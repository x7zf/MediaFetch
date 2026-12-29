"""Settings card for updating MediaFetch itself."""
from pathlib import Path

from PySide6.QtCore import QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QPushButton

from src import __version__, app_update
from src.settings import Settings
from src.workers import Task
from ui.widgets import Card, label

CHECK_EVERY_MS = 6 * 60 * 60 * 1000


class AppUpdateCard(Card):
    available = Signal(str)  # version, when it will not install by itself
    ready = Signal()         # installer downloaded and waiting

    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self.settings = settings
        self.release = None
        self.installer: Path | None = None
        self._task = None
        self._announced = ""
        self.body.addWidget(label("App updates", "heading"))
        auto = QCheckBox("Install new versions automatically")
        auto.setChecked(bool(settings.get("auto_update")))
        auto.toggled.connect(self._auto_changed)
        self.body.addWidget(auto)
        hint = label("Installs when nothing is downloading and the window is not in use, then restarts.",
                     "muted")
        self.body.addWidget(hint)
        auto.setVisible(app_update.CAN_INSTALL)
        hint.setVisible(app_update.CAN_INSTALL)
        row = QHBoxLayout()
        self.status = label(f"MediaFetch {__version__}", "muted")
        row.addWidget(self.status, 1)
        self.check_button = QPushButton("Check now")
        self.install_button = QPushButton("Install now" if app_update.CAN_INSTALL else "Open download page")
        for button in (self.check_button, self.install_button):
            button.setObjectName("secondary")
            row.addWidget(button)
        self.check_button.clicked.connect(lambda: self.check())
        self.install_button.clicked.connect(self._install_now)
        self.install_button.hide()
        self.body.addLayout(row)
        self._install_when_ready = False

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._periodic)
        self._timer.start(CHECK_EVERY_MS)

    def wants_auto_install(self) -> bool:
        """A version that already failed to install is not retried automatically."""
        return bool(self.release and self.settings.get("auto_update") and app_update.CAN_INSTALL
                    and self.settings.get("update_attempted") != self.release.version)

    def check(self) -> None:
        self._run(app_update.check, "Checking...", self._checked)

    def _periodic(self) -> None:
        if self.settings.get("check_updates") and not self.installer:
            self.check()

    def _checked(self, release) -> None:
        self._finished()
        self.release = release
        self.installer = None
        self.install_button.setVisible(bool(release))
        if not release:
            self.status.setText(f"MediaFetch {__version__} is up to date.")
            return
        self.status.setText(f"Version {release.version} is available.")
        if self.wants_auto_install():
            self._download()
        elif self._announced != release.version:
            self._announced = release.version
            self.available.emit(release.version)

    def _auto_changed(self, checked: bool) -> None:
        self.settings.set("auto_update", checked)
        if self.wants_auto_install():
            if self.installer:
                self.ready.emit()
            else:
                self._download()

    def _install_now(self) -> None:
        if not app_update.CAN_INSTALL:
            QDesktopServices.openUrl(QUrl(self.release.asset_url))
            return
        self._install_when_ready = True
        if self.installer:
            self.ready.emit()
        else:
            self._download()

    def take_manual_request(self) -> bool:
        requested, self._install_when_ready = self._install_when_ready, False
        return requested

    def _download(self) -> None:
        release = self.release
        if release:
            self._run(lambda: app_update.download(release), "Downloading update...", self._downloaded)

    def _downloaded(self, path) -> None:
        self._finished()
        self.installer = Path(path)
        self.status.setText(f"Version {self.release.version} is ready to install.")
        self.ready.emit()

    def _run(self, function, message: str, on_success) -> None:
        if self._task:
            return
        self.status.setText(message)
        self.check_button.setEnabled(False)
        self.install_button.setEnabled(False)
        self._task = Task(function, self)
        self._task.succeeded.connect(on_success)  # bound methods: run on the interface thread
        self._task.failed.connect(self._failed)
        self._task.start()

    def _failed(self, message: str) -> None:
        self._finished()
        self.status.setText(message)

    def _finished(self) -> None:
        self._task.deleteLater()
        self._task = None
        self.check_button.setEnabled(True)
        self.install_button.setEnabled(True)
