"""Impara come l'utente organizza già i propri file (cartelle esistenti e stile dei nomi).

Guarda in sola lettura le cartelle di Documenti, Desktop e Immagini, un piano alla volta: le cartelle principali e,
dentro ciascuna, solo i nomi di quello che c'è (il primo strato). Le cartelle più in basso le legge solo quando un
file deve andare lì (`children`), così non gira tutto il disco. Capisce:
- quali cartelle l'utente usa già (es. 'Fatture', 'Università', 'Casa' con dentro 'Bollette'), anche vuote
- che tipo di file ci mette dentro (estensioni e parole ricorrenti)
- come nomina i file (spazi vs trattini bassi '_')
Dove va un file lo decide organize.py.
"""
from collections import Counter
from dataclasses import dataclass, field
import os
from pathlib import Path
import re

from mingo.core.config import user_folders
from mingo.core.memory import normalize

SKIP_NAMES = {"mingo", ".git", "node_modules", "__pycache__", ".venv", "venv", "appdata",
              # made by Windows and Office, not by the person: screenshots and photos have their own rule (organize.py)
              "screenshots", "screenshot", "camera roll", "rullino", "saved pictures", "immagini salvate",
              "custom office templates", "modelli di office personalizzati",
              # a place to throw things for a while, not to keep them («temp › Mingo-main» took a note about Mingo)
              "temp", "tmp", "backup"}
UNNAMED = ("nuova cartella", "new folder")  # Windows named it, the person never did
# what a program keeps in its folder (code, settings, shortcuts): such a folder is never a place for documents
PROGRAM_EXT = {".js", ".json", ".py", ".ps1", ".vbs", ".bat", ".cmd", ".dll", ".exe", ".ini", ".lnk", ".url", ".cfg",
               ".log", ".dat", ".db", ".xml", ".yml", ".yaml", ".toml", ".html", ".css"}
NOT_THEIRS = {"desktop.ini", "thumbs.db"}  # Windows puts them in any folder


def _tokenize(text: str) -> list[str]:
    """«Fisica1_cinematica» is «fisica», «1», «cinematica»; a class like «4B» stays one word."""
    return [t for t in re.findall(r"(?<![a-z])\d+[a-z](?![a-z])|[a-z]+|\d+", normalize(text))
            if (len(t) >= 3 or t[0].isdigit() and t[-1].isalpha()) and t not in {"pdf", "doc", "docx", "jpg", "png", "txt"}]


def stem(token: str) -> str:
    """«bollette» and «bolletta», «gite» and «gita»: in Italian the last vowel changes, the word does not."""
    return token[:-1] if len(token) >= 4 and token[-1] in "aeio" else token


def words(text: str) -> set[str]:
    """The words of a name that can say what it is about: singular and plural alike, no numbers alone (years,
    «1 anno», «esercitazione 3»)."""
    return {stem(t) for t in _tokenize(text) if not t.isdigit()}


@dataclass
class FolderSignature:
    path: Path
    name: str
    name_tokens: set[str] = field(default_factory=set)  # words(name)
    file_tokens: Counter = field(default_factory=Counter)  # each word of the files' names: in how many files
    extensions: Counter = field(default_factory=Counter)
    file_count: int = 0
    subfolders: list[str] = field(default_factory=list)  # the folders inside, by name (only this layer)
    examples: list[str] = field(default_factory=list)  # a few files inside, for the AI
    spaced: int = 0  # files named «bolletta enel marzo»
    underscored: int = 0  # files named «bolletta_enel_marzo»

    @property
    def inside(self) -> set[str]:
        """The words of the folders inside: «Casa» holds «Bollette»."""
        return set().union(*(words(n) for n in self.subfolders))


def signature(path: Path) -> FolderSignature | None:
    """What is in one folder, only its own layer: None for a program's folder."""
    sig = FolderSignature(path=path, name=path.name, name_tokens=words(path.name))
    program = 0
    try:
        for entry in os.scandir(path):
            name = entry.name
            if name.startswith((".", "~$")) or name.lower() in NOT_THEIRS:
                if name in (".git",):
                    return None
                continue
            if entry.is_dir(follow_symlinks=False):
                if name == "node_modules":
                    return None
                if name.lower() not in SKIP_NAMES and not name.lower().startswith(UNNAMED):
                    sig.subfolders.append(name)
                continue
            if not entry.is_file(follow_symlinks=False) or sig.file_count >= 50:
                continue
            sig.file_count += 1
            ext = Path(name).suffix.lower()
            sig.extensions[ext] += 1
            program += ext in PROGRAM_EXT
            if len(sig.examples) < 4:
                sig.examples.append(name)
            stem_ = Path(name).stem
            sig.spaced += " " in stem_
            sig.underscored += " " not in stem_ and "_" in stem_
            for word in words(Path(name).stem):
                sig.file_tokens[word] += 1
    except OSError:
        return None
    if sig.file_count and program * 2 >= sig.file_count:
        return None
    sig.subfolders.sort(key=str.lower)
    return sig


@dataclass
class UserOrderProfile:
    folders: list[FolderSignature] = field(default_factory=list)  # the first layer: the person's main folders
    prefers_spaces: bool = True
    _below: dict = field(default_factory=dict, repr=False)

    def children(self, sig: FolderSignature) -> list[FolderSignature]:
        """The folders inside one of the person's folders: read only when a file goes down there, then remembered."""
        if sig.path not in self._below:
            self._below[sig.path] = [s for name in sig.subfolders if (s := signature(sig.path / name))]
        return self._below[sig.path]

    def below(self, depth: int = 3, limit: int = 400) -> list[tuple[FolderSignature, ...]]:
        """Every folder under the main ones, down to `depth` layers, as the path from its main folder: by name only,
        to find «Lavoro › Clienti › Bianchi Spa» for «offerta Bianchi». At most `limit` folders: names cost little to
        read (one look per folder), but not the whole disk."""
        chains, layer = [], [(s,) for s in self.folders]
        for _ in range(depth):
            layer = [c + (s,) for c in layer for s in self.children(c[-1])][:limit - len(chains)]
            chains += layer
        return chains

    def format_name(self, proposed_name: str) -> str:
        """Adatta il nome proposto (es. 'Fattura_Enel_2024-03-15.pdf') allo stile dell'utente."""
        if not proposed_name or not self.prefers_spaces:
            return proposed_name
        p = Path(proposed_name)
        clean_stem = re.sub(r"_+", " ", p.stem).strip()
        return f"{clean_stem}{p.suffix}"


def learn_user_order(roots: list[Path] | None = None, max_folders: int = 80) -> UserOrderProfile:
    """Osserva le cartelle principali dell'utente (anche vuote: una cartella appena fatta è un posto dove vuole le
    cose) e il primo strato dentro ciascuna, per ricavarne struttura e stile dei nomi."""
    if roots is None:
        uf = user_folders()
        roots = [uf[k] for k in ("Documenti", "Desktop", "Immagini") if k in uf and uf[k].exists()]

    signatures: list[FolderSignature] = []
    space_files = 0
    underscore_files = 0

    for root in roots:
        try:
            entries = sorted(os.scandir(root), key=lambda e: e.name.lower())
        except OSError:
            continue
        for entry in entries:
            if len(signatures) >= max_folders:
                break
            name = entry.name.lower()
            if not entry.is_dir(follow_symlinks=False) or name.startswith(".") or name in SKIP_NAMES or name.startswith(UNNAMED):
                continue
            sig = signature(Path(entry.path))
            if sig is None or not sig.name_tokens:
                continue
            signatures.append(sig)
            space_files += sig.spaced
            underscore_files += sig.underscored

    return UserOrderProfile(folders=signatures, prefers_spaces=space_files >= underscore_files)
