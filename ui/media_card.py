"""Shows what was found at a link: loading state, details or an error."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QProgressBar, QVBoxLayout, QWidget

from src.downloader import MediaInfo
from src.timecode import format_time
from ui.widgets import Card, label

WIDTH, HEIGHT = 192, 108


def rounded_thumbnail(data: bytes | None, width: int = WIDTH, height: int = HEIGHT) -> QPixmap | None:
    source = QPixmap()
    if not data or not source.loadFromData(data):
        return None
    scaled = source.scaled(width, height, Qt.AspectRatioMode.KeepAspectRatio,
                           Qt.TransformationMode.SmoothTransformation)
    result = QPixmap(scaled.size())
    result.fill(Qt.GlobalColor.transparent)
    painter = QPainter(result)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = QPainterPath()
    path.addRoundedRect(result.rect(), 10, 10)
    painter.setClipPath(path)
    painter.drawPixmap(0, 0, scaled)
    painter.end()
    return result


class MediaCard(Card):
    def __init__(self) -> None:
        super().__init__()
        self.status = label("", "muted")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)  # moving "busy" bar
        self.progress.setTextVisible(False)
        self.body.addWidget(self.status)
        self.body.addWidget(self.progress)

        self.details = QWidget()
        row = QHBoxLayout(self.details)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(16)
        self.thumbnail = QLabel()
        self.thumbnail.setObjectName("thumbnail")
        self.thumbnail.setFixedSize(WIDTH, HEIGHT)
        self.thumbnail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self.thumbnail)
        text = QVBoxLayout()
        self.title = label("", "heading")
        self.meta = label("", "muted")
        for item in (self.title, self.meta):
            item.setTextFormat(Qt.TextFormat.PlainText)
        text.addStretch()
        text.addWidget(self.title)
        text.addWidget(self.meta)
        text.addStretch()
        row.addLayout(text, 1)
        self.body.addWidget(self.details)
        self.hide()

    def show_loading(self) -> None:
        self._show_status("Fetching details...", "muted")
        self.progress.show()

    def show_error(self, message: str) -> None:
        self._show_status(message, "error")

    def show_info(self, info: MediaInfo) -> None:
        self.status.hide()
        self.progress.hide()
        picture = rounded_thumbnail(info.thumbnail)
        if picture:
            self.thumbnail.setPixmap(picture)
        else:
            self.thumbnail.setText("No preview")
        self.title.setText(info.title)
        self.meta.setText("  ·  ".join(p for p in (info.site, format_time(info.duration) if info.duration else "", f"{len(info.entries)} videos" if info.entries else "") if p))
        self.details.show()
        self.show()

    def _show_status(self, message: str, style: str) -> None:
        self.details.hide()
        self.progress.hide()
        self.status.setObjectName(style)
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)
        self.status.setText(message)
        self.status.show()
        self.show()
