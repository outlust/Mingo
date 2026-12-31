import json
import shutil
import sqlite3
import threading
import time
from pathlib import Path

from mingo.core.config import data_dir


def unique_path(path: Path) -> Path:
    if not path.exists():
        return path
    stem, suffix = path.stem, path.suffix
    n = 1
    while True:
        candidate = path.with_name(f"{stem} ({n}){suffix}")
        if not candidate.exists():
            return candidate
        n += 1


def backup_copy(path: Path) -> Path:
    """Copies a file into data_dir()/versioni before Mingo overwrites it."""
    folder = data_dir() / "versioni" / time.strftime("%Y-%m-%d_%H%M%S")
    folder.mkdir(parents=True, exist_ok=True)
    backup = unique_path(folder / path.name)
    shutil.copy2(path, backup)
    return backup


class ActionLog:
    """Every change Mingo makes to the disk goes through here, so it can be undone."""

    def __init__(self, db_path: Path | None = None):
        self.db_path = db_path or data_dir() / "mingo.db"
        self._lock = threading.Lock()
        self._db = sqlite3.connect(self.db_path, check_same_thread=False)
        self._db.execute(
            """CREATE TABLE IF NOT EXISTS actions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts REAL NOT NULL,
                kind TEXT NOT NULL,
                summary TEXT NOT NULL,
                ops TEXT NOT NULL,
                undone INTEGER NOT NULL DEFAULT 0
            )"""
        )
        self._db.commit()

    def begin(self, kind: str, summary: str) -> "Batch":
        return Batch(self, kind, summary)

    def _store(self, action_id: int | None, kind: str, summary: str, ops: list[dict]) -> int:
        with self._lock:
            if action_id:
                self._db.execute("UPDATE actions SET summary = ?, ops = ? WHERE id = ?",
                                 (summary, json.dumps(ops), action_id))
                self._db.commit()
                return action_id
            cur = self._db.execute(
                "INSERT INTO actions (ts, kind, summary, ops) VALUES (?, ?, ?, ?)",
                (time.time(), kind, summary, json.dumps(ops)),
            )
            self._db.commit()
            return cur.lastrowid

    def recent(self, limit: int = 30) -> list[dict]:
        with self._lock:
            rows = self._db.execute(
                "SELECT id, ts, kind, summary, ops, undone FROM actions ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            {
                "id": r[0],
                "ts": r[1],
                "kind": r[2],
                "summary": r[3],
                "count": len(json.loads(r[4])),
                "undoable": bool(json.loads(r[4])) and not r[5],
                "undone": bool(r[5]),
            }
            for r in rows
        ]

    def moves(self, action_id: int | None) -> list[tuple[str, str]]:
        if not action_id:
            return []
        with self._lock:
            row = self._db.execute("SELECT ops FROM actions WHERE id = ?", (action_id,)).fetchone()
        return [(op["src"], op["dst"]) for op in json.loads(row[0]) if op["op"] == "move"] if row else []

    def paths_restored_by(self, action_id: int) -> list[Path]:
        with self._lock:
            row = self._db.execute("SELECT ops FROM actions WHERE id = ?", (action_id,)).fetchone()
        return [Path(op["src"]) for op in json.loads(row[0]) if op["op"] == "move"] if row else []

    def undo(self, action_id: int) -> tuple[int, list[str]]:
        with self._lock:
            row = self._db.execute(
                "SELECT ops, undone FROM actions WHERE id = ?", (action_id,)
            ).fetchone()
        if not row:
            raise ValueError("Azione non trovata.")
        if row[1]:
            raise ValueError("Questa azione è già stata annullata.")
        ops = json.loads(row[0])
        restored, problems, failed = 0, [], []
        for op in reversed(ops):
            try:
                if op["op"] == "move":
                    src, dst = Path(op["src"]), Path(op["dst"])
                    if not dst.exists():
                        problems.append(f"{dst.name}: non esiste più")
                        continue
                    target = src if not src.exists() else unique_path(src)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(dst), str(target))
                    restored += 1
                elif op["op"] == "replace":
                    backup, target = Path(op["backup"]), Path(op["path"])
                    if not backup.exists():
                        problems.append(f"{target.name}: la copia di sicurezza non c'è più")
                        continue
                    if target.exists():
                        backup_copy(target)  # what was written after Mingo's change is kept too
                    shutil.copy2(backup, target)
                    restored += 1
                elif op["op"] == "mkdir":
                    folder = Path(op["path"])
                    if folder.is_dir() and not any(folder.iterdir()):
                        folder.rmdir()
                    elif folder.is_dir() and all(o["op"] == "mkdir" for o in ops):  # only made, and used since then
                        problems.append(f"nella cartella «{folder.name}» adesso c'è qualcosa, e l'ho lasciata")
            except OSError as exc:
                problems.append(f"{Path(op.get('dst', op.get('path', '?'))).name}: {exc}")
                failed.append(op)
        with self._lock:
            if failed:
                # A file open in Word stays here, so «Annulla» can be pressed again later;
                # its folders are kept too, to be removed once it is moved back.
                left = [op for op in ops if op in failed or (op["op"] == "mkdir" and Path(op["path"]).is_dir())]
                self._db.execute("UPDATE actions SET ops = ? WHERE id = ?", (json.dumps(left), action_id))
            else:
                self._db.execute("UPDATE actions SET undone = 1 WHERE id = ?", (action_id,))
            self._db.commit()
        return restored, problems


class Batch:
    def __init__(self, log: ActionLog, kind: str, summary: str):
        self.log, self.kind, self.summary = log, kind, summary
        self.ops: list[dict] = []
        self.id: int | None = None

    def mkdir(self, path: Path) -> None:
        if not path.exists():
            path.mkdir(parents=True)
            self.ops.append({"op": "mkdir", "path": str(path)})

    def move(self, src: Path, dst_dir: Path, new_name: str | None = None) -> Path:
        self.mkdir(dst_dir)
        dst = unique_path(dst_dir / (new_name or src.name))
        shutil.move(str(src), str(dst))
        self.ops.append({"op": "move", "src": str(src), "dst": str(dst)})
        # Saved at the first move and every 5: if Mingo or the PC stops halfway, the moves done can be undone.
        if self.id is None or sum(op["op"] == "move" for op in self.ops) % 5 == 0:
            self.id = self.log._store(self.id, self.kind, self.summary, self.ops)
        return dst

    def replace_file(self, path: Path, data: bytes) -> None:
        """Overwrites a file keeping a backup copy, so the change can be undone."""
        backup = backup_copy(path)
        path.write_bytes(data)
        self.ops.append({"op": "replace", "path": str(path), "backup": str(backup)})

    def commit(self, summary: str | None = None) -> int | None:
        if not self.ops:
            return None
        self.id = self.log._store(self.id, self.kind, summary or self.summary, self.ops)
        return self.id
