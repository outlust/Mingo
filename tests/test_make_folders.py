"""«Ora dentro 2 anno crea cartelle per ogni materia»: Mingo found the folder, proposed the subjects the person
already uses beside it (and, with the AI, the ones its files need), each with a ×, and made them on «Crea»."""
import json

import pytest

from mingo.core.assistant import Assistant
from mingo.core.config import user_folders
from mingo.packages.files import folders
from mingo.understanding import router


class Teacher:
    def __init__(self, names):
        self.names, self.prompts = names, []

    def chat(self, system, user, **kw):
        self.prompts.append(user)
        return json.dumps({"cartelle": self.names})


def _school():
    desk = user_folders()["Desktop"]
    for subject in ("biologia", "matematica"):
        (desk / "scuola" / "1 anno" / subject).mkdir(parents=True)
    year = desk / "scuola" / "2 anno"
    year.mkdir(parents=True)
    (year / "tema storia.docx").write_bytes(b"")
    return year


def test_the_request_is_understood_and_not_taken_for_a_file():
    assert router.route("ora dentro 2 anno crea cartelle per ogni materia").name == "make_folders"
    assert router.route("crea un file nella cartella documenti chiamato prova").name == "create_file"
    assert folders.wanted("creami le cartelle storia, inglese e latino dentro scuola", "scuola") == (
        ["storia", "inglese", "latino"], "")
    assert folders.wanted("ora dentro 2 anno crea cartelle per ogni materia", "2 anno") == ([], "materia")


def test_one_for_each_subject_in_the_year_with_the_x_and_undo():
    year = _school()
    a = Assistant()
    a.llm_if_ready = lambda: Teacher(["Storia", "../fuori", "biologia"])
    answer = a.handler("make_folders")("ora dentro 2 anno crea cartelle per ogni materia")
    rows = next(b for b in answer["blocks"] if b["type"] == "list")["items"]
    assert [r["title"] for r in rows] == ["biologia", "matematica", "storia", "fuori"]  # as theirs, never a path
    x = next(b for r in rows if r["title"] == "fuori" for b in r["buttons"])
    assert x["label"] == "×" and x["drop"] and a.act(x["action"], x["args"])["silent"]
    make = next(b for blk in answer["blocks"] for b in blk.get("buttons", []) if b["action"] == "make_folders")
    done = a.act("make_folders", make["args"])
    assert sorted(p.name for p in year.iterdir() if p.is_dir()) == ["biologia", "matematica", "storia"]
    assert a.memory.folder_orders()[str(year)][1] == "materia"  # remembered: «2 anno» is kept by subject
    undo = next(b for blk in done["blocks"] for b in blk.get("buttons", []) if b["action"] == "undo")
    a.act("undo", undo["args"])
    assert not any(p.is_dir() for p in year.iterdir())
    assert (year / "tema storia.docx").exists()


def test_without_the_ai_the_subjects_the_person_already_has():
    _school()
    a = Assistant()
    a.llm_if_ready = lambda: None
    answer = a.handler("make_folders")("dentro 2 anno crea una cartella per ogni materia")
    rows = next(b for b in answer["blocks"] if b["type"] == "list")["items"]
    assert [r["title"] for r in rows] == ["biologia", "matematica"]


@pytest.mark.parametrize("said, where, made", [
    ("Crea una cartella sul desktop che si chiama Foto Natale.", "Desktop", ["Foto Natale"]),
    ("crea una cartella chiamata Dolci e torte", "Desktop", ["Dolci e torte"]),  # no place said: on the desktop
    ("mi faresti una cartella per le ricette nei documenti?", "Documenti", ["ricette"]),
    ("crea due cartelle nei documenti, una per la casa e una per la macchina", "Documenti", ["casa", "macchina"]),
    ("Crea tre cartelle sul desktop: Marco, Anna e Luca, per favore.", "Desktop", ["Anna", "Luca", "Marco"]),
    ("Crea la cartella Viaggio in Grecia sul desktop", "Desktop", ["Viaggio in Grecia"])])
def test_folders_called_by_name_are_made_at_once(said, where, made):
    answer = Assistant().handle(said)
    assert answer["text"].startswith("Fatto: ho creato ") and "1 cartelle" not in answer["text"]
    assert sorted(p.name for p in user_folders()[where].iterdir() if p.is_dir() and p.name != "Mingo") == made
    assert answer["blocks"][0]["buttons"][0]["label"] == "Annulla"


def test_the_name_is_asked_and_one_word_is_enough():
    a, desk = Assistant(), user_folders()["Desktop"]
    assert a.handle("crea una cartella sul desktop")["text"] == "Come la chiamo?"
    assert a.handle("Vacanze.")["text"] == "Fatto: ho creato la cartella «Vacanze» in «Desktop»."
    assert a.handle("crea una cartella")["text"] == "Come la chiamo?"
    assert a.handle("chiamala Casa al mare")["text"].endswith("«Casa al mare» in «Desktop».")
    assert a.handle("crea una cartella vacanze")["text"] == "C'è già in «Desktop»: «vacanze»."
    a.handle("crea una cartella")
    assert a.handle("lascia stare")["text"] == "Va bene, lascio stare."
    a.handle("crea una cartella")
    assert a.handle("che ore sono?")["text"].startswith(("Sono le", "È l'una"))  # another request
    assert sorted(p.name for p in desk.iterdir() if p.is_dir()) == ["Casa al mare", "Vacanze"]


def test_a_place_that_is_none_of_theirs_is_asked():
    a = Assistant()
    assert a.handle("crea una cartella Foto sulla chiavetta")["text"].startswith("In quale cartella?")
    assert a.handle("nei documenti")["text"].endswith(" in «Documenti».")
    assert router.route("fammi una cartella clinica") is None


def test_a_folder_not_found_is_asked():
    a = Assistant()
    answer = a.handler("make_folders")("crea cartelle per ogni cliente dentro clienti 2027")
    assert answer["kind"] == "warn" and "In quale cartella" in answer["text"]
