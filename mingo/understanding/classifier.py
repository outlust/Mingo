"""The tiny trained model: when the rules do not understand a sentence, it guesses which problem or action it is
about. Static word vectors (1.3 MB, from minishlab/blink-multilingual-64M, MIT) and a linear layer, in pure Python:
no numpy, about 5 ms a sentence. How it was chosen and measured: docs/piani/modelli-specifici.md."""
import functools
import json
import math
import re
import unicodedata
from array import array
from pathlib import Path

from mingo.core.intent import Intent

MODEL = Path(__file__).parents[1] / "data" / "classifier"
SURE = 0.95  # below this Mingo does not act, it asks with buttons (threshold measured on held-out phrases)
# never chosen by the model, only by the rules (which then ask to confirm): they cut the person off or cannot be undone
RISKY = {"pc_do:shutdown", "pc_do:restart", "pc_do:sleep", "pc_do:lock", "pc_do:empty_bin", "pc_do:wifi_off",
         "pc_do:bluetooth_off"}
# actions that need a detail the model cannot give (which level, which app, which folder)
NEEDS_DETAIL = {"pc_do:brightness_set", "pc_do:volume_set", "pc_do:open_app", "pc_do:open_folder"}
# other requests safe to run on a guess, with no detail
_SAFE = {"performance", "space", "pc_security", "check_downloads", "help", "greeting", "thanks", "how_are_you",
         "time", "reminders_list"}


def _punct(ch: str) -> bool:
    o = ord(ch)
    return 33 <= o <= 47 or 58 <= o <= 64 or 91 <= o <= 96 or 123 <= o <= 126 or unicodedata.category(ch).startswith("P")


def _words(text: str) -> list[str]:
    """Lower case, punctuation split off: as the tokenizer the model was trained with."""
    out, cur = [], []
    for ch in text.lower():
        if ch in "\x00�" or (unicodedata.category(ch) in ("Cc", "Cf") and ch not in "\t\n\r"):
            continue
        if ch.isspace() or _punct(ch):
            if cur:
                out.append("".join(cur))
                cur = []
            if not ch.isspace():
                out.append(ch)
        else:
            cur.append(ch)
    if cur:
        out.append("".join(cur))
    return out


def _pieces(word: str, vocab: dict) -> list[int]:
    """Longest known pieces first («stampamte» → stamp ##am ##te); a word with an unknown piece is dropped."""
    ids, start = [], 0
    while start < len(word) <= 100:
        for end in range(len(word), start, -1):
            piece = word[start:end] if start == 0 else "##" + word[start:end]
            if piece in vocab:
                ids.append(vocab[piece])
                start = end
                break
        else:
            return []
    return ids


def stems(text: str) -> list[str]:
    """The roots of the words, as the model learnt them from everyday phrases: «scotta», «scottava» → «scott»;
    short words (articles, «di», «il») say nothing. `text` is already prepared."""
    plain = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    return sorted({w[:STEM] for w in _words(plain) if len(w) > 3 and w.isalpha()})


STEM = 5  # letters of a word's root


@functools.cache
def _model() -> dict:
    """Read once, the first time a sentence is not understood."""
    meta = json.loads((MODEL / "model.json").read_text(encoding="utf-8"))
    return {"vocab": {t: i for i, t in enumerate(meta["vocab"])}, "labels": meta["labels"], "dim": meta["dim"],
            "T": meta["temperature"], "scale": meta["scale"], "descriptions": meta["descriptions"],
            "emb": array("b", (MODEL / "emb.i8").read_bytes()),
            "w": array("f", (MODEL / "w.f32").read_bytes()), "b": array("f", (MODEL / "b.f32").read_bytes()),
            "stems": {t: i for i, t in enumerate(meta.get("stems", []))},
            "ws": array("f", (MODEL / "ws.f32").read_bytes()) if meta.get("stems") else array("f")}


def prepare(text: str) -> str:
    """What the model reads: the sentence as the rules read it, without what speaking added, with the typed letters
    put back and in Mingo's words («la freccina» → «il mouse»). The same in packaging/train_classifier.py."""
    from mingo.understanding import heard, plain

    return plain.translate(heard.swaps(heard.fix(text)))


def top(text: str, n: int = 3) -> list[tuple[str, float]]:
    """The n most likely labels with how sure the model is (0..1); [] if it knows none of the words."""
    m = _model()
    said = prepare(text)
    ids = [i for w in _words(said) for i in _pieces(w, m["vocab"])]
    if not ids:
        return []
    dim, emb, scale = m["dim"], m["emb"], m["scale"]
    v = [0.0] * dim
    for i in ids:  # the sentence is the mean of its word vectors, then length 1
        s, base = scale[i], i * dim
        for k in range(dim):
            v[k] += emb[base + k] * s
    norm = math.sqrt(sum(x * x for x in v)) or 1.0
    labels, w = m["labels"], m["w"]
    z = list(m["b"])
    roots = [m["stems"][r] for r in stems(said) if r in m["stems"]]
    for r in roots:  # the roots it learnt, each counting 1/√n so a long sentence does not count more
        row = r * len(labels)
        for j in range(len(labels)):
            z[j] += m["ws"][row + j] / math.sqrt(len(roots))
    for k in range(dim):
        x = v[k] / norm
        row = k * len(labels)
        for j in range(len(labels)):
            z[j] += x * w[row + j]
    top_z = max(z)
    e = [math.exp((t - top_z) / m["T"]) for t in z]
    total = sum(e)
    best = sorted(range(len(labels)), key=e.__getitem__, reverse=True)[:n]
    return [(labels[j], e[j] / total) for j in best]


def told_not_to(text: str) -> bool:
    """«non spegnere il computer», «no, non abbassare il volume»: an order not to do something. The model reads
    words, not their order, so it would see «spegnere il computer»: Mingo never acts on its guess then."""
    from mingo.understanding.problems import _plain

    return bool(re.match(r"(?:(?:no|mingo|ehi|per\s+favore|ti\s+prego)\s+)*non\s+(?:(?:mi|ci|lo|la|li|le|ti|piu)\s+)*"
                         r"\w+(?:are|ere|ire|(?:ar|er|ir)(?:lo|la|li|le|mi|ci|ne))\b", _plain(text)))


_WITH_DETAIL = ("fix_pc", "howto", "pc_do")


def label_of(intent: Intent | None) -> str | None:
    """The model's label for what the rules answered: «fix_pc:printer», «pc_do:volume_up», «weather»."""
    if intent is None:
        return None
    if intent.name == "chat":
        return "niente"  # a chat with the AI: nothing the model should run
    if intent.name == "doc_work":  # the open document: the catalog's two actions (an outline, or corrected)
        return "doc_outline" if intent.args.get("mode") == "outline" else "doc_correct"
    if intent.name in _WITH_DETAIL:
        what = next((intent.args.get(k) for k in ("problem", "topic", "action", "task") if intent.args.get(k)), None)
        return f"{intent.name}:{what}" if isinstance(what, str) else None
    return intent.name


ON_A_LINK = {"check_url", "open_site", "read_page", "remember_link"}  # what the rules read from a web address
DOUBT = 0.5  # the model's first choice at least this sure…
DOUBT_TIMES = 10  # …and this many times surer of it than of what the rules said: Mingo asks instead of running it
DOUBT_WORDS = 3  # «bluetooth off», «luminosità su»: a command this short the rules read exactly, the model cannot


def doubts(text: str, intent: Intent) -> str | None:
    """What the model is sure the person meant, when it is not what the rules understood: «è comparsa una schermata
    blu» is the blue screen, not a screenshot (the rules saw «schermata»). None when they agree, or the model does
    not know that request, or it is not sure. Measured: docs/piani/modelli-specifici.md."""
    said = label_of(intent)
    m = _model()
    if said is None or said not in m["labels"] or told_not_to(text):  # it reads words, not «non»: no say then
        return None
    if said in ON_A_LINK:  # «è sicuro paypa1.com?»: the rules read the address, the model only bits of it
        return None
    if sum(w.isalnum() for w in _words(prepare(text))) < DOUBT_WORDS:
        return None
    every = dict(top(text, len(m["labels"])))
    best = max(every, key=every.get, default=None)
    if (best and best != said and every[best] >= DOUBT and every[best] >= DOUBT_TIMES * every.get(said, 0.0)
            and to_intent(best)):
        return best
    return None


def to_intent(label: str) -> Intent | None:
    """What Mingo runs for a label; None if a guess must never run it (risky, needs a detail, or «nothing»)."""
    if label in RISKY or label in NEEDS_DETAIL:
        return None
    kind, _, what = label.partition(":")
    if kind in ("listen", "speak_answers", "use_voice"):  # catalog.OWN: «listen:off»
        return Intent(kind, {} if what == "asked" else {"on": what == "on"})
    if kind == "fix_pc":
        return Intent("fix_pc", {"problem": what})
    if kind == "howto":
        return Intent("howto", {"topic": what})
    if kind == "pc_do":
        return Intent("pc_do", {"action": what})
    return Intent(label) if label in _SAFE else None


def knows_kind(label: str | None) -> bool:
    """Was the model trained on this kind of action («fix_pc» of «fix_pc:printer»)? An add-on's actions, «write» or
    «convert_file» are not: about them it has no opinion."""
    kinds = {lab.split(":")[0] for lab in _model()["labels"]}
    return bool(label) and label.split(":")[0] in kinds


def describe(label: str) -> str:
    """«la stampante non stampa»: the label in plain words, for the «Intendi…?» buttons."""
    text = _model()["descriptions"].get(label, "")
    return text[:1].lower() + text[1:]


if __name__ == "__main__":
    assert to_intent("pc_do:shutdown") is None and to_intent("fix_pc:printer").args == {"problem": "printer"}
    print(top("la stampamte non mi stampa piu niente"))
