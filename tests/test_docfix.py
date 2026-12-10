import io
import os
import time
import zipfile
from pathlib import Path

from mingo.core.assistant import Assistant
from mingo.core.config import user_folders
from mingo.packages import documents
from mingo.understanding.router import route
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
    monkeypatch.setattr(documents, "fix", lambda core, text: (fake_correct(text), []) if fake_correct(text) != text else None)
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


def test_a_named_file_is_corrected_not_its_pdf(monkeypatch):
    # seen on the real PC: after «converti in pdf», «correggi il file biologia» asked which one, the PDF first
    from mingo.tools import files

    docs = user_folders()["Documenti"]
    (docs / "appunti biologia.docx").write_bytes(_docx([[("la fotosintesi è un processo", False)]]))
    (docs / "appunti biologia.pdf").write_bytes(b"%PDF-1.4 its printout")
    a = Assistant()
    monkeypatch.setattr(a.llm, "ensure_running", lambda: None)
    monkeypatch.setattr(documents, "fix", lambda core, text: None)
    a.index.build()
    out = a.handle("correggi il file biologia")
    assert out["text"].startswith("Ho riletto «appunti biologia.docx»"), out["text"]  # at once, no «Quale documento…?»
    both = [{"path": str(docs / "appunti biologia.pdf")}, {"path": str(docs / "appunti biologia.docx")}]
    assert files.without_printouts(both, "appunti biologia.pdf") == both  # the PDF asked for by its name
    assert files.without_printouts(both, "biologia") == both[1:]


def test_with_the_ai_a_long_file_is_corrected_to_the_end(monkeypatch):
    # seen on the real PC: with the AI on, after 4 minutes the second half of the notes was left as it was
    from mingo.packages.documents import review

    doc = user_folders()["Documenti"] / "appunti lunghi.docx"
    doc.write_bytes(_docx([[("Il sole è una stella molto grande.", False)], [("Non so perchè ha fatto così.", False)]]))
    a = Assistant()
    a.settings.ai_correction = True
    monkeypatch.setattr(a.llm, "ensure_running", lambda: None)
    asked = []
    monkeypatch.setattr(review, "fix", lambda llm, text: asked.append(text) or time.sleep(1.0))  # slow, finds nothing
    monkeypatch.setattr(documents, "AI_ON_A_FILE", 0.5)  # its time is over after the first paragraph
    out = a.act("correct_file", {"path": str(doc)})
    assert asked == ["Il sole è una stella molto grande."]
    changes = next(b for b in out["blocks"] if b["type"] == "changes")
    assert changes["title"] == "1 paragrafo da correggere" and "<ins>perché</ins>" in changes["items"][0]
    assert "Il file è lungo" in out["text"]


def test_router_correct_file():
    assert route("correggi il file relazione.docx").args == {"query": "relazione.docx"}
    assert route("correggi il documento tesi capitolo 2").name == "correct_file"
    assert route("correggi lettera.txt").args == {"query": "lettera.txt"}
    assert route("correggi: ciao come stai").name == "write"


def test_desktop_is_grouped_in_place():
    from mingo.packages.files import organize

    desk = user_folders()["Desktop"]
    for name in ("bolletta_enel.pdf", "IMG_20240101.jpg", "Screenshot 1.png", "Chrome.lnk"):
        (desk / name).write_bytes(b"x")
        os.utime(desk / name, (time.time() - 3600,) * 2)
    plan = organize.plan_by_topic(desk, group_in_place=True)
    dest = {i["name"]: Path(i["dest"]) for i in plan["items"]}
    assert dest == {"bolletta_enel.pdf": desk / "Bollette", "IMG_20240101.jpg": user_folders()["Immagini"] / "Foto",
                    "Screenshot 1.png": desk / "Screenshot"}


def _zip(files: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in files.items():
            z.writestr(name, text)
    return buf.getvalue()


def test_markdown_only_the_words_are_corrected(tmp_path):
    seen = []

    def correct(text):
        seen.append(text)
        return {"Perchè il file non si apre mai?": "Perché il file non si apre mai?",
                "Qual'è il ⟦0⟧termine⟦1⟧ per la ⟦2⟧consegna⟦3⟧?": "Qual è il ⟦0⟧termine⟦1⟧ per la ⟦2⟧consegna⟦3⟧?",
                "Vedi anche ⟦0⟧ e ⟦1⟧ che non si apre mai.": "Vedi anche ⟦1⟧ e ⟦0⟧ che non si apre mai."}.get(text, text)
    note = tmp_path / "Lezione.md"
    note.write_text("---\ntitle: Perchè il file non si apre mai?\n---\n# Perchè il file non si apre mai?\n\n"
                    "- Qual'è il **termine** per la [consegna](https://x.it/perchè)?\n"
                    "```python\nprint('Perchè il file non si apre mai?')\n```\n"
                    "| Perchè il file non si apre mai? |\n"
                    "Vedi anche [[Perchè]] e `perchè` che non si apre mai.\n", encoding="utf-8")
    new, changes = docfix.correct_file(note, correct)
    text = new.decode("utf-8")
    assert "# Perché il file non si apre mai?" in text
    assert "- Qual è il **termine** per la [consegna](https://x.it/perchè)?" in text
    assert "title: Perchè" in text and "print('Perchè" in text and "| Perchè" in text  # front matter, code, tables
    assert "Vedi anche [[Perchè]] e `perchè`" in text  # the AI moved a link: the line stays as it was
    assert len(changes) == 2


def test_libreoffice_and_powerpoint_files(tmp_path):
    odt = tmp_path / "tema.odt"
    odt.write_bytes(_zip({"mimetype": "application/vnd.oasis.opendocument.text",
                          "content.xml": '<office:text><text:h text:outline-level="1">Perchè il file non si apre mai?</text:h>'
                                         '<text:p text:style-name="P1">Qual&apos;è il <text:span text:style-name="B">termine</text:span>'
                                         ' per la consegna?</text:p></office:text>'}))
    new, changes = docfix.correct_file(odt, fake_correct)
    xml = zipfile.ZipFile(io.BytesIO(new)).read("content.xml").decode()
    assert "Perché il file" in xml and 'Qual è il <text:span text:style-name="B">termine</text:span> per la consegna?' in xml
    assert len(changes) == 2
    pptx = tmp_path / "slide.pptx"
    pptx.write_bytes(_zip({"ppt/slides/slide2.xml": "<p:sld><a:p><a:r><a:t>Perchè il file non si apre mai?</a:t></a:r></a:p></p:sld>",
                           "ppt/slides/slide10.xml": "<p:sld><a:p><a:r><a:t>Ciao a tutti voi</a:t></a:r></a:p></p:sld>"}))
    new, changes = docfix.correct_file(pptx, fake_correct)
    assert "<a:t>Perché il file non si apre mai?</a:t>" in zipfile.ZipFile(io.BytesIO(new)).read("ppt/slides/slide2.xml").decode()


def test_wrong_concepts_found_in_files_are_reported(tmp_path):
    f = tmp_path / "appunti.txt"
    f.write_text("La fotosintesi avviene nei mitocondri.", encoding="utf-8")
    concepts = []
    new, changes = docfix.correct_file(f, lambda t: ("La fotosintesi avviene nei cloroplasti.",
                                                     [{"sbagliato": "mitocondri", "giusto": "cloroplasti", "perche": ""}]),
                                       concepts=concepts)
    assert new.decode() == "La fotosintesi avviene nei cloroplasti." and concepts[0]["giusto"] == "cloroplasti"
