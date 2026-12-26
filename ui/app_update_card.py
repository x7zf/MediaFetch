"""Settings card for updating MediaFetch itself."""
import os

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QPushButton

from src import __version__, app_update, secret
from src.settings import Settings
from src.workers import Task
from ui.widgets import Card, label


class AppUpdateCard(Card):
    available = Signal()
    install_requested = Signal(str)  # path of the downloaded installer

    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self.settings = settings
        self.release = None
        self._task = None
        self._notify = False
        self.body.addWidget(label("App updates", "heading"))
        self.body.addWidget(label(
            "Needs a fine-grained GitHub token limited to this repository, with Contents: Read-only. "
            "It is stored encrypted on this PC.", "muted"))
        self.repo_field = QLineEdit(settings.get("update_repo"))
        self.repo_field.setPlaceholderText("username/repository")
        self.token_field = QLineEdit()
        self.token_field.setEchoMode(QLineEdit.EchoMode.Password)
        self._show_token_state()
        self.body.addWidget(self.repo_field)
        self.body.addWidget(self.token_field)

        row = QHBoxLayout()
        self.status = label(f"MediaFetch {__version__}", "muted")
        row.addWidget(self.status, 1)
        self.save_button = QPushButton("Save and check")
        self.install_button = QPushButton("Install update")
        for button in (self.save_button, self.install_button):
            button.setObjectName("secondary")
            row.addWidget(button)
        self.save_button.clicked.connect(self._save)
        self.install_button.clicked.connect(self._download)
        self.install_button.hide()
        self.body.addLayout(row)

    def _token(self) -> str:
        return secret.reveal(self.settings.get("update_token"))

    def _show_token_state(self) -> None:
        saved = bool(self.settings.get("update_token"))
        self.token_field.setPlaceholderText(
            "Token saved. Paste a new one to replace it." if saved else "GitHub token")

    def _save(self) -> None:
        try:
            repo = app_update.clean_repo(self.repo_field.text())
            token = self.token_field.text().strip()
            if token:
                self.settings.set("update_token", secret.protect(token))
            self.settings.set("update_repo", repo)
        except (ValueError, OSError) as error:
            self.status.setText(str(error))
            return
        self.repo_field.setText(repo)
        self.token_field.clear()
        self._show_token_state()
        self.check()

    def check(self, notify: bool = False) -> None:
        repo, token = self.settings.get("update_repo"), self._token()
        if not repo or not token:
            if not notify:
                self.status.setText("Enter the repository and a token first.")
            return
        self._notify = notify
        self.release = None
        self.install_button.hide()
        self._run(lambda: app_update.check(repo, token), "Checking...", self._checked)

    def _checked(self, release) -> None:
        self._finished()
        self.release = release
        if release:
            self.status.setText(f"Version {release.version} is available.")
            self.install_button.setVisible(os.name == "nt")
            if self._notify:
                self.available.emit()
        else:
            self.status.setText(f"MediaFetch {__version__} is up to date.")

    def _download(self) -> None:
        release, token = self.release, self._token()
        if release:
            self._run(lambda: app_update.download(release, token),
                      "Downloading installer...", self._downloaded)

    def _downloaded(self, path) -> None:
        self._finished()
        self.status.setText("Installer downloaded.")
        self.install_requested.emit(str(path))

    def _run(self, function, message: str, on_success) -> None:
        if self._task:
            return
        self.status.setText(message)
        self.save_button.setEnabled(False)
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
        self.save_button.setEnabled(True)
        self.install_button.setEnabled(True)
