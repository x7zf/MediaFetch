"""Cuts the part between two times out of a downloaded file."""
import os
import subprocess
import tempfile
import threading
from pathlib import Path

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def trim(ffmpeg_dir: str, source: Path, start: float, end: float, is_video: bool,
         on_percent, is_cancelled) -> Path | None:
    """Return the trimmed file, or None if cancelled. Raises RuntimeError on failure."""
    label = f"{stamp(start)}-{stamp(end)}"
    suffix = ".mp4" if is_video else source.suffix
    target = source.with_name(f"{source.stem} [{label}]{suffix}")
    if is_video:
        # Re-encoding gives an exact cut; copying could only cut at keyframes.
        codec = ["-map", "0:v:0?", "-map", "0:a:0?", "-c:v", "libx264", "-preset", "veryfast",
                 "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                 "-movflags", "+faststart"]
    else:
        codec = ["-map", "0:a:0", "-c", "copy"]  # no quality loss
    command = [_executable(ffmpeg_dir), "-y", "-nostdin", "-loglevel", "error",
               "-ss", str(start), "-i", str(source), "-t", str(end - start), *codec]
    return target if _run(command, target, end - start, on_percent, is_cancelled) else None


def fetch_section(ffmpeg_dir: str, inputs: list[dict], target: Path, start: float, end: float,
                  codec: list[str], on_percent, is_cancelled) -> bool:
    """Download only start..end straight from the media addresses. False if cancelled."""
    command = [_executable(ffmpeg_dir), "-y", "-nostdin", "-loglevel", "error"]
    for item in inputs:
        command += [*network_input(item["url"], item.get("http_headers")), "-ss", str(start),
                    "-t", str(end - start), "-i", item["url"]]
    if len(inputs) == 2:
        command += ["-map", "0:v:0", "-map", "1:a:0"]
    return _run([*command, *codec], target, end - start, on_percent, is_cancelled)


def grab_frame(ffmpeg_dir: str, url: str, headers: dict | None, second: float) -> bytes:
    """One small JPEG picture from the given time."""
    command = [_executable(ffmpeg_dir), "-nostdin", "-loglevel", "error",
               *network_input(url, headers), "-ss", str(second), "-i", url,
               "-frames:v", "1", "-vf", "scale=240:-2", "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1"]
    return subprocess.run(command, capture_output=True, timeout=40, check=True,
                          creationflags=_NO_WINDOW).stdout


def network_input(url: str, headers: dict | None) -> list[str]:
    """Options for reading a web address. Only web protocols are allowed."""
    if not url.lower().startswith(("http://", "https://")):
        raise ValueError("Unsupported media address.")
    options = ["-protocol_whitelist", "http,https,tcp,tls,crypto,httpproxy", "-rw_timeout", "30000000"]
    lines = "".join(f"{key}: {value}\r\n" for key, value in (headers or {}).items()
                    if not set("\r\n") & set(f"{key}{value}"))
    return options + (["-headers", lines] if lines else [])


def _executable(ffmpeg_dir: str) -> str:
    return str(Path(ffmpeg_dir) / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg"))


def _run(command: list[str], target: Path, length: float, on_percent, is_cancelled) -> bool:
    command = [*command, "-progress", "pipe:1", "-nostats", str(target)]
    finished = threading.Event()
    with tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=errors, text=True,
                                   creationflags=_NO_WINDOW)

        def watch():  # stops FFmpeg even while it is waiting for the network
            while not finished.wait(0.2):
                if is_cancelled():
                    process.kill()
                    return

        threading.Thread(target=watch, daemon=True).start()
        try:
            for line in process.stdout:
                key, _, value = line.strip().partition("=")
                if key == "out_time_us" and value.isdigit():
                    on_percent(min(100.0, int(value) / 10_000 / length))
            process.wait()
        finally:
            finished.set()
            if process.poll() is None:
                process.kill()
                process.wait()
        if is_cancelled():
            return False
        if process.returncode != 0 or not target.is_file() or not target.stat().st_size:
            errors.seek(0)
            detail = errors.read().decode(errors="replace").strip()[-200:]
            raise RuntimeError(f"FFmpeg failed. {detail}")
    return True


def stamp(seconds: float) -> str:
    hours, rest = divmod(int(seconds), 3600)
    minutes, secs = divmod(rest, 60)
    return (f"{hours}h" if hours else "") + f"{minutes}m{secs:02}s"
