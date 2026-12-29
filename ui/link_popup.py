"""Popup next to the mouse when a media link is copied, with a spotlight behind it."""
from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QPainter, QRadialGradient
from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from src.settings import Settings
from ui.combo import ComboBox
from ui.downloader_page import AUDIO_FORMATS, DEFAULT_QUALITIES
from ui.theme import ACCENT
from ui.widgets import label

WIDTH = 340
_FLAGS = (Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
          | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.NoDropShadowWindowHint)


def place_near(point: QPoint, width: int, height: int, area: QRect, gap: int = 18) -> QPoint:
    """Below and right of the mouse, flipped or clamped to stay on the screen."""
    x, y = point.x() + gap, point.y() + gap
    if x + width > area.right():
        x = point.x() - gap - width
    if y + height > area.bottom():
        y = point.y() - gap - height
    return QPoint(max(area.left(), min(x, area.right() - width)),
                  max(area.top(), min(y, area.bottom() - height)))


class Spotlight(QWidget):
    """Soft glow that draws the eye. Mouse clicks pass straight through it."""

    def __init__(self) -> None:
        super().__init__(None, _FLAGS | Qt.WindowType.WindowTransparentForInput)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.resize(720, 520)
        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setDuration(1800)
        self._fade.setKeyValueAt(0.0, 0.0)
        self._fade.setKeyValueAt(0.15, 1.0)
        self._fade.setKeyValueAt(0.6, 0.85)
        self._fade.setKeyValueAt(1.0, 0.0)
        self._fade.finished.connect(self.hide)

    def flash(self, center: QPoint) -> None:
        self.move(center - self.rect().center())
        self.setWindowOpacity(0.0)
        self.show()
        self._fade.stop()
        self._fade.start()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.translate(self.rect().center())
        painter.scale(1.0, self.height() / self.width())  # oval instead of circle
        radius = self.width() / 2
        gradient = QRadialGradient(0, 0, radius)
        for position, alpha in ((0.0, 170), (0.45, 110), (0.75, 40), (1.0, 0)):
            color = QColor(ACCENT)
            color.setAlpha(alpha)
            gradient.setColorAt(position, color)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        painter.drawEllipse(QPoint(0, 0), int(radius), int(radius))


class LinkPopup(QWidget):
    quick_download = Signal(str, str, object)  # url, "Video"/"Audio", quality or format
    customize = Signal(str)

    def __init__(self, settings: Settings) -> None:
        super().__init__(None, _FLAGS)
        self.settings = settings
        self.url = ""
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)  # keep typing elsewhere
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.setFixedWidth(WIDTH)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        frame = QFrame()
        frame.setObjectName("popup")
        outer.addWidget(frame)
        body = QVBoxLayout(frame)
        body.setContentsMargins(16, 12, 16, 16)
        body.setSpacing(10)

        top = QHBoxLayout()
        top.addWidget(label("Media link detected", "heading"), 1)
        close = QPushButton("\u2715")
        close.setObjectName("close")
        close.clicked.connect(self.hide)
        top.addWidget(close)
        body.addLayout(top)
        self.link = label("", "muted")
        self.link.setTextFormat(Qt.TextFormat.PlainText)
        self.link.setWordWrap(False)
        body.addWidget(self.link)
        self.format_box = ComboBox()
        for text, value in DEFAULT_QUALITIES:
            self.format_box.addItem(f"Video  \u00b7  {text}", ("Video", value or 0))
        for text, value in AUDIO_FORMATS:
            self.format_box.addItem(f"Audio  \u00b7  {text}", ("Audio", value))
        body.addWidget(self.format_box)
        row = QHBoxLayout()
        self.quick_button = QPushButton("Quick download")
        self.quick_button.setObjectName("primary")
        self.quick_button.clicked.connect(self._quick)
        self.custom_button = QPushButton("Customize")
        self.custom_button.setObjectName("secondary")
        self.custom_button.clicked.connect(self._customize)
        row.addWidget(self.quick_button, 1)
        row.addWidget(self.custom_button)
        body.addLayout(row)

        self.spotlight = Spotlight()
        self._slide = QPropertyAnimation(self, b"pos", self)
        self._slide.setDuration(180)
        self._slide.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._idle = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self._tick)

    def show_link(self, url: str) -> None:
        self.url = url
        short = url.split("://", 1)[-1].removeprefix("www.")
        self.link.setText(short if len(short) <= 44 else short[:43] + "\u2026")
        audio = self.settings.get("default_type") == "Audio"
        wanted = ("Audio", self.settings.get("default_audio")) if audio else \
            ("Video", self.settings.get("default_quality"))
        for index in range(self.format_box.count()):
            if tuple(self.format_box.itemData(index)) == wanted:
                self.format_box.setCurrentIndex(index)
        self.adjustSize()
        mouse = QCursor.pos()
        screen = QGuiApplication.screenAt(mouse) or QGuiApplication.primaryScreen()
        target = place_near(mouse, self.width(), self.height(), screen.availableGeometry())
        if self.settings.get("spotlight"):
            self.spotlight.flash(target + self.rect().center())
        self._slide.stop()
        self._slide.setStartValue(target + QPoint(0, 12))
        self._slide.setEndValue(target)
        self.move(target + QPoint(0, 12))
        self.show()
        self.raise_()
        self._slide.start()
        self._idle = 0.0
        self._timer.start()

    def hideEvent(self, event) -> None:
        self._timer.stop()
        self.spotlight.hide()
        super().hideEvent(event)

    def _tick(self) -> None:
        """Close after the chosen time, but not while you are using the popup."""
        seconds = self.settings.get("popup_seconds")
        if self.underMouse() or self.format_box.view().isVisible():
            self._idle = 0.0
            return
        self._idle += 0.25
        if seconds and self._idle >= seconds:
            self.hide()

    def _quick(self) -> None:
        media_type, value = self.format_box.currentData()
        self.hide()
        self.quick_download.emit(self.url, media_type, value)

    def _customize(self) -> None:
        self.hide()
        self.customize.emit(self.url)
