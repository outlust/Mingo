"""The document you are working on, in Word or in any other program: finding it, reading it, changing it.

Word is driven directly, through the same interface its macros use: Mingo finds the exact document of the
window you were working in (with many Word windows open, the last one you used), changes only the words that
need it (bold, colours and the rest stay), highlights the corrected concepts with a comment, and all the
changes of one correction are a single Ctrl+Z. Other programs (Notepad, LibreOffice, a web page...) give their
text with Ctrl+A / Ctrl+C and take it back with Ctrl+V.
"""
import gc
import logging
import re
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from mingo.desktop import winsys
from mingo.engines.engine import EngineUnavailable
from mingo.tools import writing

from . import review

log = logging.getLogger(__name__)

WORD_CLASS = "OpusApp"
NOT_DOCUMENTS = {"CabinetWClass", "ExploreWClass", "#32770", "TaskManagerWindow", "Windows.UI.Core.CoreWindow",
                 "CASCADIA_HOSTING_WINDOW_CLASS", "ConsoleWindowClass"}  # terminals: commands, not a text to fix
WD_YELLOW, WD_NO_HIGHLIGHT = 7, 0
# Heading 1, List Bullet, List Bullet 2 (the same in every language; checked in Word: -50 is List Number, which made
# the details a numbered list counting through the section)
STYLES = {"h": -2, "p": -49, "d": -55}
WD_NORMAL = -1
ITALIAN = (1040, 2064)  # wdItalian, wdSwissItalian


class DocumentGone(Exception):
    """The document was closed, or Word cannot be reached."""


@dataclass
class Target:
    hwnd: int
    title: str
    word: bool
    path: str = ""  # a file open in Word, found by its name: that document, whatever its window

    @property
    def name(self) -> str:
        """The file name, without the program name Windows puts in the title."""
        title = self.title.lstrip("*").strip()
        title = re.sub(r"\s*\[[^\]]*\]", "", title)  # "[Modalità compatibilità]"
        return title.rsplit(" - ", 1)[0].strip() if " - " in title else title


def targets(history: list[int], info=None) -> list[Target]:
    """The windows you worked in, most recent first, that can hold a text."""
    info = info or winsys.window_info
    out = []
    for hwnd in history:
        found = info(hwnd)
        if found and found[1].strip() and found[0] not in NOT_DOCUMENTS:
            out.append(Target(hwnd, found[1], found[0] == WORD_CLASS))
    return out


def wlen(text: str) -> int:
    """Length as Word counts it (UTF-16 units: an emoji is 2)."""
    return len(text.encode("utf-16-le")) // 2


def from_wlen(text: str, units: int) -> int:
    """A position counted by Word, as a position in a Python string."""
    count = 0
    for i, ch in enumerate(text):
        if count >= units:
            return i
        count += 2 if ord(ch) > 0xFFFF else 1
    return len(text)


def norm(text: str) -> str:
    return " ".join(text.lower().split())


# ---- Word -----------------------------------------------------------------------------------------

class WordDoc:
    """One Word document, used only in the thread that opened it (Word's objects belong to their thread)."""

    def __init__(self, app, doc):
        self.app = app
        self.doc = doc

    @property
    def name(self) -> str:
        return str(self.doc.Name)

    def _check(self):
        try:
            return self.doc.FullName
        except Exception as exc:
            raise DocumentGone("closed") from exc

    def paragraphs(self) -> list[tuple[int, str]]:
        """(start, text) of each paragraph with plain text (not tables, fields or pictures)."""
        content = self.doc.Content
        text = str(content.Text)
        if wlen(text) == content.End - content.Start and "\x07" not in text:  # fast: one read for the whole text
            out, pos = [], int(content.Start)
            for body in text.split("\r"):
                out.append((pos, body))
                pos += wlen(body) + 1
            return [(s, b) for s, b in out if b.strip()]
        out = []
        for p in self.doc.Paragraphs:
            r = p.Range
            raw = str(r.Text)
            body = raw[:-1] if raw.endswith("\r") else raw
            if body.strip() and "\x07" not in raw and wlen(raw) == r.End - r.Start:
                out.append((int(r.Start), body))
        return out

    def spelled(self, start: int, text: str) -> str:
        """`text` with the typos Word's own Italian dictionary is sure about already fixed (the red underlines):
        instant, offline and much better at spelling than a small AI. Names and words with digits are left alone."""
        try:
            rng = self.doc.Range(start, start + wlen(text))
            if int(rng.LanguageID) not in ITALIAN and int(self.doc.Range(start, start + 1).LanguageID) not in ITALIAN:
                return text  # a document in another language: Word's suggestions would not be Italian
            fixes = []
            for err in rng.SpellingErrors:
                word = str(err.Text)
                a = from_wlen(text, int(err.Start) - start)
                suggestions = err.GetSpellingSuggestions()
                if suggestions.Count:
                    fixes.append((a, a + len(word), word, str(suggestions.Item(1).Name)))
        except Exception:
            log.info("Word's spelling check is not available here")
            return text
        out = text
        for a, b, word, new in sorted(fixes, reverse=True):
            if out[a:b] == word and review.safe_spelling(word, new, at_start=not text[:a].strip(" \"«(")
                                                       or text[:a].rstrip()[-1:] in ".?!"):
                out = out[:a] + new + out[b:]
        return out

    def full_text(self) -> str:
        return re.sub(r"[\x07\x0b]", "\n", str(self.doc.Content.Text)).replace("\r", "\n").strip()

    def notes_text(self) -> str:
        """The text for the study notes: a line of a Word list (bullets, numbers) starts with «- » as if typed by
        hand, so «fasi:» keeps its points (seen on the real PC: Word's bullets are not in the text)."""
        try:
            listed = int(self.doc.ListParagraphs.Count)
        except Exception:
            listed = 0
        if not listed:
            return self.full_text()  # one read for the whole text
        lines = []
        for p in self.doc.Paragraphs:
            body = re.sub(r"[\x07\x0b]", "\n", str(p.Range.Text)).rstrip("\r")
            lines.append(("- " if body.strip() and int(p.Range.ListFormat.ListType) > 0 else "") + body)
        return "\n".join(lines).replace("\r", "\n").strip()

    @contextmanager
    def one_undo(self, label: str = "Correzione di Mingo"):
        """Everything done inside is one step of Ctrl+Z in Word."""
        record = None
        try:
            record = self.app.UndoRecord
            patient(lambda: record.StartCustomRecord(label))
        except Exception:
            record = None  # Word older than 2010
        try:
            yield
        finally:
            if record is not None:
                try:
                    patient(record.EndCustomRecord)
                except Exception:
                    pass

    def unchanged(self, start: int, text: str) -> bool:
        return patient(lambda: str(self.doc.Range(start, start + wlen(text)).Text)) == text

    def apply(self, start: int, before: str, after: str, spans: list[tuple[int, int, str]]) -> None:
        """Turns the text `before` at `start` into `after`, word by word (the formatting stays), and highlights
        each span of `after` with its comment. An edit whose words are no longer there is skipped."""
        skipped = False
        for a, b, new in review.edits(before, after):
            x, y = start + wlen(before[:a]), start + wlen(before[:b])
            if patient(lambda: str(self.doc.Range(x, y).Text)) != before[a:b]:
                skipped = True  # you typed here meanwhile: writing now would land in the wrong place
                continue
            patient(lambda: setattr(self.doc.Range(x, y), "Text", new))
        for a, b, comment in [] if skipped else spans:
            x, y = start + wlen(after[:a]), start + wlen(after[:b])
            patient(lambda: setattr(self.doc.Range(x, y), "HighlightColorIndex", WD_YELLOW))
            try:
                patient(lambda: self.doc.Comments.Add(self.doc.Range(x, y), comment))
            except Exception:
                log.info("could not add a comment")  # protected documents: the highlight is enough

    def replace_all(self, lines: list[tuple[str, str, str | None]]) -> None:
        """The whole document becomes the study notes: titles, points, details; corrections highlighted."""
        texts = [text for _, text, _ in lines]
        content = self.doc.Content
        content.Text = "\r".join(texts)
        content = self.doc.Content
        content.Style = WD_NORMAL
        content.HighlightColorIndex = WD_NO_HIGHLIGHT
        pos = int(content.Start)
        for kind, text, mark in lines:
            r = self.doc.Range(pos, pos + wlen(text))
            r.Style = STYLES[kind]
            if mark:
                r.HighlightColorIndex = WD_YELLOW
                try:
                    self.doc.Comments.Add(r, mark)
                except Exception:
                    log.info("could not add a comment")
            pos += wlen(text) + 1

    # -- for the live correction --

    def where_you_write(self) -> tuple[int, int, str, tuple[int, str] | None] | None:
        """(cursor, paragraph start, paragraph text, previous paragraph) while you write in this document;
        None when you are in another document or selecting text."""
        self._check()
        try:
            if str(self.app.ActiveDocument.FullName) != str(self.doc.FullName):
                return None
            sel = self.app.Selection
            pos = int(sel.Start)
            if int(sel.End) != pos:
                return None
            para = self.doc.Range(pos, pos).Paragraphs.Item(1)
        except DocumentGone:
            raise
        except Exception:
            return None  # Word is busy (a dialog is open): try again in a moment
        current = self._plain(para.Range)
        if current is None:
            return None
        previous = None
        try:
            prev = para.Previous()
            if prev is not None:
                previous = self._plain(prev.Range)
        except Exception:
            pass
        return pos, current[0], current[1], previous

    @staticmethod
    def _plain(r) -> tuple[int, str] | None:
        raw = str(r.Text)
        body = raw[:-1] if raw.endswith("\r") else raw
        if "\x07" in raw or wlen(raw) != r.End - r.Start:
            return None
        return int(r.Start), body


def _find_document(app, target: Target):
    try:
        if target.path:  # only that file: by its path, or by its exact name (a OneDrive file's path is a web address)
            docs = list(app.Documents)
            return (next((d for d in docs if str(d.FullName).lower() == target.path.lower()), None)
                    or next((d for d in docs if str(d.Name).lower() == Path(target.path).name.lower()), None))
        for w in app.Windows:
            try:
                if int(w.Hwnd) == target.hwnd:
                    return w.Document
            except Exception:
                pass
        for w in app.Windows:
            caption = str(w.Caption)
            if caption and target.title.lstrip("*").startswith(caption):
                return w.Document
        for d in app.Documents:
            if str(d.Name) and target.name.startswith(str(d.Name).rsplit(".", 1)[0]):
                return d
    except Exception:
        log.exception("looking for the Word document failed")
    return None


BUSY = (-2147418111, -2147417846)  # RPC_E_CALL_REJECTED, RPC_E_SERVERCALL_RETRYLATER


def patient(call, tries: int = 30, wait: float = 0.3):
    """While you type, Word answers "busy, call me later" to other programs. Each call is retried for up to about
    10 seconds; a refused call changed nothing, so trying again is safe."""
    for attempt in range(tries):
        try:
            return call()
        except Exception as exc:
            if not (exc.args and exc.args[0] in BUSY) or attempt == tries - 1:
                raise
            time.sleep(wait)


def word_app(hwnd: int = 0):
    """The running Word. Word puts itself in the list for the other programs only once it loses focus (seen on the
    real PC: a document just opened, still in front, and «correggimi mentre scrivo» → «Non riesco a collegarmi a
    Word»): then it is reached from its window, as screen readers do. COM must be initialized in this thread."""
    import win32com.client

    try:
        return win32com.client.GetActiveObject("Word.Application")
    except Exception:
        app = _app_from_window(hwnd) if hwnd else None
        if app is None:
            raise
        return app


def _app_from_window(hwnd: int):
    import ctypes
    import uuid

    import pythoncom
    import win32com.client
    import win32gui

    pages: list[int] = []
    try:  # the page of the document is the child window «_WwG»
        win32gui.EnumChildWindows(hwnd, lambda h, _: pages.append(h) if win32gui.GetClassName(h) == "_WwG" else None, None)
    except Exception:
        return None
    iid = ctypes.create_string_buffer(uuid.UUID("00020400-0000-0000-C000-000000000046").bytes_le, 16)  # IDispatch
    for page in pages:
        ptr = ctypes.c_void_p()
        if ctypes.windll.oleacc.AccessibleObjectFromWindow(page, ctypes.c_ulong(0xFFFFFFF0), iid, ctypes.byref(ptr)) or not ptr.value:
            continue  # 0xFFFFFFF0: OBJID_NATIVEOM, Word's own Window object
        try:
            return win32com.client.Dispatch(pythoncom.ObjectFromAddress(ptr.value, pythoncom.IID_IDispatch)).Application
        except Exception:
            log.exception("reaching Word from its window failed")
        finally:  # ObjectFromAddress holds its own reference: ours is let go, or Word could not close
            vtable = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtable[2])(ptr)
    return None


def in_word(target: Target, job):
    """Runs job(WordDoc) on the document of the window `target`, in this thread."""
    import pythoncom

    pythoncom.CoInitialize()
    app = doc = None
    try:
        try:
            app = word_app(target.hwnd)
        except Exception as exc:
            raise DocumentGone("no_word") from exc
        doc = _find_document(app, target)
        if doc is None:
            raise DocumentGone("not_found")
        return job(WordDoc(app, doc))
    finally:
        app = doc = None
        gc.collect()  # Word's objects must be released before leaving COM
        pythoncom.CoUninitialize()


# ---- any other program: Ctrl+A, Ctrl+C ... Ctrl+V ----------------------------------------------------

class OtherProgram:
    def __init__(self, target: Target):
        self.target = target
        self.user32, self.kernel32 = winsys._dlls()
        self.saved = None

    def _copy_all(self) -> str | None:
        if not winsys.focus(self.target.hwnd):
            return None
        seq = self.user32.GetClipboardSequenceNumber()
        winsys.press_ctrl("a")
        winsys.press_ctrl("c")
        for _ in range(60):  # the program needs a moment to copy
            if self.user32.GetClipboardSequenceNumber() != seq:
                break
            time.sleep(0.025)
        if self.user32.GetClipboardSequenceNumber() == seq:
            return None
        text = winsys.read_clipboard(self.user32, self.kernel32)
        return text.replace("\r\n", "\n") if text else text

    def read(self) -> str | None:
        """All the text, then the cursor goes back to the top: nothing stays selected while Mingo works."""
        self.saved = winsys.read_clipboard(self.user32, self.kernel32)
        text = self._copy_all()
        winsys.press_ctrl("home")
        self.restore()
        return text

    def write(self, original: str, new: str) -> bool:
        """Puts `new` in place of everything, only if the text is still `original` (you did not write meanwhile)."""
        self.saved = winsys.read_clipboard(self.user32, self.kernel32)
        try:
            now = self._copy_all()
            if now is None or norm(now) != norm(original):
                winsys.press_ctrl("home")
                return False
            winsys.write_clipboard(self.user32, self.kernel32, new.replace("\n", "\r\n"))
            winsys.press_ctrl("v")
            time.sleep(0.6)  # let the program paste before giving the clipboard back
            return True
        finally:
            self.restore()

    def restore(self) -> None:
        if self.saved is not None:
            winsys.write_clipboard(self.user32, self.kernel32, self.saved)


# ---- the three jobs -----------------------------------------------------------------------------------

def correct_paragraphs(paragraphs: list[str], fix, progress=None) -> list[tuple[int, str, list[dict]]]:
    """(index, corrected text, wrong concepts) for each paragraph the AI changed."""
    todo = [i for i, p in enumerate(paragraphs) if review.worth_checking(p)]
    out = []
    for n, i in enumerate(todo, 1):
        if progress:
            progress(n, len(todo))
        result = fix(paragraphs[i])
        if result:
            out.append((i, result[0], result[1]))
    return out


def correct_word(doc: WordDoc, fix, progress=None) -> dict:
    """Corrects the whole document, so you see it working: first at once everything that needs no AI (Word's
    dictionary, classic mistakes: one Ctrl+Z), then paragraph by paragraph what the AI finds (one Ctrl+Z each).
    A paragraph you change in the meantime is left alone."""
    words, notes, changed, skipped = 0, [], 0, 0
    plan = []
    for start, text in doc.paragraphs():
        quick = review.quick(doc.spelled(start, text))
        if quick != text:
            plan.append((start, text, quick))
    if plan:
        with doc.one_undo():
            for start, before, after in sorted(plan, reverse=True):  # from the bottom: earlier places do not move
                if doc.unchanged(start, before):
                    doc.apply(start, before, after, [])
                    words += writing.changed_words(before, after)
        changed = len(plan)
    undos = 1 if plan else 0  # how many Ctrl+Z take it all back
    todo = [t for _, t in doc.paragraphs() if review.worth_checking(t)]
    for n, before in enumerate(todo, 1):
        if progress:
            progress(n, len(todo), words)
        result = fix(before)
        if not result or result[0] == before:
            continue
        after, concepts = result
        start = next((s for s, t in doc.paragraphs() if t == before), None)  # it may have moved: you are writing
        if start is None:
            skipped += 1
            continue
        with doc.one_undo():
            doc.apply(start, before, after, review.concept_spans(before, after, concepts))
        words += writing.changed_words(before, after)
        notes += concepts
        changed += 1
        undos += 1
    return {"name": doc.name, "paragraphs": changed, "words": words, "concepts": notes, "skipped": skipped,
            "undos": undos}


def correct_text(text: str, fix, progress=None) -> tuple[str, int, list[dict]]:
    """For other programs: (corrected text, changed words, wrong concepts)."""
    paragraphs = text.split("\n")
    words, notes = 0, []
    for i, after, concepts in correct_paragraphs(paragraphs, fix, progress):
        words += writing.changed_words(paragraphs[i], after)
        notes += concepts
        paragraphs[i] = after
    return "\n".join(paragraphs), words, notes


# ---- live correction in Word ------------------------------------------------------------------------

class LiveCorrector:
    """While you write in a Word document: each sentence you finish (and then stop for a moment) is corrected
    in place. The sentence you are writing is never touched; each correction is one Ctrl+Z."""

    TICK = 0.7
    IDLE = 1.5  # seconds without typing before correcting

    def __init__(self, target: Target, fix, on_fix, on_end, open_doc=None, on_ready=None):
        self.target = target
        self.on_ready = on_ready or (lambda corrector: None)  # Word answered: the document is followed
        self.fix = fix  # sentence -> (corrected, concepts) | None
        self.on_fix = on_fix  # (before, after, concepts)
        self.on_end = on_end  # (corrector, reason)
        self.open_doc = open_doc or (lambda job: in_word(target, job))
        self.stop_event = threading.Event()
        self.active = False
        self.name = target.name
        self.fixed = 0

    def start(self) -> None:
        self.active = True
        threading.Thread(target=self._run, name="live-correction", daemon=True).start()

    def stop(self) -> None:
        self.stop_event.set()

    def _run(self) -> None:
        reason = ""
        try:
            self.open_doc(self._loop)
        except (DocumentGone, EngineUnavailable) as exc:
            reason = str(exc) or "closed"
        except Exception:
            log.exception("live correction failed")
            reason = "error"
        self.active = False
        self.on_end(self, reason)

    def _loop(self, doc: WordDoc) -> None:
        self.name = doc.name
        self.on_ready(self)
        log.info("live correction: following %s", self.name)
        checked: set[str] = set()
        last, changed_at, waiting = None, time.time(), 0
        while not self.stop_event.wait(self.TICK):
            state = doc.where_you_write()
            if state is None:
                waiting += 1
                if waiting % 40 == 0:  # about every 30 s: why nothing happens, for mingo.log
                    log.info("live correction: not writing in %s (another document, a selection, or Word busy)", self.name)
                continue
            waiting = 0
            pos, start, body, previous = state
            if (start, body) != last:
                last, changed_at = (start, body), time.time()
                continue
            if time.time() - changed_at < self.IDLE:
                continue
            jobs = ([(previous[0], previous[1], None)] if previous else []) + [(start, body, from_wlen(body, pos - start))]
            try:
                if self._correct_one(doc, jobs, checked):
                    last = None  # the paragraph changed: read it again before the next sentence
            except (DocumentGone, EngineUnavailable):
                raise
            except Exception:  # one sentence went wrong (Word busy too long...): the next one is tried anyway
                log.exception("live correction: a sentence could not be corrected")
                last = None

    def _correct_one(self, doc: WordDoc, jobs, checked: set[str]) -> bool:
        """Corrects the first finished sentence not checked yet; True if the document was changed.
        In two steps: at once what needs no AI (Word's dictionary, classic mistakes), then what the AI finds."""
        for p_start, p_text, cursor in jobs:
            for a, b in review.finished_sentences(p_text, cursor):
                if self.stop_event.is_set():
                    return False
                sentence = p_text[a:b]
                if norm(sentence) in checked or not review.worth_checking(sentence):
                    continue
                checked.add(norm(sentence))
                where = p_start + wlen(p_text[:a])
                quick = review.quick(doc.spelled(where, sentence))
                current = sentence
                if quick != sentence:
                    if not self._apply(doc, where, sentence, quick, []):
                        checked.discard(norm(sentence))  # you changed it meanwhile: later
                        return False
                    current = quick
                    checked.add(norm(quick))
                result = self.fix(current)
                if result and result[0].strip() != current:
                    after, concepts = result[0].strip(), result[1]
                    if self._apply(doc, where, current, after, concepts):
                        checked.add(norm(after))
                elif current == sentence:
                    log.info("live correction: nothing to change in %r", sentence[:60])
                    continue
                return True
        return False

    def _apply(self, doc: WordDoc, where: int, before: str, after: str, concepts: list[dict]) -> bool:
        with doc.one_undo():
            if not doc.unchanged(where, before):
                return False  # you changed it while the AI was thinking
            doc.apply(where, before, after, review.concept_spans(before, after, concepts))
        log.info("live correction: %r -> %r", before[:80], after[:80])
        self.fixed += 1
        self.on_fix(before, after, concepts)
        return True
