import io
import os
import time
import zipfile
from pathlib import Path

from mingo.assistant import Assistant
from mingo.config import user_folders
from mingo.router import route
from mingo.tools import docfix

FIXES = {
    "Domani ci vediamo a lle 5 davanti al uffico.": "Domani ci vediamo alle 5 davanti all'ufficio.",
    "Qual'è il termine per la consegna?": "Qual è il termine per la consegna?",
    "Perchè il file non si apre mai?": "Perché il file non si apre mai?",
}


def fake_correct(text: str) -> str:
    return FIXES.get(text, text)


def _docx(paragraph_runs: list[list[tuple[str, bool]]]) -> bytes:
    body = ""
    for runs in paragraph_runs:
        rs = "".join(
            f'<w:r>{"<w:rPr><w:b/></w:rPr>" if bold else ""}<w:t xml:space="preserve">{t}</w:t></w:r>' for t, bold in runs)
        body += f"<w:p>{rs}</w:p>"
    xml = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
           'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" mc:Ignorable="w14">'
           f"<w:body>{body}</w:body></w:document>")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", xml)
        z.writestr("word/styles.xml", "<w:styles/>")
    return buf.getvalue()


def _xml(data: bytes) -> str:
    return zipfile.ZipFile(io.BytesIO(data)).read("word/document.xml").decode()


def test_distribute_keeps_unchanged_letters_in_their_runs():
    segs = ["Domani ci vediamo ", "a lle 5", " davanti al uffico."]
    out = docfix.distribute(segs, "Domani ci vediamo alle 5 davanti all'ufficio.")
    assert "".join(out) == "Domani ci vediamo alle 5 davanti all'ufficio."
    assert out[0] == "Domani ci vediamo "
    assert out[1] == "alle 5"


def test_docx_corrected_in_place_keeping_bold_and_namespaces():
    data = _docx([
        [("Domani ci vediamo ", False), ("a lle 5", True), (" davanti al uffico.", False)],
        [("Titolo", True)],
        [("Perchè il file non si apre mai?", False)],
    ])
    new, changes = docfix._docx(data, fake_correct, time.time() + 30)
    xml = _xml(new)
    assert len(changes) == 2
    assert '<w:b/></w:rPr><w:t xml:space="preserve">alle 5</w:t>' in xml
    assert "all&apos;ufficio" in xml or "all'ufficio" in xml
    assert "Perché il file" in xml
    assert 'mc:Ignorable="w14"' in xml and "<w:t xml:space=\"preserve\">Titolo</w:t>" in xml
    other = zipfile.ZipFile(io.BytesIO(new))
    assert other.read("word/styles.xml") == b"<w:styles/>"


def test_rewrites_are_rejected():
    assert not docfix.acceptable("Domani ci vediamo alle 5.", "Ti confermo l'appuntamento di domani pomeriggio alle cinque in punto.")
    assert docfix.acceptable("Perchè il file non si apre mai?", "Perché il file non si apre mai?")


def test_text_file_keeps_encoding_and_bom(tmp_path):
    f = tmp_path / "nota.txt"
    f.write_bytes("﻿Qual'è il termine per la consegna?\n\nCiao".encode("utf-8"))
    new, changes = docfix.correct_file(f, fake_correct)
    assert new.startswith(b"\xef\xbb\xbf") and "Qual è il termine" in new.decode("utf-8-sig")
    g = tmp_path / "vecchio.txt"
    g.write_bytes("Perchè il file non si apre mai?".encode("cp1252"))
    new, _ = docfix.correct_file(g, fake_correct)
    assert new.decode("cp1252") == "Perché il file non si apre mai?"


def test_correct_file_flow_preview_apply_undo(monkeypatch):
    doc = user_folders()["Documenti"] / "relazione.docx"
    original = _docx([[("Domani ci vediamo a lle 5 davanti al uffico.", False)]])
    doc.write_bytes(original)
    past = time.time() - 60
    os.utime(doc, (past, past))
    a = Assistant()
    monkeypatch.setattr(a.llm, "ensure_running", lambda: None)
    monkeypatch.setattr("mingo.tools.writing.rewrite", lambda llm, text, mode: fake_correct(text))
    a.index.build()

    preview = a.handle("correggi il file relazione")
    assert any(b["type"] == "changes" for b in preview["blocks"])
    assert doc.read_bytes() == original  # nothing written yet
    plan = next(b["args"]["plan"] for blk in preview["blocks"] for b in blk.get("buttons", []) if b["action"] == "apply_file_fix")
    done = a.act("apply_file_fix", {"plan": plan})
    assert "alle 5" in _xml(doc.read_bytes())
    undo = next(b for blk in done["blocks"] for b in blk.get("buttons", []) if b["action"] == "undo")
    a.act("undo", undo["args"])
    assert doc.read_bytes() == original


def test_router_correct_file():
    assert route("correggi il file relazione.docx").args == {"query": "relazione.docx"}
    assert route("correggi il documento tesi capitolo 2").name == "correct_file"
    assert route("correggi lettera.txt").args == {"query": "lettera.txt"}
    assert route("correggi: ciao come stai").name == "write"


def test_desktop_is_grouped_in_place():
    from mingo.tools import organize

    desk = user_folders()["Desktop"]
    for name in ("bolletta_enel.pdf", "IMG_20240101.jpg", "Screenshot 1.png", "Chrome.lnk"):
        (desk / name).write_bytes(b"x")
        os.utime(desk / name, (time.time() - 3600,) * 2)
    plan = organize.plan_by_topic(desk, group_in_place=True)
    dest = {i["name"]: Path(i["dest"]) for i in plan["items"]}
    assert dest == {"bolletta_enel.pdf": desk / "Bollette", "IMG_20240101.jpg": desk / "Foto",
                    "Screenshot 1.png": desk / "Screenshot"}
