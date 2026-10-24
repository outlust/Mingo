import hashlib
import os
import sqlite3
import threading
import time
from collections import defaultdict
from pathlib import Path

from mingo.actions import ActionLog
from mingo.config import IS_WINDOWS, data_dir, home_dir, user_folders
from mingo.memory import normalize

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
EXT_TO_CATEGORY = {ext: cat for cat, exts in CATEGORIES.items() for ext in exts}

IN_PROGRESS_EXT = {".crdownload", ".part", ".partial", ".tmp", ".download", ".opdownload"}
SKIP_DIRS = {
    "node_modules", ".git", "__pycache__", "$recycle.bin", "appdata", "windows",
    "program files", "program files (x86)", "programdata", ".cache", ".venv", "venv",
}
SYSTEM_ROOTS = ["C:\\Windows", "C:\\Program Files", "C:\\Program Files (x86)", "C:\\ProgramData"]

KIND_WORDS = {
    "pdf": {".pdf"}, "word": {".doc", ".docx", ".odt"}, "excel": {".xls", ".xlsx", ".csv", ".ods"},
    "foto": CATEGORIES["Immagini"], "immagine": CATEGORIES["Immagini"], "immagini": CATEGORIES["Immagini"],
    "video": CATEGORIES["Video"], "canzone": CATEGORIES["Musica"], "musica": CATEGORIES["Musica"],
    "presentazione": CATEGORIES["Presentazioni"], "powerpoint": CATEGORIES["Presentazioni"],
    "zip": CATEGORIES["Archivi compressi"],
}
STOP_WORDS = {
    "il", "lo", "la", "i", "gli", "le", "un", "una", "uno", "di", "del", "della", "dei", "delle",
    "da", "in", "con", "per", "su", "file", "documento", "mio", "mia", "miei", "mie", "quel", "quello",
    "quella", "che", "ho", "e", "a", "al", "alla", "nel", "nella",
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
        self._lock = threading.Lock()
        self.last_build = 0.0
        self.building = False

    def build(self) -> int:
        if self.building:
            return 0
        self.building = True
        try:
            rows = []
            for root in self.roots_provider():
                for entry in _walk(root):
                    try:
                        st = entry.stat()
                    except OSError:
                        continue
                    p = Path(entry.path)
                    rows.append((str(p), normalize(p.stem), p.suffix.lower(), st.st_size, st.st_mtime))
            with self._lock:
                self.db.execute("DELETE FROM files")
                self.db.executemany("INSERT OR REPLACE INTO files VALUES (?, ?, ?, ?, ?)", rows)
                self.db.commit()
            self.last_build = time.time()
            return len(rows)
        finally:
            self.building = False

    def build_async(self) -> None:
        threading.Thread(target=self.build, daemon=True).start()

    def search(self, query: str, priority: list[Path] | None = None, limit: int = 15) -> list[dict]:
        words = [w for w in normalize(query).split() if w not in STOP_WORDS]
        exts: set[str] = set()
        for w in list(words):
            if w in KIND_WORDS:
                exts |= KIND_WORDS[w]
                words.remove(w)
            elif w.startswith(".") and len(w) <= 6:
                exts.add(w)
                words.remove(w)
        if not words and not exts:
            return []
        if time.time() - self.last_build > 600 and not self.building:
            self.build_async()
        sql = "SELECT path, size, mtime FROM files WHERE 1=1"
        params: list = []
        for w in words:
            sql += " AND name LIKE ?"
            params.append(f"%{w}%")
        if exts:
            sql += f" AND ext IN ({','.join('?' * len(exts))})"
            params += sorted(exts)
        sql += " ORDER BY mtime DESC LIMIT 200"
        with self._lock:
            rows = self.db.execute(sql, params).fetchall()
        if not rows and words:
            rows = self._fallback_walk(words, exts, priority or [])
        prio = [p.resolve() for p in (priority or []) if p.exists()]

        def score(row):
            path = Path(row[0])
            in_prio = any(pr in path.parents for pr in prio)
            return (0 if in_prio else 1, -row[2])

        rows.sort(key=score)
        return [
            {"path": r[0], "name": Path(r[0]).name, "folder": str(Path(r[0]).parent),
             "size": human_size(r[1]), "modified": time.strftime("%d/%m/%Y", time.localtime(r[2]))}
            for r in rows[:limit]
        ]

    def _fallback_walk(self, words, exts, priority) -> list[tuple]:
        found = []
        for root in priority:
            for entry in _walk(root, max_depth=4):
                p = Path(entry.path)
                n = normalize(p.stem)
                if all(w in n for w in words) and (not exts or p.suffix.lower() in exts):
                    st = entry.stat()
                    found.append((str(p), st.st_size, st.st_mtime))
        return found


def _hash(path: Path, chunk: int | None = None) -> str:
    h = hashlib.blake2b(digest_size=20)
    with open(path, "rb") as f:
        if chunk:
            h.update(f.read(chunk))
        else:
            for block in iter(lambda: f.read(1 << 20), b""):
                h.update(block)
    return h.hexdigest()


def find_duplicates(roots: list[Path], min_size: int = 1024, time_budget: float = 60.0) -> list[list[dict]]:
    deadline = time.time() + time_budget
    by_size: dict[int, list[Path]] = defaultdict(list)
    for root in roots:
        for entry in _walk(root):
            try:
                size = entry.stat().st_size
            except OSError:
                continue
            if size >= min_size:
                by_size[size].append(Path(entry.path))
            if time.time() > deadline:
                break

    groups = []
    for size, paths in by_size.items():
        if len(paths) < 2:
            continue
        by_quick: dict[str, list[Path]] = defaultdict(list)
        for p in paths:
            try:
                by_quick[_hash(p, 64 * 1024)].append(p)
            except OSError:
                continue
        for candidates in by_quick.values():
            if len(candidates) < 2:
                continue
            by_full: dict[str, list[Path]] = defaultdict(list)
            for p in candidates:
                try:
                    by_full[_hash(p) if size > 64 * 1024 else "same"].append(p)
                except OSError:
                    continue
            for same in by_full.values():
                if len(same) >= 2:
                    groups.append(_describe_group(same, size))
        if time.time() > deadline:
            break
    groups.sort(key=lambda g: -g[0]["bytes"] * (len(g) - 1))
    return groups


def _describe_group(paths: list[Path], size: int) -> list[dict]:
    downloads = user_folders()["Download"]

    def keep_rank(p: Path):
        st = p.stat()
        copy_marker = any(m in p.stem.lower() for m in (" (1)", " (2)", "copia", " - copy", "copy of"))
        return (downloads in p.parents, copy_marker, st.st_mtime, len(p.name))

    ordered = sorted(paths, key=keep_rank)
    return [
        {"path": str(p), "name": p.name, "folder": str(p.parent), "bytes": size,
         "size": human_size(size), "keep": i == 0}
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


def plan_organize(folder: Path, min_age_seconds: float = 120) -> list[dict]:
    plan = []
    recent = time.time() - min_age_seconds
    try:
        entries = list(os.scandir(folder))
    except OSError:
        return plan
    for entry in entries:
        if not entry.is_file(follow_symlinks=False) or entry.name.startswith((".", "~$")):
            continue
        p = Path(entry.path)
        ext = p.suffix.lower()
        if ext in IN_PROGRESS_EXT or ext in {".ini", ".lnk", ".url"}:
            continue
        try:
            if entry.stat().st_mtime > recent:
                continue
        except OSError:
            continue
        category = EXT_TO_CATEGORY.get(ext, "Altro")
        plan.append({"path": str(p), "name": p.name, "category": category})
    return plan


def apply_organize(log: ActionLog, folder: Path, plan: list[dict], summary: str | None = None) -> tuple[int | None, int]:
    batch = log.begin("organize", f"Ho messo in ordine {folder.name}")
    moved = 0
    for item in plan:
        src = Path(item["path"])
        if not src.exists() or src.parent != folder:
            continue
        try:
            batch.move(src, folder / item["category"])
            moved += 1
        except OSError:
            continue
    action_id = batch.commit(summary or f"Ho messo in ordine «{folder.name}»: {moved} file in sottocartelle")
    return action_id, moved


def folder_report(roots: list[Path], top: int = 10) -> dict:
    sizes: dict[str, int] = {}
    big: list[tuple[int, str]] = []
    old_installers: list[tuple[int, str]] = []
    month_ago = time.time() - 30 * 86400
    for root in roots:
        total = 0
        for entry in _walk(root):
            try:
                st = entry.stat()
            except OSError:
                continue
            total += st.st_size
            big.append((st.st_size, entry.path))
            ext = Path(entry.name).suffix.lower()
            if ext in CATEGORIES["Programmi di installazione"] | CATEGORIES["Immagini disco"] and st.st_mtime < month_ago:
                old_installers.append((st.st_size, entry.path))
        sizes[root.name] = total
    big.sort(reverse=True)
    old_installers.sort(reverse=True)
    return {
        "folders": [{"name": k, "size": human_size(v), "bytes": v} for k, v in sorted(sizes.items(), key=lambda x: -x[1])],
        "big_files": [{"path": p, "name": Path(p).name, "folder": str(Path(p).parent), "size": human_size(s)} for s, p in big[:top]],
        "old_installers": [{"path": p, "name": Path(p).name, "folder": str(Path(p).parent), "size": human_size(s), "bytes": s} for s, p in old_installers[:30]],
    }
