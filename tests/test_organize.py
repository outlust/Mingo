import json
import os
import time
import zipfile
from pathlib import Path

import pytest

from mingo.core.assistant import Assistant
from mingo.core.config import user_folders
from mingo.core.memory import Memory
from mingo.packages.files import organize
from mingo.tools.textract import extract_text


def _old(path: Path, content: bytes = b"x" * 100, days: float = 1) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    past = time.time() - days * 86400
    os.utime(path, (past, past))
    return path


def _pdf_with_text(text: str) -> bytes:
    """Smallest valid PDF with one line of text (no external tools)."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out


def _docx_with_text(text: str) -> bytes:
    import io

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", f"<w:document><w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>")
    return buf.getvalue()


@pytest.mark.parametrize("name,topic", [
    ("bolletta_enel_agosto.pdf", "Bollette"),
    ("Estratto Conto Intesa Sanpaolo 2026.pdf", "Banca e pagamenti"),
    ("CV_Mario_Rossi.docx", "Lavoro"),
    ("referto analisi del sangue.pdf", "Salute"),
    ("carta d'identità fronte.jpg", "Documenti personali"),
    ("biglietto trenitalia roma.pdf", "Viaggi"),
    ("scontrino_garanzia_frigo.jpg", "Acquisti e garanzie"),
    ("bollo-auto-2026.pdf", "Auto e trasporti"),
])
def test_topics_from_file_names(name, topic):
    assert organize.topic_by_keywords(Path(name).stem)[0] == topic


def test_photo_year_from_name_exif_or_date(tmp_path):
    from PIL import Image

    assert organize.photo_year(Path("IMG_20240812_mare.jpg"), time.time()) == 2024
    assert organize.photo_year(Path("WhatsApp Image 2023-05-01 at 10.02.jpeg"), time.time()) == 2023
    shot = tmp_path / "foto.jpg"
    img = Image.new("RGB", (4, 4))
    exif = img.getexif()
    exif[306] = "2019:07:14 10:00:00"
    img.save(shot, exif=exif)
    assert organize.photo_year(shot, time.time()) == 2019
    assert organize.photo_year(tmp_path / "x.png", 0) == time.localtime(0).tm_year


def test_unrelated_names_are_not_guessed():
    assert organize.topic_by_keywords("Tim Burton intervista")[0] is None
    assert organize.topic_by_keywords("documento senza nome 3")[0] is None


def test_text_is_read_from_pdf_and_docx(tmp_path):
    pdf = tmp_path / "scan001.pdf"
    pdf.write_bytes(_pdf_with_text("Enel Energia bolletta luce kWh consumati"))
    assert "bolletta" in extract_text(pdf).lower()
    docx = tmp_path / "doc1.docx"
    docx.write_bytes(_docx_with_text("Referto della visita medica"))
    assert "Referto" in extract_text(docx)


def test_plan_by_topic_end_to_end():
    downloads = user_folders()["Download"]
    docs = user_folders()["Documenti"]
    _old(downloads / "bolletta_enel_agosto.pdf")
    _old(downloads / "scan0042.pdf", _pdf_with_text("Estratto conto corrente IBAN bonifico"))
    _old(downloads / "IMG_20240512.jpg")
    _old(downloads / "Screenshot 2026-10-24.png")
    _old(downloads / "film.mp4")
    _old(downloads / "documento misterioso.pdf", _pdf_with_text("Lorem ipsum dolor sit amet"))
    _old(downloads / "setup_chrome.exe")
    (downloads / "appena_scaricato_bolletta.pdf").write_bytes(b"x")

    plan = organize.plan_by_topic(downloads)
    dest = {i["name"]: Path(i["dest"]) for i in plan["items"]}
    assert dest["bolletta_enel_agosto.pdf"] == docs / "Bollette"
    assert dest["scan0042.pdf"] == docs / "Banca e pagamenti"
    assert dest["IMG_20240512.jpg"].parent == user_folders()["Immagini"]
    assert dest["Screenshot 2026-10-24.png"] == user_folders()["Immagini"] / "Screenshots"  # Windows' own folder
    assert dest["film.mp4"] == user_folders()["Video"]
    assert plan["left"] == ["documento misterioso.pdf"]
    assert plan["installers"] == 1
    assert "appena_scaricato_bolletta.pdf" not in dest
    rows = organize.summarize(plan)
    assert rows[0]["count"] >= 1 and "›" in rows[0]["dest"]


def test_ai_is_used_only_when_unsure():
    downloads = user_folders()["Download"]
    _old(downloads / "bolletta_a2a.pdf")
    _old(downloads / "documento 7.pdf", _pdf_with_text("Gentile cliente le confermiamo la prenotazione del tavolo"))
    calls = []

    class FakeLLM:
        def chat(self, system, user, **kw):
            calls.append(user)
            return json.dumps({"categoria": "Viaggi"})

    plan = organize.plan_by_topic(downloads, llm=FakeLLM())
    assert len(calls) == 1 and "documento 7.pdf" in calls[0]
    how = {i["name"]: i["how"] for i in plan["items"]}
    assert how == {"bolletta_a2a.pdf": "nome", "documento 7.pdf": "IA"}


def test_remembered_place_wins(tmp_path):
    downloads = user_folders()["Download"]
    _old(downloads / "bolletta_iren.pdf")
    memory = Memory()
    destination = tmp_path / "casa" / "Bollette"
    memory.remember_place("bollette", destination)
    plan = organize.plan_by_topic(downloads, memory=memory)
    assert Path(plan["items"][0]["dest"]) == destination


def test_only_a_place_with_the_same_name_wins(tmp_path):
    memory = Memory()
    memory.remember_place("documenti dell'auto", tmp_path / "Auto")
    memory.remember_place("foto della casa al mare", tmp_path / "Mare")
    assert organize.topic_destination("Documenti personali", memory) == user_folders()["Documenti"] / "Documenti personali"
    assert organize.topic_destination("Casa", memory) == user_folders()["Documenti"] / "Casa"
    memory.remember_place("casa", tmp_path / "Casa")
    assert organize.topic_destination("Casa", memory) == tmp_path / "Casa"


def test_organize_command_and_undo():
    downloads = user_folders()["Download"]
    _old(downloads / "bolletta_enel.pdf")
    assistant = Assistant()
    reply = assistant.handler("organize")("Download")
    assert "Bollette" in reply["blocks"][0]["items"][0]["title"]
    plan_id = reply["blocks"][-1]["buttons"][0]["args"]["plan"]
    done = assistant.act("organize_apply", {"plan": plan_id})
    assert (user_folders()["Documenti"] / "Bollette" / "bolletta_enel.pdf").exists()
    undo = next(b for blk in done["blocks"] for b in blk.get("buttons", []) if b["action"] == "undo")
    assistant.act("undo", undo["args"])
    assert (downloads / "bolletta_enel.pdf").exists()


def test_quick_button_tidies_downloads_desktop_and_documents_with_one_undo():
    folders = user_folders()
    downloads, desktop, docs = folders["Download"], folders["Desktop"], folders["Documenti"]
    _old(downloads / "bolletta_enel.pdf")
    _old(desktop / "estratto conto marzo.pdf")
    _old(desktop / "Mingo.lnk")
    _old(docs / "referto visita.pdf")
    (docs / "Lavoro").mkdir()
    _old(docs / "Lavoro" / "bolletta_vecchia.pdf")  # sub-folders the user made are left alone
    assistant = Assistant()
    task = next(t for t in assistant.home()["tasks"] if t["icon"] == "tidy")
    reply = assistant.handle(task["text"])
    assert "«Download», «Desktop» e «Documenti»" in reply["text"]
    plan_id = reply["blocks"][-1]["buttons"][0]["args"]["plan"]

    done = assistant.act("organize_apply", {"plan": plan_id})
    assert "3 file" in done["text"]
    assert (docs / "Bollette" / "bolletta_enel.pdf").exists()
    assert (desktop / "Banca e pagamenti" / "estratto conto marzo.pdf").exists()
    assert (docs / "Salute" / "referto visita.pdf").exists()
    assert (desktop / "Mingo.lnk").exists() and (docs / "Lavoro" / "bolletta_vecchia.pdf").exists()

    undo = next(b for blk in done["blocks"] for b in blk.get("buttons", []) if b["action"] == "undo")
    assistant.act("undo", undo["args"])
    assert (downloads / "bolletta_enel.pdf").exists()
    assert (desktop / "estratto conto marzo.pdf").exists()
    assert (docs / "referto visita.pdf").exists()


def test_files_already_in_their_place_are_not_renamed():
    videos = user_folders()["Video"]
    _old(videos / "film.mp4")
    memory = Memory()
    memory.remember_place("bollette", user_folders()["Download"])
    _old(user_folders()["Download"] / "bolletta_enel.pdf")
    assert organize.plan_by_topic(videos)["items"] == []
    assert organize.plan_by_topic(user_folders()["Download"], memory=memory)["items"] == []
