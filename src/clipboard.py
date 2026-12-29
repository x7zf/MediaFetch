"""Watches the clipboard for links that yt-dlp is likely to support."""
import sys
import threading
from urllib.parse import urlparse

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QGuiApplication

MEDIA_EXTENSIONS = (".mp4", ".webm", ".mkv", ".mov", ".mp3", ".m4a", ".wav", ".m3u8", ".mpd")


def extract_url(text: str) -> str | None:
    """Return the text if it is a single http(s) link, otherwise None."""
    text = text.strip()
    if not text or len(text) > 2048 or any(c.isspace() for c in text):
        return None
    try:
        parts = urlparse(text)
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return None
    return text


def is_media_url(url: str) -> bool:
    """Check the link against yt-dlp's site-specific extractors (no network use)."""
    if urlparse(url).path.lower().endswith(MEDIA_EXTENSIONS):
        return True
    from yt_dlp.extractor import gen_extractor_classes  # slow, so imported lazily

    return any(ie.IE_NAME != "generic" and ie.suitable(url) for ie in gen_extractor_classes())


class ClipboardMonitor(QObject):
    url_detected = Signal(str)
    _checked = Signal(str)

    def __init__(self, enabled: bool, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.enabled = enabled
        self._latest: str | None = None
        self._lock = threading.Lock()
        self._checked.connect(self._report)
        self._clipboard = QGuiApplication.clipboard()
        self._seen = ""
        if sys.platform == "darwin":
            # macOS only reports changes to the app in front, so look regularly instead.
            self._seen = self._clipboard.text() if enabled else ""
            self._timer = QTimer(self)
            self._timer.timeout.connect(self._poll)
            self._timer.start(700)
        else:
            self._clipboard.dataChanged.connect(self._on_change)

    def _poll(self) -> None:
        if not self.enabled:
            return
        text = self._clipboard.text()
        if text != self._seen:
            self._seen = text
            self._on_change()

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = enabled
        self._latest = None
        if enabled and sys.platform == "darwin":
            self._seen = self._clipboard.text()  # do not react to what was copied earlier

    def _on_change(self) -> None:
        if not self.enabled or self._clipboard.ownsClipboard():
            return  # ignore text copied from inside this app
        self.check(self._clipboard.text())

    def check(self, text: str) -> None:
        self._latest = extract_url(text)
        if self._latest:
            threading.Thread(target=self._match, args=(self._latest,), daemon=True).start()

    def _match(self, url: str) -> None:
        try:
            with self._lock:
                found = is_media_url(url)
            if found:
                self._checked.emit(url)
        except Exception as error:  # never let detection crash the app
            print(f"Link detection failed: {error}")

    def _report(self, url: str) -> None:
        # Skip results that arrive after something newer was copied.
        if self.enabled and url == self._latest:
            self.url_detected.emit(url)
