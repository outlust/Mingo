"""Text documents open in an editor (Obsidian, VS Code, Notepad++...): which file it is, and the live correction
that works on the file itself.

Some editors (Obsidian, Typora, MarkText) save the file as you type and reload it by themselves when another
program changes it. So Mingo watches the file: when it stops changing for a moment, the finished sentences you
changed are corrected in the file and the editor shows them. Markdown keeps its markup.
Editors that save only with Ctrl+S (VS Code, Notepad++, Notepad) would lose the text not saved yet: they are not
followed live.
"""
import logging
import os
import re
import threading
import time
from pathlib import Path

from mingo.engines.engine import EngineUnavailable
from mingo.tools import docfix

from . import review

log = logging.getLogger(__name__)

TEXT_TYPES = {".md", ".markdown", ".txt"}
# program -> (name, saves by itself and reloads a file changed by another program, extension when the title has none)
EDITORS = {
    "obsidian.exe": ("Obsidian", True, ".md"),
    "code.exe": ("Visual Studio Code", False, None),
    "notepad++.exe": ("Notepad++", False, None),
    "typora.exe": ("Typora", True, ".md"),
    "sublime_text.exe": ("Sublime Text", False, None),
    "zed.exe": ("Zed", False, None),
    "marktext.exe": ("MarkText", True, ".md"),
    "notepad.exe": ("Blocco note", False, None),
}


def file_name_from_title(title: str, program: str) -> str | None:
    """"● Lezione 3.md - Appunti - Visual Studio Code" -> "Lezione 3.md"; Obsidian titles have no extension."""
    title = title.lstrip("*●• ").strip()
    full = re.match(r"^([A-Za-z]:\\.+?\.(?:md|markdown|txt))(?:\s+[-–]\s+|$)", title, re.I)
    if full:
        return full.group(1)
    first = re.split(r"\s+[-–—]\s+", title)[0].strip()
    if not first:
        return None
    ext = EDITORS.get(program, ("", False, None))[2]
    if Path(first).suffix.lower() in TEXT_TYPES:
        return first
    return first + ext if ext else None


def find_open_file(title: str, program: str, by_name) -> Path | None:
    """The file of an editor window: the full path when the title has it, otherwise the file with that name
    changed most recently (the one you are writing in)."""
    name = file_name_from_title(title, program)
    if not name:
        return None
    if re.match(r"^[A-Za-z]:\\", name):
        p = Path(name)
        return p if p.is_file() else None
    found = by_name(name)
    if program == "obsidian.exe":  # an Obsidian note lives in a vault (a folder with .obsidian)
        in_vault = [p for p in found if any((parent / ".obsidian").is_dir() for parent in p.parents)]
        found = in_vault or found
    return found[0] if found else None


def units(text: str, markdown: bool) -> list[tuple[int, str, str]]:
    """(line, prefix, words) to correct: Markdown keeps its markup aside, a text file is corrected line by line."""
    if markdown:
        return docfix.markdown_lines(text)
    return [(i, "", line) for i, line in enumerate(text.split("\n")) if line.strip()]


class FileLiveCorrector:
    """Watches a text file while you write it in an editor that reloads changes, and corrects in the file each
    finished sentence you changed, once the file has stopped changing for a moment."""

    TICK = 1.0
    QUIET = 2.5  # seconds without changes to the file (Obsidian saves about every 2 s while you type)

    def __init__(self, path: Path, fix, on_fix, on_end, on_ready=None):
        self.path = path
        self.name = path.name
        self.fix = fix  # sentence -> (corrected, concepts) | None
        self.on_fix = on_fix
        self.on_end = on_end
        self.on_ready = on_ready or (lambda corrector: None)
        self.markdown = path.suffix.lower() in (".md", ".markdown")
        self.stop_event = threading.Event()
        self.active = False
        self.fixed = 0
        self._checked: dict[str, str] = {}  # sentence -> its correction: a line you extend is not checked again

    def start(self) -> None:
        self.active = True
        threading.Thread(target=self._run, name="live-correction-file", daemon=True).start()

    def stop(self) -> None:
        self.stop_event.set()

    def _read(self) -> tuple[str, float] | None:
        try:
            st = self.path.stat()
            data = self.path.read_bytes()
        except OSError:
            return None
        return data.decode("utf-8-sig", errors="replace").replace("\r\n", "\n"), st.st_mtime

    def _run(self) -> None:
        reason = ""
        try:
            self._loop()
        except EngineUnavailable as exc:
            reason = str(exc)
        except Exception:
            log.exception("live correction of a file failed")
            reason = "error"
        self.active = False
        self.on_end(self, reason)

    def _loop(self) -> None:
        first = self._read()
        if first is None:
            raise FileNotFoundError(self.path)
        seen = {words for _, _, words in units(first[0], self.markdown)}  # what was there before: not touched
        last_mtime, changed_at = first[1], 0.0
        self.on_ready(self)
        log.info("live correction: following the file %s", self.path)
        while not self.stop_event.wait(self.TICK):
            now = self._read()
            if now is None:
                if not self.path.exists():
                    raise _Gone()
                continue
            text, mtime = now
            if mtime != last_mtime:
                last_mtime, changed_at = mtime, time.time()
                continue
            if not changed_at or time.time() - changed_at < self.QUIET:
                continue
            changed_at = 0.0
            for i, prefix, words in units(text, self.markdown):
                if words in seen or self.stop_event.is_set():
                    continue
                corrected = self._correct_line(words)
                seen.add(words)
                if corrected and corrected != words and self._write_line(i, prefix + words, prefix + corrected, mtime):
                    seen.add(corrected)
                    self.fixed += 1
                    self.on_fix(words, corrected, [])
                    break  # the file changed: read it again before the next line

    def _correct_line(self, words: str) -> str | None:
        """Each finished sentence of the line, corrected on its own; the end of a line you are still writing (no
        full stop yet) stays as it is."""
        masked, kept = docfix._mask(words) if self.markdown else (words, [])
        out, last = [], 0
        for a, b in review.finished_sentences(masked, len(masked)):
            out.append(masked[last:a])
            sentence = masked[a:b]
            if sentence not in self._checked:
                quick = review.quick(sentence)  # what needs no AI, then the AI on the cleaner sentence
                result = self.fix(quick)
                self._checked[sentence] = result[0].strip() if result else quick
                self._checked[self._checked[sentence]] = self._checked[sentence]
            out.append(self._checked[sentence])
            last = b
        out.append(masked[last:])
        new = "".join(out)
        return docfix._unmask(new, kept) if self.markdown else new

    def _write_line(self, i: int, before: str, after: str, mtime: float) -> bool:
        """Writes the corrected line only if the file is still the one read (you did not write meanwhile)."""
        try:
            if self.path.stat().st_mtime != mtime:
                return False
            raw = self.path.read_bytes()
        except OSError:
            return False
        bom = raw.startswith(b"\xef\xbb\xbf")
        text = raw.decode("utf-8-sig", errors="replace")
        newline = "\r\n" if "\r\n" in text else "\n"
        lines = text.replace("\r\n", "\n").split("\n")
        if i >= len(lines) or lines[i] != before:
            return False
        lines[i] = after
        tmp = self.path.with_name(self.path.name + ".mingo-tmp")
        tmp.write_bytes((b"\xef\xbb\xbf" if bom else b"") + newline.join(lines).encode("utf-8"))
        os.replace(tmp, self.path)  # in one go: the editor never sees half a file
        log.info("live correction: %r -> %r", before[:80], after[:80])
        return True


class _Gone(EngineUnavailable):
    def __init__(self):
        super().__init__("closed")
