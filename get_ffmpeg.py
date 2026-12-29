"""Downloads FFmpeg (Windows 64-bit, shared build) into the bin folder."""
import shutil
import tempfile
import urllib.request
import zipfile
from pathlib import Path

# The "shared" build keeps the code in DLLs, so it is much smaller than the static one.
URL = ("https://github.com/yt-dlp/FFmpeg-Builds/releases/download/latest/"
       "ffmpeg-master-latest-win64-gpl-shared.zip")


def main() -> None:
    target = Path(__file__).resolve().parent / "bin"
    target.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as temp:
        archive = Path(temp) / "ffmpeg.zip"
        print("Downloading FFmpeg (large file, this can take a few minutes)...")
        with urllib.request.urlopen(URL) as response, archive.open("wb") as output:
            shutil.copyfileobj(response, output)
        with zipfile.ZipFile(archive) as files:
            wanted = {}
            for entry in files.namelist():
                parts = entry.split("/")
                name = parts[-1]
                if len(parts) >= 2 and parts[-2] == "bin" and (
                        name in ("ffmpeg.exe", "ffprobe.exe") or name.endswith(".dll")):
                    wanted[name] = entry
                elif name == "LICENSE.txt":
                    wanted["FFMPEG-LICENSE.txt"] = entry
            if not {"ffmpeg.exe", "ffprobe.exe"} <= wanted.keys():
                raise SystemExit("The archive did not contain ffmpeg.exe and ffprobe.exe.")
            for old in [*target.glob("*.dll"), target / "ffmpeg.exe", target / "ffprobe.exe"]:
                old.unlink(missing_ok=True)
            for name, entry in wanted.items():
                with files.open(entry) as source, (target / name).open("wb") as output:
                    shutil.copyfileobj(source, output)
    print(f"Done. FFmpeg is in {target}")


if __name__ == "__main__":
    main()
