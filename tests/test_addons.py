"""The catalog (what Mingo can do, for the AI) and the add-ons (notes for the answers no script gives)."""
import json

import pytest

from mingo.core.assistant import Assistant
from mingo.understanding import addons, catalog, router


# ---- catalog -----------------------------------------------------------------------------------------------

def test_every_action_of_the_catalog_has_its_code():
    a = Assistant()
    ids = [s.id for s in catalog.available(a)]
    core = [s.id for s in catalog.CORE]
    assert ids[:len(core) - 1] == core[:-1] and ids[-1] == "chat"  # every core action, «chat» always last
    assert "convert_file" in ids  # and the packages' own (SKILLS)


def test_a_package_switched_off_takes_its_actions_away():
    a = Assistant()
    a.settings.packages["study"] = False
    ids = [s.id for s in catalog.available(a)]
    assert "quiz_start" not in ids and "explain" not in ids and "find_file" in ids and ids[-1] == "chat"
    assert "quiz_start" not in catalog.system(catalog.available(a))


def test_a_package_can_add_an_action_without_touching_the_core(monkeypatch):
    from mingo.packages import everyday

    monkeypatch.setattr(everyday, "SKILLS", [{"id": "send_invoice", "does": "mandare una fattura", "arg": "client"}],
                        raising=False)
    monkeypatch.setattr(everyday, "do_send_invoice", lambda core, client: {"text": f"fattura a {client}"}, raising=False)
    skills = catalog.available(Assistant())
    assert "send_invoice (mandare una fattura)" in catalog.system(skills)
    intent = router.intent_from_llm({"intent": "send_invoice", "arg": "Rossi srl"}, skills)
    assert (intent.name, intent.args) == ("send_invoice", {"client": "Rossi srl"})
    assert router.intent_from_llm({"intent": "send_invoice", "arg": ""}, skills) is None  # it needs the client
    assert router.intent_from_llm({"intent": "send_invoice", "arg": "x"}) is None  # not offered: not run


def test_the_ai_picks_a_package_action_and_it_runs(monkeypatch):
    from mingo.packages import everyday

    monkeypatch.setattr(everyday, "SKILLS", [{"id": "send_invoice", "does": "mandare una fattura", "arg": "client"}],
                        raising=False)
    monkeypatch.setattr(everyday, "do_send_invoice", lambda core, client: {"text": f"fattura a {client}"}, raising=False)
    a = Assistant()

    class Brain:
        def status(self):
            return {"state": "ready"}

        def chat(self, system, user, schema=None, **kw):
            assert "send_invoice" in schema["properties"]["intent"]["enum"]
            return json.dumps({"intent": "send_invoice", "arg": "Rossi srl"})
    a.llm = Brain()
    assert a.handle("fammi quella cosa del documento coi soldi per la Rossi srl")["text"] == "fattura a Rossi srl"
    # only named, not asked to do: an action of a package counts as one that changes something (catalog.changes)
    assert a.handle("quella cosa del documento coi soldi per la Rossi srl")["text"] == "Vuoi che lo faccia io?"


# ---- add-ons -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("text,ids", [
    ("come blocco la prima riga in excel", ["excel"]),
    ("che formula uso per sommare solo le righe di marzo?", ["excel"]),
    ("come metto la risposta automatica su outlook che vado in ferie", ["email"]),
    ("devo mandare la comunicazione delle ferie estive ai dipendenti", ["personale", "scrittura"]),
    ("scrivimi una mail per sollecitare un pagamento a un cliente", ["scrittura"]),
    ("devo scrivere una mail di benvenuto a un nuovo assunto", ["scrittura", "personale"]),
    ("quanti giorni di ferie ha un dipendente?", ["personale"]),
    ("chi era garibaldi", []),
    ("come si fa il pane in casa", []),
])
def test_the_right_notes_for_the_request(text, ids):
    assert sorted(addons.pick([text]).ids) == sorted(ids), text


def test_a_follow_up_keeps_the_topic_a_new_topic_wins():
    assert addons.pick(["come faccio un cerca.vert su excel", "e se non trova niente?"]).ids == ["excel"]
    assert addons.pick(["come faccio un cerca.vert su excel", "scrivimi una mail di sollecito a un cliente"]).ids \
        == ["scrittura"]


def test_the_notes_stay_within_the_budget():
    reg = addons.registry()
    for a in reg.addons.values():
        assert a.tokens <= reg.max_tokens // 2, a.id  # two notes always fit together
    everything = "excel formula mail outlook allegato lettera cliente sollecito ferie dipendente colloquio"
    assert sum(a.tokens for a in addons.pick([everything]).addons) <= reg.max_tokens


def test_every_note_file_exists_and_says_how_to_answer():
    for a in addons.registry().addons.values():
        assert a.text and "answer" in a.text.lower(), a.id


# ---- the two roads: a script when there is one, an answer with notes when there is not ------------------------

class Brain:
    def __init__(self):
        self.calls = []

    def status(self):
        return {"state": "ready"}

    def chat(self, system, user, schema=None, **kw):
        self.calls.append({"system": system, "user": user, "schema": schema, **kw})
        if schema is not None:
            return json.dumps({"intent": "chat", "arg": ""})
        return "Visualizza > Blocca riquadri > Blocca riga superiore."


@pytest.mark.parametrize("text", ["metti in ordine i download", "come blocco la riga in alto nel foglio excel?"])
def test_a_request_with_a_script_or_a_guide_never_reaches_the_ai(text):
    a = Assistant()
    a.llm = Brain()
    assert a.handle(text)["kind"] != "error"
    assert a.llm.calls == []


@pytest.mark.parametrize("text", ["scrivimi una mail formale per sollecitare un cliente",
                                  "preparami una lettera di disdetta per la palestra"])
def test_writing_something_new_is_not_rewriting_a_pasted_text(text):
    assert router.route(text).name == "chat"
    assert router.route("rendi più formale: ciao vieni domani").name == "write"


def test_a_sure_question_goes_straight_to_the_answer_with_its_notes():
    a = Assistant()
    a.llm = Brain()
    out = a.handle("come faccio un cerca.vert tra due fogli excel?")
    assert out["text"] == "Visualizza > Blocca riquadri > Blocca riga superiore."  # the answer of the (fake) AI
    assert len(a.llm.calls) == 1 and a.llm.calls[0]["schema"] is None  # one call: no action classification
    call = a.llm.calls[0]
    assert '<nota id="excel">' in call["user"] and "CERCA.VERT" in call["user"]
    assert call["user"].rstrip().endswith("come faccio un cerca.vert tra due fogli excel?")
    assert "Oggi è" not in call["system"]  # what changes is in the user turn: the system prompt stays cached


def test_the_system_prompt_is_the_same_for_every_question():
    a = Assistant()
    a.llm = Brain()
    a.handle("come faccio un cerca.vert tra due fogli excel?")
    a.handle("scrivimi una mail formale per sollecitare un cliente")
    a.handle("chi ha scritto i promessi sposi?")
    chats = [c for c in a.llm.calls if c["schema"] is None]
    assert len(chats) == 3 and len({c["system"] for c in chats}) == 1


def test_writing_a_mail_gets_room_for_the_whole_text():
    a = Assistant()
    a.llm = Brain()
    a.handle("scrivimi una mail formale per sollecitare un cliente")
    call = [c for c in a.llm.calls if c["schema"] is None][-1]
    assert call["max_tokens"] >= 600 and '<nota id="scrittura">' in call["user"]


def test_requests_with_no_script_are_noted_for_the_team():
    from mingo.core.config import data_dir

    a = Assistant()
    a.llm = Brain()
    a.handle("come faccio un cerca.vert tra due fogli excel?")
    lines = (data_dir() / "senza_script.jsonl").read_text(encoding="utf-8").splitlines()
    assert json.loads(lines[-1])["addons"] == ["excel"]
