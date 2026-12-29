"""MediaFetch - application entry point."""
import os
import shutil
import sys
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QEvent, QObject, QStandardPaths
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from src import APP_NAME, __version__, system, updater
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


def prepare_platform() -> None:
    """Small fixes needed by the packaged app on Linux and macOS."""
    if os.name == "nt":
        return
    import certifi

    os.environ.setdefault("SSL_CERT_FILE", certifi.where())  # for secure connections
    if sys.platform == "linux":
        # Popups can only be placed at the mouse through X11 (XWayland on Wayland).
        os.environ.setdefault("QT_QPA_PLATFORM", "xcb;wayland")
        if getattr(sys, "frozen", False):
            # Programs started from here (file manager, player) must use their own libraries.
            original = os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
            if original is None:
                os.environ.pop("LD_LIBRARY_PATH", None)
            else:
                os.environ["LD_LIBRARY_PATH"] = original


class MacEvents(QObject):
    """Cmd+Q really quits, and clicking the Dock icon reopens a hidden window."""

    def __init__(self, window) -> None:
        super().__init__(window)
        self.window = window

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.Type.Quit:
            self.window.quitting = True
        elif event.type() == QEvent.Type.ApplicationActivate:
            if not any(w.isVisible() for w in QApplication.topLevelWidgets()):
                self.window.handle_message("show")
        return False


def main() -> int:
    QCoreApplication.setApplicationName(APP_NAME)
    QCoreApplication.setApplicationVersion(__version__)
    log_to_file()
    prepare_platform()
    move_old_data()
    updater.activate()  # must run before anything imports yt_dlp
    if len(sys.argv) == 3 and sys.argv[1] == "--selftest":
        from src import selftest

        return selftest.run(sys.argv[2])

    app = QApplication(sys.argv)
    background = "--background" in sys.argv
    if "--quit" in sys.argv:
        system.notify_running_instance("quit")
        return 0
    # Only one copy runs; a second launch just shows the first one.
    if system.notify_running_instance("ping" if background else "show"):
        return 0
    app.setQuitOnLastWindowClosed(False)  # the app can live in the tray
    server = system.InstanceServer(app)
    from ui.main_window import MainWindow
    app.setStyle("Fusion")
    if os.name == "nt":
        font = QFont("Segoe UI")
        font.setPointSize(10)
        app.setFont(font)
    app.setStyleSheet(STYLESHEET)

    window = MainWindow()
    server.message.connect(window.handle_message)
    # Lets Windows shut down or the installer close the app.
    app.commitDataRequest.connect(lambda _: setattr(window, "quitting", True))
    if sys.platform == "darwin":
        app.installEventFilter(MacEvents(window))
    if not (background and window.settings.get("background")):
        window.show()
    elif not QSystemTrayIcon.isSystemTrayAvailable() and os.name != "nt":
        window.showMinimized()  # some Linux desktops have no tray to hide in
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
