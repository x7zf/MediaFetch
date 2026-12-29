import time

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QFrame, QHBoxLayout, QMainWindow, QMessageBox, QPushButton,
    QMenu, QStackedWidget, QSystemTrayIcon, QVBoxLayout, QWidget,
)

from src import APP_NAME, __version__, app_update, system
from src.clipboard import ClipboardMonitor, extract_url, is_media_url
from src.history import Entry, History
from src.queue import COMPLETED, FAILED, DownloadQueue, QueueItem
from src.settings import Settings
from src.workers import Task
from ui.downloader_page import DownloaderPage
from ui.history_page import HistoryPage
from ui.icons import icon
from ui.link_popup import LinkPopup
from ui.progress_overlay import ProgressOverlay
from ui.quick_download import QuickDownload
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
        self.tray.activated.connect(self._tray_clicked)
        menu = QMenu(self)
        menu.addAction("Open MediaFetch", self._bring_to_front)
        menu.addAction("Quit", self.quit_app)
        self.tray.setContextMenu(menu)
        self._tray_timer = QTimer(self)
        self._tray_timer.setSingleShot(True)
        self._tray_timer.timeout.connect(self._hide_tray)
        self.quitting = False
        self._told_about_tray = False
        self._jobs: set[QuickDownload] = set()
        self._last_link = ("", 0.0)
        if self.settings.get("background"):
            self.tray.show()
        self.popup = LinkPopup(self.settings)
        self.popup.quick_download.connect(self._quick_download)
        self.popup.customize.connect(self._open_link)
        system.set_autostart(bool(self.settings.get("autostart")))
        self.overlay = ProgressOverlay(self.queue)
        self.overlay.open_requested.connect(self._show_queue)
        self._overlay_timer = QTimer(self)
        self._overlay_timer.timeout.connect(self._update_overlay)
        self._overlay_timer.start(300)
        QTimer.singleShot(1500, self._warm_up)
        self.queue.item_added.connect(self._update_overlay)
        self.queue.item_changed.connect(self._update_overlay)
        self.queue.item_changed.connect(self._notify_when_done)

        self.toast = Toast(central)
        self.monitor = ClipboardMonitor(bool(self.settings.get("clipboard_monitoring")), self)
        self.monitor.url_detected.connect(self._on_url_detected)
        self.settings.changed.connect(self._setting_changed)
        update_card = self.settings_page.app_update
        self.update_card = update_card
        update_card.available.connect(
            lambda version: self._announce(f"MediaFetch {version} is available in Settings"))
        update_card.ready.connect(self._try_update)
        self._started = time.monotonic()
        self._update_timer = QTimer(self)
        self._update_timer.timeout.connect(self._try_update)
        self._update_timer.start(30_000)
        if self.settings.get("check_updates"):
            update_card.check()
            self.settings_page.check_for_updates(
                lambda: self._announce("yt-dlp update available in Settings"))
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

    def _idle_for_update(self) -> bool:
        """True when restarting would not interrupt anything."""
        if self.popup.isVisible() or system.fullscreen_active():
            return False
        just_started = (time.monotonic() - self._started < 90
                        and not self.downloader_page.url_input.text())
        return not self.isVisible() or self.isMinimized() or just_started

    def _try_update(self) -> None:
        card = self.update_card
        if not card.installer:
            return
        manual = card.take_manual_request()
        if self.queue.active_count() or self._jobs:
            if manual:
                QMessageBox.information(
                    self, APP_NAME, "Wait for your downloads to finish, then click Install now again.")
            return
        if not manual and not (card.wants_auto_install() and self._idle_for_update()):
            return
        hidden = not self.isVisible() and not manual
        self.settings.set("update_attempted", card.release.version)
        try:
            app_update.run_installer(card.installer, "background" if hidden else "show")
        except OSError as error:
            card.installer = None
            self._announce(f"Could not start the installer: {error}")
            return
        self.quit_app()  # the installer must be able to replace the program files

    def _warm_up(self) -> None:
        """Load the slow parts of yt-dlp in the background, so the first link is quick."""
        self._warm_task = Task(lambda: is_media_url("https://example.com/warm-up"), self)
        self._warm_task.start()

    def _update_overlay(self, *_) -> None:
        outside = not self.isVisible() or self.isMinimized() or not self.isActiveWindow()
        # A dialog or dropdown of this app also counts as being inside it.
        outside = outside and QApplication.activeModalWidget() is None
        wanted = (outside and bool(self.settings.get("progress_bar"))
                  and not system.fullscreen_active())
        self.overlay.refresh(wanted, len(self._jobs))

    def _show_queue(self) -> None:
        self.overlay.hide()  # comes back when you leave the app again
        self.pages.setCurrentIndex(1)
        self.nav_group.button(1).setChecked(True)
        self._bring_to_front()

    def closeEvent(self, event) -> None:
        keep = self.settings.get("background") and QSystemTrayIcon.isSystemTrayAvailable()
        if keep and not self.quitting:
            event.ignore()
            self.hide()
            self.tray.show()
            if not self._told_about_tray:
                self._told_about_tray = True
                self.tray.showMessage(APP_NAME, "Still running here. Right-click the icon to quit.",
                                      self.windowIcon(), 5000)
            return
        if self.queue.active_count() or self._jobs:
            self._bring_to_front()
            answer = QMessageBox.question(self, APP_NAME, "Downloads are unfinished. Cancel them and quit?")
            if answer != QMessageBox.StandardButton.Yes:
                self.quitting = False
                event.ignore()
                return
            self.queue.shutdown()
        self.popup.hide()
        self.overlay.hide()
        self.tray.hide()
        event.accept()
        QApplication.quit()

    def quit_app(self) -> None:
        self.quitting = True
        self.close()

    def handle_message(self, message: str) -> None:
        """Sent by a second launch of the app, or by the installer."""
        if message == "quit":
            self.quit_app()
        elif message == "show":
            self._bring_to_front()

    def _on_url_detected(self, url: str) -> None:
        # Some programs write the clipboard twice for one copy.
        if url == self._last_link[0] and time.monotonic() - self._last_link[1] < 2:
            return
        self._last_link = (url, time.monotonic())
        action = self.settings.get("detect_action")
        busy = self.settings.get("quiet_fullscreen") and system.fullscreen_active()
        if self.isActiveWindow() or action == "fill" or busy:
            self.downloader_page.set_url(url)
            self.toast.show_message("Media link detected")
        elif action == "open":
            self._open_link(url)
        else:
            self.popup.show_link(url)

    def _open_link(self, url: str) -> None:
        self.downloader_page.set_url(url)
        self.pages.setCurrentIndex(0)
        self.nav_group.button(0).setChecked(True)
        self._bring_to_front()

    def _quick_download(self, url: str, media_type: str, value) -> None:
        job = QuickDownload(url, media_type, value, self.settings, self.queue, self)
        job.queued.connect(self._quick_queued)
        job.needs_choice.connect(self._open_link)
        job.failed.connect(self._quick_failed)
        job.finished.connect(self._quick_finished)
        self._jobs.add(job)
        job.start()
        self._update_overlay()
        self._announce("Reading link, the download starts shortly")

    def _quick_queued(self, title: str) -> None:
        self.toast.show_message("Added to queue")

    def _quick_failed(self, url: str, message: str) -> None:
        self._announce(f"Quick download failed: {message}")

    def _quick_finished(self, job: QuickDownload) -> None:
        self._jobs.discard(job)

    def _announce(self, text: str) -> None:
        """In the window if you can see it, otherwise as a Windows notification."""
        if self.isVisible() and not self.isMinimized():
            self.toast.show_message(text)
            return
        self.tray.show()
        self.tray.showMessage(APP_NAME, text, self.windowIcon(), 5000)
        self._tray_timer.start(10000)

    def _tray_clicked(self, reason) -> None:
        if reason != QSystemTrayIcon.ActivationReason.Context:  # right-click opens the menu
            self._bring_to_front()

    def _hide_tray(self) -> None:
        if not self.settings.get("background"):
            self.tray.hide()

    def _bring_to_front(self) -> None:
        system.raise_window(self)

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
        if key == "background":
            self.tray.setVisible(bool(self.settings.get(key)))
        elif key == "autostart":
            system.set_autostart(bool(self.settings.get(key)))
        elif key == "parallel":
            self.queue.set_parallel(self.settings.get(key))
        elif key == "clipboard_monitoring":
            self.monitor.set_enabled(bool(self.settings.get(key)))
