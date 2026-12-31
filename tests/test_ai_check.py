"""The action the AI picks runs only if the tiny model agrees (Assistant._check_ai); the questions to know go to the
AI that answers (router.ASKS_OPINION); the small rule fixes of 2026-12-03 (docs/piani/modelli-specifici.md)."""
import json

import pytest

from mingo.core.assistant import Assistant
from mingo.understanding import classifier, router

ODD = "quella cosa del documento coi soldi per la Rossi srl"  # no rule takes it


class Brain:
    def __init__(self, answer):
        self.answer = answer

    def status(self):
        return {"state": "ready"}

    def chat(self, system, user, schema=None, **kw):
        if schema is None:  # the answer of «chat»
            return "risposta dell'IA"
        return json.dumps(self.answer)


def _mingo(monkeypatch, ai, top):
    a = Assistant()
    a.llm = Brain(ai)
    monkeypatch.setattr(classifier, "top", lambda text: [(label, 0.3) for label in top])
    ran = []
    a.do_find_file = lambda query="", **kw: ran.append(query) or {"text": f"cerco {query}"}
    return a, ran


def test_the_ai_action_runs_when_the_tiny_model_agrees(monkeypatch):
    a, ran = _mingo(monkeypatch, {"intent": "find_file", "arg": "bolletta"}, ["thanks", "find_file", "greeting"])
    assert router.route(ODD) is None
    assert a.handle(ODD)["text"] == "cerco bolletta" and ran == ["bolletta"]


def test_when_they_disagree_mingo_asks_and_runs_nothing(monkeypatch):
    a, ran = _mingo(monkeypatch, {"intent": "find_file", "arg": "bolletta"}, ["fix_pc:printer", "thanks", "greeting"])
    answer = a.handle(ODD)
    assert ran == [] and answer["text"].startswith("Non sono sicuro")
    buttons = [b for block in answer["blocks"] if block["type"] == "buttons" for b in block["buttons"]]
    actions = [b["action"] for b in buttons]
    assert actions == ["meant", "guess", "answer"]  # what the AI understood, the tiny model's, «rispondimi e basta»
    assert "bolletta" in buttons[0]["label"] or "file" in buttons[0]["label"]
    assert buttons[1]["args"]["label"] == "fix_pc:printer"

    assert a.act_meant(**buttons[0]["args"])["text"] == "cerco bolletta" and ran == ["bolletta"]
    assert a.act_answer(ODD)["text"]  # the AI answers, nothing runs
    assert ran == ["bolletta"]


def test_an_order_not_to_do_runs_nothing(monkeypatch):
    a, ran = _mingo(monkeypatch, {"intent": "find_file", "arg": "volume"}, ["find_file"])
    checked = a._check_ai("per favore non abbassare il volume", router.Intent("pc_do", {"action": "volume_down"}))
    assert checked.name == "dont_act"


def test_an_action_the_tiny_model_never_learnt_is_left_to_the_ai(monkeypatch):
    a, ran = _mingo(monkeypatch, {}, ["thanks"])
    intent = router.Intent("send_invoice", {"client": "Rossi srl"})  # an add-on's action
    assert not classifier.knows_kind("send_invoice") and classifier.knows_kind("fix_pc:printer")
    assert a._check_ai(ODD, intent) is intent


def test_meant_runs_only_what_the_ai_may_pick(monkeypatch):
    a, ran = _mingo(monkeypatch, {}, [])
    assert "non lo so fare" in a.act_meant("act_unlearn", {"text": "x"}, "x")["text"]
    assert ran == []


@pytest.mark.parametrize("said, name", [
    ("ricordami cosa ti avevo detto sul compleanno di marta", "recall"),
    ("ricordami dove ho messo il passaporto", None),  # not saved as a fact
    ("ricordati che il codice del cancello è 4512", "remember_fact"),
    ("ricordami di chiamare il medico domani alle 9", "reminder"),
    ("traduci in inglese: dove si trova la stazione?", "chat"),
    ("spiegami la differenza tra ram e disco fisso", "chat"),
    ("è vero che fa bene spegnere il computer ogni sera?", "chat"),
    ("conviene tenere il portatile sempre attaccato?", "chat"),
    ("è vero che domani piove?", "weather"),  # a question for every day: its rule still takes it
    ("come si scrive qual è, con l'apostrofo?", "spell"),
    ("il computer è lentissimo", "performance"),
])
def test_questions_and_small_fixes(said, name):
    intent = router.route(said)
    if name is None:
        assert intent is None or intent.name != "remember_fact"
    else:
        assert intent is not None and intent.name == name, intent


def test_a_pc_action_only_the_ai_sees_is_asked_even_if_the_tiny_model_agrees(monkeypatch):
    # «abbassa la serranda»: both see «abbassa» and think of the volume; the rules know it is not an order for the PC
    a, ran = _mingo(monkeypatch, {"intent": "pc_do", "arg": "volume_down"}, ["pc_do:volume_down", "thanks"])
    checked = a._check_ai("abbassa la serranda", router.Intent("pc_do", {"action": "volume_down"}))
    assert isinstance(checked, dict) and checked["text"].startswith("Non sono sicuro")
    actions = [b["action"] for block in checked["blocks"] if block["type"] == "buttons" for b in block["buttons"]]
    assert actions[0] == "meant" and actions[-1] == "answer"


def test_a_sure_guess_never_runs_a_pc_action(monkeypatch):
    a = Assistant()
    monkeypatch.setattr(a, "_guesses", lambda text: [("pc_do:volume_down", 0.99)])
    assert a._guess("abbassa la serranda") is None
    monkeypatch.setattr(a, "_guesses", lambda text: [("fix_pc:printer", 0.99)])
    assert a._guess("la stampamte non va").name == "fix_pc"


@pytest.mark.parametrize("name, args", [("howto", {"topic": "screenshot"}), ("pc_do", {"action": "volume_up"}),
                                        ("undo_last", {}), ("group_files", {"kinds": [".pdf"], "folder": "Desktop"})])
def test_yes_runs_what_the_rules_read_too(monkeypatch, name, args):
    """«Parli di questo computer?» › «Sì»: the guides and the orders of the PC answered «non lo so fare» (2026-12-25)."""
    a, ran = _mingo(monkeypatch, {}, [])
    monkeypatch.setattr(a, f"do_{name}", lambda **kw: ran.append(kw) or {"text": "fatto"}, raising=False)
    assert a.act_meant(name, args, "x")["text"] == "fatto" and ran == [args]
