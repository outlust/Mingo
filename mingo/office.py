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

from mingo import winsys
from mingo.engine import EngineUnavailable
from mingo.tools import clickfix, review, writing

log = logging.getLogger(__name__)

WORD_CLASS = "OpusApp"
NOT_DOCUMENTS = {"CabinetWClass", "ExploreWClass", "#32770", "TaskManagerWindow", "Windows.UI.Core.CoreWindow"}
WD_YELLOW, WD_NO_HIGHLIGHT = 7, 0
STYLES = {"h": -2, "p": -49, "d": -50}  # Heading 1, List Bullet, List Bullet 2 (the same in every language)
WD_NORMAL = -1
ITALIAN = (1040, 2064)  # wdItalian, wdSwissItalian


class DocumentGone(Exception):
    """The document was closed, or Word cannot be reached."""


@dataclass
class Target:
    hwnd: int
    title: str
    word: bool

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

    @contextmanager
    def one_undo(self, label: str = "Correzione di Mingo"):
        """Everything done inside is one step of Ctrl+Z in Word."""
        record = None
        try:
            record = self.app.UndoRecord
            record.StartCustomRecord(label)
        except Exception:
            record = None  # Word older than 2010
        try:
            yield
        finally:
            if record is not None:
                try:
                    record.EndCustomRecord()
                except Exception:
                    pass

    def unchanged(self, start: int, text: str) -> bool:
        return str(self.doc.Range(start, start + wlen(text)).Text) == text

    def apply(self, start: int, before: str, after: str, spans: list[tuple[int, int, str]]) -> None:
        """Turns the text `before` at `start` into `after`, word by word (the formatting stays), and highlights
        each span of `after` with its comment."""
        for a, b, new in review.edits(before, after):
            self.doc.Range(start + wlen(before[:a]), start + wlen(before[:b])).Text = new
        for a, b, comment in spans:
            r = self.doc.Range(start + wlen(after[:a]), start + wlen(after[:b]))
            r.HighlightColorIndex = WD_YELLOW
            try:
                self.doc.Comments.Add(r, comment)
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


class _BusyWord:
    """When you are typing, Word answers "busy, call me later" to other programs: without this, any change Mingo
    makes at that moment fails. With it, Windows retries for up to 10 seconds."""

    _public_methods_ = ["HandleInComingCall", "RetryRejectedCall", "MessagePending"]

    def __init__(self):
        import pythoncom

        self._com_interfaces_ = [pythoncom.IID_IMessageFilter]

    def HandleInComingCall(self, call_type, caller, tick_count, info):  # noqa: N802 (COM names)
        return 0  # SERVERCALL_ISHANDLED

    def RetryRejectedCall(self, callee, tick_count, reject_type):  # noqa: N802
        return 150 if reject_type == 2 and tick_count < 10000 else -1  # SERVERCALL_RETRYLATER: try again in 150 ms

    def MessagePending(self, callee, tick_count, pending_type):  # noqa: N802
        return 2  # PENDINGMSG_WAITDEFPROCESS


def _patient_with_word() -> None:
    try:
        import pythoncom
        from win32com.server.util import wrap

        pythoncom.CoRegisterMessageFilter(wrap(_BusyWord(), pythoncom.IID_IMessageFilter))
    except Exception:
        log.warning("cannot ask Windows to retry when Word is busy", exc_info=True)


def in_word(target: Target, job):
    """Runs job(WordDoc) on the document of the window `target`, in this thread."""
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    _patient_with_word()
    app = doc = None
    try:
        try:
            app = win32com.client.GetActiveObject("Word.Application")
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
        self.user32, self.kernel32 = clickfix._dlls()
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
        text = clickfix.read_clipboard(self.user32, self.kernel32)
        return text.replace("\r\n", "\n") if text else text

    def read(self) -> str | None:
        """All the text, then the cursor goes back to the top: nothing stays selected while Mingo works."""
        self.saved = clickfix.read_clipboard(self.user32, self.kernel32)
        text = self._copy_all()
        winsys.press_ctrl("home")
        self.restore()
        return text

    def write(self, original: str, new: str) -> bool:
        """Puts `new` in place of everything, only if the text is still `original` (you did not write meanwhile)."""
        self.saved = clickfix.read_clipboard(self.user32, self.kernel32)
        try:
            now = self._copy_all()
            if now is None or norm(now) != norm(original):
                winsys.press_ctrl("home")
                return False
            clickfix.write_clipboard(self.user32, self.kernel32, new.replace("\n", "\r\n"))
            winsys.press_ctrl("v")
            time.sleep(0.6)  # let the program paste before giving the clipboard back
            return True
        finally:
            self.restore()

    def restore(self) -> None:
        if self.saved is not None:
            clickfix.write_clipboard(self.user32, self.kernel32, self.saved)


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
    """Corrects the whole document. The AI works first, then everything is changed at once (one Ctrl+Z);
    a paragraph you changed in the meantime is left alone."""
    paras = doc.paragraphs()
    spelled = [doc.spelled(s, t) for s, t in paras]  # Word's dictionary first, then the AI on the cleaner text
    found = {i: (after, concepts) for i, after, concepts in correct_paragraphs(spelled, fix, progress)}
    results = [(i, *found.get(i, (spelled[i], []))) for i in range(len(paras)) if i in found or spelled[i] != paras[i][1]]
    fresh = doc.paragraphs()  # you may have written something while the AI was working
    used, plan = set(), []
    for i, after, concepts in results:
        before = paras[i][1]
        match = next((k for k, (s, t) in enumerate(fresh) if t == before and k not in used), None)
        if match is None:
            continue
        used.add(match)
        plan.append((fresh[match][0], before, after, concepts))
    words, notes = 0, []
    with doc.one_undo():
        for start, before, after, concepts in sorted(plan, reverse=True):  # from the bottom: earlier places do not move
            doc.apply(start, before, after, review.concept_spans(before, after, concepts))
            words += writing.changed_words(before, after)
            notes += concepts
    return {"name": doc.name, "paragraphs": len(plan), "words": words, "concepts": notes,
            "skipped": len(results) - len(plan)}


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
        """Corrects the first finished sentence not checked yet; True if the document was changed."""
        for p_start, p_text, cursor in jobs:
            for a, b in review.finished_sentences(p_text, cursor):
                if self.stop_event.is_set():
                    return False
                sentence = p_text[a:b]
                if norm(sentence) in checked or not review.worth_checking(sentence):
                    continue
                checked.add(norm(sentence))
                where = p_start + wlen(p_text[:a])
                spelled = doc.spelled(where, sentence)
                result = self.fix(spelled) or ((spelled, []) if spelled != sentence else None)
                if not result:
                    log.info("live correction: nothing to change in %r", sentence[:60])
                    continue
                after, concepts = result
                with doc.one_undo():
                    if not doc.unchanged(where, sentence):
                        checked.discard(norm(sentence))  # you changed it while the AI was thinking: later
                        return False
                    doc.apply(where, sentence, after, review.concept_spans(sentence, after, concepts))
                log.info("live correction: %r -> %r", sentence[:80], after[:80])
                checked.add(norm(after))
                self.fixed += 1
                self.on_fix(sentence, after, concepts)
                return True
        return False
