"""Click-through Cocoa monitor edges; reuses the Windows renderer's pink gradients."""
import io
import math
import time

from PIL import Image

from mingo.desktop.appearance import normalize
from mingo.desktop.screen_glow import render_edge


class MacGlow:
    def __init__(self, bar, settings):
        self.bar, self.settings = bar, settings
        self.windows = []
        self.area = None
        self.closed = self.wanted = False
        self.alpha = 0.0
        self.changed = 0.0
        self.start_alpha = 0.0
        self.generation = 0
        previous = bar.on_visible
        def visible(on):
            previous(on)
            from PyObjCTools import AppHelper
            AppHelper.callAfter(self._visible, on)
        bar.on_visible = visible

    def start(self):
        pass  # No windows or animation timer until the chat is actually shown.

    def _visible(self, on):
        if self.closed:
            return
        self.wanted = bool(on)
        self.start_alpha, self.changed = self.alpha, time.monotonic()
        self.generation += 1
        self._tick(self.generation)

    def _prepare(self, screen):
        import AppKit as A
        frame = screen.frame()
        scale = screen.backingScaleFactor()
        area = (frame.origin.x, frame.origin.y, frame.size.width, frame.size.height, scale)
        if area == self.area:
            return
        self._clear()
        self.area = area
        x, y, w, h, scale = area
        depth = min(38, max(14, .032*min(w, h)))
        rectangles = ((x, y+h-depth, w, depth), (x+w-depth, y, depth, h),
                      (x, y, w, depth), (x, y, depth, h))
        for i, rect in enumerate(rectangles):
            length = w if i % 2 == 0 else h
            image = render_edge(round(length*scale), round(depth*scale), 0)
            if i == 1:
                image = image.transpose(Image.Transpose.ROTATE_90)
            elif i == 2:
                image = image.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
            elif i == 3:
                image = image.transpose(Image.Transpose.ROTATE_270)
            png = io.BytesIO()
            image.save(png, format="PNG")
            raw = png.getvalue()
            nsimage = A.NSImage.alloc().initWithData_(A.NSData.dataWithBytes_length_(raw, len(raw)))
            window = A.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
                A.NSMakeRect(*rect), A.NSWindowStyleMaskBorderless, A.NSBackingStoreBuffered, False)
            window.setReleasedWhenClosed_(False)
            window.setOpaque_(False)
            window.setBackgroundColor_(A.NSColor.clearColor())
            window.setHasShadow_(False)
            window.setIgnoresMouseEvents_(True)
            window.setLevel_(A.NSStatusWindowLevel)
            window.setCollectionBehavior_(A.NSWindowCollectionBehaviorCanJoinAllSpaces |
                                          A.NSWindowCollectionBehaviorFullScreenAuxiliary)
            view = A.NSImageView.alloc().initWithFrame_(A.NSMakeRect(0, 0, rect[2], rect[3]))
            view.setImage_(nsimage)
            view.setImageScaling_(A.NSImageScaleAxesIndependently)
            window.setContentView_(view)
            window.setAlphaValue_(0)
            window.orderFrontRegardless()
            self.windows.append(window)

    def _tick(self, generation):
        import AppKit as A
        from PyObjCTools import AppHelper
        if self.closed or generation != self.generation:
            return
        native = self.bar.window.native
        if native is None:
            return
        motion = normalize(self.settings.appearance)["animations"] and not A.NSWorkspace.sharedWorkspace().accessibilityDisplayShouldReduceMotion()
        now = time.monotonic()
        progress = min(1, (now-self.changed)/(.56 if self.wanted else .36)) if motion else 1
        self.alpha = self.start_alpha + ((1 if self.wanted else 0)-self.start_alpha)*(1-(1-progress)**3)
        if not self.wanted and self.alpha < .001:
            self._clear()
            return
        screen = native.screen()
        if screen is not None:
            self._prepare(screen)
        visible = native.isVisible() and not native.isMiniaturized()
        for i, window in enumerate(self.windows):
            breath = .82+.18*math.sin(now*math.tau/18+i*.7)**2 if motion else 1
            window.setAlphaValue_(self.alpha*breath if visible else 0)
        AppHelper.callLater(.05 if motion else .5, self._tick, generation)

    def _clear(self):
        for window in self.windows:
            window.orderOut_(None)
            window.close()
        self.windows.clear()
        self.area = None

    def destroy(self):
        self.closed = True
        self.generation += 1
        from PyObjCTools import AppHelper
        AppHelper.callAfter(self._clear)
