import os
import time
from pathlib import Path
from types import SimpleNamespace

from mingo.core.assistant import Assistant
from mingo.core.config import user_folders
from mingo.tools import files


def _old(path: Path, content: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    past = time.time() - 3600
    os.utime(path, (past, past))
    return path


def test_index_is_remembered_between_starts():
    _old(user_folders()["Documenti"] / "contratto.pdf", b"x" * 100)
    first = files.FileIndex(files.allowed_roots)
    assert first.is_stale()
    assert first.build() == 1
    second = files.FileIndex(files.allowed_roots)
    assert not second.is_stale()
    assert second.search("contratto")[0]["name"] == "contratto.pdf"


def test_organize_and_undo_update_index_without_rescan(monkeypatch):
    downloads = user_folders()["Download"]
    _old(downloads / "bolletta.pdf", b"x" * 100)
    assistant = Assistant()
    assistant.index.build()
    monkeypatch.setattr(assistant.index, "build", lambda: (_ for _ in ()).throw(AssertionError("full rescan")))

    reply = assistant.handler("organize")("Download")
    plan_id = reply["blocks"][-1]["buttons"][0]["args"]["plan"]
    result = assistant.act("organize_apply", {"plan": plan_id})
    assert assistant.index.search("bolletta")[0]["folder"] == str(user_folders()["Documenti"] / "Bollette")

    undo_id = next(b for blk in result["blocks"] for b in blk.get("buttons", []) if b["action"] == "undo")["args"]["id"]
    assistant.act("undo", {"id": undo_id})
    assert assistant.index.search("bolletta")[0]["folder"] == str(downloads)


def test_quarantined_files_disappear_from_search():
    docs = user_folders()["Documenti"]
    _old(docs / "copia.pdf", b"x" * 100)
    assistant = Assistant()
    assistant.index.build()
    assistant.act("quarantine_file", {"path": str(docs / "copia.pdf")})
    assert assistant.index.search("copia") == []


def test_cloud_only_files_are_never_read():
    assert files.is_cloud_only(SimpleNamespace(st_file_attributes=0x400000))
    assert files.is_cloud_only(SimpleNamespace(st_file_attributes=0x1000))
    assert not files.is_cloud_only(SimpleNamespace(st_file_attributes=0x20))
    assert not files.is_cloud_only(os.stat(__file__))


def test_big_files_are_compared_by_samples(monkeypatch):
    monkeypatch.setattr(files, "FULL_HASH_LIMIT", 10_000)
    docs = user_folders()["Documenti"]
    a = _old(docs / "video.mp4", b"A" * 50_000)
    b = _old(docs / "video copia.mp4", b"A" * 50_000)
    c = _old(docs / "altro.mp4", b"A" * 25_000 + b"B" + b"A" * 24_999)
    assert files._hash(a, 50_000, quick=False) == files._hash(b, 50_000, quick=False)
    groups = files.find_duplicates([docs])
    assert len(groups) == 1 and {f["name"] for f in groups[0]} == {"video.mp4", "video copia.mp4"}
    assert c.exists()


def test_a_small_office_file_that_unpacks_huge_is_read_only_at_the_start(tmp_path):
    import tracemalloc
    import zipfile
    from mingo.tools import textract

    path = tmp_path / "conti.xlsx"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/sharedStrings.xml", "<t>conto</t>" * 2_000_000)  # 24 MB unpacked, a few KB on the disk
    tracemalloc.start()
    text = textract._office(path, ["xl/sharedStrings.xml"])
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert "conto" in text and peak < 5_000_000
