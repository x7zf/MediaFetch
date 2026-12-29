# Third-party software

The MediaFetch installers include these programs and libraries. Each keeps its own licence.

| Component | Licence | Source |
|---|---|---|
| FFmpeg and ffprobe (GPL; Apple silicon Macs use the Homebrew build and its libraries, https://formulae.brew.sh/formula/ffmpeg; Intel Macs use https://evermeet.cx/ffmpeg/) | GPL-3.0, see `_internal/bin/FFMPEG-LICENSE.txt` | https://github.com/FFmpeg/FFmpeg (build scripts: https://github.com/yt-dlp/FFmpeg-Builds) |
| Qt and PySide6 | LGPL-3.0 | https://code.qt.io/cgit/pyside/pyside-setup.git and https://download.qt.io |
| yt-dlp | Unlicense | https://github.com/yt-dlp/yt-dlp |
| yt-dlp-ejs | Unlicense, includes MIT and ISC parts | https://github.com/yt-dlp/ejs |
| Deno | MIT | https://github.com/denoland/deno |
| Python | PSF License | https://www.python.org |
| mutagen | GPL-2.0-or-later | https://github.com/quodlibet/mutagen |
| PyCryptodomex | BSD and public domain | https://github.com/Legrandin/pycryptodome |
| Brotli | MIT | https://github.com/google/brotli |
| certifi | MPL-2.0 | https://github.com/certifi/python-certifi |
| requests | Apache-2.0 | https://github.com/psf/requests |
| urllib3 | MIT | https://github.com/urllib3/urllib3 |
| websockets | BSD-3-Clause | https://github.com/python-websockets/websockets |
| PyInstaller bootloader | GPL-2.0 with an exception for bundled apps | https://github.com/pyinstaller/pyinstaller |

The GPL and LGPL licence texts are at https://www.gnu.org/licenses/.
The Qt libraries are separate files in `_internal`, so they can be replaced.
