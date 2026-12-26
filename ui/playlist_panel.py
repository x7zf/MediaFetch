"""List of videos in a playlist, with a checkbox for each."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QListWidget, QListWidgetItem, QPushButton

from src.downloader import PlaylistEntry
from src.timecode import format_time
from ui.widgets import Card, label


class PlaylistPanel(Card):
    def __init__(self) -> None:
        super().__init__()
        self.entries: list[PlaylistEntry] = []
        row = QHBoxLayout()
        self.count = label("", "heading")
        row.addWidget(self.count, 1)
        for text, state in (("Select all", True), ("Select none", False)):
            button = QPushButton(text)
            button.setObjectName("secondary")
            button.clicked.connect(lambda _=False, s=state: self._set_all(s))
            row.addWidget(button)
        self.body.addLayout(row)
        self.list = QListWidget()
        self.list.setMinimumHeight(260)
        self.list.itemChanged.connect(self._update_count)
        self.body.addWidget(self.list)
        self.hide()

    def show_entries(self, entries: list[PlaylistEntry]) -> None:
        self.entries = entries
        self.list.blockSignals(True)
        self.list.clear()
        for entry in entries:
            length = f"   ({format_time(entry.duration)})" if entry.duration else ""
            item = QListWidgetItem(f"{entry.title}{length}")
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked)
            self.list.addItem(item)
        self.list.blockSignals(False)
        self._update_count()
        self.setVisible(bool(entries))

    def selected(self) -> list[PlaylistEntry]:
        return [e for i, e in enumerate(self.entries)
                if self.list.item(i).checkState() == Qt.CheckState.Checked]

    def _set_all(self, checked: bool) -> None:
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        for i in range(self.list.count()):
            self.list.item(i).setCheckState(state)

    def _update_count(self, *_) -> None:
        self.count.setText(f"{len(self.selected())} of {len(self.entries)} videos selected")
