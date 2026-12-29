"""Small progress bar in the corner of the screen while you use other programs."""
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFrame, QHBoxLayout, QProgressBar, QPushButton, QVBoxLayout, QWidget

from src import queue as q
from ui.widgets import label

WIDTH = 300
DONE_SECONDS = 5


class ProgressOverlay(QWidget):
    open_requested = Signal()

    def __init__(self, queue: q.DownloadQueue) -> None:
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.WindowDoesNotAcceptFocus)  # never takes your typing
        self.queue = queue
        self.dismissed = False
        self._busy = False
        self._batch: list = []  # items shown since the queue was last empty
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.setFixedWidth(WIDTH)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        frame = QFrame()
        frame.setObjectName("popup")
        outer.addWidget(frame)
        body = QVBoxLayout(frame)
        body.setContentsMargins(14, 10, 14, 12)
        body.setSpacing(6)
        top = QHBoxLayout()
        self.title = label("", "heading")
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setWordWrap(False)
        top.addWidget(self.title, 1)
        close = QPushButton("\u2715")
        close.setObjectName("close")
        close.clicked.connect(self.dismiss)
        top.addWidget(close)
        body.addLayout(top)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        body.addWidget(self.bar)
        self.detail = label("", "muted")
        body.addWidget(self.detail)

        self._done_timer = QTimer(self)
        self._done_timer.setSingleShot(True)
        self._done_timer.timeout.connect(self.hide)

    def dismiss(self) -> None:
        """Closed by you: stays away until the next new batch of downloads."""
        self.dismissed = True
        self.hide()

    def refresh(self, wanted: bool, reading: int) -> None:
        """wanted: you are outside the app. reading: quick downloads still being looked up."""
        active = [i for i in self.queue.items if i.state not in q.FINISHED]
        if not active and not reading:
            self._busy = False
            self._finish(wanted)
            return
        if not self._busy:  # something new after being idle
            self._busy = True
            self._done_timer.stop()
            self.dismissed = False
            self._batch = []
        self._batch += [i for i in active if i not in self._batch]
        if not wanted or self.dismissed:
            self.hide()
            return

        running = [i for i in active if i.state == q.RUNNING]
        first = running[0] if running else (active[0] if active else None)
        progress = first.progress if first else None
        self._set_title(first.info.title if first else "Reading link...")
        finished = sum(i.state in q.FINISHED for i in self._batch)
        percent = progress.percent if progress else None
        if percent is None:
            self.bar.setRange(0, 0)
        else:
            self.bar.setRange(0, 100)
            self.bar.setValue(int(percent))
        parts = [progress.status if progress else "Starting"]
        if percent is not None:
            parts.append(f"{percent:.0f}%")
        if len(self._batch) > 1:
            parts.append(f"{finished} of {len(self._batch)} done")
        self.detail.setText("  \u00b7  ".join(parts))
        self._place()

    def _finish(self, wanted: bool) -> None:
        if not self._batch:
            if not self._done_timer.isActive():
                self.hide()
            return
        states = [i.state for i in self._batch]
        self._batch = []
        done, failed = states.count(q.COMPLETED), states.count(q.FAILED)
        if not wanted or self.dismissed or not (done or failed):
            self.hide()
            return
        self._set_title("Downloads finished" if not failed else "Finished with errors")
        self.bar.setRange(0, 100)
        self.bar.setValue(100)
        self.detail.setText(f"{done} completed" + (f", {failed} failed" if failed else ""))
        self._place()
        self._done_timer.start(DONE_SECONDS * 1000)

    def _set_title(self, text: str) -> None:
        self.title.setText(self.title.fontMetrics().elidedText(
            text, Qt.TextElideMode.ElideRight, WIDTH - 70))

    def _place(self) -> None:
        self.adjustSize()
        area = QGuiApplication.primaryScreen().availableGeometry()  # above the taskbar
        self.move(area.right() - self.width() - 16, area.bottom() - self.height() - 16)
        if not self.isVisible():
            self.show()

    def mousePressEvent(self, event) -> None:
        self.open_requested.emit()
