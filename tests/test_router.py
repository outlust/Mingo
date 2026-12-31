import sys

import pytest

from mingo.understanding.router import intent_from_llm, route


@pytest.mark.parametrize("text,name,args", [
    ("trovami il pdf del contratto", "find_file", {"query": "il pdf del contratto"}),
    ("Metti in ordine la cartella Download", "organize", {"folder": "Download"}),
    ("sistema il desktop", "organize", {"folder": "Desktop"}),
    ("metti in ordine download, desktop e documenti", "organize", {"folders": ["Download", "Desktop", "Documenti"]}),
    ("riordina tutto", "organize", {"folders": ["Download", "Desktop", "Documenti"]}),
    ("metti in ordine tutte le cartelle", "organize", {"folders": ["Download", "Desktop", "Documenti"]}),
    ("metti in ordine tutto il desktop", "organize", {"folder": "Desktop"}),
    ("sistema la scrivania e i documenti", "organize", {"folders": ["Desktop", "Documenti"]}),
    ("trova i file doppi", "duplicates", {"folder": None}),
    ("ci sono doppioni nelle foto?", "duplicates", {"folder": "Immagini"}),
    ("il pc è lentissimo", "performance", {}),
    ("libera spazio sul disco", "space", {}),
    ("chiudi chrome", "close_program", {"name": "chrome"}),
    ("cerca su internet orari farmacia", "web_search", {"query": "orari farmacia"}),
    ("cerca ricette di pasta online", "web_search", {"query": "ricette di pasta"}),
    ("questo sito è sicuro? poste-ita1iane.com", "check_url", {"url": "poste-ita1iane.com"}),
    ("apri www.wikipedia.org", "open_site", {"url": "www.wikipedia.org"}),
    ("riassumi https://example.com/articolo", "read_page", {"url": "https://example.com/articolo"}),
    ("annulla", "undo_last", {}),
    ("ciao", "greeting", {}),
    ("cosa sai fare?", "help", {}),
    ("controlla i download", "check_downloads", {}),
    ("ricordami di chiamare il commercialista", "remember_fact", {"fact": "chiamare il commercialista"}),
    ("cosa sai del commercialista?", "recall", {"query": "commercialista"}),
    ("dove sono le fatture?", "where_is", {"query": "fatture"}),
    # the words a rule missed on new requests (2026-12-23): said otherwise here, the measure has its own
    ("ci sono file ripetuti nei download?", "duplicates", {"folder": "Download"}),
    ("controlla se è pericoloso: offerte-poste.top", "check_url", {"url": "offerte-poste.top"}),
    ("ho ricevuto bit.ly/abc123, posso aprirlo?", "check_url", {"url": "bit.ly/abc123"}),
    ("riassumi questo articolo: https://example.com/notizia", "read_page", {"url": "https://example.com/notizia"}),
    ("segnati questo sito per dopo: www.example.com", "remember_link", {"url": "www.example.com", "name": "www.example.com"}),
    ("mi sono trasferita a Lecce", "set_city", {"city": "Lecce"}),
    ("per le previsioni usa la città di Trento", "set_city", {"city": "Trento"}),
    ("imposta Bologna come la mia città", "set_city", {"city": "Bologna"}),
    ("correggi il testo che sto scrivendo in word", "doc_work", {"mode": "correct"}),
    ("riscrivi in modo più educato: mandami i soldi", "write", {"mode": "formale", "text": "mandami i soldi"}),
    ("correggi: il riassunto è pronto", "write", {"mode": "correggi", "text": "il riassunto è pronto"}),
    ("vorrei scrivere con la voce", "dictation", {"stop": False}),
    ("voglio dettare una mail", "dictation", {"stop": False}),  # not a conversion to a text file
    ("vorrei convertire la tesina in pdf", "convert_file", {"query": "tesina", "to": ".pdf"}),
    ("fammi un riassunto di questo articolo: https://example.com/a", "read_page", {"url": "https://example.com/a"}),
])
def test_route(text, name, args):
    intent = route(text)
    assert intent is not None, text
    assert intent.name == name
    for k, v in args.items():
        assert intent.args.get(k) == v


def test_reminders_asked_about_and_what_is_no_timer():
    assert route("ho dei promemoria per domani?").name == "reminders_list"
    for text in ("suona una canzone", "quando sono passati i corrieri?", "conta le foto", "quanti minuti conta un'ora?"):
        assert (route(text) or route("ciao")).name != "reminder", text


@pytest.mark.parametrize("text", ["vorrei una camera doppia", "te l'ho detto ripetute volte", "la porta ha la serratura doppia"])
def test_double_things_are_no_double_files(text):
    assert route(text) is None


def test_remember_place_with_path():
    intent = route(r"ricorda che le fatture sono in C:\Lavoro\Fatture")
    assert intent.name == "remember_place"
    assert intent.args == {"name": "fatture", "path": r"C:\Lavoro\Fatture"}


def test_remember_place_with_known_folder():
    intent = route("ricorda che i contratti sono in documenti")
    assert intent.name == "remember_place"
    assert intent.args["path"] == "Documenti"


def test_write_with_inline_text():
    intent = route("correggi: ciao come stai, domani ci vediamo a lle 5")
    assert intent.name == "write"
    assert intent.args == {"mode": "correggi", "text": "ciao come stai, domani ci vediamo a lle 5"}


def test_words_that_only_look_like_a_request():
    # «cerca di…» is «try to», a file named like a letter is a file
    for text, not_this in (("cerca di dormire di più", "find_file"),
                           ("c'è un file che si chiama lettera a Marco, me lo correggi?", "write")):
        intent = route(text)
        assert intent is None or intent.name != not_this, text


def test_unknown_returns_none():
    assert route("qual è il senso della vita") is None


def test_llm_output_is_restricted_to_closed_list():
    assert intent_from_llm({"intent": "delete_everything", "arg": "C:\\"}) is None
    assert intent_from_llm({"intent": "find_file", "arg": ""}) is None
    intent = intent_from_llm({"intent": "find_file", "arg": "contratto affitto"})
    assert intent.name == "find_file" and intent.args == {"query": "contratto affitto"}


def test_fixing_problems_is_not_tidying():
    intent = route("sistema tutti i problemi del pc")
    assert intent is None or intent.name != "organize"


@pytest.mark.skipif(sys.platform == "win32", reason="starts and closes a real program: on Windows tests never do")
def test_closing_a_program_by_its_name():
    """«chiudi lo sleep»: found among all open programs (not only the heavy ones) and closed without a click."""
    import subprocess

    from mingo.core.assistant import Assistant
    from mingo.tools import system

    import psutil

    # a program that is not Mingo's own (Mingo never closes its own engines): started, then left on its own
    pid = int(subprocess.run(["sh", "-c", "sleep 30 >/dev/null 2>&1 & echo $!"], capture_output=True, text=True).stdout)
    try:
        assert route("chiudi lo sleep per favore").args == {"name": "sleep"}
        assert system.find_program("lo sleep")["name"] == "sleep"
        out = Assistant().handler("close_program")("sleep")  # in the pc package
        assert out["text"].startswith("Ho chiuso") and not psutil.pid_exists(pid)
    finally:
        if psutil.pid_exists(pid):
            psutil.Process(pid).kill()
    assert system.find_program("un programma che non esiste") is None
    assert system.ALIASES["blocco note"] == ["notepad.exe"]


def test_windows_program_without_windows_requires_force_confirmation(monkeypatch):
    from types import SimpleNamespace

    from mingo.desktop import winsys
    from mingo.core.assistant import Assistant
    from mingo.tools import system

    # Windows sleep.exe has no window: it can be found, but must not be killed silently.
    process = SimpleNamespace(pid=12345, info={"name": "sleep.exe"})
    monkeypatch.setattr(system, "IS_WINDOWS", True)
    monkeypatch.setattr(system.psutil, "Process", lambda pid: SimpleNamespace(children=lambda **kw: []))
    monkeypatch.setattr(system.psutil, "process_iter", lambda attrs: iter([process]))
    monkeypatch.setattr(winsys, "program_windows", lambda pids: [])
    assert route("chiudi lo sleep per favore").args == {"name": "sleep"}
    assert system.find_program("lo sleep") == {"name": "sleep.exe", "label": "Sleep", "pids": [12345]}
    out = Assistant().handler("close_program")("sleep")
    assert out["kind"] == "warn" and "senza finestre" in out["text"]
    button = out["blocks"][0]["buttons"][0]
    assert button["action"] == "close_program" and button["args"] == {"name": "sleep.exe"}
    assert button["confirm"]
