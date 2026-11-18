import hashlib
import heapq
import logging
import os
import sqlite3
import threading
import time
from collections import defaultdict
from pathlib import Path

from mingo.core.actions import ActionLog
from mingo.core.config import IS_WINDOWS, data_dir, home_dir, user_folders
from mingo.core.memory import normalize
from mingo.tools import finder

log = logging.getLogger(__name__)

CATEGORIES = {
    "Documenti": {".pdf", ".doc", ".docx", ".odt", ".txt", ".rtf", ".md", ".epub"},
    "Fogli di calcolo": {".xls", ".xlsx", ".xlsm", ".csv", ".ods"},
    "Presentazioni": {".ppt", ".pptx", ".odp", ".key"},
    "Immagini": {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".heic", ".svg", ".tif", ".tiff"},
    "Video": {".mp4", ".mov", ".avi", ".mkv", ".wmv", ".webm", ".m4v"},
    "Musica": {".mp3", ".wav", ".flac", ".m4a", ".ogg", ".aac", ".wma"},
    "Archivi compressi": {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2"},
    "Programmi di installazione": {".exe", ".msi", ".msix", ".appx"},
    "Immagini disco": {".iso", ".img", ".vhd"},
}

IN_PROGRESS_EXT = {".crdownload", ".part", ".partial", ".tmp", ".download", ".opdownload"}
SKIP_DIRS = {
    "node_modules", ".git", "__pycache__", "$recycle.bin", "appdata", "windows",
    "program files", "program files (x86)", "programdata", ".cache", ".venv", "venv",
}
SYSTEM_ROOTS = ["C:\\Windows", "C:\\Program Files", "C:\\Program Files (x86)", "C:\\ProgramData"]
# FILE_ATTRIBUTE_OFFLINE | RECALL_ON_OPEN | RECALL_ON_DATA_ACCESS
CLOUD_ATTRIBUTES = 0x1000 | 0x40000 | 0x400000
FULL_HASH_LIMIT = 256 * 1024 * 1024
MAX_INDEXED_FILES = 400_000
INDEX_MAX_AGE = 6 * 3600

KIND_WORDS = {
    "pdf": {".pdf"}, "word": {".doc", ".docx", ".odt"}, "excel": {".xls", ".xlsx", ".csv", ".ods"},
    "foto": CATEGORIES["Immagini"], "immagine": CATEGORIES["Immagini"], "immagini": CATEGORIES["Immagini"],
    "video": CATEGORIES["Video"], "canzone": CATEGORIES["Musica"], "musica": CATEGORIES["Musica"],
    "presentazione": CATEGORIES["Presentazioni"], "powerpoint": CATEGORIES["Presentazioni"],
    "zip": CATEGORIES["Archivi compressi"], "foglio": CATEGORIES["Fogli di calcolo"],
    "fogli": CATEGORIES["Fogli di calcolo"], "audio": CATEGORIES["Musica"], "slide": CATEGORIES["Presentazioni"],
    # "trova il docx del preventivo": every known extension is also a word
    **{ext[1:]: {ext} for exts in CATEGORIES.values() for ext in exts},
}


def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def allowed_roots(extra: list[str] | None = None) -> list[Path]:
    roots = [p for p in user_folders().values() if p.exists()]
    for name in ("OneDrive", "Google Drive", "Dropbox"):
        p = home_dir() / name
        if p.exists():
            roots.append(p)
    roots += [Path(p) for p in (extra or []) if Path(p).exists()]
    return roots


def is_allowed(path: Path, roots: list[Path]) -> bool:
    try:
        resolved = path.resolve()
    except OSError:
        return False
    for system in SYSTEM_ROOTS:
        if IS_WINDOWS and str(resolved).lower().startswith(system.lower()):
            return False
    return any(resolved == r.resolve() or r.resolve() in resolved.parents for r in roots)


def _walk(root: Path, max_depth: int = 8):
    stack = [(root, 0)]
    while stack:
        folder, depth = stack.pop()
        try:
            with os.scandir(folder) as it:
                for entry in it:
                    name = entry.name
                    if name.startswith((".", "~$")):
                        continue
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            if depth < max_depth and name.lower() not in SKIP_DIRS:
                                stack.append((Path(entry.path), depth + 1))
                        elif entry.is_file(follow_symlinks=False):
                            yield entry
                    except OSError:
                        continue
        except OSError:
            continue


class FileIndex:
    """Index of file names in the user's own folders only (not the whole disk): small and fast."""

    def __init__(self, roots_provider, db_path: Path | None = None):
        self.roots_provider = roots_provider
        self.db = sqlite3.connect(db_path or data_dir() / "index.db", check_same_thread=False)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS files (path TEXT PRIMARY KEY, name TEXT, ext TEXT, size INTEGER, mtime REAL)"
        )
        self.db.execute("CREATE INDEX IF NOT EXISTS idx_name ON files(name)")
        self.db.commit()
        self.db.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value REAL)")
        self.db.commit()
        self._lock = threading.Lock()
        self._build_lock = threading.Lock()
        row = self.db.execute("SELECT value FROM meta WHERE key = 'last_build'").fetchone()
        self.last_build = row[0] if row else 0.0
        self.building = False
        self._vocab = finder.Vocabulary(set())
        self._vocab_of = -1.0  # last_build the vocabulary was made from

    def build(self) -> int:
        """Rebuilds the index in batches into a side table, then swaps it in: low memory, search keeps working."""
        if not self._build_lock.acquire(blocking=False):
            return 0
        self.building = True
        started = time.time()
        count = 0
        try:
            with self._lock:
                self.db.execute("DROP TABLE IF EXISTS files_new")
                self.db.execute("CREATE TABLE files_new (path TEXT PRIMARY KEY, name TEXT, ext TEXT, size INTEGER, mtime REAL)")
            batch = []
            for root in self.roots_provider():
                for entry in _walk(root):
                    try:
                        st = entry.stat()
                    except OSError:
                        continue
                    p = Path(entry.path)
                    batch.append((str(p), normalize(p.stem), p.suffix.lower(), st.st_size, st.st_mtime))
                    if len(batch) >= 5000:
                        count += self._insert(batch)
                        batch = []
                    if count >= MAX_INDEXED_FILES:
                        break
                if count >= MAX_INDEXED_FILES:
                    log.warning("file index capped at %d files", MAX_INDEXED_FILES)
                    break
            count += self._insert(batch)
            with self._lock:
                self.db.execute("DROP TABLE files")
                self.db.execute("ALTER TABLE files_new RENAME TO files")
                self.db.execute("CREATE INDEX IF NOT EXISTS idx_name ON files(name)")
                self.last_build = time.time()
                self.db.execute("INSERT OR REPLACE INTO meta VALUES ('last_build', ?)", (self.last_build,))
                self.db.commit()
            log.info("file index: %d files in %.1fs", count, time.time() - started)
            self.vocabulary()  # ready before the first search
            return count
        finally:
            self.building = False
            self._build_lock.release()

    def _insert(self, rows: list[tuple]) -> int:
        if not rows:
            return 0
        with self._lock:
            self.db.executemany("INSERT OR REPLACE INTO files_new VALUES (?, ?, ?, ?, ?)", rows)
            self.db.commit()
        return len(rows)

    def apply_moves(self, moves: list[tuple[str, str]], keep_under: list[Path]) -> None:
        """Keeps the index right after Mingo moves files, without rescanning the disk."""
        roots = [r.resolve() for r in keep_under]
        with self._lock:
            for old, new in moves:
                p = Path(new)
                visible = any(r == p.parent.resolve() or r in p.parent.resolve().parents for r in roots)
                if visible:
                    self.db.execute(
                        "UPDATE OR REPLACE files SET path = ?, name = ?, ext = ? WHERE path = ?",
                        (str(p), normalize(p.stem), p.suffix.lower(), old),
                    )
                    self._vocab_of = -1.0  # a renamed file may bring new words
                else:
                    self.db.execute("DELETE FROM files WHERE path = ?", (old,))
            self.db.commit()

    def is_stale(self, max_age: float = INDEX_MAX_AGE) -> bool:
        return time.time() - self.last_build > max_age

    def build_async(self) -> None:
        if not self.building:
            threading.Thread(target=self.build, name="file-index", daemon=True).start()

    def vocabulary(self) -> "finder.Vocabulary":
        """Every word that appears in a file name: used to forgive typos ("boletta" -> "bolletta")."""
        if self._vocab_of != self.last_build:
            stamp = self.last_build
            with self._lock:
                names = self.db.execute("SELECT name FROM files").fetchall()
            words: set[str] = set()
            for (name,) in names:
                words.update(finder.tokens(name))
            self._vocab, self._vocab_of = finder.Vocabulary(words), stamp
        return self._vocab

    def search(self, query: str, priority: list[Path] | None = None, limit: int = 15) -> list[dict]:
        """Loose search: plurals, typos, everyday words and folder names all count (see finder.py)."""
        q = finder.parse(query, KIND_WORDS)
        if q.empty:
            return []
        if self.is_stale():
            self.build_async()
        finder.add_typos(q, self.vocabulary())
        rows = self._candidates(q)
        if not rows and q.words:
            rows = self._fallback_walk(priority or [])
        roots = sorted((str(r) for r in self.roots_provider()), key=len, reverse=True)

        def folder_tokens(path: str) -> list[str]:
            for root in roots:
                if path.startswith(root + os.sep):
                    return [t for part in path[len(root) + 1:].split(os.sep)[:-1] for t in finder.tokens(part)]
            return []

        prio = [str(p.resolve()) + os.sep for p in (priority or []) if p.exists()]
        folders = user_folders()
        place_roots = [str(folders[label]) + os.sep for label in q.places if label in folders]
        ranked = finder.rank(q, rows, folder_tokens, prio, place_roots)
        return [
            {"path": r[0], "name": Path(r[0]).name, "folder": str(Path(r[0]).parent),
             "size": human_size(r[1]), "modified": time.strftime("%d/%m/%Y", time.localtime(r[2]))}
            for r in ranked[:limit]
        ]

    def by_name(self, name: str) -> list[Path]:
        """Files with exactly this name, the most recently changed first (the one you are working on)."""
        p = Path(name)
        with self._lock:
            rows = self.db.execute("SELECT path FROM files WHERE name = ? AND ext = ? ORDER BY mtime DESC LIMIT 20",
                                   (normalize(p.stem), p.suffix.lower())).fetchall()
        return [Path(r[0]) for r in rows if Path(r[0]).name.lower() == p.name.lower() and Path(r[0]).exists()]

    def _candidates(self, q: "finder.Query") -> list[tuple]:
        """Files whose name or folders contain any of the words (or their variants): ranking comes after."""
        name_terms = sorted(set().union(*(c.name_terms() for c in q.words))) if q.words else []
        folder_terms = sorted(set().union(*(c.folder_terms() for c in q.words))) if q.words else []
        where, params = [], []
        if name_terms or folder_terms:
            where.append("(" + " OR ".join(["instr(name, ?) > 0"] * len(name_terms) + ["path LIKE ?"] * len(folder_terms)) + ")")
            params += name_terms + [f"%{t}%" for t in folder_terms]
        if q.exts:
            where.append(f"ext IN ({','.join('?' * len(q.exts))})")
            params += sorted(q.exts)
        if q.recent_days:
            where.append("mtime > ?")
            params.append(time.time() - q.recent_days * 86400)
        sql = "SELECT path, size, mtime FROM files" + (" WHERE " + " AND ".join(where) if where else "")
        with self._lock:
            return self.db.execute(sql + " ORDER BY mtime DESC LIMIT 3000", params).fetchall()

    def _fallback_walk(self, priority: list[Path]) -> list[tuple]:
        """While the index is still being built, look in the remembered places directly."""
        found = []
        for root in priority:
            for entry in _walk(root, max_depth=4):
                try:
                    st = entry.stat()
                except OSError:
                    continue
                found.append((entry.path, st.st_size, st.st_mtime))
        return found


def is_cloud_only(st: os.stat_result) -> bool:
    """OneDrive/Drive 'online-only' placeholders: reading them would download the whole file."""
    return bool(getattr(st, "st_file_attributes", 0) & CLOUD_ATTRIBUTES)


def _hash(path: Path, size: int, quick: bool) -> str:
    h = hashlib.blake2b(digest_size=20)
    with open(path, "rb") as f:
        if quick:
            h.update(f.read(64 * 1024))
        elif size <= FULL_HASH_LIMIT:
            for block in iter(lambda: f.read(1 << 20), b""):
                h.update(block)
        else:
            # Very big files (videos, disk images): compare 8 samples spread across the file.
            step = size // 8
            for i in range(8):
                f.seek(i * step)
                h.update(f.read(1 << 20))
            f.seek(max(0, size - (1 << 20)))
            h.update(f.read(1 << 20))
    return h.hexdigest()


def find_duplicates(roots: list[Path], min_size: int = 1024, time_budget: float = 45.0) -> list[list[dict]]:
    deadline = time.time() + time_budget
    by_size: dict[int, list[Path]] = defaultdict(list)
    for root in roots:
        for entry in _walk(root):
            try:
                st = entry.stat()
            except OSError:
                continue
            if st.st_size >= min_size and not is_cloud_only(st):
                by_size[st.st_size].append(Path(entry.path))
            if time.time() > deadline:
                break

    groups = []
    for size in sorted(by_size, reverse=True):
        paths = list(dict.fromkeys(by_size[size]))  # nested roots list a file twice: not a copy of itself
        if len(paths) < 2:
            continue
        if time.time() > deadline:
            break
        by_quick: dict[str, list[Path]] = defaultdict(list)
        for p in paths:
            try:
                by_quick[_hash(p, size, quick=True)].append(p)
            except OSError:
                continue
        for candidates in by_quick.values():
            if len(candidates) < 2:
                continue
            by_full: dict[str, list[Path]] = defaultdict(list)
            for p in candidates:
                if time.time() > deadline:
                    break
                try:
                    by_full[_hash(p, size, quick=False) if size > 64 * 1024 else "same"].append(p)
                except OSError:
                    continue
            for same in by_full.values():
                if len(same) >= 2:
                    groups.append(_describe_group(same, size))
    groups.sort(key=lambda g: -g[0]["bytes"] * (len(g) - 1))
    return groups


def _describe_group(paths: list[Path], size: int) -> list[dict]:
    downloads = user_folders()["Download"]

    def keep_rank(p: Path):
        st = p.stat()
        copy_marker = any(m in p.stem.lower() for m in (" (1)", " (2)", "copia", " - copy", "copy of"))
        return (downloads in p.parents, copy_marker, st.st_mtime, len(p.name))

    ordered = sorted(paths, key=keep_rank)
    sampled = size > FULL_HASH_LIMIT  # compared only by samples: two different backups can look the same
    return [
        {"path": str(p), "name": p.name, "folder": str(p.parent), "bytes": size,
         "size": human_size(size), "keep": i == 0 or sampled}
        for i, p in enumerate(ordered)
    ]


def quarantine_dir() -> Path:
    path = data_dir() / "quarantena" / time.strftime("%Y-%m-%d_%H%M%S")
    return path


def move_to_quarantine(log: ActionLog, paths: list[Path], reason: str) -> tuple[int | None, int, int]:
    batch = log.begin("quarantine", reason)
    target = quarantine_dir()
    moved, freed = 0, 0
    for p in paths:
        try:
            size = p.stat().st_size
            batch.move(p, target)
            moved += 1
            freed += size
        except OSError:
            continue
    action_id = batch.commit(f"{reason}: {moved} file messi da parte ({human_size(freed)})")
    return action_id, moved, freed


def empty_old_quarantine(days: int = 30) -> int:
    from send2trash import send2trash

    base = data_dir() / "quarantena"
    if not base.exists():
        return 0
    removed = 0
    limit = time.time() - days * 86400
    for folder in base.iterdir():
        if folder.is_dir() and folder.stat().st_mtime < limit:
            try:
                send2trash(str(folder))
                removed += 1
            except OSError:
                continue
    return removed


def apply_plan(log: ActionLog, folders: list[Path], items: list[dict], summary: str) -> tuple[int | None, int]:
    """Moves each planned file to its own destination; one undoable action for the whole batch.
    Files that are no longer directly inside one of the planned `folders` are skipped."""
    batch = log.begin("organize", summary)
    moved = 0
    for item in items:
        src = Path(item["path"])
        if not src.exists() or src.parent not in folders:
            continue
        try:
            batch.move(src, Path(item["dest"]))
            moved += 1
        except OSError:
            continue
    return batch.commit(summary), moved


def folder_report(roots: list[Path], top: int = 10, time_budget: float = 20.0) -> dict:
    deadline = time.time() + time_budget
    sizes: dict[str, int] = {}
    big: list[tuple[int, str]] = []
    old_installers: list[tuple[int, str]] = []
    month_ago = time.time() - 30 * 86400
    installer_ext = CATEGORIES["Programmi di installazione"] | CATEGORIES["Immagini disco"]
    for root in roots:
        total = 0
        for entry in _walk(root):
            try:
                st = entry.stat()
            except OSError:
                continue
            if is_cloud_only(st):
                continue
            total += st.st_size
            if len(big) < top:
                heapq.heappush(big, (st.st_size, entry.path))
            elif st.st_size > big[0][0]:
                heapq.heapreplace(big, (st.st_size, entry.path))
            if Path(entry.name).suffix.lower() in installer_ext and st.st_mtime < month_ago:
                old_installers.append((st.st_size, entry.path))
            if time.time() > deadline:
                break
        sizes[root.name] = total
        if time.time() > deadline:
            log.warning("folder report stopped after %.0fs", time_budget)
            break
    big.sort(reverse=True)
    old_installers.sort(reverse=True)
    return {
        "folders": [{"name": k, "size": human_size(v), "bytes": v} for k, v in sorted(sizes.items(), key=lambda x: -x[1])],
        "big_files": [{"path": p, "name": Path(p).name, "folder": str(Path(p).parent), "size": human_size(s)} for s, p in big[:top]],
        "old_installers": [{"path": p, "name": Path(p).name, "folder": str(Path(p).parent), "size": human_size(s), "bytes": s} for s, p in old_installers[:30]],
    }
