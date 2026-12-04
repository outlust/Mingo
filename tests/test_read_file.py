"""«leggi il file appunti sul desktop»: what is written in it, not «correct the open document»."""
import pytest

from mingo.core import config
from mingo.understanding.router import route


@pytest.mark.parametrize("text,query,summary,aloud", [
    ("leggi il file appunti sul desktop", "appunti sul desktop", False, False),
    ("leggimi il file appunti", "appunti", False, False),
    ("cosa c'è scritto nel file appunti", "appunti", False, False),
    ("leggi ad alta voce il file appunti", "appunti", False, True),
    ("riassumi il documento verbale", "verbale", True, False),
    ("di cosa parla il pdf contratto", "contratto", True, False),
    ("leggi appunti.txt", "appunti.txt", False, False),
])
def test_reading_a_file_is_understood(text, query, summary, aloud):
    intent = route(text)
    assert intent.name == "read_file" and intent.args == {"query": query, "summary": summary, "aloud": aloud}


@pytest.mark.parametrize("text,name", [("correggi il file appunti", "correct_file"), ("trova il file appunti", "find_file"),
                                       ("rileggi il documento aperto", "doc_work")])
def test_the_other_file_requests_stay_as_they_were(text, name):
    assert route(text).name == name


def test_the_file_is_shown_in_the_chat():
    from mingo.core.assistant import Assistant
    from mingo.packages import files as files_pkg

    desktop = config.user_folders()["Desktop"]
    desktop.mkdir(parents=True, exist_ok=True)
    (desktop / "appunti.txt").write_text("La fotosintesi avviene nei cloroplasti.\nIl ciclo dell'acqua ha quattro fasi.",
                                         encoding="utf-8")
    a = Assistant()
    a.index.build()
    out = files_pkg.do_read_file(a, "appunti sul desktop")
    assert "appunti.txt" in out["text"] and "cloroplasti" in out["text"] and "quattro fasi" in out["text"]
    labels = [b["label"] for b in out["blocks"][0]["buttons"]]
    assert "Apri il file" in labels and "Leggimelo ad alta voce" in labels
    assert files_pkg.do_read_file(a, "nessunfilecosi")["kind"] == "warn"
