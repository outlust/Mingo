"""The tiny model: it helps only where the rules are silent, and never runs a risky action on a guess."""
import pytest

from mingo.understanding import classifier, learned, router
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


@pytest.mark.parametrize("said", ["non abbassare il volume", "no, non spegnere il computer", "mingo non chiuderlo"])
def test_an_order_not_to_is_never_run_on_a_guess(said):
    assert classifier.told_not_to(said)
    assert Assistant._guess(Assistant.__new__(Assistant), said) is None


@pytest.mark.parametrize("said", ["non mi va internet", "non riesco a stampare", "non sento niente"])
def test_a_problem_said_with_non_is_not_an_order_not_to(said):
    assert not classifier.told_not_to(said)


def test_the_model_knows_every_problem_and_guide_it_was_given_phrases_for():
    from pathlib import Path

    given = {line[3:].partition("|")[0].strip() for line in
             (Path(__file__).parents[1] / "packaging" / "data" / "frasi_di_tutti.txt").read_text(encoding="utf-8").splitlines()
             if line.startswith("## ")}
    assert given <= set(classifier._model()["labels"])


SMALL = "non riesco a leggere, è tutto minuscolo"


def test_rules_and_model_disagreeing_ask_with_both():
    # «minuscolo» made the rules take the resolution; the model is sure it is the small text (until 2026-12-10 the
    # example was «è comparsa una schermata blu», a screenshot for the rules: they read the blue screen now)
    said = SMALL
    answer = Assistant()._doubt(said, router.route(said))
    labels = [b["args"].get("label") for b in answer["blocks"][0]["buttons"]]
    assert labels == ["fix_pc:small_text", None] and answer["blocks"][0]["buttons"][1]["action"] == "as_said"


@pytest.mark.parametrize("said", ["alza il volume", "la stampante non stampa", "non mi va internet",
                                  "fammi uno screenshot", "trova la lettera per il comune"])
def test_rules_the_model_agrees_with_are_not_doubted(said):
    assert classifier.doubts(said, router.route(said)) is None


def test_a_button_choice_is_learnt_and_can_be_unlearnt(monkeypatch):
    said = "il coso per le foto non mi va"
    a = Assistant.__new__(Assistant)
    monkeypatch.setattr(a, "do_fix_pc", lambda problem: {"text": problem, "blocks": []}, raising=False)
    assert a._learnt(said) is None
    a.act_guess("fix_pc:webcam", said)
    assert a._learnt("Mingo, il coso per le foto non mi va!").args == {"problem": "webcam"}  # same words
    assert a._learnt("il coso per le foto non mi va mai") is None  # a word more: only offered first
    assert learned.close("il coso per le foto non mi va mai") == "fix_pc:webcam"
    learned.unremember(said)
    assert a._learnt(said) is None


def test_a_learnt_choice_is_never_a_risky_action():
    learned.remember("chiudi baracca", "pc_do:shutdown")
    assert Assistant._learnt(Assistant.__new__(Assistant), "chiudi baracca") is None


def test_saying_the_rules_were_right_stops_the_doubt():
    said = SMALL
    learned.remember(said, learned.RULES)
    assert Assistant()._doubt(said, router.route(said)) is None


def test_the_whole_way_ask_then_learn_then_answer(monkeypatch):
    a = Assistant()
    said = SMALL
    ran = []
    monkeypatch.setattr(a, "do_fix_pc", lambda problem: ran.append(problem) or {"text": "ok", "blocks": []},
                        raising=False)
    first = a.handle(said)
    assert first["text"].startswith("Non sono sicuro") and not ran  # asked, nothing run
    a.act("guess", first["blocks"][0]["buttons"][0]["args"])
    again = a.handle(said)  # the second time: straight to it, with the way out
    assert ran == ["small_text", "small_text"] and again["blocks"][-1]["buttons"][0]["action"] == "unlearn"


def test_no_doubt_offers_a_package_switched_off():
    said = "è comparsa una schermata blu e il computer si è riavviato"
    a = Assistant()
    a.settings.packages["screen"] = False  # the blue screen guide is in the screen package
    assert a._doubt(said, router.route(said)) is None
