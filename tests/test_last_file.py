"""«trasforma il file appunti in un word» › «ora trasformalo in uno schema»: «-lo» is that Word file, not the
window used last (it was the terminal). The conversation remembers it; the chat's bin forgets it."""
import json
import time

from mingo.core import config
from mingo.packages.documents import office
from mingo.tools import docfix
from mingo.understanding import context


def _assistant():
    from mingo.core.assistant import Assistant
    return Assistant()


def _answer_about(path: str) -> dict:
    return {"text": "Fatto: ho creato «appunti.docx».", "blocks": [{"type": "buttons", "buttons": [
        {"label": "Apri il file", "action": "open_file", "args": {"path": path}}]}]}


def _doc():
    desktop = config.user_folders()["Desktop"]
    desktop.mkdir(parents=True, exist_ok=True)
    doc = desktop / "appunti.docx"
    doc.write_bytes(docfix.minimal_docx(["La fotosintesi avviene nei cloroplasti.", "Il ciclo dell'acqua ha quattro fasi."]))
    return doc


def test_the_conversation_remembers_the_files_and_forgets_them():
    doc = _doc()
    c = context.Conversation()
    c.add("trasforma il file appunti in un word", _answer_about(str(doc)), "convert_file")
    assert c.latest_file() == str(doc)
    text = c.describe()
    assert "trasforma il file appunti in un word" in text and "1. appunti.docx" in text
    c.updated = time.time() - 3600  # an hour without a word: «-lo» does not mean it any more
    assert c.latest_file() is None and c.empty()


def test_the_chat_bin_forgets_the_conversation():
    a = _assistant()
    a.conversation.add("x", _answer_about(str(_doc())), "convert_file")
    a.act("clear_context", {})
    assert a.conversation.empty()


def test_requests_that_lean_on_the_conversation():
    for text in ("correggilo", "trasformalo in uno schema", "leggimelo", "convertilo in pdf", "aprilo",
                 "e quello di prima?", "fai lo stesso con l'altro", "mandala anche a me", "lo apri?", "me la mandi?"):
        assert context.refers(text), text
    for text in ("trova la bolletta della luce", "che tempo fa a Verona", "alza il volume",
                 "chi ha scritto la divina commedia?"):  # «la» mid-sentence is «the», not «it»
        assert not context.refers(text), text


def test_transform_it_asks_about_the_file_just_made(monkeypatch):
    from mingo.packages import documents

    doc = _doc()
    a = _assistant()
    a.conversation.add("trasforma il file appunti in un word", _answer_about(str(doc)), "convert_file")
    monkeypatch.setattr(a.llm, "status", lambda: {"state": "ready"})
    out = documents.do_doc_work(a, "outline", it=True)
    assert "appunti.docx" in out["text"]
    yes = out["blocks"][0]["buttons"][0]
    assert yes["action"] == "doc_run" and yes["args"]["path"] == str(doc)


def test_the_ai_picks_the_file_of_the_conversation(monkeypatch):
    """«correggilo»: the AI reads the conversation and says «file 1»; Mingo corrects that very file."""
    doc = _doc()
    a = _assistant()
    a.conversation.add("trasforma il file appunti in un word", _answer_about(str(doc)), "convert_file")
    seen = {}

    def chat(system, user, **kw):
        seen["system"], seen["schema"] = system, kw.get("schema")
        return json.dumps({"intent": "correct_file", "arg": "", "file": 1})
    monkeypatch.setattr(a.llm, "status", lambda: {"state": "ready"})
    monkeypatch.setattr(a.llm, "chat", chat)
    ran = {}
    monkeypatch.setattr(a, "act", lambda name, args: ran.update(name=name, args=args) or {"text": "ok", "blocks": []})
    a.handle("correggilo")
    assert "1. appunti.docx" in seen["system"] and "file" in seen["schema"]["properties"]
    assert ran == {"name": "correct_file", "args": {"path": str(doc)}}


def test_a_word_file_becomes_an_outline_in_word(monkeypatch):
    from mingo.packages import documents
    from mingo.packages.documents import review

    doc = _doc()
    seen = {}

    def outline(llm, text, correct=None):
        seen["text"] = text
        return {"sezioni": [{"titolo": "Scienze", "punti": [{"testo": "La fotosintesi", "dettagli": []}]}], "correzioni": []}
    monkeypatch.setattr(review, "outline", outline)
    done = documents.doc_file(_assistant(), "outline", doc)
    assert seen["text"].split("\n") == ["La fotosintesi avviene nei cloroplasti.", "Il ciclo dell'acqua ha quattro fasi."]
    assert done["kind"] == "ok"
    assert docfix.docx_paragraphs(doc)[0] == "Scienze"  # still a Word file, now the outline (a «Titolo 1»)


def test_a_terminal_is_not_a_document():
    windows = {1: ("CASCADIA_HOSTING_WINDOW_CLASS", "◑ Riattivazione Defender"), 2: ("OpusApp", "Tesina.docx - Word")}
    assert [t.hwnd for t in office.targets([1, 2], info=windows.get)] == [2]


def test_the_outline_in_word_uses_real_headings_and_lists():
    import zipfile
    import io

    data = docfix.outline_docx([("h", "Fotosintesi", None), ("p", "Avviene nei cloroplasti", None),
                                ("d", "Clorofilla", "Mingo: avevi scritto «clorofila»")])
    z = zipfile.ZipFile(io.BytesIO(data))
    xml = z.read("word/document.xml").decode("utf-8")
    assert '<w:pStyle w:val="Heading1"/>' in xml and xml.count("<w:numPr>") == 2
    assert '<w:ilvl w:val="1"/>' in xml and '<w:highlight w:val="yellow"/>' in xml
    assert {"word/styles.xml", "word/numbering.xml", "word/settings.xml", "word/_rels/document.xml.rels"} <= set(z.namelist())
    path = config.user_folders()["Desktop"] / "schema.docx"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    assert docfix.docx_paragraphs(path)[:2] == ["Fotosintesi", "Avviene nei cloroplasti"]  # still readable as text
    # for the outline the lines of a Word list are marked, as typed by hand (seen on the real PC: «fasi:» lost them)
    marked = docfix.docx_paragraphs(path, lists=True)
    assert marked[:2] == ["Fotosintesi", "- Avviene nei cloroplasti"] and marked[2].startswith("- Clorofilla")


def test_a_word_file_open_in_word_is_changed_through_word(monkeypatch):
    # Word locks the open .docx: writing the file failed with «Permission denied»; now Word changes that document
    from types import SimpleNamespace

    from mingo.packages import documents

    doc = _doc()
    seen = {}
    monkeypatch.setattr(documents, "_held_open", lambda path: True)
    monkeypatch.setattr(documents, "_doc_word", lambda core, mode, target: seen.update(target=target) or {"text": "ok", "kind": "ok"})
    events = []
    core = SimpleNamespace(events=SimpleNamespace(push=events.append), notify=lambda *a: None, state={})
    monkeypatch.setattr(documents, "state", lambda core: core.state)
    documents._doc_job(core, "outline", office.Target(0, doc.name, False), doc)
    assert seen["target"].word and seen["target"].path == str(doc)
    assert events[-1]["reply"]["kind"] == "ok"


def test_the_open_file_is_found_by_its_path_in_word():
    from types import SimpleNamespace as Doc

    docs = [Doc(FullName=r"C:\altro\guidof.docx", Name="guidof.docx"), Doc(FullName=r"C:\Desktop\guidof.docx", Name="guidof.docx")]
    app = Doc(Documents=docs, Windows=[])
    assert office._find_document(app, office.Target(0, "guidof.docx", True, r"c:\desktop\guidof.docx")) is docs[1]
    assert office._find_document(app, office.Target(0, "x.docx", True, r"C:\Desktop\x.docx")) is None  # never another one


def test_a_word_just_opened_is_reached_from_its_window(monkeypatch):
    # Word joins the list for other programs only after losing focus: «correggimi mentre scrivo» in a document
    # just opened said «Non riesco a collegarmi a Word» (seen on the real PC)
    import pytest
    win32com = pytest.importorskip("win32com.client")

    def not_listed(name):
        raise OSError("Operation unavailable")

    monkeypatch.setattr(win32com, "GetActiveObject", not_listed)
    monkeypatch.setattr(office, "_app_from_window", lambda hwnd: f"word of {hwnd}")
    assert office.word_app(42) == "word of 42"
    with pytest.raises(OSError):
        office.word_app(0)  # no window to go through: as before
