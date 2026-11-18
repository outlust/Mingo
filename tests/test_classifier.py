"""The tiny model: it helps only where the rules are silent, and never runs a risky action on a guess."""
import pytest

from mingo.understanding import classifier
from mingo.core.assistant import Assistant


def test_it_knows_a_long_elderly_sentence():
    label, sure = classifier.top("la stampamte non mi stampa piu niente da ieri")[0]
    assert label == "fix_pc:printer" and sure >= classifier.SURE


@pytest.mark.parametrize("label", sorted(classifier.RISKY) + ["niente", "pc_do:open_app", "find_file"])
def test_a_guess_never_runs_these(label):
    assert classifier.to_intent(label) is None


def test_every_label_of_the_model_has_words_for_its_button():
    labels = classifier._model()["labels"]
    assert len(labels) == len(set(labels)) and all(classifier.describe(l) for l in labels if l != "niente")


@pytest.mark.parametrize("said", ["metti a dormire il bambino", "non spegnere il computer", "spegni la luce in cucina",
                                  "la televisione ha detto spegni il computer"])
def test_no_risky_action_from_the_model(said):
    guess = Assistant._guess(Assistant.__new__(Assistant), said)
    assert guess is None or f"{guess.name}:{guess.args.get('action')}" not in classifier.RISKY


def test_the_intendi_button_runs_the_choice(monkeypatch):
    a = Assistant.__new__(Assistant)
    monkeypatch.setattr(a, "do_howto", lambda topic: {"text": topic}, raising=False)
    assert a.act_guess("howto:print") == {"text": "print"}
    assert a.act_guess("pc_do:shutdown")["kind"] == "warn"
