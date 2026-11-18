"""The router's photograph: about 2000 requests taken from the corpora, each with what router.route gives today,
plus 50 follow-ups to a list of 5 files (router.route_followup). tests/test_snapshot_router.py checks that the
router still gives the same answers, so moving rules around cannot change Mingo without anyone noticing.

The requests come from the corpus generators with fixed seeds, so the same code always makes the same list.

Usage: python packaging/make_snapshot.py      rewrites tests/data/router_snapshot.json from the current code
Run it only when a change of answers is wanted, and explain the differences in the commit.
"""
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "tests", "data", "router_snapshot.json")
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, HERE)

SHOWN = 5  # files in the list the follow-ups talk about


def answer(intent) -> list | None:
    """An Intent as plain JSON values: [name, args] or None."""
    return None if intent is None else json.loads(json.dumps([intent.name, intent.args], default=str))


def followups() -> list[str]:
    """50 short replies to a list of files: opening, which one, where it is, and some that are not follow-ups."""
    which = ["il primo", "la seconda", "il terzo", "la quarta", "il quinto", "l'ultimo", "il 2", "la 4"]
    ask = ["apri {w}", "aprimi {w}", "{w}", "quello {w}", "{w} dov'è", "fammi vedere dove sta {w}"]
    out = [a.format(w=w) for a in ask for w in which[:6]]  # 36
    out += ["aprilo", "aprila", "apri pure", "ok aprilo", "si aprila", "dov'è", "in che cartella si trova",
            "mostramelo nella cartella", "cerca il primo", "trova la seconda bolletta",
            "apri il secondo file che ti ho detto ieri sera", "grazie", "che tempo fa", "4"]
    return out


def requests() -> list[str]:
    import create_corpus
    import fixit_corpus
    import heldout_corpus
    import intent_corpus
    import simple_corpus
    import skills_corpus
    import voice_corpus

    out = [c["text"] for c in intent_corpus.generate(700, seed=9)]
    for make, seed, n in ((fixit_corpus.make, 7, 250), (skills_corpus.make, 11, 300), (create_corpus.make, 31, 150)):
        rng = random.Random(seed)
        out += [make(rng)[0] for _ in range(n)]
    rng = random.Random(5)
    out += [voice_corpus.speak(voice_corpus.requests(rng)[0], rng)[0] for _ in range(250)]
    rng = random.Random(77)
    out += [text for text, _ in heldout_corpus.CASES]
    out += [voice_corpus.speak(rng.choice(heldout_corpus.CASES)[0], rng)[0] for _ in range(100)]
    rng = random.Random(13)
    out += rng.sample([text for text, _ in simple_corpus.CASES], 150)
    out += [text for text, _ in simple_corpus.SHORT_CASES][:100]
    return list(dict.fromkeys(out))  # without repeats, in the same order


def main() -> None:
    from mingo import router

    data = {"shown": SHOWN,
            "route": [[t, answer(router.route(t))] for t in requests()],
            "followup": [[t, answer(router.route_followup(t, SHOWN))] for t in followups()]}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=0)
        f.write("\n")
    print(f"{len(data['route'])} requests, {len(data['followup'])} follow-ups -> {os.path.normpath(OUT)}")


if __name__ == "__main__":
    main()
