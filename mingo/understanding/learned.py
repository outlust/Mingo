"""What the person taught Mingo by pressing a button. They said «il coso per le foto non mi va» and then picked
«Intendi: la fotocamera non funziona?»: the next time Mingo answers that straight away. It learns how *this* person
speaks, which no phrase written in advance can know.

Kept on this PC only (data_dir()/capito.json), as the roots of the words (after the same cleaning the tiny model
gets) and never the sentence: [«coso», «foto», «non», «va»]. The roots are compared as a set, so the same words in
another order, with «Mingo,» or another article, are the same request; a word more or less is not («la stampante non
va» is not «la stampante va»), and then the choice only comes first among the «Intendi…?» buttons."""
import json
import logging
import time
import unicodedata

from mingo.core.config import data_dir, write_safely

log = logging.getLogger(__name__)
FILE = "capito.json"
MOST = 500  # the oldest choices go when there are more
RULES = "rules"  # «what the rules said was right»: no doubt about that sentence again
CLOSE = 0.6  # this much of the roots in common (and at least two): the choice is offered first, never run

# words that say nothing about the request, and are dropped («per favore mingo, la stampante» = «la stampante»)
_FILLER = {"il", "lo", "la", "i", "gli", "le", "l", "un", "uno", "una", "un'", "di", "del", "della", "dello", "dei",
           "degli", "delle", "a", "al", "alla", "e", "ed", "che", "mi", "ti", "ci", "si", "mingo", "ehi", "dai",
           "senti", "scusa", "per", "favore", "prego", "ma", "allora", "ecco", "beh", "boh", "oh", "eh", "ah", "po"}


def key(text: str) -> list[str]:
    """The roots of the words that count: «Mingo, la stampante fa le bizze!» → [«bizze», «fa», «stamp»]."""
    from mingo.understanding import classifier

    said = unicodedata.normalize("NFKD", classifier.prepare(text).lower()).encode("ascii", "ignore").decode()
    words = [w for w in classifier._words(said) if w.isalnum() and w not in _FILLER]
    return sorted({w[:classifier.STEM] for w in words})


def _path():
    return data_dir() / FILE


def _load() -> list[dict]:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []  # none yet, or a broken file: Mingo starts again, it never stops for this


def remember(text: str, label: str) -> None:
    """«this sentence meant that»: a label of the tiny model, or RULES. A newer choice for the same words wins."""
    k = key(text)
    if not k:
        return
    kept = [c for c in _load() if c.get("key") != k]
    kept.append({"key": k, "label": label, "ts": int(time.time())})
    try:
        write_safely(_path(), json.dumps(kept[-MOST:], ensure_ascii=False))
    except OSError:  # a full or read-only disk: the button still does what was asked, Mingo just does not learn
        log.warning("could not keep what was chosen", exc_info=True)


def recall(text: str) -> str | None:
    """The label chosen for these same words, or None."""
    k = key(text)
    return next((c["label"] for c in reversed(_load()) if k and c.get("key") == k), None)


def close(text: str) -> str | None:
    """The label chosen for a sentence much like this one («la stampante fa sempre le bizze»), to offer first."""
    k = set(key(text))
    best, score = None, 0.0
    for c in _load():
        other = set(c.get("key", []))
        shared = len(k & other)
        s = shared / len(k | other) if shared >= 2 else 0.0
        if s >= CLOSE and s >= score and c.get("label") != RULES:
            best, score = c["label"], s
    return best


def unremember(text: str) -> None:
    """«Non intendevo questo»: the choice for these words goes."""
    k = key(text)
    kept = [c for c in _load() if c.get("key") != k]
    if len(kept) != len(_load()):
        write_safely(_path(), json.dumps(kept, ensure_ascii=False))
