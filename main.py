"""MediaFetch - application entry point."""
import shutil
import sys
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QStandardPaths
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

from src import APP_NAME, __version__, updater
from ui.theme import STYLESHEET


def log_to_file() -> None:
    """The EXE has no console, so messages and errors go to log.txt in AppData."""
    if sys.stderr is not None:
        return
    folder = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation))
    folder.mkdir(parents=True, exist_ok=True)
    log = (folder / "log.txt").open("w", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = log


def move_old_data() -> None:
    """Copy settings and history saved under the app's earlier name."""
    new = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation))
    old = new.parent / "YT Downloader"
    for name in ("settings.json", "history.json"):
        try:
            if (old / name).is_file() and not (new / name).exists():
                new.mkdir(parents=True, exist_ok=True)
                shutil.copy2(old / name, new / name)
        except OSError as error:
            print(f"Could not copy {name}: {error}")


def main() -> int:
    QCoreApplication.setApplicationName(APP_NAME)
    QCoreApplication.setApplicationVersion(__version__)
    log_to_file()
    move_old_data()
    updater.activate()  # must run before anything imports yt_dlp
    if len(sys.argv) == 3 and sys.argv[1] == "--selftest":
        from src import selftest

        return selftest.run(sys.argv[2])

    app = QApplication(sys.argv)
    from ui.main_window import MainWindow
    app.setStyle("Fusion")
    font = QFont("Segoe UI")
    font.setPointSize(10)
    app.setFont(font)
    app.setStyleSheet(STYLESHEET)

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
