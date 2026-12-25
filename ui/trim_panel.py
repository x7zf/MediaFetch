"""'Download only part of it': checkbox, slider and exact time fields."""
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from src.timecode import format_time, parse_time
from ui.range_slider import RangeSlider
from ui.widgets import label


class TrimPanel(QWidget):
    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(10)
        self.enable_box = QCheckBox("Download only a part (from A to B)")
        layout.addWidget(self.enable_box)

        self.controls = QWidget()
        inner = QVBoxLayout(self.controls)
        inner.setContentsMargins(0, 0, 0, 0)
        self.slider = RangeSlider()
        inner.addWidget(self.slider)
        row = QHBoxLayout()
        self.start_field, self.end_field = QLineEdit(), QLineEdit()
        self.length = label("", "muted")
        for caption, field in (("Start", self.start_field), ("End", self.end_field)):
            row.addWidget(label(caption, "muted"))
            field.setFixedWidth(100)
            field.editingFinished.connect(self._typed)
            row.addWidget(field)
            row.addSpacing(12)
        row.addWidget(self.length, 1)
        inner.addLayout(row)
        layout.addWidget(self.controls)

        self.slider.changed.connect(self._show_values)
        self.enable_box.toggled.connect(self.controls.setVisible)
        self.set_duration(None)

    def set_duration(self, duration: float | None) -> None:
        usable = bool(duration and duration >= 2)
        self.enable_box.setChecked(False)
        self.enable_box.setEnabled(usable)
        self.controls.hide()
        self.slider.set_maximum(int(duration) if usable else 1)
        self.setVisible(usable)

    def selection(self) -> tuple[int | None, int | None]:
        """(start, end) in seconds, or (None, None) for the whole file."""
        if not self.enable_box.isChecked():
            return None, None
        self._typed()
        low, high = self.slider.low, self.slider.high
        if low == 0 and high == self.slider.maximum:
            return None, None
        return low, high

    def _typed(self) -> None:
        low, high = parse_time(self.start_field.text()), parse_time(self.end_field.text())
        self.slider.set_values(self.slider.low if low is None else low,
                               self.slider.high if high is None else high)

    def _show_values(self, low: int, high: int) -> None:
        self.start_field.setText(format_time(low))
        self.end_field.setText(format_time(high))
        self.length.setText(f"Length {format_time(high - low)}")
