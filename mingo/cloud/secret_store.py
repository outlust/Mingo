"""Keeps secrets (the Google refresh token) encrypted for the current Windows user with DPAPI."""
import ctypes
import os
from pathlib import Path

from mingo.core.config import IS_WINDOWS


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]


def _dpapi(data: bytes, protect: bool) -> bytes:
    crypt32 = ctypes.WinDLL("crypt32")
    kernel32 = ctypes.WinDLL("kernel32")
    buf = ctypes.create_string_buffer(data, len(data))
    blob_in = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte)))
    blob_out = _Blob()
    fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    if not fn(ctypes.byref(blob_in), None, None, None, None, 0x1, ctypes.byref(blob_out)):  # UI_FORBIDDEN
        raise OSError("DPAPI failed")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


def save(path: Path, secret: str) -> None:
    data = secret.encode("utf-8")
    if IS_WINDOWS:
        data = _dpapi(data, protect=True)
    path.write_bytes(data)
    if not IS_WINDOWS:
        os.chmod(path, 0o600)


def load(path: Path) -> str | None:
    if not path.exists():
        return None
    data = path.read_bytes()
    if IS_WINDOWS:
        data = _dpapi(data, protect=False)
    return data.decode("utf-8")
