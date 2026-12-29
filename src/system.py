"""Helpers that differ between Windows, Linux and macOS."""
import ctypes
import getpass
import os
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

MUTEX_NAME = "MediaFetchRunning"  # installer.iss checks this name
_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_mutex = None


def _server_name() -> str:
    return f"MediaFetch-{getpass.getuser()}"


def notify_running_instance(message: str) -> bool:
    """Send 'show', 'quit' or 'ping' to an already running copy. False if there is none."""
    socket = QLocalSocket()
    socket.connectToServer(_server_name())
    if not socket.waitForConnected(500):
        return False
    if os.name == "nt":  # let the running copy bring its window forward
        ctypes.windll.user32.AllowSetForegroundWindow(-1)
    socket.write(message.encode())
    socket.waitForBytesWritten(1000)
    if message == "quit":
        socket.waitForDisconnected(60_000)  # ends when the other copy exits
    else:
        socket.disconnectFromServer()
    return True


class InstanceServer(QObject):
    """Receives messages from later launches, so only one copy ever runs."""

    message = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        global _mutex
        if os.name == "nt":
            _mutex = ctypes.windll.kernel32.CreateMutexW(None, False, MUTEX_NAME)
        self._open: list[QLocalSocket] = []
        self._server = QLocalServer(self)
        self._server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self._server.newConnection.connect(self._accept)
        QLocalServer.removeServer(_server_name())  # left over after a crash
        if not self._server.listen(_server_name()):
            print(f"Single-instance server failed: {self._server.errorString()}")

    def _accept(self) -> None:
        while socket := self._server.nextPendingConnection():
            self._open.append(socket)  # kept open so 'quit' can wait for us to exit
            socket.readyRead.connect(lambda s=socket: self.message.emit(bytes(s.readAll()).decode(errors="ignore")))


def can_autostart() -> bool:
    return bool(getattr(sys, "frozen", False))


def _autostart_file() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library/LaunchAgents/io.github.x7zf.mediafetch.plist"
    config = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(config) / "autostart" / "mediafetch.desktop"


def _autostart_text(program: str) -> str:
    if sys.platform == "darwin":
        return ('<?xml version="1.0" encoding="UTF-8"?>\n<plist version="1.0"><dict>\n'
                "<key>Label</key><string>io.github.x7zf.mediafetch</string>\n"
                f"<key>ProgramArguments</key><array><string>{escape(program)}</string>"
                "<string>--background</string></array>\n"
                "<key>RunAtLoad</key><true/>\n</dict></plist>\n")
    quoted = program.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%")
    return ("[Desktop Entry]\nType=Application\nName=MediaFetch\n"
            f'Exec="{quoted}" --background\nTerminal=false\n')


def set_autostart(enabled: bool) -> None:
    """Start MediaFetch in the background when you sign in."""
    if not can_autostart():
        return
    try:
        if os.name == "nt":
            _set_windows_autostart(enabled)
        elif enabled:
            # An AppImage runs from a temporary folder, so start the file itself.
            program = os.environ.get("APPIMAGE") or sys.executable
            target = _autostart_file()
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(_autostart_text(program), encoding="utf-8")
        else:
            _autostart_file().unlink(missing_ok=True)
    except OSError as error:
        print(f"Could not change the startup setting: {error}")


def _set_windows_autostart(enabled: bool) -> None:
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as key:
        if enabled:
            command = subprocess.list2cmdline([sys.executable, "--background"])
            winreg.SetValueEx(key, "MediaFetch", 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(key, "MediaFetch")
            except FileNotFoundError:
                pass


def fullscreen_active() -> bool:
    """True while a fullscreen game, video or presentation is running."""
    if os.name != "nt":
        return False
    state = ctypes.c_int()
    if ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state)) != 0:
        return False
    return state.value in (2, 3, 4)


def raise_window(window) -> None:
    """Show a window above others, even when the app was in the background."""
    window.showNormal() if window.isMinimized() else window.show()
    window.raise_()
    window.activateWindow()
    if os.name == "nt":
        # Windows may refuse to move focus, so also lift the window to the top once.
        user32 = ctypes.windll.user32
        handle = ctypes.c_void_p(int(window.winId()))
        flags = 0x0001 | 0x0002 | 0x0040  # keep size and position, show
        for order in (-1, -2):  # topmost, then normal again
            user32.SetWindowPos(handle, ctypes.c_void_p(order), 0, 0, 0, 0, flags)
        user32.SetForegroundWindow(handle)
