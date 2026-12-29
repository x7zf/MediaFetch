import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QDir, Qt, QTimer, QUrl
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
        elif sys.platform == "darwin" and path.is_file():
            subprocess.Popen(["open", "-R", str(path)])
        elif path.parent.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))
        else:
            self.note.setText("The folder no longer exists.")


PAGE_SIZE = 30


class HistoryPage(Page):
    """Cards are only built while the page is open, which keeps startup fast."""

    def __init__(self, history: History) -> None:
        super().__init__("Download History", "Completed and failed downloads.")
        self.history = history
        self.cards: dict[str, HistoryCard] = {}
        self._limit = PAGE_SIZE
        row = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search history")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._new_search)
        row.addWidget(self.search, 1)
        self.clear_button = _button("Clear history", self._confirm_clear)
        row.addWidget(self.clear_button)
        self.body.addLayout(row)
        self.empty = empty_state("history", "No history yet", "Finished downloads will be listed here.")
        self.body.addWidget(self.empty)
        self.list = QVBoxLayout()
        self.list.setSpacing(12)
        self.body.addLayout(self.list)
        self.more_button = _button("Show more", self._show_more)
        self.body.addWidget(self.more_button)
        self.body.addStretch()
        history.added.connect(self._changed)
        history.removed.connect(self._changed)
        self._refresh()

    def showEvent(self, event) -> None:
        self._refresh()
        super().showEvent(event)

    def _changed(self, _entry: Entry) -> None:
        # Clearing removes many entries in a row, so rebuild once afterwards.
        QTimer.singleShot(0, self._refresh)

    def _new_search(self, _text: str) -> None:
        self._limit = PAGE_SIZE
        self._refresh()

    def _show_more(self) -> None:
        self._limit += PAGE_SIZE
        self._refresh()

    def _matches(self) -> list[Entry]:
        words = self.search.text().casefold().split()
        return [e for e in self.history.entries
                if all(w in f"{e.title} {e.site} {e.format} {e.url}".casefold() for w in words)]

    def _refresh(self) -> None:
        has_entries = bool(self.history.entries)
        self.empty.setVisible(not has_entries)
        self.clear_button.setVisible(has_entries)
        self.search.setVisible(has_entries)
        if not self.isVisible():
            self.more_button.hide()
            return
        matches = self._matches()
        wanted = matches[:self._limit]
        keep = {e.id for e in wanted}
        for key in [k for k in self.cards if k not in keep]:
            card = self.cards.pop(key)
            card.hide()
            card.deleteLater()
        for position, entry in enumerate(wanted):
            if entry.id not in self.cards:
                self.cards[entry.id] = HistoryCard(entry, self.history)
                self.list.insertWidget(position, self.cards[entry.id])
        self.more_button.setVisible(len(matches) > self._limit)

    def _confirm_clear(self) -> None:
        answer = QMessageBox.question(
            self, "Clear history", "Remove all history entries? Your downloaded files are kept.")
        if answer == QMessageBox.StandardButton.Yes:
            self.history.clear()
