import os

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QFrame, QHBoxLayout, QMainWindow, QMessageBox, QPushButton,
    QSystemTrayIcon,
    QStackedWidget, QVBoxLayout, QWidget,
)

from src import APP_NAME, __version__
from src.clipboard import ClipboardMonitor, extract_url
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

        self.queue.set_parallel(self.settings.get("parallel"))
        self.setAcceptDrops(True)
        self.downloader_page.url_input.setAcceptDrops(False)  # the window handles drops
        self._done = self._errors = 0
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        self.tray.setToolTip(APP_NAME)
        self.tray.messageClicked.connect(self._bring_to_front)
        self.tray.activated.connect(lambda _: self._bring_to_front())
        self._tray_timer = QTimer(self)
        self._tray_timer.setSingleShot(True)
        self._tray_timer.timeout.connect(self.tray.hide)
        self.queue.item_changed.connect(self._notify_when_done)

        self.toast = Toast(central)
        self.monitor = ClipboardMonitor(bool(self.settings.get("clipboard_monitoring")), self)
        self.monitor.url_detected.connect(self._on_url_detected)
        self.settings.changed.connect(self._setting_changed)
        update_card = self.settings_page.app_update
        update_card.available.connect(
            lambda: self.toast.show_message("New MediaFetch version available in Settings"))
        update_card.install_requested.connect(self._install_update)
        if self.settings.get("check_updates"):
            update_card.check(notify=True)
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

    def _install_update(self, path: str) -> None:
        if self.queue.active_count():
            QMessageBox.information(
                self, APP_NAME, "Wait for your downloads to finish, then click Install update again.")
            return
        try:
            os.startfile(path)  # opens the setup wizard (Windows only)
        except OSError as error:
            QMessageBox.warning(self, APP_NAME, f"Could not start the installer: {error}")
            return
        self.close()  # the installer must be able to replace the program files

    def closeEvent(self, event) -> None:
        if self.queue.active_count():
            answer = QMessageBox.question(self, APP_NAME, "Downloads are unfinished. Cancel them and quit?")
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self.queue.shutdown()
        self.tray.hide()
        event.accept()

    def _on_url_detected(self, url: str) -> None:
        self.downloader_page.set_url(url)
        self.toast.show_message("Media link detected")

    def _bring_to_front(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _notify_when_done(self, item: QueueItem) -> None:
        if item.state == COMPLETED:
            self._done += 1
        elif item.state == FAILED:
            self._errors += 1
        if self.queue.active_count() or not (self._done or self._errors):
            return
        text = f"{self._done} finished" + (f", {self._errors} failed" if self._errors else "")
        self._done = self._errors = 0
        if not self.settings.get("notify"):
            return
        self.toast.show_message(f"Downloads: {text}")
        if not self.isActiveWindow():
            QApplication.alert(self)  # flashes the taskbar button
            self.tray.show()
            self.tray.showMessage(APP_NAME, f"Downloads: {text}", self.windowIcon(), 6000)
            self._tray_timer.start(10000)

    @staticmethod
    def _dropped_url(event) -> str | None:
        data = event.mimeData()
        text = data.urls()[0].toString() if data.hasUrls() else data.text()
        return extract_url(text)

    def dragEnterEvent(self, event) -> None:
        if self._dropped_url(event):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        url = self._dropped_url(event)
        if url:
            self.downloader_page.set_url(url)
            self.pages.setCurrentIndex(0)
            self.nav_group.button(0).setChecked(True)
            event.acceptProposedAction()

    def _setting_changed(self, key: str) -> None:
        if key == "parallel":
            self.queue.set_parallel(self.settings.get(key))
        elif key == "clipboard_monitoring":
            self.monitor.set_enabled(bool(self.settings.get(key)))
