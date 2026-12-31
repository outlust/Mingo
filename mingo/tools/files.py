import hashlib
import heapq
import logging
import os
import queue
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
WATCHED_MAX_AGE = 24 * 3600  # with the watcher on: only a safety net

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


def without_printouts(results: list[dict], query: str = "") -> list[dict]:
    """«tema.pdf» found next to «tema.docx» is its printout (often made by Mingo: «converti in pdf»): correcting or
    converting «tema» means the original (seen on the real PC: the text came out of the PDF, its lines joined). Not
    when the PDF is asked for («correggi tema.pdf», «converti il pdf del tema»)."""
    if "pdf" in normalize(query).replace(".", " ").split():
        return results
    originals = {Path(r["path"]).stem.lower() for r in results if Path(r["path"]).suffix.lower() != ".pdf"}
    return [r for r in results if Path(r["path"]).suffix.lower() != ".pdf" or Path(r["path"]).stem.lower() not in originals]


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
        row = self.db.execute("SELECT value FROM meta WHERE key = 'build_seconds'").fetchone()
        self.build_seconds = row[0] if row else None  # how long the last full scan took
        # the watcher: Windows tells Mingo at once when a file is added, deleted, moved or changed in the folders
        self.watching = False
        self._observer = None
        self._watched: list[str] = []
        self._polling = False
        self._events: "queue.Queue[tuple]" = queue.Queue()
        self._missed: list[tuple] = []  # what changed while a full scan was running: replayed on the new table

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
                self.build_seconds = self.last_build - started
                self.db.execute("INSERT OR REPLACE INTO meta VALUES ('last_build', ?)", (self.last_build,))
                self.db.execute("INSERT OR REPLACE INTO meta VALUES ('build_seconds', ?)", (self.build_seconds,))
                missed, self._missed = self._missed, []
                self._apply(missed)  # the changes seen during the scan, which may have missed them
                self.db.commit()
            log.info("file index: %d files in %.1fs", count, time.time() - started)
            self.vocabulary()  # ready before the first search
            if self.watching:
                self.watch(allow_polling=self._polling)  # a folder added in the settings is watched too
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

    def is_stale(self, max_age: float | None = None) -> bool:
        if max_age is None:  # watched: every change is already in, a full scan once a day only to be safe
            max_age = WATCHED_MAX_AGE if self.watching else INDEX_MAX_AGE
        return time.time() - self.last_build > max_age

    # ---- the watcher -----------------------------------------------------------------------------------------

    def watch(self, allow_polling: bool = False) -> bool:
        """Keeps the index right as files change, instead of waiting for the next full scan.
        The full scan still runs once a day: Windows may drop changes when thousands happen at once."""
        try:
            from watchdog.events import FileSystemEventHandler
            from watchdog.observers import Observer
        except ImportError:
            return False
        roots = sorted({str(r) for r in self.roots_provider() if Path(r).is_dir()}, key=len)
        roots = [r for r in roots if not any(r.startswith(o + os.sep) for o in roots if o != r)]  # not twice
        if self.watching and roots == self._watched:
            return True
        index = self

        class Handler(FileSystemEventHandler):
            def on_any_event(self, event):
                if event.event_type in ("created", "deleted", "modified", "moved"):
                    index._events.put((event.event_type, os.fsdecode(event.src_path),
                                       os.fsdecode(getattr(event, "dest_path", "") or ""), event.is_directory))

        observer = Observer()
        if "Polling" in type(observer).__name__ and not allow_polling:
            # Windows' change notifications are missing: polling every folder all the time would load the PC
            log.warning("file watcher: no change notifications here, the index is refreshed by full scans")
            return False
        observer.daemon = True
        try:
            for root in roots:
                observer.schedule(Handler(), root, recursive=True)
            observer.start()
        except Exception:
            log.exception("file watcher unavailable: the index is refreshed by full scans")
            return False
        old, self._observer, self._watched, self._polling = self._observer, observer, roots, allow_polling
        if old:
            old.stop()
        if not self.watching:
            self.watching = True
            threading.Thread(target=self._drain, name="file-watch", daemon=True).start()
            log.info("file watcher on %d folders", len(roots))
        return True

    def stop_watching(self) -> None:
        self.watching = False
        if self._observer:
            self._observer.stop()
            self._observer = None
        self._watched = []

    def _drain(self) -> None:
        """Changes come in bursts (a save is several events): applied together, a moment later."""
        while self.watching:
            try:
                batch = [self._events.get(timeout=1.0)]
            except queue.Empty:
                continue
            time.sleep(0.3)
            while True:
                try:
                    batch.append(self._events.get_nowait())
                except queue.Empty:
                    break
            try:
                with self._lock:
                    if self.building:
                        self._missed += batch
                    self._apply(batch)
                    self.db.commit()
            except Exception:
                log.exception("file watcher: could not apply %d changes", len(batch))

    def _skipped(self, path: str) -> bool:
        for root in self._watched:
            if path.startswith(root + os.sep):
                parts = path[len(root) + 1:].split(os.sep)
                return any(p.startswith((".", "~$")) or p.lower() in SKIP_DIRS for p in parts)
        return True  # not under a watched folder

    def _apply(self, events: list[tuple]) -> None:
        """Called with self._lock held."""
        for kind, src, dest, is_dir in events:
            if kind == "moved":
                self._forget(src)
                if is_dir or os.path.isdir(dest):
                    self._add_tree(dest)
                else:
                    self._add(dest)
            elif kind == "deleted":
                self._forget(src)
            elif is_dir:
                if kind == "created":
                    self._add_tree(src)  # a folder copied or moved in from elsewhere: its files arrive with it
            else:
                self._add(src)

    def _add(self, path: str) -> None:
        if self._skipped(path) or not os.path.isfile(path):
            return
        try:
            st = os.stat(path)
        except OSError:
            return  # gone already (a temporary file)
        p = Path(path)
        self.db.execute("INSERT OR REPLACE INTO files VALUES (?, ?, ?, ?, ?)",
                        (path, normalize(p.stem), p.suffix.lower(), st.st_size, st.st_mtime))
        if self._vocab_of == self.last_build:
            self._vocab.add(finder.tokens(normalize(p.stem)))

    def _add_tree(self, folder: str) -> None:
        if self._skipped(folder):
            return
        for entry in _walk(Path(folder)):
            self._add(entry.path)

    def _forget(self, path: str) -> None:
        """A file, or a whole folder (on Windows a deleted folder may not say it was one)."""
        prefix = path + os.sep
        self.db.execute("DELETE FROM files WHERE path = ? OR substr(path, 1, ?) = ?", (path, len(prefix), prefix))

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
        folders = user_folders()
        place_roots = [str(folders[label]) + os.sep for label in q.places if label in folders]
        rows += self._fresh(q, [Path(p) for p in place_roots] or
                            [folders[k] for k in ("Desktop", "Download", "Documenti") if k in folders],
                            {r[0] for r in rows})
        if not rows and q.words:
            rows = self._fallback_walk(priority or [])
        roots = sorted((str(r) for r in self.roots_provider()), key=len, reverse=True)

        def folder_tokens(path: str) -> list[str]:
            for root in roots:
                if path.startswith(root + os.sep):
                    return [t for part in path[len(root) + 1:].split(os.sep)[:-1] for t in finder.tokens(part)]
            return []

        prio = [str(p.resolve()) + os.sep for p in (priority or []) if p.exists()]
        ranked = finder.rank(q, rows, folder_tokens, prio, place_roots)
        return [
            {"path": r[0], "name": Path(r[0]).name, "folder": str(Path(r[0]).parent),
             "size": human_size(r[1]), "modified": time.strftime("%d/%m/%Y", time.localtime(r[2]))}
            for r in ranked[:limit]
        ]

    def similar(self, query: str) -> list[dict]:
        """When search() finds nothing: the files whose name sounds like what was said («rachele bikoli» → «Rachele Piccoli»)."""
        vocabulary, words = self.vocabulary(), []
        for c in finder.parse(query, KIND_WORDS).words:
            if vocabulary.known(c.word, c.stem) or not c.word.isalpha():
                words.append(c.word)
            elif len(c.word) >= 4:
                words += finder.nearest(c.word, [w for w in vocabulary.words if abs(len(w) - len(c.word)) <= 3], limit=1)
        return self.search(" ".join(words)) if words else []

    def folders(self, query: str, limit: int = 5) -> list[dict]:
        """Folders whose name, with the folders above it, has every word of the request («la cartella delle fatture
        2024»). Taken from the paths of the indexed files: no scan of its own.
        shortcut: a folder with no indexed file in it (empty) is not found; index the folders too if it is missed."""
        q = finder.parse(query, {})  # no file kinds: «foto», «musica» are folder names here
        if not q.words:
            return []
        finder.add_typos(q, self.vocabulary())
        # the word said (or a synonym, or a typo of it): a folder of the same topic («Lezione 5» for «scuola») is not it
        terms = sorted({t for c in q.words for t in {c.word, c.stem} | c.synonyms | c.fuzzy if len(t) >= 3})
        roots = sorted((str(r) for r in self.roots_provider()), key=len, reverse=True)
        with self._lock:
            rows = self.db.execute("SELECT path, mtime FROM files WHERE " + " OR ".join(["path LIKE ?"] * len(terms)) +
                                   " LIMIT 20000", [f"%{t}%" for t in terms]).fetchall()
        newest: dict[str, float] = {}
        for path, mtime in rows:
            root = next((r for r in roots if path.startswith(r + os.sep)), None)
            if root is None:
                continue
            parts = path[len(root) + 1:].split(os.sep)[:-1]
            for i, part in enumerate(parts):  # only the folders whose own name has one of the words
                if any(t in normalize(part) for t in terms):
                    folder = os.path.join(root, *parts[:i + 1])
                    newest[folder] = max(newest.get(folder, 0.0), mtime)

        def above(path: str) -> list[str]:
            root = next((r for r in roots if path.startswith(r + os.sep)), path)
            return [t for part in path[len(root) + 1:].split(os.sep)[:-1] for t in finder.tokens(part)]

        found = []
        for folder, mtime in newest.items():
            name = finder.tokens(os.path.basename(folder))
            quality = [c.match(name, above(folder), mtime) for c in q.words]
            if all(quality):
                found.append((sum(quality), -folder.count(os.sep), mtime, folder))
        found.sort(reverse=True)  # then the shallower one: «Scuola» before «Scuola\Vecchi\scuola»
        return [{"path": f, "name": os.path.basename(f), "folder": os.path.dirname(f), "size": "cartella",
                 "modified": time.strftime("%d/%m/%Y", time.localtime(m)), "is_folder": True}
                for _, _, m, f in found[:limit] if os.path.isdir(f)]

    def recent(self, exts: list[str], limit: int = 6) -> list[dict]:
        """The files with these extensions changed last, the newest first (the one you are working on)."""
        if not exts:
            return []
        with self._lock:
            rows = self.db.execute(f"SELECT path, size, mtime FROM files WHERE ext IN ({','.join('?' * len(exts))}) "
                                   "ORDER BY mtime DESC LIMIT ?", (*exts, limit * 2)).fetchall()
        return [{"path": p, "name": Path(p).name, "folder": str(Path(p).parent), "size": human_size(s),
                 "modified": time.strftime("%d/%m/%Y", time.localtime(m))} for p, s, m in rows if Path(p).exists()][:limit]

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
        # a word that is in the path of the searched folders themselves (the Windows user name, as in
        # C:/Users/maria) would match every file: only the folders inside them count
        roots_text = " ".join(normalize(str(r)) for r in self.roots_provider())
        folder_terms = [t for t in folder_terms if t not in roots_text]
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
        # the files with more of the words in their name first, so the limit never drops them for newer ones
        order = " ORDER BY " + ("(" + " + ".join(["(instr(name, ?) > 0)"] * len(name_terms)) + ") DESC, "
                                if name_terms else "")
        with self._lock:
            return self.db.execute(sql + order + "mtime DESC LIMIT 3000", params + name_terms).fetchall()

    def _fresh(self, q: "finder.Query", folders: list[Path], known: set[str]) -> list[tuple]:
        """Files made or saved after the last index build (it is rebuilt every few hours), looked up on the disk:
        «appunti.txt» created on the Desktop a minute ago must be found, not older «appunti» elsewhere.
        Only the top of the folders where new files land, so it stays fast."""
        terms = sorted(set().union(*(c.name_terms() for c in q.words))) if q.words else []
        if not terms:
            return []
        since = self.last_build - 60
        found = []
        for folder in folders:
            for entry in _walk(folder, max_depth=1):
                p = Path(entry.name)
                if entry.path in known or (q.exts and p.suffix.lower() not in q.exts) or \
                        not any(t in normalize(p.stem) for t in terms):
                    continue
                try:
                    st = entry.stat()
                except OSError:
                    continue
                if max(st.st_mtime, st.st_ctime) >= since:  # ctime on Windows: when it was created or copied here
                    found.append((entry.path, st.st_size, st.st_mtime))
                    known.add(entry.path)
        return found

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


def in_use(path: Path) -> bool:
    """Open in a program that keeps it (Word, Excel): Office's lock file «~$…» beside it, or Windows refuses to open
    it for writing. Opened without writing: the file does not change."""
    if any((path.parent / ("~$" + name)).exists() for name in (path.name, path.name[2:])):
        return True
    if not os.access(path, os.W_OK):
        return False  # read-only: nobody is writing it
    try:
        with open(path, "r+b"):
            return False
    except PermissionError:
        return True
    except OSError:
        return False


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


PROGRAM_EXT = {".exe", ".dll", ".sys", ".so", ".pyd"}


def _program_folder(folder: Path, root: Path, seen: dict[Path, bool]) -> bool:
    """Is the folder, or one above it below the root, a program's (it has an .exe or a .dll) or a code project's
    (.git)? Its files go with it: two copies of a program are not doubles to clear (seen on the real PC: «Togli 189
    copie» would have taken the AI engine of Mingo itself, Mingo/bin, the same files as Mingo/build/bin). Never the
    root itself: an installer in Download does not make Download a program."""
    if folder == root or root not in folder.parents:
        return False
    if folder not in seen:
        try:
            own = any(e.name == ".git" or e.is_file() and os.path.splitext(e.name)[1].lower() in PROGRAM_EXT
                      for e in os.scandir(folder))
        except OSError:
            own = False
        seen[folder] = own or _program_folder(folder.parent, root, seen)
    return seen[folder]


def find_duplicates(roots: list[Path], min_size: int = 1024, time_budget: float = 45.0) -> list[list[dict]]:
    deadline = time.time() + time_budget
    by_size: dict[int, list[Path]] = defaultdict(list)
    programs: dict[Path, bool] = {}
    for root in roots:
        for entry in _walk(root):
            try:
                st = entry.stat()
            except OSError:
                continue
            if st.st_size >= min_size and not is_cloud_only(st) and not _program_folder(Path(entry.path).parent, root, programs):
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
    action_id = batch.commit(f"{reason}: {moved} file {'messo' if moved == 1 else 'messi'} da parte ({human_size(freed)})")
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
            batch.move(src, Path(item["dest"]), new_name=item.get("new_name"))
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
