"""Windows-specific helpers. Each one does nothing harmful on other systems."""
import ctypes
import getpass
import os
import subprocess
import sys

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
    return os.name == "nt" and bool(getattr(sys, "frozen", False))


def set_autostart(enabled: bool) -> None:
    """Start MediaFetch in the background when you sign in to Windows."""
    if not can_autostart():
        return
    import winreg

    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as key:
            if enabled:
                command = subprocess.list2cmdline([sys.executable, "--background"])
                winreg.SetValueEx(key, "MediaFetch", 0, winreg.REG_SZ, command)
            else:
                try:
                    winreg.DeleteValue(key, "MediaFetch")
                except FileNotFoundError:
                    pass
    except OSError as error:
        print(f"Could not change the startup setting: {error}")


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
