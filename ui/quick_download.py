"""Reads a link in the background and adds it to the queue, without opening the app."""
from PySide6.QtCore import QObject, Signal

from src.downloader import DownloadRequest, fetch_info
from src.queue import DownloadQueue
from src.settings import Settings
from src.workers import Task


class QuickDownload(QObject):
    queued = Signal(str)          # title
    needs_choice = Signal(str)    # url of a playlist: the user picks videos in the app
    failed = Signal(str, str)     # url, message
    finished = Signal(object)     # this job

    def __init__(self, url: str, media_type: str, value, settings: Settings,
                 queue: DownloadQueue, parent: QObject) -> None:
        super().__init__(parent)
        self.url, self.media_type, self.value = url, media_type, value
        self.settings, self.queue = settings, queue
        self._task = Task(lambda: fetch_info(url), self)
        # Bound methods, so the results arrive on the interface thread.
        self._task.succeeded.connect(self._ready)
        self._task.failed.connect(self._error)

    def start(self) -> None:
        self._task.start()

    def _ready(self, info) -> None:
        if info.entries:
            self.needs_choice.emit(self.url)
        else:
            audio = self.media_type == "Audio"
            self.queue.add(info, DownloadRequest(
                url=info.url,
                folder=self.settings.download_folder(),
                sort_by_site=bool(self.settings.get("sort_by_site")),
                audio_format=self.value if audio else None,
                height=None if audio else (self.value or None),
                info=info.raw,
                info_time=info.fetched,
            ))
            self.queued.emit(info.title)
        self._end()

    def _error(self, message: str) -> None:
        self.failed.emit(self.url, message)
        self._end()

    def _end(self) -> None:
        self.finished.emit(self)
        self.deleteLater()
