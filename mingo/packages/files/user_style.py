"""Impara come l'utente organizza già i propri file (cartelle esistenti e stile dei nomi).

Scansiona in sola lettura le sottocartelle di Documenti, Desktop e Immagini per capire:
- quali cartelle l'utente usa già (es. 'Fatture', 'Università', 'Progetti', 'Casa')
- che tipo di file ci mette dentro (estensioni e parole ricorrenti)
- come nomina i file (spazi vs trattini bassi '_')
"""
from collections import Counter
from dataclasses import dataclass, field
import os
from pathlib import Path
import re

from mingo.core.config import user_folders
from mingo.core.memory import normalize

SKIP_NAMES = {"mingo", ".git", "node_modules", "__pycache__", ".venv", "venv", "appdata"}


def _tokenize(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]{3,}", normalize(text)) if t not in {"pdf", "doc", "docx", "jpg", "png", "txt"}]


@dataclass
class FolderSignature:
    path: Path
    name: str
    name_tokens: set[str] = field(default_factory=set)
    file_tokens: Counter = field(default_factory=Counter)
    extensions: Counter = field(default_factory=Counter)
    file_count: int = 0


@dataclass
class UserOrderProfile:
    folders: list[FolderSignature] = field(default_factory=list)
    prefers_spaces: bool = True

    def match_folder(self, filename: str, content: str = "", ext: str = "") -> Path | None:
        """Restituisce la cartella dell'utente più affine al file, oppure None."""
        if not self.folders:
            return None
        name_toks = set(_tokenize(Path(filename).stem))
        content_toks = set(_tokenize(content[:1000])) if content else set()
        ext_low = ext.lower()

        best_path: Path | None = None
        best_score = 0

        for sig in self.folders:
            score = 0
            # Match diretto sul nome della cartella (peso alto)
            for t in sig.name_tokens:
                if t in name_toks:
                    score += 5
                elif t in content_toks:
                    score += 3
            # Match sulle parole ricorrenti nei file già presenti nella cartella
            for t in name_toks:
                if sig.file_tokens.get(t, 0) >= 2:
                    score += 2
            # Bonus leggero se l'estensione è comune in quella cartella (solo se c'è già match semantico)
            if score > 0 and ext_low and sig.extensions.get(ext_low, 0) >= 2:
                score += 1

            if score > best_score:
                best_score = score
                best_path = sig.path

        return best_path if best_score >= 5 else None

    def format_name(self, proposed_name: str) -> str:
        """Adatta il nome proposto (es. 'Fattura_Enel_2024-03-15.pdf') allo stile dell'utente."""
        if not proposed_name or not self.prefers_spaces:
            return proposed_name
        p = Path(proposed_name)
        clean_stem = re.sub(r"_+", " ", p.stem).strip()
        return f"{clean_stem}{p.suffix}"


def learn_user_order(roots: list[Path] | None = None, max_folders: int = 80) -> UserOrderProfile:
    """Osserva le cartelle già ordinate dell'utente per ricavarne struttura e stile dei nomi."""
    if roots is None:
        uf = user_folders()
        roots = [uf[k] for k in ("Documenti", "Desktop", "Immagini") if k in uf and uf[k].exists()]

    signatures: list[FolderSignature] = []
    space_files = 0
    underscore_files = 0

    for root in roots:
        if not root.exists():
            continue
        try:
            entries = sorted(os.scandir(root), key=lambda e: e.name.lower())
        except OSError:
            continue

        for entry in entries:
            if len(signatures) >= max_folders:
                break
            if not entry.is_dir(follow_symlinks=False):
                continue
            if entry.name.startswith(".") or entry.name.lower() in SKIP_NAMES:
                continue

            sub_path = Path(entry.path)
            sig = FolderSignature(path=sub_path, name=entry.name, name_tokens=set(_tokenize(entry.name)))

            try:
                for f_entry in os.scandir(sub_path):
                    if not f_entry.is_file(follow_symlinks=False) or f_entry.name.startswith((".", "~$")):
                        continue
                    sig.file_count += 1
                    fp = Path(f_entry.name)
                    sig.extensions[fp.suffix.lower()] += 1
                    for tok in _tokenize(fp.stem):
                        sig.file_tokens[tok] += 1
                    if " " in fp.stem:
                        space_files += 1
                    elif "_" in fp.stem:
                        underscore_files += 1
                    if sig.file_count >= 50:
                        break
            except OSError:
                continue

            if sig.name_tokens and sig.file_count > 0:
                signatures.append(sig)

    prefers_spaces = space_files >= underscore_files
    return UserOrderProfile(folders=signatures, prefers_spaces=prefers_spaces)
