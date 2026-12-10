"""«Ora dentro 2 anno crea cartelle per ogni materia»: Mingo found the folder, proposed the subjects the person
already uses beside it (and, with the AI, the ones its files need), each with a ×, and made them on «Crea»."""
import json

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


def test_a_folder_not_found_is_asked():
    a = Assistant()
    answer = a.handler("make_folders")("crea cartelle per ogni cliente dentro clienti 2027")
    assert answer["kind"] == "warn" and "In quale cartella" in answer["text"]
