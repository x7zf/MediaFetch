from PySide6.QtCore import QDir, Qt
from PySide6.QtWidgets import (
    QCheckBox, QFileDialog, QGridLayout, QHBoxLayout, QPushButton,
)

from src import __version__, system, updater
from src.settings import Settings
from src.workers import Task
from ui.app_update_card import AppUpdateCard
from ui.combo import ComboBox
from ui.downloader_page import AUDIO_FORMATS, DEFAULT_QUALITIES
from ui.widgets import Card, Page, label


def _button(text: str, action) -> QPushButton:
    button = QPushButton(text)
    button.setObjectName("secondary")
    button.clicked.connect(lambda: action())
    return button


class SettingsPage(Page):
    def __init__(self, settings: Settings) -> None:
        super().__init__("Settings", "Changes are saved automatically.")
        self.settings = settings
        self._task: Task | None = None

        downloads = Card()
        downloads.body.addWidget(label("Downloads", "heading"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(10)
        grid.setColumnStretch(1, 1)
        self.folder_label = label("", "muted")
        self.folder_label.setTextFormat(Qt.TextFormat.PlainText)
        folder_row = QHBoxLayout()
        folder_row.addWidget(self.folder_label, 1)
        folder_row.addWidget(_button("Change", self._choose_folder))
        grid.addWidget(label("Download folder"), 0, 0)
        grid.addLayout(folder_row, 0, 1)
        self.type_box = self._combo("default_type", [("Video", "Video"), ("Audio", "Audio")])
        qualities = [(text, value or 0) for text, value in DEFAULT_QUALITIES]
        self.quality_box = self._combo("default_quality", qualities)
        self.audio_box = self._combo("default_audio", AUDIO_FORMATS)
        for row, (text, box) in enumerate((("Download type", self.type_box),
                                           ("Video quality", self.quality_box),
                                           ("Audio format", self.audio_box)), start=1):
            caption = label(text)
            caption.setMinimumWidth(130)
            grid.addWidget(caption, row, 0)
            grid.addWidget(box, row, 1)
        parallel = self._combo("parallel", [(str(n), n) for n in range(1, 5)])
        grid.addWidget(label("Downloads at once"), 4, 0)
        grid.addWidget(parallel, 4, 1)
        downloads.body.addLayout(grid)
        downloads.body.addWidget(self._checkbox("sort_by_site", "Sort downloads into a folder per website"))
        downloads.body.addWidget(label(
            "Without your own folder, this uses Videos\\MediaFetch. Unticked, it uses Downloads.", "muted"))
        downloads.body.addWidget(self._checkbox("notify", "Notify me when downloads finish"))
        downloads.body.addWidget(self._checkbox(
            "progress_bar", "Show a floating progress bar when I am outside the app"))
        downloads.body.addWidget(self._checkbox(
            "fast_trim", "Faster trimming: download only the chosen part when possible"))
        self.body.addWidget(downloads)

        clipboard = Card()
        clipboard.body.addWidget(label("Link detection", "heading"))
        self.clipboard_box = self._checkbox("clipboard_monitoring", "Detect copied media links")
        clipboard.body.addWidget(self.clipboard_box)
        detect = QGridLayout()
        detect.setHorizontalSpacing(16)
        detect.setVerticalSpacing(10)
        detect.setColumnStretch(1, 1)
        self.action_box = self._combo("detect_action", [
            ("Show a popup next to the mouse", "popup"),
            ("Open the app and paste the link", "open"),
            ("Only fill in the link, quietly", "fill"),
        ])
        self.seconds_box = self._combo("popup_seconds", [
            ("5 seconds", 5), ("8 seconds", 8), ("15 seconds", 15), ("30 seconds", 30),
            ("Until I close it", 0),
        ])
        for row, (text, box) in enumerate((("When detected", self.action_box),
                                           ("Popup stays", self.seconds_box))):
            caption = label(text)
            caption.setMinimumWidth(130)
            detect.addWidget(caption, row, 0)
            detect.addWidget(box, row, 1)
        clipboard.body.addLayout(detect)
        clipboard.body.addWidget(self._checkbox("spotlight", "Spotlight glow behind the popup"))
        clipboard.body.addWidget(self._checkbox(
            "quiet_fullscreen", "Do not interrupt fullscreen games and videos"))
        clipboard.body.addWidget(label("Nothing downloads until you click.", "muted"))
        self.body.addWidget(clipboard)

        background = Card()
        background.body.addWidget(label("Background", "heading"))
        background.body.addWidget(self._checkbox(
            "background", "Keep running in the tray when the window is closed"))
        autostart = self._checkbox("autostart", "Start MediaFetch when I sign in to Windows")
        autostart.setEnabled(system.can_autostart())
        background.body.addWidget(autostart)
        background.body.addWidget(label("To quit completely, right-click the tray icon.", "muted"))
        self.body.addWidget(background)

        updates = Card()
        updates.body.addWidget(label("Updates", "heading"))
        updates.body.addWidget(self._checkbox("check_updates", "Check for updates at startup"))
        row = QHBoxLayout()
        self.update_status = label(f"yt-dlp {updater.installed_version()}", "muted")
        row.addWidget(self.update_status, 1)
        self.check_button = _button("Check now", self.check_for_updates)
        self.install_button = _button("Update yt-dlp", self._install)
        self.install_button.hide()
        row.addWidget(self.check_button)
        row.addWidget(self.install_button)
        updates.body.addLayout(row)
        self.body.addWidget(updates)

        self.app_update = AppUpdateCard(settings)
        self.body.addWidget(self.app_update)

        about = Card()
        about.body.addWidget(label("About", "heading"))
        about.body.addWidget(label(f"MediaFetch {__version__}", "muted"))
        about.body.addWidget(label(
            "Third-party licences are listed in THIRD_PARTY_NOTICES.md in the install folder.", "muted"))
        self.body.addWidget(about)
        self.body.addStretch()

        settings.changed.connect(lambda key: key in ("download_folder", "sort_by_site") and self._show_folder())
        self._show_folder()

    def _combo(self, key: str, choices: list[tuple]) -> ComboBox:
        box = ComboBox()
        for text, value in choices:
            box.addItem(text, value)
        box.setCurrentIndex(max(0, box.findData(self.settings.get(key))))
        box.currentIndexChanged.connect(lambda: self.settings.set(key, box.currentData()))
        return box

    def _checkbox(self, key: str, text: str) -> QCheckBox:
        box = QCheckBox(text)
        box.setChecked(bool(self.settings.get(key)))
        box.toggled.connect(lambda checked: self.settings.set(key, checked))
        return box

    def _show_folder(self) -> None:
        self.folder_label.setText(QDir.toNativeSeparators(self.settings.download_folder()))

    def _choose_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self, "Choose download folder", self.settings.download_folder())
        if folder:
            self.settings.set("download_folder", folder)

    def check_for_updates(self, on_found=None) -> None:
        def done(version):
            self._finished()
            if version:
                self.update_status.setText(f"yt-dlp {version} is available.")
                self.install_button.show()
                if on_found:
                    on_found()
            else:
                self.update_status.setText(f"yt-dlp {updater.installed_version()} is up to date.")

        self._run(updater.latest_version, "Checking...", done)

    def _install(self) -> None:
        def done(version):
            self._finished()
            self.install_button.hide()
            self.update_status.setText(f"yt-dlp {version} installed. Restart the app to use it.")

        self._run(updater.install_latest, "Downloading update...", done)

    def _run(self, function, message: str, on_success) -> None:
        if self._task:
            return
        self.update_status.setText(message)
        self.check_button.setEnabled(False)
        self.install_button.setEnabled(False)
        self._task = Task(function, self)
        self._task.succeeded.connect(self._task_succeeded)
        self._task.failed.connect(self._task_failed)
        self._on_success = on_success
        self._task.start()

    # Bound methods, so results are handled on the interface thread.
    def _task_succeeded(self, result) -> None:
        self._on_success(result)

    def _task_failed(self, message: str) -> None:
        self._finished()
        self.update_status.setText(f"Could not reach the update server or install: {message}")

    def _finished(self) -> None:
        self._task.deleteLater()
        self._task = None
        self.check_button.setEnabled(True)
        self.install_button.setEnabled(True)
