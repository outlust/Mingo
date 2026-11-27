"""Pink monitor edges while the chat is open. Four small, click-through native surfaces.

The web preview is the design reference; Windows draws directly with per-pixel alpha,
without another WebView or a screen-sized bitmap. Importing this module opens nothing.
"""
import ctypes
import logging
import math
import sys
import threading
import time
from functools import lru_cache

from PIL import Image, ImageChops

from mingo.desktop.appearance import normalize

log = logging.getLogger(__name__)
TICK_MS = 50
STATIC_MS = 500
WS_EX_TRANSPARENT = 0x20


def edge_rects(bounds, scale=1.0):
    left, top, right, bottom = bounds
    width, height = right-left, bottom-top
    depth = max(1, min(round(min(38*scale, max(14*scale, .032*min(width, height)))), width//3, height//3))
    return ((left, top, width, depth), (right-depth, top, depth, height),
            (left, bottom-depth, width, depth), (left, top, depth, height))


@lru_cache(maxsize=4)
def _edge_base(length, depth):
    # Gradient profiles are painted once per size. Only a 192-sample light band changes.
    profile = bytes(round(255 * (.64*math.exp(-6*y/max(1, depth-1)) + .06) *
                          (1-y/max(1, depth-1))**2) for y in range(depth))
    alpha = Image.frombytes("L", (1, depth), profile).resize((length, depth), Image.Resampling.NEAREST)
    colors = Image.new("RGBA", (1, depth))
    colors.putdata([(250-round(18*y/max(1, depth-1)), 137-round(52*y/max(1, depth-1)),
                     191-round(28*y/max(1, depth-1)), 255) for y in range(depth)])
    return colors.resize((length, depth), Image.Resampling.NEAREST), alpha


def render_edge(length, depth, seconds):
    colors, profile = _edge_base(length, depth)
    samples = bytes(round(255*(.66 + .22*math.cos(i/191*math.tau-seconds*math.tau/36)**2 +
                               .12*math.sin(i/191*math.pi+seconds*math.tau/46)**2)) for i in range(192))
    band = Image.frombytes("L", (192, 1), samples).resize((length, 1), Image.Resampling.BILINEAR)
    out = colors.copy()
    out.putalpha(ImageChops.multiply(profile, band.resize((length, depth), Image.Resampling.NEAREST)))
    return out


class GlowController:
    """All state lives on the native thread; the backend is replaceable in lifecycle tests."""
    def __init__(self, backend, settings):
        self.backend, self.settings = backend, settings
        self.wanted = self.closed = False
        self.hwnd = 0
        self.area = None
        self.alpha = self.target = self.start_alpha = 0.0
        self.changed_at = 0.0
        self.last_frame = None

    def set_chat(self, visible, hwnd=0, now=None):
        if self.closed:
            return
        self.wanted = bool(visible)
        if visible:
            self.hwnd = hwnd
        self.tick(now)

    def tick(self, now=None):
        if self.closed:
            return
        now = time.monotonic() if now is None else now
        motion = normalize(getattr(self.settings, "appearance", {}))["animations"] and self.backend.motion_allowed()
        area = self.backend.monitor(self.hwnd) if self.wanted else self.area
        if self.wanted and area is None:  # minimized, cloaked, destroyed, or disconnected
            self._hide()
            self.backend.timer(STATIC_MS)
            return
        if area != self.area:
            self._hide()  # never leave a light behind on the previous monitor
            self.area = area
        target = float(self.wanted and area is not None)
        if target != self.target:
            self.start_alpha, self.changed_at, self.target = self.alpha, now, target
        duration = .56 if target else .36
        progress = min(1.0, max(0.0, (now-self.changed_at)/duration)) if motion else 1.0
        eased = 1-(1-progress)**3
        self.alpha = self.start_alpha + (self.target-self.start_alpha)*eased
        if not target and self.alpha <= .001:
            self._hide()
            self.backend.timer(0)
            return
        phase = now if motion else 0.0
        key = (area, round(phase, 2), round(self.alpha, 3))
        if area and key != self.last_frame:
            self.backend.present(area, phase, self.alpha)
            self.last_frame = key
        self.backend.timer(TICK_MS if motion else STATIC_MS)

    def _hide(self):
        self.backend.hide()
        self.area = self.last_frame = None
        self.alpha = self.target = self.start_alpha = 0.0

    def close(self):
        self.closed = True
        self._hide()
        self.backend.timer(0)


class NativeScreenGlow:
    def __init__(self, settings):
        if sys.platform != "win32":
            raise RuntimeError("the screen glow needs Windows")
        self.settings = settings
        self.handles = []
        self._surfaces = {}
        self._pictures = []
        self._geometry = None
        self._uploaded = {}
        self._ready = threading.Event()
        self._lock = threading.Lock()
        self._pending = (False, 0)
        self._stopping = False
        self._visible = False
        self._interval = 0
        self._motion_at = 0.0
        self._motion = True
        self._error = None
        self._thread = threading.Thread(target=self._run, name="screen-glow", daemon=True)
        self._thread.start()
        if not self._ready.wait(10) or self._error:
            self.destroy()
            raise RuntimeError("screen glow could not start") from self._error

    def set_chat(self, visible, hwnd=0):
        with self._lock:
            self._pending = (bool(visible), int(hwnd))
        if self.handles and not self._stopping:
            self.n.user32.PostMessageW(self.handles[0], self.n.WM_APP, 0, 0)

    def destroy(self):
        self._stopping = True
        if self.handles:
            self.n.user32.PostMessageW(self.handles[0], self.n.WM_CLOSE, 0, 0)
        if threading.current_thread() is not self._thread:
            self._thread.join(timeout=2)

    def _run(self):
        try:
            self._create()
            self.controller = GlowController(self, self.settings)
            self._ready.set()
            log.info("screen glow ready (four click-through edges)")
            msg = self.w.MSG()
            while not self._stopping and self.n.user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                self.n.user32.TranslateMessage(ctypes.byref(msg))
                self.n.user32.DispatchMessageW(ctypes.byref(msg))
        except Exception as error:
            self._error = error
            log.exception("screen glow failed")
        finally:
            self._ready.set()
            if hasattr(self, "controller"):
                self.controller.close()
            for hwnd in self.handles:
                self.n.user32.DestroyWindow(hwnd)
            self.handles.clear()
            self._free_surfaces()
            if getattr(self, "_atom", 0):
                self.n.user32.UnregisterClassW(self._class_name, self._instance)

    def _create(self):
        from ctypes import wintypes
        from mingo.desktop import island_native as n
        from mingo.desktop.winsys import MONITORINFO

        self.n, self.w, self.monitor_info = n, wintypes, MONITORINFO
        u, w = n.user32, wintypes
        # Separate DLL instances in island_native keep these bindings away from WebView2.
        u.MonitorFromWindow.argtypes = [w.HWND, w.DWORD]
        u.MonitorFromWindow.restype = w.HMONITOR
        u.GetMonitorInfoW.argtypes = [w.HMONITOR, ctypes.POINTER(MONITORINFO)]
        u.IsIconic.argtypes = [w.HWND]
        u.GetDpiForWindow.argtypes = [w.HWND]
        u.GetDpiForWindow.restype = w.UINT
        u.SystemParametersInfoW.argtypes = [w.UINT, w.UINT, w.LPVOID, w.UINT]
        u.UnregisterClassW.argtypes = [w.LPCWSTR, w.HINSTANCE]
        self.dwm = ctypes.WinDLL("dwmapi")
        self.dwm.DwmGetWindowAttribute.argtypes = [w.HWND, w.DWORD, w.LPVOID, w.DWORD]
        self.dwm.DwmGetWindowAttribute.restype = ctypes.c_long
        u.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        u.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
        u.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))  # per-monitor v2, physical pixels
        self._proc = n.WNDPROC(self._wndproc)
        self._instance = n.kernel32.GetModuleHandleW(None)
        self._class_name = f"MingoScreenGlow_{id(self)}"
        wc = n.WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(wc)
        wc.lpfnWndProc, wc.hInstance, wc.lpszClassName = self._proc, self._instance, self._class_name
        self._atom = u.RegisterClassExW(ctypes.byref(wc))
        if not self._atom:
            raise ctypes.WinError(ctypes.get_last_error())
        for name in ("top", "right", "bottom", "left"):
            hwnd = u.CreateWindowExW(n.WS_EX_LAYERED | n.WS_EX_TOOLWINDOW | n.WS_EX_TOPMOST |
                                    n.WS_EX_NOACTIVATE | WS_EX_TRANSPARENT,
                                    self._class_name, f"Mingo screen glow {name}", n.WS_POPUP,
                                    0, 0, 1, 1, None, None, self._instance, None)
            if not hwnd:
                raise ctypes.WinError(ctypes.get_last_error())
            self.handles.append(hwnd)

    def _wndproc(self, hwnd, msg, wp, lp):
        n = self.n
        try:
            if msg == n.WM_APP:
                with self._lock:
                    wanted, chat = self._pending
                self.controller.set_chat(wanted, chat)
                return 0
            if msg == n.WM_TIMER or msg in (n.WM_DPICHANGED, 0x007E, 0x001A):
                # Display/DPI/preferences changes; timer also follows chat moves and minimization.
                if hasattr(self, "controller"):
                    self._motion_at = 0 if msg == 0x001A else self._motion_at
                    self.controller.tick()
                return 0
            if msg == n.WM_MOUSEACTIVATE:
                return n.MA_NOACTIVATE
            if msg == 0x0084:  # WM_NCHITTEST; layered + WS_EX_TRANSPARENT also passes across threads
                return -1  # HTTRANSPARENT
            if msg == n.WM_CLOSE:
                self._stopping = True
                return 0
        except Exception:
            log.exception("screen glow message failed; hiding edges")
            self.controller.close()
        return n.user32.DefWindowProcW(hwnd, msg, wp, lp)

    def monitor(self, hwnd):
        u, w = self.n.user32, self.w
        if not hwnd or not u.IsWindowVisible(hwnd) or u.IsIconic(hwnd):
            return None
        cloaked = w.DWORD()
        if self.dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked)) == 0 and cloaked.value:
            return None
        monitor = u.MonitorFromWindow(hwnd, 2)
        info = self.monitor_info()
        info.cbSize = ctypes.sizeof(info)
        if not monitor or not u.GetMonitorInfoW(monitor, ctypes.byref(info)):
            return None
        r = info.rcMonitor
        return (r.left, r.top, r.right, r.bottom), (u.GetDpiForWindow(hwnd) or 96)/96

    def motion_allowed(self):
        now = time.monotonic()
        if now-self._motion_at > .5:
            allowed = self.w.BOOL(True)
            if self.n.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(allowed), 0):
                self._motion = bool(allowed.value)
            self._motion_at = now
        return self._motion

    def timer(self, interval):
        if self.handles and interval != self._interval:
            if interval:
                if not self.n.user32.SetTimer(self.handles[0], 1, interval, None):
                    raise ctypes.WinError(ctypes.get_last_error())
            else:
                self.n.user32.KillTimer(self.handles[0], 1)
            self._interval = interval

    def hide(self):
        if self._visible:
            for hwnd in self.handles:
                self.n.user32.ShowWindow(hwnd, self.n.SW_HIDE)
            self._visible = False
            log.info("screen glow hidden")

    def present(self, area, phase, opacity):
        bounds, scale = area
        rects = edge_rects(bounds, scale)
        if area != self._geometry:
            self._free_surfaces()
            self._pictures = []
            for i, (_, _, width, height) in enumerate(rects):
                vertical = i in (1, 3)
                image = render_edge(height if vertical else width, width if vertical else height, i*6)
                if i:
                    image = image.transpose((Image.Transpose.ROTATE_270, Image.Transpose.ROTATE_180,
                                             Image.Transpose.ROTATE_90)[i-1])
                self._pictures.append(image)
            self._geometry = area
        # The light passes gently between edges. Reuse the native bitmaps: no pixel painting per tick.
        for i, (hwnd, rect, image) in enumerate(zip(self.handles, rects, self._pictures)):
            pulse = .86 + .14*math.sin(phase*math.tau/18-i*math.pi/2)
            self._blit(hwnd, image, rect[0], rect[1], opacity*pulse)
        if not self._visible:
            for hwnd in self.handles:
                self.n.user32.ShowWindow(hwnd, self.n.SW_SHOWNOACTIVATE)
            self._visible = True
            log.info("screen glow shown on monitor %s scale %.2f", bounds, scale)

    def _free_surfaces(self):
        if not hasattr(self, "n"):
            return
        for mem, bitmap, old, _bits, _size in self._surfaces.values():
            self.n.gdi32.SelectObject(mem, old)
            self.n.gdi32.DeleteObject(bitmap)
            self.n.gdi32.DeleteDC(mem)
        self._surfaces.clear()
        self._uploaded.clear()

    def _blit(self, hwnd, image, x, y, opacity):
        n, w = self.n, self.w
        cached = self._surfaces.get(hwnd)
        if cached and cached[-1] != image.size:
            self._free_surfaces()
            cached = None
        if cached is None:
            mem = n.gdi32.CreateCompatibleDC(None)
            if not mem:
                raise ctypes.WinError(ctypes.get_last_error())
            bits = ctypes.c_void_p()
            bmi = n.BITMAPINFOHEADER(ctypes.sizeof(n.BITMAPINFOHEADER), image.width, -image.height, 1, 32, 0, 0, 0, 0, 0, 0)
            bitmap = n.gdi32.CreateDIBSection(mem, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
            if not bitmap:
                n.gdi32.DeleteDC(mem)
                raise ctypes.WinError(ctypes.get_last_error())
            old = n.gdi32.SelectObject(mem, bitmap)
            cached = self._surfaces[hwnd] = (mem, bitmap, old, bits, image.size)
            data = image.convert("RGBa").tobytes("raw", "BGRa")
            ctypes.memmove(bits, data, len(data))
        mem, _bitmap, _old, bits, size = cached
        alpha = round(max(0, min(1, opacity))*255)
        key = (x, y, size, alpha)
        if self._uploaded.get(hwnd) == key:
            return
        blend = n.BLENDFUNCTION(n.AC_SRC_OVER, 0, alpha, n.AC_SRC_ALPHA)
        if not n.user32.UpdateLayeredWindow(hwnd, None, ctypes.byref(w.POINT(x, y)), ctypes.byref(w.SIZE(*size)),
                                           mem, ctypes.byref(w.POINT(0, 0)), 0, ctypes.byref(blend), n.ULW_ALPHA):
            raise ctypes.WinError(ctypes.get_last_error())
        self._uploaded[hwnd] = key


class _Binding:
    def __init__(self, bar, glow):
        self.bar, self.glow, self.previous = bar, glow, bar.on_visible

        def changed(visible):
            try:
                self.previous(visible)
            finally:
                try:
                    glow.set_chat(visible, bar._hwnd() if visible else 0)
                except Exception:
                    log.exception("cannot sync screen glow with chat")

        self.callback = bar.on_visible = changed
        changed(bar.visible)

    def destroy(self):
        if self.bar.on_visible is self.callback:
            self.bar.on_visible = self.previous
        self.glow.destroy()


def attach(bar, settings):
    if sys.platform != "win32":
        return None
    return _Binding(bar, NativeScreenGlow(settings))
