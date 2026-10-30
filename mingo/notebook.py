"""Mingo's notebook: notes written in Mingo's own editor (TipTap, mingo/ui/notebook.html), kept as Markdown files
in the "Quaderno" folder of Mingo's memory, so Obsidian or the Notepad open them too.

In its own editor Mingo knows exactly what you write, so the live correction needs no tricks: every finished
sentence is corrected where it is (the sure corrections, unless you turned the AI on), Ctrl+Z undoes it.
"""
import os
import re
import time
from pathlib import Path

from mingo.tools import review

FOLDER = "Quaderno"
MAX_NOTE = 2_000_000  # characters: a book fits, a mistake (a pasted video) does not


def safe_name(name: str) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name).strip(" .")
    return (name[:80] or "Senza titolo")


class Notebook:
    def __init__(self, root: Path):
        self.folder = root / FOLDER
        self.folder.mkdir(parents=True, exist_ok=True)

    def path(self, name: str) -> Path:
        return self.folder / (safe_name(name) + ".md")

    def notes(self) -> list[dict]:
        """The notes, the one you touched last first."""
        files = sorted(self.folder.glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True)
        return [{"name": p.stem, "changed": p.stat().st_mtime} for p in files]

    def read(self, name: str) -> str:
        p = self.path(name)
        return p.read_text(encoding="utf-8-sig") if p.is_file() else ""

    def save(self, name: str, markdown: str) -> dict:
        if len(markdown) > MAX_NOTE:
            raise ValueError("La nota è troppo lunga.")
        p = self.path(name)
        tmp = p.with_name(p.name + ".mingo-tmp")
        tmp.write_text(markdown, encoding="utf-8")
        os.replace(tmp, p)  # in one go: Obsidian never sees half a note
        return {"name": p.stem, "changed": p.stat().st_mtime}

    def new_name(self, base: str = "Appunti") -> str:
        stamp = time.strftime("%d-%m-%Y")
        name, n = f"{base} {stamp}", 2
        while self.path(name).exists():
            name, n = f"{base} {stamp} ({n})", n + 1
        return name

    def rename(self, old: str, new: str) -> str:
        src, dst = self.path(old), self.path(new)
        if dst.exists() and dst != src:
            raise ValueError("Esiste già una nota con questo nome.")
        if src.exists():
            os.replace(src, dst)
        return dst.stem


def live_edits(text: str, cursor: int | None, correct) -> list[dict]:
    """The corrections of the finished sentences of a paragraph (the one you are still writing stays as it is):
    [{"start", "end", "text", "old"}], the last first, so they can be applied one after the other."""
    out = []
    for a, b in review.finished_sentences(text, cursor):
        sentence = text[a:b]
        result = correct(sentence)
        if not result:
            continue
        new = result[0].strip()
        lead = len(sentence) - len(sentence.lstrip())
        body = sentence.strip()
        for start, end, repl in review.edits(body, new):
            out.append({"start": a + lead + start, "end": a + lead + end, "text": repl,
                        "old": body[start:end]})
    return sorted(out, key=lambda e: e["start"], reverse=True)
