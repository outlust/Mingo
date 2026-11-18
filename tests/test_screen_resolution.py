"""«Rimetti la risoluzione» only tries the new mode: saved with «Tieni», otherwise back to the old one."""
import ctypes
import time
from types import SimpleNamespace

from mingo.packages.screen import windows


class FakeUser32:
    MODES = [(800, 600, 60), (1920, 1080, 75)]  # what the driver lists; the screen is now at 800×600

    def __init__(self):
        self.calls = []  # (width, flags) of each change

    def EnumDisplaySettingsW(self, device, k, mode):
        if k >= len(self.MODES):
            return False
        mode._obj.dmPelsWidth, mode._obj.dmPelsHeight, mode._obj.dmDisplayFrequency = self.MODES[max(k, 0)]
        return True

    def ChangeDisplaySettingsExW(self, device, mode, hwnd, flags, param):
        self.calls.append((mode._obj.dmPelsWidth, flags))
        return 0


def test_the_new_resolution_is_saved_only_after_tieni(monkeypatch):
    user32 = FakeUser32()
    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(user32=user32), raising=False)
    monkeypatch.setattr(windows, "TRY_SECONDS", 0.05)

    assert windows.best_resolution("x")
    assert user32.calls == [(1920, 2), (1920, 0)]  # tested, then shown without saving
    assert windows.keep_resolution("x")
    assert user32.calls[-1] == (1920, 1)  # saved
    time.sleep(0.2)
    assert len(user32.calls) == 3  # the timer finds nothing to undo

    user32.calls.clear()
    windows.best_resolution("x")
    time.sleep(0.2)  # nobody pressed «Tieni»
    assert user32.calls[-1] == (800, 0)
    assert not windows.keep_resolution("x")
