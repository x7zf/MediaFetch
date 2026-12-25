"""Runs slow yt-dlp work in background threads so the window never freezes."""
import threading

from PySide6.QtCore import QObject, Signal

from src.downloader import (
    Cancelled, DownloadRequest, MediaError, clean_error, download, fetch_info,
)


class InfoFetcher(QObject):
    finished = Signal(object)  # MediaInfo
    failed = Signal(str)
    _done = Signal(int, object, str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._request = 0
        self._done.connect(self._deliver)

    def fetch(self, url: str) -> None:
        self._request += 1
        threading.Thread(target=self._run, args=(self._request, url), daemon=True).start()

    def cancel(self) -> None:
        self._request += 1  # results from older requests are ignored

    def _run(self, request: int, url: str) -> None:
        try:
            self._done.emit(request, fetch_info(url), "")
        except MediaError as error:
            self._done.emit(request, None, str(error))
        except Exception as error:
            self._done.emit(request, None, clean_error(str(error)))

    def _deliver(self, request: int, info: object, error: str) -> None:
        if request != self._request:
            return
        if error:
            self.failed.emit(error)
        else:
            self.finished.emit(info)


class DownloadWorker(QObject):
    progress = Signal(object)  # Progress
    completed = Signal(str)    # final file path
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, request: DownloadRequest, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.request = request
        self._cancel = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def cancel(self) -> None:
        self._cancel.set()

    def is_running(self) -> bool:
        return self._thread.is_alive()

    def wait(self, seconds: float) -> None:
        self._thread.join(seconds)

    def _run(self) -> None:
        try:
            path = download(self.request, self.progress.emit, self._cancel)
            self.completed.emit(str(path))
        except Cancelled:
            self.cancelled.emit()
        except Exception as error:
            if self._cancel.is_set():
                self.cancelled.emit()
            else:
                self.failed.emit(clean_error(str(error)))


class Task(QObject):
    """Runs one function in the background and reports its result."""

    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, function, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._function = function

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        try:
            self.succeeded.emit(self._function())
        except Exception as error:
            self.failed.emit(clean_error(str(error)))
