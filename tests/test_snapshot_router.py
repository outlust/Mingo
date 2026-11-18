"""The router's photograph: about 2000 requests from the corpora must get the same answer as when it was taken.
A wanted change of answers: run python packaging/make_snapshot.py and explain the differences in the commit."""
import json
import os
import sys

from mingo.understanding import router

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "packaging"))

from make_snapshot import OUT, answer  # noqa: E402


def _differences(cases, route) -> list[str]:
    return [f"{text!r}: was {want}, now {got}" for text, want in cases if (got := answer(route(text))) != want]


def test_the_router_answers_as_in_the_snapshot():
    with open(OUT, encoding="utf-8") as f:
        data = json.load(f)
    assert len(data["route"]) >= 2000 and len(data["followup"]) == 50
    diff = _differences(data["route"], router.route)
    diff += _differences(data["followup"], lambda t: router.route_followup(t, data["shown"]))
    assert not diff, f"{len(diff)} answers changed, the first ones:\n" + "\n".join(diff[:20])
