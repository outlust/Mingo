"""PowerPoint, the one the person is using: opens a presentation, starts it full screen, changes slide."""
import ctypes
from contextlib import contextmanager
from pathlib import Path

from mingo.core.config import IS_WINDOWS


def showing() -> bool:
    """Is a presentation full screen now? (PowerPoint's own window for it)"""
    return IS_WINDOWS and bool(ctypes.windll.user32.FindWindowW("screenClass", None))


@contextmanager
def _powerpoint(start: bool = False):
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    app = None
    try:
        try:
            app = win32com.client.GetActiveObject("PowerPoint.Application")
        except pythoncom.com_error:
            app = win32com.client.Dispatch("PowerPoint.Application") if start else None
        yield app
    finally:
        app = None
        pythoncom.CoUninitialize()


def show(path: Path | None, run: bool) -> str:
    """Opens the file (None: the one already open) and, with run, starts it. Its name, or "" when none is open."""
    with _powerpoint(start=path is not None) as app:
        if not app:
            return ""
        if path:
            app.Visible = True
            deck = next((d for d in app.Presentations if str(d.FullName).lower() == str(path).lower()), None) or app.Presentations.Open(str(path))
        elif not app.Presentations.Count:
            return ""
        else:
            deck = app.ActivePresentation
        name = str(deck.Name)
        if run:
            deck.SlideShowSettings.Run()
            app.SlideShowWindows(1).Activate()
        return name


def go(to: str | int) -> tuple[int, int] | None:
    """"next", "prev", "last" or a number: (the slide it is on now, how many there are); None when no presentation is open."""
    with _powerpoint() as app:
        if not app or not app.Presentations.Count:
            return None
        if app.SlideShowWindows.Count:
            window = app.SlideShowWindows(1)
            view, count = window.View, window.Presentation.Slides.Count
            if to == "next":
                view.Next()  # also the next animation, as the keyboard does
            elif to == "prev":
                view.Previous()
            else:
                view.GotoSlide(count if to == "last" else max(1, min(count, to)))
            return (count if view.State == 5 else view.Slide.SlideIndex), count  # 5: the black page at the end
        view, count = app.ActiveWindow.View, app.ActivePresentation.Slides.Count
        now = view.Slide.SlideIndex
        view.GotoSlide(max(1, min(count, {"next": now + 1, "prev": now - 1, "last": count}.get(to, to))))
        return view.Slide.SlideIndex, count


def end() -> bool:
    """Leaves the full screen; the file stays open."""
    with _powerpoint() as app:
        if not app or not app.SlideShowWindows.Count:
            return False
        app.SlideShowWindows(1).View.Exit()
        return True
