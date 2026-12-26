"""'Download only part of it': checkbox, slider and exact time fields."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from src.ffmpeg import ffmpeg_folder
from src.timecode import format_time, parse_time
from src.trim import grab_frame
from src.workers import Task
from ui.media_card import rounded_thumbnail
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
        pictures = QHBoxLayout()
        self.frames = []
        for caption in ("Starts here", "Ends here"):
            column = QVBoxLayout()
            frame = QLabel()
            frame.setObjectName("thumbnail")
            frame.setFixedSize(240, 135)
            frame.setAlignment(Qt.AlignmentFlag.AlignCenter)
            column.addWidget(frame)
            column.addWidget(label(caption, "muted"))
            pictures.addLayout(column)
            self.frames.append(frame)
        pictures.addStretch()
        self.preview_area = QWidget()
        self.preview_area.setLayout(pictures)
        inner.addWidget(self.preview_area)
        layout.addWidget(self.controls)

        self._preview = None
        self._task = None
        self._shown = [None, None]  # the second each picture belongs to
        self._delay = QTimer(self)
        self._delay.setSingleShot(True)
        self._delay.setInterval(400)
        self._delay.timeout.connect(self._load_frame)

        self.slider.changed.connect(self._show_values)
        self.enable_box.toggled.connect(self.controls.setVisible)
        self.enable_box.toggled.connect(lambda: self._delay.start())
        self.set_duration(None)

    def set_duration(self, duration: float | None, preview: tuple | None = None) -> None:
        self._preview = preview
        self._shown = [None, None]
        for frame in getattr(self, "frames", []):
            frame.clear()
        self.preview_area.setVisible(preview is not None)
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
        self._delay.start()

    def _load_frame(self) -> None:
        """Fetch one missing picture at a time, then look again."""
        folder = ffmpeg_folder()
        if self._task or not self._preview or not folder or not self.enable_box.isChecked():
            return
        # The very last moment has no picture, so the end uses one second earlier.
        wanted = [self.slider.low, max(self.slider.low, self.slider.high - 1)]
        for side, second in enumerate(wanted):
            if self._shown[side] != second:
                url, headers = self._preview
                self._request = (side, second, url)
                self.frames[side].setText("Loading...")
                self._task = Task(lambda: grab_frame(folder, url, headers, second), self)
                self._task.succeeded.connect(self._frame_ready)
                self._task.failed.connect(self._frame_failed)
                self._task.start()
                return

    def _frame_ready(self, data) -> None:
        self._finish_frame(rounded_thumbnail(data, 240, 135))

    def _frame_failed(self, _message: str) -> None:
        self._finish_frame(None)

    def _finish_frame(self, picture) -> None:
        side, second, url = self._request
        self._task.deleteLater()
        self._task = None
        if self._preview and self._preview[0] == url:  # still the same video
            self._shown[side] = second
            if picture:
                self.frames[side].setPixmap(picture)
            else:
                self.frames[side].setText("No preview")
        self._load_frame()
