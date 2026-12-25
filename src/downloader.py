"""All direct use of yt-dlp lives here. Nothing in this file touches the UI."""
import re
import shutil
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from src.ffmpeg import deno_path, ffmpeg_folder
from src.trim import trim


@dataclass
class Quality:
    height: int
    size: int | None  # estimated bytes, including audio


@dataclass
class MediaInfo:
    url: str
    title: str
    site: str
    duration: float | None
    thumbnail: bytes | None
    qualities: list[Quality] = field(default_factory=list)  # highest first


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
        "socket_timeout": 20,
        **_runtime_options(),
    }
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            data = ydl.extract_info(url, download=False)
            if not data:
                raise MediaError("No media was found at this link.")
            if data.get("_type") in ("playlist", "multi_video"):
                raise MediaError("Playlists are not supported yet. Paste a link to a single video.")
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
    )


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
        **_runtime_options(),
    }
    if request.audio_format is None:
        resolution = f"res:{request.height}" if request.height else "res"
        options["format"] = "bv*+ba/b"
        # At equal resolution, prefer H.264 and AAC because they play everywhere.
        options["format_sort"] = [resolution, "fps", "vcodec:h264", "acodec:aac"]
        options["merge_output_format"] = "mp4/mkv"
        options["outtmpl"] = "%(title).120B [%(id).40B]%(height& {}p|)s.%(ext)s"
    else:
        options["format"] = "ba/b"
        if request.audio_format == "m4a":
            # An AAC source is copied as it is; anything else is converted to AAC.
            options["format"] = "ba[acodec^=mp4a]/ba[acodec=aac]/ba/b"
        options["outtmpl"] = "%(title).120B [%(id).40B].%(ext)s"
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
        with yt_dlp.YoutubeDL(options) as ydl:
            data = ydl.extract_info(request.url, download=True)
        check_cancel()
        if data and data.get("entries"):
            data = next((e for e in data["entries"] if e), None)
        files = (data or {}).get("requested_downloads") or []
        source = Path(files[0]["filepath"]) if files else None
        if not source or not source.is_file():
            raise MediaError("The download finished without producing a file.")
        if request.start is not None and request.end is not None:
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
