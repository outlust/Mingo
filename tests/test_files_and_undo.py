import os
import shutil
import time
from pathlib import Path

from mingo.core.actions import ActionLog
from mingo.core.config import data_dir, user_folders
from mingo.core.memory import Memory
from mingo.tools import files


def _old(path: Path, content: bytes = b"x" * 2048) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    past = time.time() - 3600
    os.utime(path, (past, past))
    return path


def test_apply_plan_and_undo_across_folders():
    downloads = user_folders()["Download"]
    docs = user_folders()["Documenti"]
    _old(downloads / "bolletta.pdf")
    _old(downloads / "foto.jpg")
    items = [
        {"path": str(downloads / "bolletta.pdf"), "dest": str(docs / "Bollette")},
        {"path": str(downloads / "foto.jpg"), "dest": str(user_folders()["Immagini"] / "2026")},
    ]
    log = ActionLog()
    action_id, moved = files.apply_plan(log, [downloads], items, "test")
    assert moved == 2
    assert (docs / "Bollette" / "bolletta.pdf").exists()

    restored, problems = log.undo(action_id)
    assert restored == 2 and not problems
    assert (downloads / "bolletta.pdf").exists() and (downloads / "foto.jpg").exists()
    assert not (docs / "Bollette").exists()


def test_undoing_a_folder_in_use_does_not_say_it_is_undone():
    """«Annullato: ho rimesso a posto 0 file», with the folder still there and what was put in it (2026-12-26)."""
    from mingo.core.assistant import Assistant

    a, docs, ids = Assistant(), user_folders()["Documenti"], []
    for name in ("Ricette", "Vacanze"):
        batch = a.log.begin("mkdir", name)
        batch.mkdir(docs / name)
        ids.append(batch.commit())
    (docs / "Ricette" / "torta.txt").write_text("farina", encoding="utf-8")
    kept, gone = a.act_undo(ids[0]), a.act_undo(ids[1])
    assert kept["text"].startswith("Non ho annullato niente") and "Ricette" in kept["text"] and kept["kind"] == "warn"
    assert (docs / "Ricette" / "torta.txt").exists()
    assert gone["text"] == "Annullato." and not (docs / "Vacanze").exists()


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


def test_nested_roots_do_not_make_a_file_its_own_copy():
    docs = user_folders()["Documenti"]
    _old(docs / "Bollette" / "luce.pdf", b"A" * 100_000)
    assert files.find_duplicates([docs, docs / "Bollette"]) == []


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


def test_a_failed_undo_can_be_retried(monkeypatch):
    downloads = user_folders()["Download"]
    _old(downloads / "aperto.docx")
    log = ActionLog()
    batch = log.begin("organize", "test")
    batch.move(downloads / "aperto.docx", user_folders()["Documenti"] / "Lavoro")
    action_id = batch.commit()

    real_move = shutil.move
    monkeypatch.setattr(shutil, "move", lambda *a: (_ for _ in ()).throw(PermissionError("aperto in Word")))
    restored, problems = log.undo(action_id)
    assert restored == 0 and problems
    assert log.recent(1)[0]["undoable"]

    monkeypatch.setattr(shutil, "move", real_move)
    restored, problems = log.undo(action_id)
    assert restored == 1 and not problems
    assert (downloads / "aperto.docx").exists()
    assert not (user_folders()["Documenti"] / "Lavoro").exists()
    assert not log.recent(1)[0]["undoable"]


def test_settings_survive_a_crash_while_saving(monkeypatch, caplog):
    from mingo.core.config import Settings, data_dir

    Settings(city="Bologna").save()
    monkeypatch.setattr(os, "replace", lambda *a: (_ for _ in ()).throw(OSError("power cut")))
    try:
        Settings(city="Roma").save()
    except OSError:
        pass
    assert Settings.load().city == "Bologna"

    (data_dir() / "settings.json").write_text("{broken", encoding="utf-8")
    assert Settings.load().city != "Bologna"
    assert "settings.json" in caplog.text


def test_an_interrupted_batch_can_be_undone():
    downloads = user_folders()["Download"]
    log = ActionLog()
    batch = log.begin("organize", "test")
    for n in range(33):  # the PC switched off after 33 moves
        batch.move(_old(downloads / f"f{n}.txt"), user_folders()["Documenti"] / "Riordino")
    # Mingo is closed here: commit() never runs.
    restored, problems = ActionLog(log.db_path).undo(log.recent(1)[0]["id"])
    assert restored >= 30 and not problems  # saved every 5 moves


def test_very_big_duplicates_are_not_preselected(monkeypatch):
    monkeypatch.setattr(files, "FULL_HASH_LIMIT", 50_000)  # stands for 256 MB: above it only samples are compared
    docs = user_folders()["Documenti"]
    _old(docs / "backup1.img", b"A" * 100_000)
    _old(docs / "backup2.img", b"A" * 100_000)
    groups = files.find_duplicates([docs])
    assert len(groups) == 1 and all(f["keep"] for f in groups[0])


def test_undoing_a_correction_keeps_what_was_written_after():
    from mingo.core.assistant import Assistant
    doc = user_folders()["Documenti"] / "tesi.txt"
    doc.parent.mkdir(parents=True, exist_ok=True)
    doc.write_text("lunedi", encoding="utf-8")
    a = Assistant()
    batch = a.log.begin("docfix", "Ho corretto tesi.txt")
    batch.replace_file(doc, "lunedi corretto".encode())
    action_id = batch.commit()
    doc.write_text("lunedi corretto + altre pagine", encoding="utf-8")

    out = a.do_undo_last()  # only asks, with the «Annulla» button
    assert out["blocks"][0]["buttons"][0]["args"] == {"id": action_id}
    assert doc.read_text(encoding="utf-8").endswith("altre pagine")

    a.act_undo(action_id)
    assert doc.read_text(encoding="utf-8") == "lunedi"
    kept = [p.read_text(encoding="utf-8") for p in (data_dir() / "versioni").rglob("tesi*.txt")]
    assert "lunedi corretto + altre pagine" in kept


def test_a_whole_disk_the_home_or_programs_folders_are_not_remembered_places(isolated_home):
    from mingo.core.assistant import Assistant
    a = Assistant()
    root = Path(isolated_home.anchor)
    for folder in (root, isolated_home, isolated_home.parent, isolated_home / "AppData" / "Local" / "Programs",
                   root / "Program Files" / "Mingo", root / "Windows" / "System32",
                   isolated_home / "Documents" / ".." / ".." / ".."):
        out = a.handler("remember_place")(name="foto", path=str(folder))
        assert out["kind"] == "warn", folder
    assert a.memory.places() == {}


def test_a_remembered_place_keeps_its_sub_folder():
    from mingo.core.assistant import Assistant
    from mingo.understanding.router import route
    a = Assistant()
    for said, sub in (("ricordati che le bollette sono in Documenti\Bollette", "Bollette"),
                      ("ricordati che le foto del mare sono nella cartella immagini/mare 2020", "mare 2020")):
        intent = route(said)
        a.handler("remember_place")(**intent.args)
        label = intent.args["path"].split("\\")[0]
        assert user_folders()[label] / sub in a.memory.places().values(), said
