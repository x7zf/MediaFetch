"""Cuts the part between two times out of a downloaded file."""
import os
import subprocess
import tempfile
from pathlib import Path


def trim(ffmpeg_dir: str, source: Path, start: float, end: float, is_video: bool,
         on_percent, is_cancelled) -> Path | None:
    """Return the trimmed file, or None if cancelled. Raises RuntimeError on failure."""
    label = f"{_stamp(start)}-{_stamp(end)}"
    suffix = ".mp4" if is_video else source.suffix
    target = source.with_name(f"{source.stem} [{label}]{suffix}")
    if is_video:
        # Re-encoding gives an exact cut; copying could only cut at keyframes.
        codec = ["-map", "0:v:0", "-map", "0:a:0?", "-c:v", "libx264", "-preset", "veryfast",
                 "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                 "-movflags", "+faststart"]
    else:
        codec = ["-map", "0:a:0", "-c", "copy"]  # no quality loss
    executable = Path(ffmpeg_dir) / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
    command = [str(executable), "-y", "-nostdin", "-loglevel", "error",
               "-ss", str(start), "-i", str(source), "-t", str(end - start),
               *codec, "-progress", "pipe:1", "-nostats", str(target)]

    with tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(
            command, stdout=subprocess.PIPE, stderr=errors, text=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            for line in process.stdout:
                if is_cancelled():
                    return None
                key, _, value = line.strip().partition("=")
                if key == "out_time_us" and value.isdigit():
                    on_percent(min(100.0, int(value) / 10_000 / (end - start)))
            process.wait()
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
        if process.returncode != 0 or not target.is_file():
            errors.seek(0)
            detail = errors.read().decode(errors="replace").strip()[-200:]
            raise RuntimeError(f"Trimming failed. {detail}")
    return target


def _stamp(seconds: float) -> str:
    hours, rest = divmod(int(seconds), 3600)
    minutes, secs = divmod(rest, 60)
    return (f"{hours}h" if hours else "") + f"{minutes}m{secs:02}s"
