import pytest

from mingo.core.assistant import Assistant
from mingo.understanding.router import route


@pytest.mark.parametrize("text,name,args", [
    ("il numero del dottor Rossi è 035 223344 tienilo a mente", "remember_fact", {"fact": "il numero del dottor Rossi è 035 223344"}),
    ("ok allora ricordati solo che il bancomat è nel portafoglio marrone", "remember_fact",
     {"fact": "il bancomat è nel portafoglio marrone"}),
    ("qual era il numero del dottore che ti avevo detto", "recall", {"query": "numero del dottore"}),
    ("cosa ti avevo detto per giovedi?", "recall", {"query": "giovedi"}),
    ("dove ho messo la chiave della cantina?", "recall", {"query": "chiave della cantina", "where": True}),
    ("dove ho messo gli occhiali", "recall", {"query": "occhiali", "where": True}),
    ("dove ho messo la bolletta della luce", "where_is", {"query": "bolletta della luce"}),  # a file
])
def test_remembering_and_recalling_as_people_say_it(text, name, args):
    got = route(text)
    assert (got.name, got.args) == (name, args), text


def test_pins_and_passwords_are_never_saved():
    a = Assistant()
    r = a.handle("ricordati che il pin del bancomat di mio marito non te lo dico")
    assert r["kind"] == "warn" and "Non ho salvato" in r["text"]
    r = a.handle("ricordati che il pin del bancomat è 4521")
    assert "Non ho salvato" in r["text"] and not a.memory.recall("bancomat")


def test_where_did_i_put_looks_in_memory_first():
    a = Assistant()
    a.handle("ricordati che la chiave della cantina l'ho messa nel cassetto della cucina")
    assert "cassetto della cucina" in str(a.handle("dove ho messo la chiave della cantina?"))
    assert a.handle("dove ho messo gli occhiali")["text"].startswith("Non me l'hai detto")
    a.handle("ricordati che giovedi viene la Carla a pulire")
    assert "Carla" in str(a.handle("cosa ti avevo detto per giovedi?"))
