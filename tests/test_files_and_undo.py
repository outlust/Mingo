import os
import time
from pathlib import Path

from mingo.actions import ActionLog
from mingo.config import user_folders
from mingo.memory import Memory
from mingo.tools import files


def _old(path: Path, content: bytes = b"x" * 2048) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    past = time.time() - 3600
    os.utime(path, (past, past))
    return path


def test_organize_and_undo():
    downloads = user_folders()["Download"]
    _old(downloads / "fattura.pdf")
    _old(downloads / "foto.jpg")
    _old(downloads / "setup.exe")
    (downloads / "in_corso.crdownload").write_bytes(b"x")

    plan = files.plan_organize(downloads)
    assert {p["category"] for p in plan} == {"Documenti", "Immagini", "Programmi di installazione"}

    log = ActionLog()
    action_id, moved = files.apply_organize(log, downloads, plan)
    assert moved == 3
    assert (downloads / "Documenti" / "fattura.pdf").exists()
    assert (downloads / "in_corso.crdownload").exists()

    restored, problems = log.undo(action_id)
    assert restored == 3 and not problems
    assert (downloads / "fattura.pdf").exists()
    assert not (downloads / "Documenti").exists()


def test_duplicates_keep_original_and_quarantine_copies():
    docs = user_folders()["Documenti"]
    downloads = user_folders()["Download"]
    original = _old(docs / "contratto.pdf", b"A" * 100_000)
    copy = _old(downloads / "contratto (1).pdf", b"A" * 100_000)
    _old(docs / "diverso.pdf", b"B" * 100_000)

    groups = files.find_duplicates([docs, downloads])
    assert len(groups) == 1
    keep = [f for f in groups[0] if f["keep"]]
    assert keep[0]["path"] == str(original)

    log = ActionLog()
    action_id, moved, freed = files.move_to_quarantine(log, [copy], "test")
    assert moved == 1 and freed == 100_000 and not copy.exists()
    log.undo(action_id)
    assert copy.exists()


def test_search_prioritises_remembered_places(isolated_home):
    work = isolated_home / "Documents" / "Lavoro"
    _old(work / "contratto affitto.pdf")
    _old(isolated_home / "Downloads" / "contratto affitto vecchio.pdf")
    mem = Memory()
    mem.remember_place("contratti", work)

    index = files.FileIndex(lambda: files.allowed_roots())
    index.build()
    results = index.search("pdf contratto affitto", priority=[work])
    assert results[0]["folder"] == str(work)
    assert len(results) == 2


def test_system_folders_never_allowed():
    roots = files.allowed_roots()
    assert not files.is_allowed(Path("/etc/passwd"), roots)
    assert files.is_allowed(user_folders()["Documenti"] / "x.txt", roots)


def test_memory_is_plain_obsidian_markdown():
    mem = Memory()
    mem.remember_place("fatture", Path("/tmp/Fatture"))
    mem.remember_place("Fatture", Path("/tmp/Fatture2"))
    mem.remember_fact("il commercialista si chiama Rossi")
    assert mem.places() == {"fatture": Path("/tmp/Fatture2")}
    assert mem.recall("commercialista")[0][1].startswith("il commercialista si chiama Rossi")
    assert "[[Luoghi]]" in (mem.root / "Mingo.md").read_text(encoding="utf-8")
