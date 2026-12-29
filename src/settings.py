"""Settings stored as JSON in the user's AppData folder (never in the project)."""
import json
from pathlib import Path

from PySide6.QtCore import QObject, QStandardPaths, Signal

DEFAULTS = {
    "clipboard_monitoring": True,
    "download_folder": "",      # empty means Videos/MediaFetch, or Downloads without sorting
    "sort_by_site": True,       # one subfolder per website
    "default_type": "Video",
    "default_quality": 0,       # 0 means best available
    "default_audio": "m4a",
    "check_updates": True,
    "parallel": 2,
    "notify": True,
    "fast_trim": True,
    "detect_action": "popup",    # "popup", "open" or "fill"
    "popup_seconds": 8,          # 0 keeps the popup until closed
    "spotlight": True,
    "quiet_fullscreen": True,
    "background": True,          # closing the window keeps the app in the tray
    "autostart": False,
    "progress_bar": True,       # floating progress while outside the app
    "auto_update": True,
    "update_attempted": "",    # last version installed automatically
}


class Settings(QObject):
    changed = Signal(str)  # name of the setting

    def __init__(self, path: Path | None = None) -> None:
        super().__init__()
        if path is None:
            folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
            path = Path(folder) / "settings.json"
        self.path = path
        self._data = dict(DEFAULTS)
        try:
            stored = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(stored, dict):
                self._data.update({k: v for k, v in stored.items() if k in DEFAULTS})
                if stored.keys() - DEFAULTS.keys():
                    self._save()  # drops old settings, such as a saved GitHub token
        except (OSError, ValueError):
            pass  # first run or damaged file: use defaults

    def get(self, key: str):
        return self._data[key]

    def download_folder(self) -> str:
        if self._data["download_folder"]:
            return self._data["download_folder"]
        location = QStandardPaths.writableLocation
        if self._data["sort_by_site"]:
            return str(Path(location(QStandardPaths.StandardLocation.MoviesLocation)) / "MediaFetch")
        return location(QStandardPaths.StandardLocation.DownloadLocation)

    def set(self, key: str, value) -> None:
        self._data[key] = value
        self.changed.emit(key)
        self._save()

    def _save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self._data, indent=2), encoding="utf-8")
        except OSError as error:
            print(f"Could not save settings: {error}")
