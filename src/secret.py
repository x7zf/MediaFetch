"""Encrypts the GitHub token with Windows DPAPI, tied to your Windows account."""
import base64
import ctypes
import os


def _crypt(data: bytes, protect: bool) -> bytes:
    if os.name != "nt":
        raise OSError("Saving the token is only supported on Windows.")
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]

    buffer = ctypes.create_string_buffer(data, len(data))
    source = Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    result = Blob()
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    function = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    if not function(ctypes.byref(source), None, None, None, None, 0, ctypes.byref(result)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        free = ctypes.WinDLL("kernel32").LocalFree
        free.argtypes = [ctypes.c_void_p]
        free(result.data)


def protect(text: str) -> str:
    return base64.b64encode(_crypt(text.encode(), True)).decode()


def reveal(stored: str) -> str:
    """Empty text if nothing is stored or it cannot be decrypted on this PC."""
    if not stored:
        return ""
    try:
        return _crypt(base64.b64decode(stored), False).decode()
    except (OSError, ValueError):
        return ""
