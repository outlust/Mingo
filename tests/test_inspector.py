"""The inspector (mingo/tools/inspector.py): what a file really is, and what a document is about.

Used by the security check (a program dressed as a PDF), by the text extraction (PDFs pypdf cannot read) and by
the tidy-up (bills, invoices, pay slips recognised from their content, renamed with the date written inside).
"""
import os
import time
from pathlib import Path

import pytest

from mingo.core.assistant import Assistant
from mingo.core.config import user_folders
from mingo.packages.files import organize, user_style
from mingo.tools import security
from mingo.tools.inspector import inspect_deep_document, inspect_packet

PROGRAM = b"MZ\x90\x00" + b"\x00" * 56 + b"\x40\x00\x00\x00" + b"PE\x00\x00" + b"\x00" * 300
WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 40
BILL = ("Enel Energia S.p.A. - Bolletta luce. Periodo di fornitura marzo 2024. Codice POD IT001E12345678. "
        "Data emissione 15/03/2024. Fattura n. 123456789. Totale da pagare: 84,30 euro.")
PAY_SLIP_MARCH = "Busta paga - Cedolino di marzo 2024. Retribuzione netta 1.450,00 euro. Trattenute INPS."


def _old(path: Path, content: bytes, days: float = 3) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    past = time.time() - days * 86400
    os.utime(path, (past, past))
    return path


# ---- what a file really is (security) ------------------------------------------------------------------------------

def test_a_program_dressed_as_a_pdf_is_a_danger(tmp_path):
    fake = tmp_path / "fattura marzo.pdf"
    fake.write_bytes(PROGRAM)
    assert inspect_packet(fake).pericoloso
    result = security.check_file(fake)
    assert result["level"] == "pericolo" and any("in realtà è un programma" in r for r in result["reasons"])


def test_a_photo_of_another_format_is_only_noted(tmp_path):
    photo = tmp_path / "vacanze.png"
    photo.write_bytes(WEBP)
    result = security.check_file(photo)
    assert result["level"] == "attenzione" and any("dentro c'è altro" in r for r in result["reasons"])


@pytest.mark.parametrize("name,content", [
    ("Main.java", b"public class Main { static void main(String[] a) { } }\n"),  # measured: read as Python
    ("note.txt", b"# Titolo\n\n- uno\n- due\n"),  # Markdown in a .txt: text all the same
    ("dati.csv", b"nome;eta\nAnna;30\n"),
    ("setup.tmp", PROGRAM),  # an installer's temporary file: normal, not dressed as a document
])
def test_text_of_another_kind_and_normal_files_are_not_warnings(tmp_path, name, content):
    f = tmp_path / name
    f.write_bytes(content)
    assert security.check_file(f)["reasons"] == ["Non vedo segnali di pericolo in questo file."], name


# ---- what a document is about -----------------------------------------------------------------------------------------

def test_a_bill_with_a_generic_name_is_recognised(tmp_path):
    f = tmp_path / "scan_001.txt"
    f.write_text(BILL, encoding="utf-8")
    r = inspect_deep_document(f, text=BILL)
    assert (r.sottocartella, r.fornitore, r.data_doc) == ("Bollette", "Enel Energia", "2024-03-15")
    assert r.nome_ordinato == "Bolletta_Enel_Energia_2024-03-15_n123456789.txt"


def test_dates_are_never_invented(tmp_path):
    f = tmp_path / "doc.txt"
    f.write_text("x", encoding="utf-8")
    assert inspect_deep_document(f, text=PAY_SLIP_MARCH).nome_ordinato == "Cedolino_2024-03.txt"
    undated = inspect_deep_document(f, text="Busta paga. Retribuzione netta. Trattenute INPS.")
    assert undated.data_doc is None and undated.nome_ordinato == "Cedolino.txt"  # not today, not the file's date


# ---- the tidy-up ----------------------------------------------------------------------------------------------------

def test_tidy_name_keeps_the_extension_and_the_person_style():
    spaces, underscores = user_style.UserOrderProfile(prefers_spaces=True), user_style.UserOrderProfile(prefers_spaces=False)
    pdf = Path("scan_001.pdf")
    assert organize.tidy_name(pdf, "Bolletta_Enel_2024-03-15.pdf", spaces) == "Bolletta Enel 2024-03-15.pdf"
    assert organize.tidy_name(pdf, "Bolletta_Enel_2024-03-15.pdf", underscores) == "Bolletta_Enel_2024-03-15.pdf"
    assert organize.tidy_name(pdf, "Fattura_Rossi_2024-01-02.exe", spaces) == "Fattura Rossi 2024-01-02.pdf"
    assert organize.tidy_name(pdf, "Fattura: <a|b>.pdf", spaces) == "Fattura ab.pdf"  # no character Windows refuses
    assert organize.tidy_name(pdf, "", spaces) is None


def test_a_bill_is_moved_renamed_and_the_undo_puts_back_its_name():
    downloads = user_folders()["Download"]
    _old(downloads / "scan_001.txt", BILL.encode("utf-8"))
    a = Assistant()
    reply = a.handler("organize")("Download")
    assert "scan_001.txt → Bolletta Enel Energia 2024-03-15 n123456789.txt" in str(reply)  # the rename is shown first
    plan = reply["blocks"][-1]["buttons"][0]["args"]["plan"]
    done = a.act("organize_apply", {"plan": plan})
    moved = user_folders()["Documenti"] / "Bollette" / "Bolletta Enel Energia 2024-03-15 n123456789.txt"
    assert moved.read_text(encoding="utf-8") == BILL and not (downloads / "scan_001.txt").exists()
    undo = next(b for blk in done["blocks"] for b in blk.get("buttons", []) if b["action"] == "undo")
    a.act("undo", undo["args"])
    assert (downloads / "scan_001.txt").read_text(encoding="utf-8") == BILL and not moved.exists()


def test_a_pay_slip_with_no_date_keeps_its_name():
    downloads = user_folders()["Download"]
    _old(downloads / "documento_rossi_aprile.txt", b"Busta paga. Retribuzione netta. Trattenute INPS. Competenze.")
    plan = organize.plan_by_topic(downloads, profile=user_style.UserOrderProfile())
    item = next(i for i in plan["items"] if i["name"] == "documento_rossi_aprile.txt")
    assert item["label"] == "Lavoro" and item["new_name"] is None


def test_what_the_inspector_does_not_know_is_not_put_in_lavoro():
    downloads = user_folders()["Download"]
    _old(downloads / "varie.txt", b"Lista della spesa: pane, latte, uova. Ricordarsi il regalo per Giulia.")
    plan = organize.plan_by_topic(downloads, profile=user_style.UserOrderProfile())
    assert "varie.txt" in plan["left"] and not plan["items"]


def test_a_folder_the_person_already_uses_wins():
    docs = user_folders()["Documenti"]
    for i in range(3):
        _old(docs / "Condominio" / f"verbale assemblea condominio {i}.pdf", b"x")
    downloads = user_folders()["Download"]
    _old(downloads / "verbale condominio dicembre.pdf", b"x")
    plan = organize.plan_by_topic(downloads, profile=user_style.learn_user_order())
    item = next(i for i in plan["items"] if i["name"] == "verbale condominio dicembre.pdf")
    assert (item["dest"], item["how"]) == (str(docs / "Condominio"), "stile utente")


def test_a_broken_inspector_never_stops_the_tidy_up(monkeypatch, caplog):
    import mingo.tools.inspector as inspector

    def broken(*a, **k):
        raise RuntimeError("guasto")
    monkeypatch.setattr(inspector, "inspect_deep_document", broken)
    downloads = user_folders()["Download"]
    _old(downloads / "scan_002.txt", BILL.encode("utf-8"))
    plan = organize.plan_by_topic(downloads, profile=user_style.UserOrderProfile())
    assert [(i["label"], i["new_name"]) for i in plan["items"]] == [("Bollette", None)]  # from its words, as before
    assert "the inspector could not read scan_002.txt" in caplog.text  # and the fault is in the log
