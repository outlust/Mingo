"""Protection against "ClickFix": a web page copies a malicious command to the clipboard and asks the
victim to paste it in Win+R / the Terminal / the Explorer address bar.

Two layers:
1. ClipboardGuard: when a *browser* puts a dangerous command on the clipboard, it is replaced at once
   with harmless text (the original is kept so the user can restore it on purpose).
2. CommandSentinel: if such a command still starts from the Run box / Explorer / Terminal, it is stopped.
"""
import ctypes
import logging
import os
import re
import threading
import time

import psutil

from mingo.config import IS_WINDOWS

log = logging.getLogger(__name__)

LAUNCHER = re.compile(
    r"\b(powershell(?:\.exe)?|pwsh|mshta(?:\.exe)?|cmd(?:\.exe)?\s*/[ckr]|wscript|cscript|rundll32|regsvr32|certutil|"
    r"bitsadmin|msiexec|conhost|forfiles|curl(?:\.exe)?|wget|finger)\b", re.I)
NETWORK = re.compile(r"(https?://|ftp://|\\\\[\w.-]+@?\w*\\|\b\d{1,3}(?:\.\d{1,3}){3}\b|\b[a-z0-9-]+\.(?:com|net|org|ru|xyz|top|shop|site|live|cc|io|me)/)", re.I)
EXECUTE = re.compile(
    r"(\biex\b|invoke-expression|invoke-webrequest|\biwr\b|\birm\b|invoke-restmethod|downloadstring|downloadfile|"
    r"net\.webclient|start-process|frombase64string|-e(?:nc|ncodedcommand)?\s+[a-z0-9+/=]{20,}|"
    r"-w(?:indowstyle)?\s+h(?:idden)?\b|-nop(?:rofile)?\b|executionpolicy\s+bypass|-ep\s+bypass|\.hta\b|\.ps1\b|"
    r"\|\s*(?:iex|cmd|sh)\b|&&\s*start\b)", re.I)
BAIT = re.compile(r"(not a robot|non sono un robot|captcha|verification id|verifica id|ray id|cloudflare|human verification|✅|✔)", re.I)

BROWSERS = {"chrome.exe", "msedge.exe", "firefox.exe", "opera.exe", "brave.exe", "vivaldi.exe", "iexplore.exe",
            "arc.exe", "yandex.exe", "browser.exe", "msedgewebview2.exe"}
WATCHED = {"powershell.exe", "pwsh.exe", "mshta.exe", "cmd.exe", "wscript.exe", "cscript.exe", "conhost.exe",
           "rundll32.exe", "regsvr32.exe", "certutil.exe", "bitsadmin.exe", "curl.exe", "msiexec.exe"}
LAUNCH_PARENTS = {"explorer.exe", "windowsterminal.exe", "openconsole.exe", "conhost.exe", "cmd.exe"}

SAFE_TEXT = ("Mingo ha bloccato un comando pericoloso copiato da una pagina web. "
             "Non incollarlo in Esegui (Win+R), nel Terminale o nella barra di Esplora file.")


def assess(text: str) -> tuple[bool, list[str]]:
    """Is this text a ClickFix-style command? Returns (dangerous, reasons in Italian)."""
    if not text or len(text) > 8000:
        return False, []
    sample = text.strip()
    launcher = LAUNCHER.search(sample)
    if not launcher:
        return False, []
    reasons = [f"avvia «{launcher.group(1).split('.')[0].lower()}», un programma che esegue comandi"]
    net, run, bait = NETWORK.search(sample), EXECUTE.search(sample), BAIT.search(sample)
    if net:
        reasons.append("scarica qualcosa da internet")
    if run:
        reasons.append("esegue codice nascosto o scaricato")
    if bait:
        reasons.append("contiene una finta verifica «non sono un robot»")
    if re.search(r"#\s{3,}|#.*(robot|verif|id[:\s])", sample, re.I):
        reasons.append("nasconde il comando dietro un commento innocuo")
    dangerous = bool(net or run or bait)
    return dangerous, reasons if dangerous else []


# ---- clipboard (Windows) -------------------------------------------------------------------

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002


def _dlls():
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.GetClipboardData.restype = ctypes.c_void_p
    user32.GetClipboardData.argtypes = [wintypes.UINT]
    user32.SetClipboardData.restype = ctypes.c_void_p
    user32.SetClipboardData.argtypes = [wintypes.UINT, ctypes.c_void_p]
    user32.GetClipboardOwner.restype = wintypes.HWND
    user32.GetClipboardSequenceNumber.restype = wintypes.DWORD
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
    return user32, kernel32


def _open(user32) -> bool:
    for _ in range(10):  # another program may hold the clipboard for a moment
        if user32.OpenClipboard(None):
            return True
        time.sleep(0.03)
    return False


def read_clipboard(user32, kernel32) -> str | None:
    if not _open(user32):
        return None
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return None
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            return None
        try:
            return ctypes.wstring_at(ptr)
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def write_clipboard(user32, kernel32, text: str) -> bool:
    data = ctypes.create_unicode_buffer(text)
    size = ctypes.sizeof(data)
    if not _open(user32):
        return False
    try:
        user32.EmptyClipboard()
        handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, size)
        ptr = kernel32.GlobalLock(handle)
        ctypes.memmove(ptr, data, size)
        kernel32.GlobalUnlock(handle)
        if not user32.SetClipboardData(CF_UNICODETEXT, handle):
            kernel32.GlobalFree(handle)
            return False
        return True
    finally:
        user32.CloseClipboard()


def clipboard_owner_process(user32) -> str:
    from ctypes import wintypes

    hwnd = user32.GetClipboardOwner()
    if not hwnd:
        return ""
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    try:
        return psutil.Process(pid.value).name().lower()
    except psutil.Error:
        return ""


class ClipboardGuard:
    """Checks the clipboard each time it changes (cheap sequence-number poll, ~3 times a second)."""

    def __init__(self, on_block):
        self.on_block = on_block
        self.last_blocked: str | None = None
        self._stop = threading.Event()
        self._skip_seq = None

    def start(self) -> bool:
        if not IS_WINDOWS:
            return False
        threading.Thread(target=self._loop, name="clipboard-guard", daemon=True).start()
        return True

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        user32, kernel32 = _dlls()
        seq = user32.GetClipboardSequenceNumber()
        while not self._stop.wait(0.3):
            current = user32.GetClipboardSequenceNumber()
            if current == seq:
                continue
            seq = current
            if current == self._skip_seq:
                continue
            try:
                self._check(user32, kernel32)
            except Exception:
                log.exception("clipboard check failed")

    def _check(self, user32, kernel32) -> None:
        source = clipboard_owner_process(user32)
        if source not in BROWSERS:
            return
        text = read_clipboard(user32, kernel32)
        dangerous, reasons = assess(text or "")
        if not dangerous:
            return
        if write_clipboard(user32, kernel32, SAFE_TEXT):
            self._skip_seq = user32.GetClipboardSequenceNumber()
        self.last_blocked = text
        log.warning("blocked a ClickFix command copied by %s", source)
        self.on_block(text, source, reasons)

    def restore(self) -> bool:
        if not self.last_blocked or not IS_WINDOWS:
            return False
        user32, kernel32 = _dlls()
        ok = write_clipboard(user32, kernel32, self.last_blocked)
        if ok:
            self._skip_seq = user32.GetClipboardSequenceNumber()
            self.last_blocked = None
        return ok


# ---- second net: commands that start anyway -------------------------------------------------

class CommandSentinel:
    """Stops a command interpreter started from the Run box, Explorer or a terminal with a ClickFix command."""

    def __init__(self, on_stop, interval: float = 0.5):
        self.on_stop = on_stop
        self.interval = interval
        self._stop = threading.Event()
        self._seen: set[int] = set()

    def start(self) -> bool:
        if not IS_WINDOWS:
            return False
        self._seen = set(psutil.pids())
        threading.Thread(target=self._loop, name="command-sentinel", daemon=True).start()
        return True

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.wait(self.interval):
            try:
                self.scan()
            except Exception:
                log.exception("command sentinel failed")

    def scan(self) -> None:
        pids = set(psutil.pids())
        new = pids - self._seen
        self._seen = pids
        for pid in new:
            try:
                proc = psutil.Process(pid)
                name = proc.name().lower()
                if name not in WATCHED or pid == os.getpid():
                    continue
                parent = proc.parent()
                if not parent or parent.name().lower() not in LAUNCH_PARENTS:
                    continue
                command = " ".join(proc.cmdline())
            except psutil.Error:
                continue
            dangerous, reasons = assess(command)
            if dangerous:
                self._kill(proc)
                log.warning("stopped a ClickFix command started by %s", parent.name())
                self.on_stop(command, reasons)

    @staticmethod
    def _kill(proc: psutil.Process) -> None:
        try:
            for child in proc.children(recursive=True):
                child.kill()
            proc.kill()
        except psutil.Error:
            pass
