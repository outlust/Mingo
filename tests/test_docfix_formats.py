"""Correcting Excel, LibreOffice Calc and Impress files in place, and PDFs into a new Word file."""
import io
import os
import time
import zipfile

import pytest

from mingo.core.assistant import Assistant
from mingo.core.config import user_folders
from mingo.packages import documents
from mingo.tools import docfix
from mingo.understanding.router import route

WRONG = "Domani ci vediamo a lle 5 davanti al uffico."
RIGHT = "Domani ci vediamo alle 5 davanti all'ufficio."


def fake_correct(text: str) -> str:
    return text.replace(WRONG, RIGHT)


def _zip(parts: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, xml in parts.items():
            z.writestr(name, xml)
    return buf.getvalue()


def _xlsx(strings: list[str]) -> bytes:
    """An Excel file: the text of the cells is in the shared strings; the second one in two pieces, one bold."""
    items = []
    for s in strings:
        if " a lle " in s:
            head, tail = s.split(" a lle ", 1)
            items.append(f'<si><r><rPr><b/></rPr><t xml:space="preserve">{head} </t></r><r><t>a lle {tail}</t></r></si>')
        else:
            items.append(f"<si><t>{s}</t></si>")
    shared = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><sst xmlns="http://schemas.openxmlformats.org/'
              f'spreadsheetml/2006/main" count="{len(strings)}" uniqueCount="{len(strings)}">{"".join(items)}</sst>')
    return _zip({"[Content_Types].xml": "<Types/>", "xl/sharedStrings.xml": shared,
                 "xl/worksheets/sheet1.xml": "<worksheet><sheetData/></worksheet>"})


def _shared(data: bytes) -> str:
    return zipfile.ZipFile(io.BytesIO(data)).read("xl/sharedStrings.xml").decode()


def _open_document(kind: str, text: str) -> bytes:
    body = {"spreadsheet": f"<table:table><table:table-row><table:table-cell><text:p>{text}</text:p>"
                           "</table:table-cell></table:table-row></table:table>",
            "presentation": f"<draw:page><draw:frame><draw:text-box><text:p>{text}</text:p></draw:text-box></draw:frame>"
                            "</draw:page>"}[kind]
    xml = ('<?xml version="1.0" encoding="UTF-8"?><office:document-content '
           'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
           'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
           'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
           'xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0">'
           f"<office:body><office:{kind}>{body}</office:{kind}></office:body></office:document-content>")
    return _zip({"mimetype": f"application/vnd.oasis.opendocument.{kind}", "content.xml": xml})


def _pdf(lines: list[str]) -> bytes:
    """A real one-page PDF with these lines of text (Helvetica), built by hand."""
    def esc(t: str) -> str:
        return t.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = "BT /F1 11 Tf 14 TL 50 780 Td " + " ".join(f"({esc(t)}) Tj T*" for t in lines) + " ET"
    stream_bytes = stream.encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length " + str(len(stream_bytes)).encode() + b" >>\nstream\n" + stream_bytes + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


PDF_LINES = [
    "Questo verbale riassume la riunione del gruppo di lavoro di oggi e tutte le",
    "decisioni che abbiamo preso insieme.",
    WRONG,
    "Porta il preventivo firmato e la lista dei fornitori da chiamare la settimana",
    "prossima per le consegne di gennaio.",
]


# ---- Excel ---------------------------------------------------------------------------------------------------

def test_excel_cells_are_corrected_keeping_bold_pieces(tmp_path):
    f = tmp_path / "budget.xlsx"
    f.write_bytes(_xlsx(["Totale", WRONG, "Note per il commercialista sulle spese di marzo"]))
    new, changes = docfix.correct_file(f, fake_correct)
    assert changes == [(WRONG, RIGHT)]
    xml = _shared(new)
    assert "<b/>" in xml and "alle 5 davanti all&#x27;ufficio." not in xml  # quotes are not escaped needlessly
    assert "".join(__import__("re").findall(r"<t[^>]*>(.*?)</t>", xml.split("<si>")[2])) == RIGHT
    assert "<si><t>Totale</t></si>" in xml  # one word: not worth checking, never touched
    names = zipfile.ZipFile(io.BytesIO(new)).namelist()
    assert "xl/worksheets/sheet1.xml" in names  # the rest of the file is copied as it was


def test_excel_with_nothing_to_fix_is_left_alone(tmp_path):
    f = tmp_path / "numeri.xlsx"
    original = _xlsx(["Gennaio", "Febbraio", "Le spese sono state approvate dal responsabile"])
    f.write_bytes(original)
    assert docfix.correct_file(f, fake_correct) == (original, [])


# ---- LibreOffice Calc and Impress ------------------------------------------------------------------------------

@pytest.mark.parametrize("ext,kind", [(".ods", "spreadsheet"), (".odp", "presentation")])
def test_libreoffice_calc_and_impress(tmp_path, ext, kind):
    f = tmp_path / f"file{ext}"
    f.write_bytes(_open_document(kind, WRONG))
    new, changes = docfix.correct_file(f, fake_correct)
    assert changes == [(WRONG, RIGHT)]
    assert RIGHT.replace("'", "'") in zipfile.ZipFile(io.BytesIO(new)).read("content.xml").decode()


# ---- PDF -------------------------------------------------------------------------------------------------------

def test_pdf_lines_become_paragraphs(tmp_path):
    f = tmp_path / "verbale.pdf"
    f.write_bytes(_pdf(PDF_LINES))
    assert docfix.pdf_paragraphs(f) == [
        "Questo verbale riassume la riunione del gruppo di lavoro di oggi e tutte le decisioni che abbiamo preso insieme.",
        WRONG,
        "Porta il preventivo firmato e la lista dei fornitori da chiamare la settimana prossima per le consegne di gennaio.",
    ]


def test_pdf_becomes_a_corrected_word_file_and_the_pdf_is_untouched(monkeypatch):
    pdf = user_folders()["Documenti"] / "verbale riunione.pdf"
    original = _pdf(PDF_LINES)
    pdf.write_bytes(original)
    past = time.time() - 60
    os.utime(pdf, (past, past))
    a = Assistant()
    monkeypatch.setattr(a.llm, "ensure_running", lambda: None)
    monkeypatch.setattr(documents, "fix", lambda core, text: (fake_correct(text), []) if fake_correct(text) != text else None)
    a.index.build()

    preview = a.handle("correggi il pdf verbale riunione")
    assert "non si può correggere dentro" in preview["text"] and "verbale riunione (corretto).docx" in preview["text"]
    plan = next(b["args"]["plan"] for blk in preview["blocks"] for b in blk.get("buttons", []) if b["action"] == "apply_file_fix")
    done = a.act("apply_file_fix", {"plan": plan})
    out = pdf.with_name("verbale riunione (corretto).docx")
    assert out.exists() and pdf.read_bytes() == original
    xml = zipfile.ZipFile(out).read("word/document.xml").decode()
    assert "all&#x27;ufficio" in xml or "all'ufficio" in xml
    assert 'w:val="it-IT"' in xml and "decisioni che abbiamo preso insieme." in xml
    assert "Il PDF non l'ho toccato" in done["text"]

    again = a.act("apply_file_fix", {"plan": a.make_plan("docfix", path=str(pdf), data=b"x", mtime=pdf.stat().st_mtime,
                                                          out=str(out))})
    assert "(corretto) (" in again["text"] or "(corretto)" in again["text"]
    assert out.read_bytes() != b"x"  # a second copy never overwrites the first one


def test_a_scanned_pdf_says_why(monkeypatch):
    pdf = user_folders()["Documenti"] / "scansione.pdf"
    pdf.write_bytes(_pdf([]))
    a = Assistant()
    monkeypatch.setattr(a.llm, "ensure_running", lambda: None)
    out = a.act("correct_file", {"path": str(pdf)})
    assert out["kind"] == "warn" and "scansione" in out["text"]


def test_the_word_file_opens_as_a_word_document():
    data = docfix.minimal_docx(["Primo paragrafo con <tag> & simboli.", "Secondo."])
    z = zipfile.ZipFile(io.BytesIO(data))
    assert {"[Content_Types].xml", "_rels/.rels", "word/document.xml"} <= set(z.namelist())
    assert "&lt;tag&gt; &amp; simboli." in z.read("word/document.xml").decode()
    # today's Word, not «Modalità compatibilità» (seen in Word on the real PC)
    assert 'w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word" w:val="15"' in \
        z.read("word/settings.xml").decode()
    assert 'Target="settings.xml"' in z.read("word/_rels/document.xml.rels").decode()


# ---- what people say ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("text,query", [
    ("correggi budget.xlsx", "budget.xlsx"),
    ("correggi il file verbale.pdf", "verbale.pdf"),
    ("correggi il pdf del verbale", "verbale"),
    ("correggi l'excel delle spese", "spese"),
    ("correggi la presentazione vendite", "vendite"),
    ("correggi il foglio excel budget", "budget"),
    ("correggi il powerpoint della riunione", "riunione"),
    ("controlla gli errori nel pdf contratto", "contratto"),
    ("correggi gli errori nella presentazione vendite", "vendite"),
])
def test_router_new_formats(text, query):
    assert (route(text).name, route(text).args) == ("correct_file", {"query": query}), text
