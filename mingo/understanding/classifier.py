"""The tiny trained model: when the rules do not understand a sentence, it guesses which problem or action it is
about. Static word vectors (1.3 MB, from minishlab/blink-multilingual-64M, MIT) and a linear layer, in pure Python:
no numpy, about 5 ms a sentence. How it was chosen and measured: docs/piani/modelli-specifici.md."""
import functools
import json
import math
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
_NEEDS_DETAIL = {"pc_do:brightness_set", "pc_do:volume_set", "pc_do:open_app", "pc_do:open_folder"}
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


@functools.cache
def _model() -> dict:
    """Read once, the first time a sentence is not understood."""
    meta = json.loads((MODEL / "model.json").read_text(encoding="utf-8"))
    return {"vocab": {t: i for i, t in enumerate(meta["vocab"])}, "labels": meta["labels"], "dim": meta["dim"],
            "T": meta["temperature"], "scale": meta["scale"], "descriptions": meta["descriptions"],
            "emb": array("b", (MODEL / "emb.i8").read_bytes()),
            "w": array("f", (MODEL / "w.f32").read_bytes()), "b": array("f", (MODEL / "b.f32").read_bytes())}


def top(text: str, n: int = 3) -> list[tuple[str, float]]:
    """The n most likely labels with how sure the model is (0..1); [] if it knows none of the words."""
    m = _model()
    ids = [i for w in _words(text) for i in _pieces(w, m["vocab"])]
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


def to_intent(label: str) -> Intent | None:
    """What Mingo runs for a label; None if a guess must never run it (risky, needs a detail, or «nothing»)."""
    if label in RISKY or label in _NEEDS_DETAIL:
        return None
    kind, _, what = label.partition(":")
    if kind == "fix_pc":
        return Intent("fix_pc", {"problem": what})
    if kind == "howto":
        return Intent("howto", {"topic": what})
    if kind == "pc_do":
        return Intent("pc_do", {"action": what})
    return Intent(label) if label in _SAFE else None


def describe(label: str) -> str:
    """«la stampante non stampa»: the label in plain words, for the «Intendi…?» buttons."""
    text = _model()["descriptions"].get(label, "")
    return text[:1].lower() + text[1:]


if __name__ == "__main__":
    assert to_intent("pc_do:shutdown") is None and to_intent("fix_pc:printer").args == {"problem": "printer"}
    print(top("la stampamte non mi stampa piu niente"))
