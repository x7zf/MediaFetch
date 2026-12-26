import os
import subprocess
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QDir, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QMessageBox, QPushButton, QVBoxLayout

from src.history import Entry, History
from ui.widgets import Card, Page, empty_state, label


def _button(text: str, action) -> QPushButton:
    button = QPushButton(text)
    button.setObjectName("secondary")
    button.clicked.connect(lambda: action())
    return button


def _date(text: str) -> str:
    try:
        return datetime.fromisoformat(text).strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return text


class HistoryCard(Card):
    def __init__(self, entry: Entry, history: History) -> None:
        super().__init__()
        self.entry = entry
        title = label(entry.title, "heading")
        meta = label("  ·  ".join(
            ("Completed" if entry.success else "Failed", entry.site, entry.format, _date(entry.date))
        ), "muted")
        if entry.success:
            detail = label(QDir.toNativeSeparators(entry.path), "muted")
        else:
            detail = label(entry.error, "error")
        for widget in (title, meta, detail):
            widget.setTextFormat(Qt.TextFormat.PlainText)
            self.body.addWidget(widget)

        row = QHBoxLayout()
        self.note = label("", "error")
        row.addWidget(self.note, 1)
        if entry.success:
            row.addWidget(_button("Open file", self._open_file))
            row.addWidget(_button("Show in folder", self._show_in_folder))
        row.addWidget(_button("Copy link", lambda: QGuiApplication.clipboard().setText(entry.url)))
        row.addWidget(_button("Remove", lambda: history.remove(entry)))
        self.body.addLayout(row)

    def _open_file(self) -> None:
        if Path(self.entry.path).is_file():
            self.note.setText("")
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.entry.path))
        else:
            self.note.setText("The file was moved or deleted.")

    def _show_in_folder(self) -> None:
        path = Path(self.entry.path)
        if os.name == "nt" and path.is_file():
            # Opens Explorer with the file highlighted.
            subprocess.Popen(f'explorer /select,"{os.path.normpath(path)}"')
        elif path.parent.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))
        else:
            self.note.setText("The folder no longer exists.")


class HistoryPage(Page):
    def __init__(self, history: History) -> None:
        super().__init__("Download History", "Completed and failed downloads.")
        self.history = history
        self.cards: dict[str, HistoryCard] = {}
        row = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search history")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        row.addWidget(self.search, 1)
        self.clear_button = _button("Clear history", self._confirm_clear)
        row.addWidget(self.clear_button)
        self.body.addLayout(row)
        self.empty = empty_state("history", "No history yet", "Finished downloads will be listed here.")
        self.body.addWidget(self.empty)
        self.list = QVBoxLayout()
        self.list.setSpacing(12)
        self.body.addLayout(self.list)
        self.body.addStretch()
        for entry in reversed(history.entries):
            self._add(entry)
        history.added.connect(self._add)
        history.removed.connect(self._remove)
        self._update_extras()

    def _add(self, entry: Entry) -> None:
        card = HistoryCard(entry, self.history)
        self.cards[entry.id] = card
        self.list.insertWidget(0, card)  # newest on top
        self._filter()
        self._update_extras()

    def _remove(self, entry: Entry) -> None:
        card = self.cards.pop(entry.id, None)
        if card:
            card.hide()
            card.deleteLater()
        self._update_extras()

    def _filter(self, *_) -> None:
        words = self.search.text().casefold().split()
        for card in self.cards.values():
            e = card.entry
            text = f"{e.title} {e.site} {e.format} {e.url}".casefold()
            card.setVisible(all(word in text for word in words))

    def _confirm_clear(self) -> None:
        answer = QMessageBox.question(
            self, "Clear history", "Remove all history entries? Your downloaded files are kept.")
        if answer == QMessageBox.StandardButton.Yes:
            self.history.clear()

    def _update_extras(self) -> None:
        self.empty.setVisible(not self.cards)
        self.clear_button.setVisible(bool(self.cards))
        self.search.setVisible(bool(self.cards))
