"""A slider with two handles for choosing a start and an end."""
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from ui.theme import ACCENT, TEXT

RADIUS = 9


class RangeSlider(QWidget):
    changed = Signal(int, int)

    def __init__(self) -> None:
        super().__init__()
        self.maximum = 1
        self.low, self.high = 0, 1
        self._dragging: str | None = None
        self._active = "low"
        self.setMinimumHeight(28)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_maximum(self, maximum: int) -> None:
        self.maximum = max(1, maximum)
        self.set_values(0, self.maximum)

    def set_values(self, low: int, high: int) -> None:
        """Keeps at least one second between the handles."""
        self.low = max(0, min(low, self.maximum - 1))
        self.high = max(self.low + 1, min(high, self.maximum))
        self.update()
        self.changed.emit(self.low, self.high)

    def _x(self, value: int) -> float:
        return RADIUS + (self.width() - 2 * RADIUS) * value / self.maximum

    def _value(self, x: float) -> int:
        span = max(1, self.width() - 2 * RADIUS)
        return round((x - RADIUS) / span * self.maximum)

    def _move(self, value: int) -> None:
        if self._active == "low":
            self.set_values(min(value, self.high - 1), self.high)
        else:
            self.set_values(self.low, max(value, self.low + 1))

    def mousePressEvent(self, event) -> None:
        x = event.position().x()
        to_low, to_high = abs(x - self._x(self.low)), abs(x - self._x(self.high))
        self._active = "low" if to_low < to_high or (to_low == to_high and x < self._x(self.low)) else "high"
        self._dragging = self._active
        self._move(self._value(x))

    def mouseMoveEvent(self, event) -> None:
        if self._dragging:
            self._move(self._value(event.position().x()))

    def mouseReleaseEvent(self, event) -> None:
        self._dragging = None

    def keyPressEvent(self, event) -> None:
        step = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1}.get(event.key())
        if step is None:
            super().keyPressEvent(event)
        else:
            self._move((self.low if self._active == "low" else self.high) + step)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        middle = self.height() / 2
        painter.setBrush(QColor("#2d3240"))
        painter.drawRoundedRect(QRectF(RADIUS, middle - 3, self.width() - 2 * RADIUS, 6), 3, 3)
        painter.setBrush(QColor(ACCENT))
        painter.drawRect(QRectF(self._x(self.low), middle - 3, self._x(self.high) - self._x(self.low), 6))
        for value in (self.low, self.high):
            painter.setBrush(QColor(TEXT))
            painter.drawEllipse(QRectF(self._x(value) - RADIUS, middle - RADIUS, 2 * RADIUS, 2 * RADIUS))
