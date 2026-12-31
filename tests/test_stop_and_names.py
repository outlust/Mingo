"""What the user asked on 2026-12-31: stop Mingo while it thinks, the island that closes after the answer, similar names, songs
on Spotify, PowerPoint, the «Agenda» page."""
import threading
import time
import urllib.request
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace

import pytest

from mingo.core import assistant
from mingo.core.answer import btn
from mingo.core.assistant import Assistant
from mingo.engines.engine import STOP, Stopped
from mingo.packages import documents
from mingo.packages.audio_video import spotify
from mingo.packages.documents import slides
from mingo.tools import finder, pcdo, system
from mingo.understanding import router


def until(done, seconds=5):
    end = time.time() + seconds
    while not done() and time.time() < end:
        time.sleep(0.01)
    return done()


# ---- «Ferma» ----

def test_stop_cuts_the_call_the_ai_is_waiting_for():
    held = threading.Event()

    class Slow(BaseHTTPRequestHandler):
        def do_GET(self):
            held.set()
            time.sleep(3)

    server = HTTPServer(("127.0.0.1", 0), Slow)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    ended = []

    def ask():
        with STOP.during():
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{server.server_port}/", timeout=10)
            except Stopped:
                ended.append(time.time())
    started = time.time()
    thread = threading.Thread(target=ask)
    thread.start()
    held.wait(5)
    STOP.now()
    thread.join(2)
    assert ended and ended[0] - started < 2
    STOP.check()  # who was not asking goes on
    threading.Thread(target=server.shutdown, daemon=True).start()


def test_a_stopped_request_does_nothing_more(monkeypatch):
    a, done = Assistant(), []

    def slow(text):
        STOP.now()
        return router.Intent("time", {})
    monkeypatch.setattr(a, "_answer", lambda text: a._run(slow(text), text))
    monkeypatch.setattr(a, "handler", lambda name: done.append(name))
    assert a.handle("che ore sono")["stopped"] and not done
    monkeypatch.undo()
    assert "stopped" not in a.handle("che ore sono")


# ---- the island after the answer ----

@pytest.mark.parametrize("blocks, rest", [([], 0), ([{"type": "buttons", "buttons": [btn("Apri", "x")]}], 1)])
def test_the_island_closes_soon_after_the_last_word(monkeypatch, blocks, rest):
    a, reading = Assistant(), [True]
    monkeypatch.setattr(assistant, "ISLAND_REST", (0.2, 0.5))
    monkeypatch.setattr(a.speaker, "say", lambda text: True)
    monkeypatch.setattr(a.speaker, "speaking", lambda: reading[0])
    a.say_aloud("Domani a Padova piove tutto il giorno.", blocks=blocks)
    time.sleep(0.4)
    assert a.island_view()["text"]  # still reading
    reading[0] = False
    assert until(lambda: not a.island_view()["text"], 1.5)


# ---- similar names ----

@pytest.mark.parametrize("said, name", [("uotsap", "WhatsApp"), ("pauer point", "PowerPoint"), ("crom", "Google Chrome"), ("ecsel", "Excel"),
                                        ("il forno", None), ("fatture", None), ("zum", None)])
def test_the_name_that_sounds_like_it(said, name):
    names = ["WhatsApp", "PowerPoint", "Google Chrome", "Excel", "Windows PowerShell", "Tastiera su schermo", "Blocco note"]
    assert finder.nearest(said, names) == ([name] if name else [])


def test_a_program_that_only_sounds_like_it_is_asked_for(monkeypatch):
    a = Assistant()
    monkeypatch.setattr(system, "find_program", lambda said: {"name": "whatsapp.exe", "label": "WhatsApp", "pids": [1], "similar": True})
    monkeypatch.setattr(system, "close_gracefully", lambda exe: pytest.fail("closed on a guess"))
    assert a.handle("chiudi uotsap")["text"].endswith("Intendevi WhatsApp?")
    monkeypatch.setattr(pcdo, "IS_WINDOWS", True)
    monkeypatch.setattr(pcdo, "open_app", lambda name: False)
    monkeypatch.setattr(pcdo, "similar_apps", lambda name: ["WhatsApp"])
    answer = a.handle("apri uotsap")
    assert "Intendevi WhatsApp?" in answer["text"] and answer["blocks"][0]["buttons"][0]["args"]["app"] == "whatsapp"


# ---- songs ----

@pytest.mark.parametrize("said, query", [
    ("metti Albachiara di Vasco Rossi", "Albachiara di Vasco Rossi"), ("Metti una canzone dei Pooh", "pooh"), ("metti il jazz su Spotify", "il jazz"),
    ("metti su un po' di musica rock", "rock"), ("fai partire la canzone Azzurro", "azzurro"),
    ("metti la musica", None), ("metti la canzone di prima", None), ("metti la prossima canzone", None), ("Metti il file di Word sul Desktop", None),
    ("fammi sentire la registrazione della lezione", None), ("metti la sveglia alle 7", None), ("apri spotify", None)])
def test_which_requests_are_songs(said, query):
    intent = router.route(said)
    assert (intent.args.get("query") if intent and intent.name == "play_song" else None) == query


def test_the_right_song_is_pressed():
    before = {"Riproduci HARDEST Mix di Spotify"}
    names = [*before, "Riproduci Colpa d'Alfredo di Vasco Rossi", "Riproduci Albachiara di Vasco Rossi"]
    assert spotify.best("albachiara vasco rossi", names, before) == names[2]
    assert spotify.best("una che non somiglia", names, before) == names[1]  # Spotify's first result
    assert spotify.best("albachiara", [*before], before) == ""  # the page has not changed yet


# ---- PowerPoint ----

@pytest.mark.parametrize("said, args", [
    ("prossima slide", {"to": "next"}), ("vai avanti di una slide", {"to": "next"}), ("torna alla slide precedente", {"to": "prev"}),
    ("vai alla slide 5", {"to": 5}), ("vai alla quinta slide", {"to": 5}), ("vai all'ultima slide", {"to": "last"}), ("chiudi la presentazione", {"to": "end"}),
    ("fai partire la presentazione della tesi", {"name": "tesi", "run": True}), ("apri la presentazione vendite 2026", {"name": "vendite 2026", "run": False}),
    ("hey mingo, avvia le slide del progetto Rossi", {"name": "progetto rossi", "run": True})])
def test_slides_said(said, args):
    intent = router.route(said)
    assert intent.name in ("slides", "show_slides") and intent.args == args


@pytest.mark.parametrize("said", ["avanti", "apri powerpoint", "chiudi powerpoint", "crea una presentazione", "come si fa una presentazione?",
                                  "presentazione domani alle 10", "domani inizia la presentazione del libro"])
def test_not_slides(said, monkeypatch):
    monkeypatch.setattr(slides, "showing", lambda: False)
    intent = router.route(said)
    assert not intent or intent.name not in ("slides", "show_slides")


def test_forward_is_the_slide_while_one_is_full_screen(monkeypatch):
    monkeypatch.setattr(slides, "showing", lambda: True)
    monkeypatch.setattr(documents, "IS_WINDOWS", True)
    asked = []
    monkeypatch.setattr(slides, "go", lambda to: asked.append(to) or (4, 9))
    answer = Assistant().handle("avanti")
    assert asked == ["next"] and answer["text"] == "Slide 4 di 9." and answer["hush"]


def test_the_presentation_named_is_found_and_started(monkeypatch, tmp_path):
    monkeypatch.setattr(documents, "IS_WINDOWS", True)
    deck, shown, a = tmp_path / "Tesi finale.pptx", [], Assistant()
    a.index = SimpleNamespace(search=lambda q: [], similar=lambda q: [{"path": str(tmp_path / "tesi.docx")}, {"path": str(deck)}], building=False)
    monkeypatch.setattr(slides, "show", lambda path, run: shown.append((path, run)) or path.name)
    assert "Tesi finale" in documents.do_show_slides(a, "tesy")["text"] and shown == [(deck, True)]


# ---- the «Agenda» page ----

def test_the_agenda_page_has_appointments_and_reminders_in_order():
    a = Assistant()
    assert a.act("agenda_all", {})["text"] == "Non hai niente in programma."
    a.handle("segna dentista tra 3 giorni alle 10")
    due = datetime.now() + timedelta(days=1)
    from mingo.packages import everyday
    everyday.state(a)["reminders"].add(due, "chiamare Anna")
    rows = a.act("agenda_all", {})["blocks"][0]["items"]
    assert [r["title"] for r in rows] == ["chiamare Anna", "Dentista"] and all(r["buttons"] for r in rows)
