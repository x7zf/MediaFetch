"""Run by GitHub Actions: is a link copied in another program noticed?"""
import subprocess
import sys
import time

sys.path.insert(0, ".")

from PySide6.QtWidgets import QApplication

from src.clipboard import ClipboardMonitor

app = QApplication([])
monitor = ClipboardMonitor(True)
found = []
monitor.url_detected.connect(found.append)
url = "https://example.com/clip.mp4"


def wait(seconds):
    end = time.time() + seconds
    while time.time() < end and not found:
        app.processEvents()
        time.sleep(0.05)


wait(2)
if sys.platform == "darwin":
    subprocess.run(["pbcopy"], input=url.encode(), check=True)
elif sys.platform == "win32":
    subprocess.run(["powershell", "-Command", f"Set-Clipboard '{url}'"], check=True)
else:
    subprocess.run(["xclip", "-selection", "clipboard"], input=url.encode(), check=True,
                   stdout=subprocess.DEVNULL)
wait(10)
assert found == [url], f"not detected: {found}"
print("Clipboard detection passed")
