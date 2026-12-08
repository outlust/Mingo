"""Converting files: the phrases, the data formats, images, the chain of steps, the chat flow."""
import json
import os
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from mingo.core.assistant import Assistant
from mingo.core.config import user_folders
from mingo.packages import conversions
from mingo.packages.conversions import data, engine
from mingo.understanding.router import route

NO_OFFICE = {"python", "pillow"}
WORD = {"python", "pillow", "word"}


# ---- what people say -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("text,query,to,kinds", [
    ("converti il contratto in pdf", "contratto", ".pdf", []),
    ("mi serve il preventivo in pdf per favore", "preventivo", ".pdf", []),
    ("modifica questo word in pdf", "", ".pdf", [".doc", ".docx", ".odt", ".rtf"]),
    ("fai diventare questo word un pdf", "", ".pdf", [".doc", ".docx", ".odt", ".rtf"]),
    ("converti da word a pdf", "", ".pdf", [".doc", ".docx", ".odt", ".rtf"]),
    ("trasforma clienti.csv in xml", "clienti.csv", ".xml", []),
    ("converti il csv clienti in json", "clienti", ".json", [".csv"]),
    ("salva il foglio excel budget come csv", "budget", ".csv", [".csv", ".ods", ".xls", ".xlsx"]),
    ("trasformami le slide della riunione in pdf", "riunione", ".pdf", [".odp", ".ppt", ".pptx"]),
    ("converti il pdf del verbale in word", "verbale", ".docx", [".pdf"]),
    ("converti logo.png in jpg", "logo.png", ".jpg", []),
    # the format said before the file, the name in quotes
    ("fammi il pdf della relazione", "relazione", ".pdf", []),
    ("converti in pdf la tesina", "tesina", ".pdf", []),
    ("da word a pdf il file relazione", "relazione", ".pdf", [".doc", ".docx", ".odt", ".rtf"]),
    ('converti il file "relazione" in un pdf', "relazione", ".pdf", []),
    # «file di», «documento di» before the format (seen on the real PC: «in un file di testo» asked which format)
    ('converti il file "tema storia" in un file di testo', "tema storia", ".txt", []),
    ("trasforma la relazione in un documento di word", "relazione", ".docx", []),
    ("converti in un file di testo la tesina", "tesina", ".txt", []),
])
def test_conversions_said_in_many_ways(text, query, to, kinds):
    intent = route(text)
    assert (intent.name, intent.args) == ("convert_file", {"query": query, "to": to, "kinds": kinds}), text


@pytest.mark.parametrize("text,name", [
    ("converti 10 miglia in km", "convert"),
    ("quanti euro sono 100 dollari", None),
    ("come faccio a convertire un word in pdf", "howto"),
    ("rendi più formale: ciao vieni domani", "write"),
    ("correggi il pdf del verbale", "correct_file"),
    ("voglio il pdf della bolletta", None),  # a file to find, not to make
    ("fai una foto dello schermo", "pc_do"),
])
def test_other_requests_are_not_conversions(text, name):
    intent = route(text)
    assert (intent.name if intent else None) != "convert_file", text
    if name:
        assert intent.name == name, text


@pytest.mark.parametrize("text", ["fammi un pdf", "cambia la lingua in inglese", "converti in pdf",
                                  "passa a word", "salva in pdf"])
def test_no_file_named_no_conversion(text):
    assert conversions.parse(text) is None, text


# ---- data: CSV, TSV, JSON, XML ---------------------------------------------------------------------------------------

def _csv(tmp_path, text: str, name="clienti.csv") -> Path:
    p = tmp_path / name
    p.write_bytes(text.encode("utf-8-sig"))
    return p


def test_italian_csv_to_json_keeps_numbers_right(tmp_path):
    src = _csv(tmp_path, "Nome;Città;Importo;Codice;Migliaia\nRossi;Verona;1200,50;00123;1.200\n"
                         "Bianchi;Milano;300;00456;2.500\n")
    out = engine.convert(src, ".json", NO_OFFICE)
    rows = json.loads(out.read_text(encoding="utf-8"))
    assert rows[0] == {"Nome": "Rossi", "Città": "Verona", "Importo": 1200.5, "Codice": "00123", "Migliaia": "1.200"}
    assert rows[1]["Importo"] == 300  # the whole column is numbers: every value is one


def test_csv_with_commas_and_quotes(tmp_path):
    src = _csv(tmp_path, 'nome,note\n"Rossi, Mario","dice ""ciao"""\n')
    rows = json.loads(engine.convert(src, ".json", NO_OFFICE).read_text(encoding="utf-8"))
    assert rows == [{"nome": "Rossi, Mario", "note": 'dice "ciao"'}]


def test_csv_to_xml_and_back(tmp_path):
    src = _csv(tmp_path, "Data di nascita;2024;Nome\n01/02/1990;sì;Anna\n")
    xml = engine.convert(src, ".xml", NO_OFFICE)
    root = ET.parse(xml).getroot()
    assert root.tag == "righe" and root[0].find("Data_di_nascita").text == "01/02/1990"
    assert root[0].find("_2024").text == "sì"  # a tag cannot start with a digit
    back = engine.convert(xml, ".csv", NO_OFFICE)
    assert back.name == "clienti (1).csv" and src.read_bytes().startswith(b"\xef\xbb\xbf")
    assert back.read_text(encoding="utf-8-sig").splitlines() == ["Data_di_nascita;_2024;Nome", "01/02/1990;sì;Anna"]


def test_json_tree_to_xml_and_xml_to_json(tmp_path):
    src = tmp_path / "ordine.json"
    src.write_text(json.dumps({"ordine": {"@id": "7", "cliente": "Rossi", "righe": [{"cod": "A1", "qta": 2},
                                                                                    {"cod": "B2", "qta": 1}]}}),
                   encoding="utf-8")
    xml = engine.convert(src, ".xml", NO_OFFICE)
    root = ET.parse(xml).getroot()
    assert root.tag == "ordine" and root.get("id") == "7" and [r.find("cod").text for r in root.findall("righe")] == ["A1", "B2"]
    again = json.loads(engine.convert(xml, ".json", NO_OFFICE).read_text(encoding="utf-8"))
    assert again["ordine"]["righe"][1] == {"cod": "B2", "qta": 1} and again["ordine"]["@id"] == "7"


def test_json_records_to_csv_flattens_nested_fields(tmp_path):
    src = tmp_path / "utenti.json"
    src.write_text(json.dumps({"totale": 2, "utenti": [{"nome": "Anna", "indirizzo": {"citta": "Roma"}, "tag": ["a", "b"]},
                                                       {"nome": "Luca", "email": "l@x.it"}]}), encoding="utf-8")
    lines = engine.convert(src, ".csv", NO_OFFICE).read_text(encoding="utf-8-sig").splitlines()
    assert lines == ["nome;indirizzo.citta;tag;email", "Anna;Roma;a, b;", "Luca;;;l@x.it"]


def test_broken_json_says_why(tmp_path):
    src = tmp_path / "rotto.json"
    src.write_text("{ non è json", encoding="utf-8")
    with pytest.raises(engine.CannotConvert, match="JSON non è valido"):
        engine.convert(src, ".csv", NO_OFFICE)
    assert not (tmp_path / "rotto.csv").exists()  # nothing half written


# ---- images ------------------------------------------------------------------------------------------------------------

def test_images_between_formats_and_to_pdf(tmp_path):
    from PIL import Image

    src = tmp_path / "logo.png"
    Image.new("RGBA", (40, 30), (255, 0, 0, 0)).save(src)  # fully transparent
    jpg = engine.convert(src, ".jpg", NO_OFFICE)
    with Image.open(jpg) as img:
        assert img.format == "JPEG" and img.getpixel((5, 5))[0] > 240 and img.getpixel((5, 5))[1] > 240  # white
    assert engine.convert(src, ".pdf", NO_OFFICE).read_bytes().startswith(b"%PDF")
    with Image.open(engine.convert(src, ".ico", NO_OFFICE)) as img:
        assert img.format == "ICO"


# ---- the map of the steps ------------------------------------------------------------------------------------------------

def test_the_best_engine_is_chosen_and_steps_are_chained():
    assert [e.engine for e in engine.route(".docx", ".pdf", WORD)] == ["word"]
    assert [e.engine for e in engine.route(".pdf", ".docx", WORD)] == ["word"]
    assert {e.engine for e in engine.route(".pdf", ".docx", NO_OFFICE)} == {"python"}  # only the text, but it works
    assert [e.engine for e in engine.route(".csv", ".json", WORD)] == ["python"]  # no program for what Python does
    xlsx_to_xml = engine.route(".xlsx", ".xml", {"python", "excel"})
    assert [(e.engine, e.target) for e in xlsx_to_xml] == [("excel", ".csv"), ("python", ".xml")]
    assert engine.route(".docx", ".pdf", NO_OFFICE) is None
    assert engine.route(".mp4", ".mp3", WORD | {"excel", "powerpoint", "libreoffice"}) is None


def test_what_is_missing_is_said(tmp_path, monkeypatch):
    src = tmp_path / "lettera.docx"
    src.write_bytes(b"x")
    monkeypatch.setattr(engine, "available_engines", lambda: set(NO_OFFICE))
    with pytest.raises(engine.CannotConvert, match="serve Word"):
        engine.convert(src, ".pdf")
    with pytest.raises(engine.CannotConvert, match="già un file Word"):
        engine.convert(src, ".docx")
    video = tmp_path / "ferie.mp4"
    video.write_bytes(b"x")
    with pytest.raises(engine.CannotConvert, match="non so convertire"):
        engine.convert(video, ".mp3")


def test_a_failing_program_leaves_no_file_and_says_who(tmp_path, monkeypatch):
    src = tmp_path / "lettera.docx"
    src.write_bytes(b"x")

    def broken(a, b):
        raise OSError("COM non risponde")
    monkeypatch.setattr(engine, "word", broken)
    with pytest.raises(engine.CannotConvert, match="Word non è riuscito"):
        engine.convert(src, ".pdf", WORD)
    assert sorted(p.name for p in tmp_path.iterdir() if p.is_file()) == ["lettera.docx"]


# ---- in the chat ------------------------------------------------------------------------------------------------------------

def _assistant(monkeypatch):
    a = Assistant()
    monkeypatch.setattr(engine, "available_engines", lambda: set(NO_OFFICE))
    a.index.build()
    return a


def test_one_file_found_is_converted_at_once(monkeypatch):
    src = user_folders()["Documenti"] / "clienti.csv"
    src.write_bytes("Nome;Importo\nRossi;10\n".encode("utf-8-sig"))
    a = _assistant(monkeypatch)
    out = a.handle("trasforma il csv clienti in json")
    assert out["kind"] == "ok" and "clienti.json" in out["text"] and "L'originale non l'ho toccato" in out["text"]
    assert json.loads((src.parent / "clienti.json").read_text(encoding="utf-8")) == [{"Nome": "Rossi", "Importo": 10}]
    assert src.read_bytes() == "Nome;Importo\nRossi;10\n".encode("utf-8-sig")


def test_the_original_is_converted_not_its_pdf(monkeypatch):
    # seen on the real PC: after «converti in pdf», «in un file di testo» took the PDF made from it (lines joined)
    from mingo.tools import docfix

    docs = user_folders()["Documenti"]
    (docs / "tema storia.docx").write_bytes(docfix.minimal_docx(["La Rivoluzione francese", "iniziata nel 1789"]))
    (docs / "tema storia.pdf").write_bytes(b"%PDF-1.4 the printout of the docx")
    os.utime(docs / "tema storia.pdf", (time.time() + 60,) * 2)  # made after it
    a = _assistant(monkeypatch)
    out = a.handle('converti il file "tema storia" in un file di testo')
    assert out["kind"] == "ok", out["text"]
    assert (docs / "tema storia.txt").read_text(encoding="utf-8-sig") == "La Rivoluzione francese\niniziata nel 1789\n"


def test_this_kind_of_file_offers_the_last_ones_changed(monkeypatch):
    docs = user_folders()["Documenti"]
    for i, name in enumerate(["vecchio.csv", "nuovo.csv"]):
        (docs / name).write_text("a;b\n1;2\n", encoding="utf-8")
        os.utime(docs / name, (time.time() - 100 + i * 50,) * 2)
    a = _assistant(monkeypatch)
    out = a.handle("converti questo csv in xml")
    items = [b for b in out["blocks"] if b.get("type") == "list"][0]["items"]
    assert out["text"] == "Quale file converto in XML?" and [i["title"] for i in items] == ["nuovo.csv", "vecchio.csv"]
    button = items[0]["buttons"][0]
    assert button["action"] == "convert_file" and button["args"]["to"] == ".xml"
    done = a.act("convert_file", button["args"])
    assert done["kind"] == "ok" and (docs / "nuovo.xml").exists()


def test_a_conversion_that_needs_office_says_so(monkeypatch):
    (user_folders()["Documenti"] / "lettera.docx").write_bytes(b"x")
    a = _assistant(monkeypatch)
    out = a.handle("converti la lettera in pdf")
    assert out["kind"] == "warn" and "Ho trovato «lettera.docx», ma" in out["text"] and "serve Word" in out["text"]


def test_only_files_of_your_folders(tmp_path, monkeypatch):
    outside = tmp_path / "fuori.csv"
    outside.write_text("a;b\n1;2\n", encoding="utf-8")
    a = _assistant(monkeypatch)
    out = a.act("convert_file", {"path": str(outside), "to": ".json"})
    assert out["kind"] == "warn" and not (tmp_path / "fuori.json").exists()


def test_the_ai_fallback_can_convert(monkeypatch):
    (user_folders()["Documenti"] / "listino.csv").write_text("a;b\n1;2\n", encoding="utf-8")
    a = _assistant(monkeypatch)
    assert "convert_file" in [s.id for s in __import__("mingo.understanding.catalog", fromlist=["x"]).available(a)]
    out = conversions.do_convert_file(a, text="il listino lo voglio in json")
    assert out["kind"] == "ok" and (user_folders()["Documenti"] / "listino.json").exists()
