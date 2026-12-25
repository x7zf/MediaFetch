from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QButtonGroup, QFrame, QHBoxLayout, QMainWindow, QMessageBox, QPushButton,
    QStackedWidget, QVBoxLayout, QWidget,
)

from src import APP_NAME, __version__
from src.clipboard import ClipboardMonitor
from src.history import Entry, History
from src.queue import COMPLETED, FAILED, DownloadQueue, QueueItem
from src.settings import Settings
from ui.downloader_page import DownloaderPage
from ui.history_page import HistoryPage
from ui.icons import icon
from ui.queue_page import QueuePage, format_text
from ui.settings_page import SettingsPage
from ui.theme import ACCENT
from ui.toast import Toast
from ui.widgets import label


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(icon("download", ACCENT))
        self.resize(1000, 660)
        self.setMinimumSize(760, 500)

        self.settings = Settings()

        self.queue = DownloadQueue(self)
        self.history = History(parent=self)

        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(210)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(14, 22, 14, 18)
        side.setSpacing(6)
        brand = label(APP_NAME, "brand")
        brand.setContentsMargins(10, 0, 0, 14)
        side.addWidget(brand)

        self.pages = QStackedWidget()
        self.downloader_page = DownloaderPage(self.settings, self.queue)
        self.queue_page = QueuePage(self.queue)
        self.history_page = HistoryPage(self.history)
        self.settings_page = SettingsPage(self.settings)

        group = QButtonGroup(self)
        self.nav_group = group
        entries = [
            ("Downloader", "download", self.downloader_page),
            ("Queue", "queue", self.queue_page),
            ("History", "history", self.history_page),
            ("Settings", "settings", self.settings_page),
        ]
        for index, (text, icon_name, page) in enumerate(entries):
            button = QPushButton("  " + text)
            button.setObjectName("nav")
            button.setIcon(icon(icon_name, ACCENT))
            button.setIconSize(QSize(18, 18))
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setChecked(index == 0)
            group.addButton(button, index)
            side.addWidget(button)
            self.pages.addWidget(page)
        group.idClicked.connect(self.pages.setCurrentIndex)

        side.addStretch()
        version = label(f"v{__version__}", "version")
        version.setContentsMargins(10, 0, 0, 0)
        side.addWidget(version)

        central = QWidget()
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(sidebar)
        layout.addWidget(self.pages)
        self.setCentralWidget(central)

        self.toast = Toast(central)
        self.monitor = ClipboardMonitor(bool(self.settings.get("clipboard_monitoring")), self)
        self.monitor.url_detected.connect(self._on_url_detected)
        self.settings.changed.connect(self._setting_changed)
        if self.settings.get("check_updates"):
            self.settings_page.check_for_updates(
                lambda: self.toast.show_message("yt-dlp update available in Settings"))
        self.downloader_page.queued.connect(lambda: self.toast.show_message("Added to queue"))
        self.queue.item_added.connect(self._update_queue_count)
        self.queue.item_changed.connect(self._update_queue_count)
        self.queue.item_changed.connect(self._record_history)

    def _record_history(self, item: QueueItem) -> None:
        if item.state not in (COMPLETED, FAILED):  # cancelled downloads are not kept
            return
        self.history.add(Entry(
            title=item.info.title,
            site=item.info.site,
            url=item.request.url,
            format=format_text(item.request),
            success=item.state == COMPLETED,
            path=str(item.path or ""),
            folder=item.request.folder,
            error=item.error,
        ))

    def _update_queue_count(self, *_) -> None:
        count = self.queue.active_count()
        self.nav_group.button(1).setText(f"  Queue ({count})" if count else "  Queue")

    def closeEvent(self, event) -> None:
        if self.queue.active_count():
            answer = QMessageBox.question(self, APP_NAME, "Downloads are unfinished. Cancel them and quit?")
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self.queue.shutdown()
        event.accept()

    def _on_url_detected(self, url: str) -> None:
        self.downloader_page.set_url(url)
        self.toast.show_message("Media link detected")

    def _setting_changed(self, key: str) -> None:
        if key == "clipboard_monitoring":
            self.monitor.set_enabled(bool(self.settings.get(key)))
