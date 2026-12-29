"""All direct use of yt-dlp lives here. Nothing in this file touches the UI."""
import copy
import re
import shutil
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from src.ffmpeg import deno_path, ffmpeg_folder
from src.sites import site_folder
from src.trim import fetch_section, stamp, trim


@dataclass
class Quality:
    height: int
    size: int | None  # estimated bytes, including audio


@dataclass
class PlaylistEntry:
    url: str
    title: str
    duration: float | None
    index: int | None = None  # set when the video has no address of its own


@dataclass
class MediaInfo:
    url: str
    title: str
    site: str
    duration: float | None
    thumbnail: bytes | None
    qualities: list[Quality] = field(default_factory=list)  # highest first
    entries: list[PlaylistEntry] = field(default_factory=list)  # playlists only
    raw: dict | None = field(default=None, repr=False)  # lets the download skip a second lookup
    fetched: float = 0.0
    preview: tuple[str, dict] | None = None  # small video stream for trim pictures


class MediaError(Exception):
    """A problem that can be shown to the user as it is."""


def _runtime_options() -> dict:
    path = deno_path()
    return {"js_runtimes": {"deno": {"path": path}}} if path else {}


class _SilentLogger:
    def debug(self, message): pass
    def warning(self, message): pass
    def error(self, message): pass


def fetch_info(url: str) -> MediaInfo:
    import yt_dlp  # slow to load, so not imported before it is needed

    options = {
        "quiet": True,
        "no_warnings": True,
        "logger": _SilentLogger(),
        "noplaylist": True,
        "extract_flat": "in_playlist",  # don't walk through whole playlists
        "playlistend": 500,
        "socket_timeout": 20,
        **_runtime_options(),
    }
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            data = ydl.extract_info(url, download=False)
            if not data:
                raise MediaError("No media was found at this link.")
            if data.get("_type") in ("playlist", "multi_video"):
                return _playlist_info(url, data)
            if data.get("live_status") in ("is_live", "is_upcoming"):
                raise MediaError("Live and upcoming streams are not supported. Try again after it ends.")
            raw = ydl.sanitize_info(data, True)
            thumbnail = _load_thumbnail(ydl, data.get("thumbnail"))
    except yt_dlp.utils.DownloadError as error:
        raise MediaError(clean_error(str(error))) from error

    return MediaInfo(
        url=url,
        title=data.get("title") or "Untitled",
        site=data.get("extractor_key") or "Unknown site",
        duration=data.get("duration"),
        thumbnail=thumbnail,
        qualities=list_qualities(data.get("formats") or [], data.get("duration")),
        preview=_preview_stream(data),
        raw=raw,
        fetched=time.monotonic(),
    )


def _playlist_info(url: str, data: dict) -> MediaInfo:
    entries = []
    for number, item in enumerate(data.get("entries") or [], start=1):
        if not item or item.get("ie_key") == "YoutubeTab" or item.get("_type") == "playlist":
            continue  # unavailable, or a list inside the list
        own = item.get("url") if item.get("_type") in ("url", "url_transparent") else None
        entries.append(PlaylistEntry(
            url=own or url,
            title=item.get("title") or own or f"Video {number}",
            duration=item.get("duration"),
            index=None if own else number,
        ))
    if not entries:
        raise MediaError("No videos were found. Open a specific playlist or video.")
    return MediaInfo(url=url, title=data.get("title") or "Playlist",
                     site=data.get("extractor_key") or "Unknown site",
                     duration=None, thumbnail=None, entries=entries)


_FFMPEG_PROTOCOLS = ("http", "https", "m3u8", "m3u8_native")


def _preview_stream(data: dict) -> tuple[str, dict] | None:
    formats = data.get("formats") or [data]
    usable = [f for f in formats if f.get("url") and f.get("vcodec") != "none"
              and f.get("ext") not in ("mhtml", "mp3", "m4a")
              and f.get("protocol", "https") in _FFMPEG_PROTOCOLS
              and (f.get("height") or 999) >= 144]
    if not usable:
        return None
    best = min(usable, key=lambda f: f.get("height") or 9999)
    return best["url"], best.get("http_headers") or {}


def clean_error(message: str) -> str:
    message = re.sub(r"\x1b\[[0-9;]*m", "", message)
    message = message.removeprefix("ERROR: ").strip()
    return message[:300] or "The link could not be read."


def _load_thumbnail(ydl, url: str | None) -> bytes | None:
    if not url:
        return None
    try:
        with ydl.urlopen(url) as response:
            return response.read(5_000_000)
    except Exception:
        return None  # a missing picture is not an error


def _size(item: dict | None, duration: float | None) -> int | None:
    if not item:
        return None
    size = item.get("filesize") or item.get("filesize_approx")
    if not size and duration and item.get("tbr"):
        size = item["tbr"] * 1000 / 8 * duration
    return int(size) if size else None


def list_qualities(formats: list[dict], duration: float | None) -> list[Quality]:
    """One entry per resolution. 'height' is the short side, so vertical video works."""
    audio_only = [f for f in formats if f.get("vcodec") == "none" and f.get("acodec") != "none"]
    best_audio = max(audio_only, key=lambda f: f.get("abr") or f.get("tbr") or 0, default=None)

    best: dict[int, dict] = {}
    for item in formats:
        if item.get("vcodec") == "none" or not item.get("height"):
            continue
        height = min(item["height"], item.get("width") or item["height"])
        if height < 144:
            continue  # storyboards and previews
        if height not in best or (item.get("tbr") or 0) > (best[height].get("tbr") or 0):
            best[height] = item

    result = []
    for height in sorted(best, reverse=True):
        size = _size(best[height], duration)
        if size and best[height].get("acodec") == "none":
            size += _size(best_audio, duration) or 0
        result.append(Quality(height, size))
    return result


# ---------------------------------------------------------------- downloading

@dataclass
class DownloadRequest:
    url: str
    folder: str
    audio_format: str | None = None  # "mp3", "m4a", "wav", "best"; None means video
    height: int | None = None        # video only; None means best
    start: float | None = None       # seconds; with 'end', keep only this part
    end: float | None = None
    playlist_index: int | None = None  # which video of a page holding several
    fast_trim: bool = True             # fetch only the wanted part if possible
    sort_by_site: bool = False         # save into a subfolder named after the website
    info: dict | None = field(default=None, repr=False)  # result of an earlier lookup
    info_time: float = 0.0


@dataclass
class Progress:
    status: str
    percent: float | None = None
    speed: float | None = None  # bytes per second
    eta: float | None = None    # seconds
    total: int | None = None    # bytes


class Cancelled(Exception):
    pass


def build_options(request: DownloadRequest) -> dict:
    options = {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "logger": _SilentLogger(),
        "noplaylist": True,
        "socket_timeout": 20,
        "windowsfilenames": True,
        "concurrent_fragment_downloads": 5,  # much faster for streams split into pieces
        **_runtime_options(),
    }
    if request.audio_format is None:
        resolution = f"res:{request.height}" if request.height else "res"
        options["format"] = "bv*+ba/b"
        # At equal resolution, prefer H.264 and AAC because they play everywhere.
        options["format_sort"] = [resolution, "fps", "vcodec:h264", "acodec:aac"]
        options["merge_output_format"] = "mp4/mkv"
        options["outtmpl"] = "%(title).80B [%(id).24B]%(height& {}p|)s.%(ext)s"
    else:
        options["format"] = "ba/b"
        if request.audio_format == "m4a":
            # An AAC source is copied as it is; anything else is converted to AAC.
            options["format"] = "ba[acodec^=mp4a]/ba[acodec=aac]/ba/b"
        options["outtmpl"] = "%(title).80B [%(id).24B].%(ext)s"
        options["postprocessors"] = [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": request.audio_format,
            "preferredquality": "0" if request.audio_format == "mp3" else "192",
        }]
    return options


_move_lock = threading.Lock()  # two downloads must not pick the same name


def _free_name(path: Path) -> Path:
    """Never overwrite an existing file."""
    candidate, number = path, 2
    while candidate.exists():
        candidate = path.with_name(f"{path.stem} ({number}){path.suffix}")
        number += 1
    return candidate


def _section_codec(audio_format: str | None, source_codec: str) -> tuple[str, list[str]] | None:
    """File ending and FFmpeg settings for a section, or None if unsure."""
    aac = source_codec.startswith(("mp4a", "aac"))
    if audio_format is None:
        return ".mp4", ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"]
    if audio_format == "mp3":
        return ".mp3", ["-vn", "-c:a", "libmp3lame", "-q:a", "0"]
    if audio_format == "wav":
        return ".wav", ["-vn", "-c:a", "pcm_s16le"]
    if audio_format == "m4a":
        return ".m4a", ["-vn", "-c:a", "copy"] if aac else ["-vn", "-c:a", "aac", "-b:a", "192k"]
    ending = ".m4a" if aac else {"opus": ".opus", "mp3": ".mp3"}.get(source_codec)
    return (ending, ["-vn", "-c:a", "copy"]) if ending else None


INFO_LIFETIME = 30 * 60  # media addresses expire, so older lookups are repeated


def _extract(ydl, request: DownloadRequest, download_now: bool) -> dict:
    """Use the earlier lookup if it is fresh, otherwise look the link up again."""
    import yt_dlp

    if request.info and time.monotonic() - request.info_time < INFO_LIFETIME:
        try:
            return ydl.process_ie_result(copy.deepcopy(request.info), download=download_now)
        except (yt_dlp.utils.DownloadError, yt_dlp.utils.ExtractorError,
                yt_dlp.utils.EntryNotInPlaylist) as error:
            print(f"Looking the link up again: {error}")
            request.info = None
    return ydl.extract_info(request.url, download=download_now)


def _fetch_part(request, options, work: Path, ffmpeg: str, report, cancel) -> Path | None:
    """Download only the chosen part. None means: use the normal way instead."""
    import yt_dlp

    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            data = _extract(ydl, request, False)
            if data.get("entries"):
                data = next(e for e in data["entries"] if e)
            inputs = data.get("requested_formats") or [data]
            if len(inputs) > 2 or any(i.get("protocol") not in _FFMPEG_PROTOCOLS for i in inputs):
                return None
            choice = _section_codec(request.audio_format, str(inputs[-1].get("acodec") or ""))
            if not choice:
                return None
            ending, codec = choice
            name = Path(ydl.prepare_filename(data)).stem
        target = work / f"{name} [{stamp(request.start)}-{stamp(request.end)}]{ending}"
        report(Progress("Downloading part", percent=0))
        done = fetch_section(ffmpeg, inputs, target, request.start, request.end, codec,
                             lambda percent: report(Progress("Downloading part", percent=percent)),
                             cancel.is_set)
    except Exception as error:  # fall back to downloading everything
        print(f"Fast trim not possible: {error}")
        return None
    if not done:
        raise Cancelled
    return target


def download(request: DownloadRequest, report, cancel: threading.Event) -> Path:
    """Download one item and return the final file. 'report' receives Progress."""
    import yt_dlp

    ffmpeg = ffmpeg_folder()
    if not ffmpeg:
        raise MediaError("FFmpeg was not found. Run get_ffmpeg.py and try again.")

    last_report = 0.0

    def check_cancel():
        if cancel.is_set():
            raise Cancelled

    def on_download(data):
        nonlocal last_report
        check_cancel()
        if data["status"] != "downloading" or time.monotonic() - last_report < 0.2:
            return
        last_report = time.monotonic()
        info = data.get("info_dict") or {}
        part = "audio" if info.get("vcodec") == "none" else "video"
        if request.audio_format:
            part = "audio"
        total = data.get("total_bytes") or data.get("total_bytes_estimate")
        done = data.get("downloaded_bytes")
        report(Progress(
            f"Downloading {part}",
            percent=min(100.0, done * 100 / total) if total and done is not None else None,
            speed=data.get("speed"),
            eta=data.get("eta"),
            total=int(total) if total else None,
        ))

    def on_processing(data):
        check_cancel()
        if data["status"] == "started":
            report(Progress("Processing with FFmpeg"))

    try:
        folder = Path(request.folder)
        if request.sort_by_site:
            folder = folder / site_folder(request.url)
        is_new = not folder.exists()
        folder.mkdir(parents=True, exist_ok=True)
        # Work in a private folder so cancelling never leaves or removes other files.
        work = Path(tempfile.mkdtemp(prefix=".ytdl-", dir=folder))
    except OSError as error:
        raise MediaError(f"Cannot use the download folder: {error}") from error

    try:
        options = build_options(request)
        options.update({
            "paths": {"home": str(work)},
            "ffmpeg_location": ffmpeg,
            "progress_hooks": [on_download],
            "postprocessor_hooks": [on_processing],
        })
        check_cancel()
        report(Progress("Starting"))
        if request.playlist_index:
            options.update({"noplaylist": False, "playlist_items": str(request.playlist_index)})
        trimming = request.start is not None and request.end is not None
        source = None
        if trimming and request.fast_trim:
            source = _fetch_part(request, options, work, ffmpeg, report, cancel)
            check_cancel()
        if source:
            trimming = False  # already cut
        else:
            with yt_dlp.YoutubeDL(options) as ydl:
                data = _extract(ydl, request, True)
            check_cancel()
            if data and data.get("entries"):
                data = next((e for e in data["entries"] if e), None)
            files = (data or {}).get("requested_downloads") or []
            source = Path(files[0]["filepath"]) if files else None
            if not source or not source.is_file():
                raise MediaError("The download finished without producing a file.")
        if trimming:
            report(Progress("Trimming", percent=0))
            source = trim(ffmpeg, source, request.start, request.end,
                          request.audio_format is None,
                          lambda percent: report(Progress("Trimming", percent=percent)),
                          cancel.is_set)
            if source is None:
                raise Cancelled
        with _move_lock:
            target = _free_name(folder / source.name)
            shutil.move(source, target)
        return target
    except yt_dlp.utils.DownloadError as error:
        check_cancel()
        raise MediaError(clean_error(str(error))) from error
    finally:
        shutil.rmtree(work, ignore_errors=True)
        if request.sort_by_site and is_new:
            try:
                folder.rmdir()  # only succeeds if nothing was saved in it
            except OSError:
                pass
