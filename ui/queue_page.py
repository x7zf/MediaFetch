from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout

from src import queue as q
from src.downloader import Progress
from src.timecode import format_time
from ui.media_card import rounded_thumbnail
from ui.widgets import Card, Page, empty_state, label


def _size(value: float) -> str:
    if value >= 1024 ** 3:
        return f"{value / 1024 ** 3:.2f} GB"
    return f"{value / 1024 ** 2:.1f} MB"


def describe(progress: Progress) -> str:
    parts = [progress.status]
    if progress.percent is not None:
        parts.append(f"{progress.percent:.0f}%")
    if progress.total:
        parts.append(_size(progress.total))
    if progress.speed:
        parts.append(f"{_size(progress.speed)}/s")
    if progress.eta is not None:
        parts.append(f"{format_time(progress.eta)} left")
    return "  ·  ".join(parts)


def format_text(request) -> str:
    if request.audio_format:
        text = "Best audio" if request.audio_format == "best" else request.audio_format.upper()
    else:
        text = f"Video {request.height}p" if request.height else "Video, best"
    if request.start is not None:
        text += f", {format_time(request.start)} to {format_time(request.end)}"
    return text


class QueueCard(Card):
    def __init__(self, item: q.QueueItem) -> None:
        super().__init__()
        self.item = item
        top = QHBoxLayout()
        top.setSpacing(14)
        thumbnail = QLabel()
        thumbnail.setObjectName("thumbnail")
        thumbnail.setFixedSize(128, 72)
        thumbnail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        picture = rounded_thumbnail(item.info.thumbnail, 128, 72)
        if picture:
            thumbnail.setPixmap(picture)
        else:
            thumbnail.setText("No preview")
        top.addWidget(thumbnail)

        text = QVBoxLayout()
        title = label(item.info.title, "heading")
        source = label(f"{item.info.site}  ·  {format_text(item.request)}", "muted")
        self.status = label("", "muted")
        for widget in (title, source, self.status):
            widget.setTextFormat(Qt.TextFormat.PlainText)
            text.addWidget(widget)
        top.addLayout(text, 1)

        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.clicked.connect(item.cancel)
        self.open_button = QPushButton("Open folder")
        self.open_button.clicked.connect(self._open_folder)
        self.retry_button = QPushButton("Retry")
        self.retry_button.clicked.connect(item.retry)
        for button in (self.cancel_button, self.retry_button, self.open_button):
            button.setObjectName("secondary")
            top.addWidget(button, alignment=Qt.AlignmentFlag.AlignVCenter)
        self.body.addLayout(top)

        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.body.addWidget(self.bar)
        self.refresh()

    def refresh(self) -> None:
        item, state = self.item, self.item.state
        progress = item.progress if state == q.RUNNING else None
        if state == q.RUNNING:
            text = describe(progress) if progress else "Starting"
        elif state == q.COMPLETED:
            text = f"Completed: {item.path.name}"
        elif state == q.FAILED:
            text = f"Failed: {item.error}"
        else:
            text = {q.WAITING: "Waiting", q.CANCELLING: "Cancelling...",
                    q.CANCELLED: "Cancelled"}[state]
        self.status.setText(text)
        self.bar.setVisible(state in (q.RUNNING, q.CANCELLING))
        if progress and progress.percent is not None:
            self.bar.setRange(0, 100)
            self.bar.setValue(int(progress.percent))
        else:
            self.bar.setRange(0, 0)
        self.cancel_button.setVisible(state not in q.FINISHED)
        self.cancel_button.setEnabled(state != q.CANCELLING)
        self.open_button.setVisible(state == q.COMPLETED)
        self.retry_button.setVisible(state in (q.FAILED, q.CANCELLED))

    def _open_folder(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.item.path.parent)))


class QueuePage(Page):
    def __init__(self, queue: q.DownloadQueue) -> None:
        super().__init__("Download Queue", "Active and waiting downloads.")
        self.queue = queue
        self.cards: dict[q.QueueItem, QueueCard] = {}
        row = QHBoxLayout()
        row.addStretch()
        self.clear_button = QPushButton("Clear finished")
        self.clear_button.setObjectName("secondary")
        self.clear_button.clicked.connect(queue.clear_finished)
        row.addWidget(self.clear_button)
        self.body.addLayout(row)
        self.empty = empty_state("queue", "The queue is empty", "Downloads you start will appear here.")
        self.body.addWidget(self.empty)
        self.list = QVBoxLayout()
        self.list.setSpacing(12)
        self.body.addLayout(self.list)
        self.body.addStretch()
        queue.item_added.connect(self._add)
        queue.item_changed.connect(self._change)
        queue.item_removed.connect(self._remove)
        self._update_extras()

    def _add(self, item: q.QueueItem) -> None:
        self.cards[item] = QueueCard(item)
        self.list.addWidget(self.cards[item])
        self._update_extras()

    def _change(self, item: q.QueueItem) -> None:
        if item in self.cards:
            self.cards[item].refresh()
            self._update_extras()

    def _remove(self, item: q.QueueItem) -> None:
        card = self.cards.pop(item)
        card.hide()
        card.deleteLater()
        self._update_extras()

    def _update_extras(self) -> None:
        self.empty.setVisible(not self.cards)
        self.clear_button.setVisible(any(i.state in q.FINISHED for i in self.cards))
