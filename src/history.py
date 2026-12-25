"""Download history, stored as JSON in the user's AppData folder."""
import json
import os
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QObject, QStandardPaths, Signal

MAX_ENTRIES = 200


@dataclass
class Entry:
    title: str
    site: str
    url: str
    format: str
    success: bool
    path: str = ""   # finished file (successful downloads)
    folder: str = ""
    error: str = ""
    date: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    id: str = field(default_factory=lambda: uuid.uuid4().hex)


class History(QObject):
    added = Signal(object)    # Entry
    removed = Signal(object)  # Entry

    def __init__(self, path: Path | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        if path is None:
            folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
            path = Path(folder) / "history.json"
        self.path = path
        self.entries: list[Entry] = self._load()  # newest first

    def add(self, entry: Entry) -> None:
        self.entries.insert(0, entry)
        self.added.emit(entry)
        for old in self.entries[MAX_ENTRIES:]:
            self.entries.remove(old)
            self.removed.emit(old)
        self._save()

    def remove(self, entry: Entry) -> None:
        if entry in self.entries:
            self.entries.remove(entry)
            self.removed.emit(entry)
            self._save()

    def clear(self) -> None:
        for entry in list(self.entries):
            self.entries.remove(entry)
            self.removed.emit(entry)
        self._save()

    def _load(self) -> list[Entry]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return [Entry(**item) for item in data][:MAX_ENTRIES]
        except FileNotFoundError:
            return []
        except (OSError, ValueError, TypeError) as error:
            print(f"Could not read history: {error}")
            try:  # keep the damaged file instead of overwriting it
                os.replace(self.path, self.path.with_suffix(".bak"))
            except OSError:
                pass
            return []

    def _save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp = self.path.with_suffix(".tmp")
            temp.write_text(json.dumps([asdict(e) for e in self.entries], indent=2), encoding="utf-8")
            os.replace(temp, self.path)  # never leaves a half-written file
        except OSError as error:
            print(f"Could not save history: {error}")
