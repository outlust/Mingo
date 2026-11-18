"""The problem engine (mingo/understanding/problems.py): every problem has one entry in the one ORDER, an answer, and examples
that lead to it. See docs/architettura-pacchetti.md, section 10."""
from mingo import packages
from mingo.understanding import problems
from mingo.core.assistant import Assistant


def test_order_and_entries_are_the_same_problems():
    ids = [e["id"] for e in problems.entries()]
    assert len(ids) == len(set(ids)), "a problem with two entries"
    assert len(problems.ORDER) == len(set(problems.ORDER)), "a problem twice in ORDER"
    assert set(ids) == set(problems.ORDER)


def test_every_problem_is_answered():
    for e in problems.entries():
        answered_by = problems.entry(e.get("same_as", e["id"]))  # cert_error is answered by the time check
        assert answered_by.get("fix") or answered_by.get("guide"), e["id"]


def test_package_problems_have_examples_that_lead_to_them():
    for p in packages.ALL:
        for e in getattr(p, "PROBLEMS", []):
            assert len(e["examples"]) >= 3, e["id"]
            for example in e["examples"]:
                assert problems.match(example) == e["id"], (p.NAME, example)


def test_a_guide_and_a_check_answer_through_the_engine(monkeypatch):
    out = Assistant().do_fix_pc("offscreen_window")
    assert out["kind"] == "info" and out["blocks"][0]["buttons"][0]["style"] == "primary"
    monkeypatch.setattr("mingo.tools.fixit.IS_WINDOWS", True)
    monkeypatch.setattr(Assistant, "_fix_battery", lambda self: {"text": "batteria ok"})
    assert Assistant().do_fix_pc("battery")["text"] == "batteria ok"
    assert "Non conosco" in Assistant().do_fix_pc("nothing_like_this")["text"]


def test_a_problem_of_a_package_switched_off(monkeypatch):
    from mingo.packages.devices import windows

    monkeypatch.setattr("mingo.tools.fixit.IS_WINDOWS", True)
    monkeypatch.setattr("mingo.tools.pcdo.IS_WINDOWS", True)
    monkeypatch.setattr(windows, "service_running", lambda name: None)
    monkeypatch.setattr(windows, "printers", lambda: [])
    monkeypatch.setattr(windows, "bluetooth", lambda core, on: {"text": f"bluetooth {on}"})
    a = Assistant()
    assert "stampante" in a.handle("la stampante non stampa")["text"].lower()
    assert a.handle("accendi il bluetooth")["text"] == "bluetooth True"
    a.settings.packages["devices"] = False
    off = "Questo è nel pacchetto Periferiche, spento: accendilo da Impostazioni → Pacchetti"
    for said in ("la stampante non stampa", "non riesco a espellere la chiavetta", "accendi il bluetooth"):
        assert a.handle(said)["text"] == off, said
