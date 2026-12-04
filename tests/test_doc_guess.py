"""«fammi uno schema», «sistemami gli appunti», «correggi»: few words, and Mingo still offers the right document
first (not the browser or the terminal used last)."""
import os
import time

from mingo.core import config
from mingo.packages import documents
from mingo.packages.documents import office
from mingo.tools import docfix


def _assistant(*files_on_desktop: str):
    from mingo.core.assistant import Assistant

    desktop = config.user_folders()["Desktop"]
    desktop.mkdir(parents=True, exist_ok=True)
    for name in files_on_desktop:
        p = desktop / name
        if p.suffix == ".docx":
            p.write_bytes(docfix.minimal_docx(["La fotosintesi avviene nei cloroplasti."]))
        else:
            p.write_text("La fotosintesi avviene nei cloroplasti.", encoding="utf-8")
    a = Assistant()
    a.index.build()
    return a, desktop


BROWSER = (office.Target(1, "LOKI Agent - Brave", False), None, "brave", False)
WORD = (office.Target(2, "Tesina.docx - Word", True), None, "winword", False)


def test_the_words_of_the_request_find_the_file():
    a, desktop = _assistant("appunti.txt", "lista spesa.txt")
    a.recent.append("sistemami gli appunti")
    found = documents._likely_documents(a, "outline", [BROWSER], documents._request_words(a))
    assert found[0]["name"] == "appunti.txt"  # not the browser used last
    assert found[-1]["name"] == "LOKI Agent"  # the browser: last


def test_the_file_of_the_conversation_comes_first():
    a, desktop = _assistant("appunti.docx", "relazione.docx")
    a.conversation.add("trasforma il file appunti in un word", {"text": "Fatto", "blocks": [{"type": "buttons", "buttons": [
        {"label": "Apri il file", "action": "open_file", "args": {"path": str(desktop / "appunti.docx")}}]}]})
    a.recent.append("fammi uno schema")
    found = documents._likely_documents(a, "outline", [WORD, BROWSER], documents._request_words(a))
    assert found[0]["name"] == "appunti.docx" and found[1]["name"] == "Tesina.docx"


def test_the_document_open_in_word_before_an_old_file():
    a, desktop = _assistant("vecchio.docx")
    old = time.time() - 10 * 86400
    os.utime(desktop / "vecchio.docx", (old, old))
    a.index.build()
    a.recent.append("correggi")
    found = documents._likely_documents(a, "correct", [BROWSER, WORD], documents._request_words(a))
    assert found[0]["name"] == "Tesina.docx" and all(c["name"] != "vecchio.docx" for c in found)


def test_a_document_changed_today_is_offered_when_nothing_else_says_which():
    a, desktop = _assistant("appunti.docx")
    a.recent.append("fammi uno schema")
    found = documents._likely_documents(a, "outline", [BROWSER], documents._request_words(a))
    assert found[0]["name"] == "appunti.docx"


def test_only_a_browser_open_keeps_the_old_answer():
    a, _ = _assistant()
    a.recent.append("correggi")
    assert documents._likely_documents(a, "correct", [BROWSER], documents._request_words(a)) == []


def test_asked_from_word_that_document_first_unless_you_name_another(monkeypatch):
    monkeypatch.setattr(documents.winsys, "window_info", lambda h: ("OpusApp", "Tesina.docx - Word") if h == 7 else None)
    a, desktop = _assistant("appunti.docx")
    a.conversation.add("trasforma il file appunti in un word", {"text": "Fatto", "blocks": [{"type": "buttons", "buttons": [
        {"label": "Apri il file", "action": "open_file", "args": {"path": str(desktop / "appunti.docx")}}]}]})
    answer = documents.act_doc_from_word(a, 7, "Tesina.docx")  # «Chiedi a Mingo» in its tab
    assert "«Tesina.docx»" in answer["text"] and answer["blocks"][0]["buttons"][0]["args"]["hwnd"] == 7
    a.recent.append("correggilo")
    found = documents._likely_documents(a, "correct", [BROWSER, WORD], documents._request_words(a))
    assert found[0]["window"][0].hwnd == 7 and [c["name"] for c in found].count("Tesina.docx") == 1
    monkeypatch.setattr(a.conversation, "latest_file", lambda: str(desktop / "appunti.docx"))
    monkeypatch.setattr(a.llm, "status", lambda: {"state": "ready"})
    monkeypatch.setattr(documents, "IS_WINDOWS", True)
    picked = documents.do_doc_work(a, "outline", it=True)
    assert picked["blocks"][0]["buttons"][0]["args"]["hwnd"] == 7  # «schematizzalo»: not the file of the chat
    a.recent.append("correggi il file appunti")  # another file, by its name
    assert documents._likely_documents(a, "correct", [BROWSER], documents._request_words(a))[0]["name"] == "appunti.docx"
