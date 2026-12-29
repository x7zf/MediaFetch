"""The download queue: keeps the items and starts them a few at a time."""
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from src.downloader import DownloadRequest, MediaInfo, Progress
from src.workers import DownloadWorker

WAITING, RUNNING, CANCELLING = "waiting", "running", "cancelling"
COMPLETED, FAILED, CANCELLED = "completed", "failed", "cancelled"
FINISHED = (COMPLETED, FAILED, CANCELLED)


class QueueItem(QObject):
    changed = Signal(object)  # this item

    def __init__(self, info: MediaInfo, request: DownloadRequest, parent: QObject) -> None:
        super().__init__(parent)
        self.info = info
        self.request = request
        self.state = WAITING
        self.progress: Progress | None = None
        self.path: Path | None = None
        self.error = ""
        self.worker: DownloadWorker | None = None

    def start(self) -> None:
        self.state = RUNNING
        self.worker = DownloadWorker(self.request, self)
        self.worker.progress.connect(self._on_progress)
        self.worker.completed.connect(self._on_completed)
        self.worker.failed.connect(self._on_failed)
        self.worker.cancelled.connect(self._on_cancelled)
        self.worker.start()
        self.changed.emit(self)

    def retry(self) -> None:
        if self.state in (FAILED, CANCELLED):
            self.progress, self.error, self.path = None, "", None
            self.request.info = None  # look the link up again
            self._set(WAITING)

    def cancel(self) -> None:
        if self.state == WAITING:
            self._set(CANCELLED)
        elif self.state == RUNNING:
            self.worker.cancel()
            self._set(CANCELLING)

    def _on_progress(self, progress: Progress) -> None:
        if self.state == RUNNING:
            self.progress = progress
            self.changed.emit(self)

    def _on_completed(self, path: str) -> None:
        self.path = Path(path)
        self._set(COMPLETED)

    def _on_failed(self, message: str) -> None:
        self.error = message
        self._set(FAILED)

    def _on_cancelled(self) -> None:
        self._set(CANCELLED)

    def _set(self, state: str) -> None:
        self.state = state
        self.changed.emit(self)


class DownloadQueue(QObject):
    item_added = Signal(object)
    item_changed = Signal(object)
    item_removed = Signal(object)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.items: list[QueueItem] = []
        self.max_parallel = 2

    def add(self, info: MediaInfo, request: DownloadRequest) -> None:
        item = QueueItem(info, request, self)
        item.changed.connect(self._on_item_changed)
        self.items.append(item)
        self.item_added.emit(item)
        self._start_next()

    def set_parallel(self, count: int) -> None:
        self.max_parallel = max(1, min(int(count), 4))
        self._start_next()

    def active_count(self) -> int:
        return sum(item.state not in FINISHED for item in self.items)

    def clear_finished(self) -> None:
        for item in [i for i in self.items if i.state in FINISHED]:
            self.items.remove(item)
            self.item_removed.emit(item)
            item.deleteLater()

    def shutdown(self) -> None:
        """Cancel everything and give workers a moment to remove temporary files."""
        for item in self.items:
            if item.state == WAITING:
                item.state = CANCELLED
        workers = [i.worker for i in self.items if i.worker and i.worker.is_running()]
        for worker in workers:
            worker.cancel()
        for worker in workers:
            worker.wait(5)

    def _on_item_changed(self, item: QueueItem) -> None:
        self.item_changed.emit(item)
        if item.state in FINISHED or item.state == WAITING:
            self._start_next()

    def _start_next(self) -> None:
        for item in self.items:
            busy = sum(i.state in (RUNNING, CANCELLING) for i in self.items)
            if busy >= self.max_parallel:
                return
            if item.state == WAITING:
                item.start()
