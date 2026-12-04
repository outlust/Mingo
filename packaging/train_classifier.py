"""Trains Mingo's tiny model (mingo/understanding/classifier.py): the guess Mingo makes when no rule understands a
request, so it can understand it said in a way no rule was written for.

    python packaging/train_classifier.py <folder of minishlab/blink-multilingual-64M>

The folder holds model.safetensors and tokenizer.json from https://huggingface.co/minishlab/blink-multilingual-64M
(MIT). Only for training: it needs numpy, Mingo itself does not. About 10 minutes. Run it again after adding phrases
to packaging/data/frasi_di_tutti.txt or after changing the rules, the problems or the guides.

What it learns from:
  - packaging/data/frasi_di_tutti.txt: the requests as people say them, by label, each also «said» with the voice's
    effects (voice_corpus.speak). They count the most, and a fifth of them is kept aside first to choose how sure
    the model may say it is: on them it may act wrongly on at most WRONG_AT_SURE of the phrases;
  - the corpora in packaging/ (intent, fixit, skills, create, heldout, simple), labelled with what the rules do;
  - every problem's examples (PROBLEMS) and the phrases in tests/data/parole_semplici.txt;
  - «niente»: what Mingo must not act on (an order not to, a sentence about something that is not the PC).

What it reads of a sentence: the mean of its words' vectors (what the words mean) and the roots of its words learnt
from the everyday phrases («scotta», «scottava» → «scott»), which the vectors alone do not tell.
"""
import json
import random
import struct
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import numpy as np  # noqa: E402

import heldout_corpus  # noqa: E402
import simple_corpus  # noqa: E402
import voice_corpus  # noqa: E402
from mingo.understanding import classifier, problems, router  # noqa: E402

OUT = classifier.MODEL
SEED = 5
PER_CORPUS = 25000  # voice_corpus.requests: problems, actions, guides, new files and everyday requests
EVERYDAY = HERE / "data" / "frasi_di_tutti.txt"  # the requests as people say them, by label
SAID_AGAIN = 4  # each of those also said this many times with the voice's effects
EVERYDAY_WEIGHT = 4.0  # and they count more than the corpora's: they are how people really speak
WRONG_AT_SURE = 0.01  # of the phrases kept aside, at most this part may be acted on wrongly
ASIDE = 0.2  # the part of them kept aside to measure the model on sentences it has not seen
MIN_EXAMPLES = 8  # a label seen fewer times than this is left out: the model would only guess it at random
label_of = classifier.label_of  # the rules are the teacher: what they answered, as a label of the model


def everyday() -> tuple[list[tuple[str, str]], dict]:
    """(sentence, label) from frasi_di_tutti.txt, and the button's words of the labels that give them."""
    out, words, label = [], {}, None
    for line in EVERYDAY.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("## "):
            label, _, said = (x.strip() for x in line[3:].partition("|"))
            if said:
                words[label] = said
        elif line and not line.startswith("#") and label:
            out.append((line, label))
    return out, words


def sentences(rng: random.Random) -> list[tuple[str, str]]:
    """(sentence, label): what the rules do with each sentence of the corpora, as written and as said."""
    raw = []  # (sentence, label wanted by the corpus or None, «!» when the sentence asks for nothing)
    for _ in range(PER_CORPUS):
        s, want, _, _ = voice_corpus.requests(rng)
        raw.append((s, None, isinstance(want, str) and want.startswith("!")))
    for cases in (heldout_corpus.CASES, heldout_corpus.CASES_B, heldout_corpus.CASES_C, heldout_corpus.CASES_D,
                  simple_corpus.CASES, simple_corpus.SHORT_CASES):
        raw += [(s, None, want.startswith("!")) for s, want in cases]
    for e in problems.entries():  # the problem's own examples: that problem, whatever comes first in ORDER
        raw += [(s, f"fix_pc:{e['id']}", False) for s in e.get("examples", [])]
    everyday = HERE.parent / "tests" / "data" / "parole_semplici.txt"
    for line in everyday.read_text(encoding="utf-8").splitlines():
        if "|" in line and not line.startswith("#"):
            s, want = (x.strip() for x in line.split("|"))
            raw.append((s, want if ":" in want else None, False))
    out = []
    for s, want, nothing in raw:
        for said in (s, voice_corpus.speak(s, rng)[0]):
            got = want or label_of(router.route(said))
            if got is None and nothing:
                got = "niente"  # «non spegnere il computer»: left alone, and the model must leave it too
            if got:
                out.append((said, got))
    return out


# ---- the word vectors ---------------------------------------------------------------------------------------

def load_vectors(folder: Path):
    """The tokenizer's pieces and the float32 vector of each, from the model's files."""
    vocab = json.loads((folder / "tokenizer.json").read_text(encoding="utf-8"))["model"]["vocab"]
    with open(folder / "model.safetensors", "rb") as f:
        size = struct.unpack("<Q", f.read(8))[0]
        head = json.loads(f.read(size))["embeddings"]
        assert head["dtype"] == "F32", head
        rows, dim = head["shape"]
        data = np.frombuffer(f.read(), dtype=np.float32, count=rows * dim).reshape(rows, dim)
    return vocab, data


def fit(X, y, weight, n_lab: int):
    """Softmax regression; every label weighs the same whatever its number of sentences."""
    dim = X.shape[1]
    w = np.zeros((dim, n_lab), np.float32)
    b = np.zeros(n_lab, np.float32)
    freq = np.bincount(y, weights=weight, minlength=n_lab).astype(np.float32)
    weight = weight / np.sqrt(np.maximum(freq, 1))[y]
    weight = (weight / weight.mean()).astype(np.float32)
    onehot = np.eye(n_lab, dtype=np.float32)[y]
    m_w, v_w, m_b, v_b = np.zeros_like(w), np.zeros_like(w), np.zeros_like(b), np.zeros_like(b)
    lr, decay = 0.05, 1e-4
    for step in range(1, 1201):
        z = X @ w + b
        z -= z.max(axis=1, keepdims=True)
        p = np.exp(z)
        p /= p.sum(axis=1, keepdims=True)
        g = (p - onehot) * weight[:, None] / len(y)
        gw, gb = X.T @ g + decay * w, g.sum(axis=0)
        for param, grad, m, v in ((w, gw, m_w, v_w), (b, gb, m_b, v_b)):
            m *= 0.9
            m += 0.1 * grad
            v *= 0.999
            v += 0.001 * grad * grad
            param -= lr * (m / (1 - 0.9 ** step)) / (np.sqrt(v / (1 - 0.999 ** step)) + 1e-8)
    return w, b


def temperature(z, y, labels) -> float:
    """The temperature for how sure the model says it is, chosen on phrases it has not learnt: the one that lets it
    act on most of them (sure ≥ classifier.SURE) while acting wrongly on at most WRONG_AT_SURE of them."""
    runs = np.array([classifier.to_intent(label) is not None for label in labels])
    best = None
    for t in np.arange(0.05, 3.01, 0.05):
        zt = z / t
        p = np.exp(zt - zt.max(axis=1, keepdims=True))
        p /= p.sum(axis=1, keepdims=True)
        pick = p.argmax(axis=1)
        sure = (p.max(axis=1) >= classifier.SURE) & runs[pick]
        wrong = (sure & (pick != y)).sum()
        if wrong <= WRONG_AT_SURE * len(y) and (best is None or sure.sum() > best[1]):
            best = (float(t), int(sure.sum()), int(wrong), float((pick == y).mean()))
    t, sure, wrong, right = best or (3.0, 0, 0, 0.0)
    print(f"frasi di tutti i giorni messe da parte: {len(y)}, prima scelta giusta {right:.1%}; temperatura {t:.2f}: "
          f"agisce su {sure}, sbagliando {wrong}")
    return t


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    folder = Path(sys.argv[1])
    start = time.time()
    rng = random.Random(SEED)
    data = [(s, label, -1) for s, label in sentences(rng)]  # (sentence, label, which everyday phrase or -1)
    phrases, words = everyday()
    for k, (s, label) in enumerate(phrases):
        data += [(s, label, k)] + [(voice_corpus.speak(s, rng)[0], label, k) for _ in range(SAID_AGAIN)]
    counts = Counter(label for _, label, _ in data)
    data = [d for d in data if counts[d[1]] >= MIN_EXAMPLES]
    labels = sorted({label for _, label, _ in data})
    print(f"{len(data)} frasi, {len(labels)} etichette [{time.time() - start:.0f} s]")
    left = sorted(label for label, c in counts.items() if c < MIN_EXAMPLES)
    if left:
        print(f"   lasciate fuori (meno di {MIN_EXAMPLES} frasi): {', '.join(left)}")

    full_vocab, vectors = load_vectors(folder)
    texts = [classifier.prepare(s) for s, _, _ in data]
    used = sorted({i for t in texts for w in classifier._words(t) for i in classifier._pieces(w, full_vocab)})
    by_id = {i: t for t, i in full_vocab.items()}
    pieces = [by_id[i] for i in used]
    small = {p: j for j, p in enumerate(pieces)}
    emb = vectors[used]
    scale = np.abs(emb).max(axis=1) / 127
    scale[scale == 0] = 1
    emb_i8 = np.round(emb / scale[:, None]).astype(np.int8)
    emb_q = emb_i8.astype(np.float32) * scale[:, None].astype(np.float32)  # as the model will read them

    def vec(text):
        ids = [i for w in classifier._words(text) for i in classifier._pieces(w, small)]
        if not ids:
            return np.zeros(emb_q.shape[1], np.float32)
        v = emb_q[ids].sum(axis=0)
        return v / (np.linalg.norm(v) or 1)

    X = np.stack([vec(t) for t in texts])
    # the roots of the words of the everyday phrases (seen in at least two of them): what the word vectors alone do
    # not tell («scotta» → the PC is too hot); each sentence's roots count 1/√n
    root_count = Counter(r for t, d in zip(texts, data) if d[2] >= 0 and d[0] == phrases[d[2]][0]
                         for r in classifier.stems(t))
    roots = sorted(r for r, c in root_count.items() if c >= 2)
    root_index = {r: j for j, r in enumerate(roots)}
    R = np.zeros((len(texts), len(roots)), np.float32)
    for i, t in enumerate(texts):
        js = [root_index[r] for r in classifier.stems(t) if r in root_index]
        if js:
            R[i, js] = 1 / np.sqrt(len(js))
    X = np.hstack([X, R])
    print(f"   {len(roots)} radici di parole")
    index = {label: j for j, label in enumerate(labels)}
    y = np.array([index[label] for _, label, _ in data])
    phrase = np.array([k for _, _, k in data])
    # a part of the everyday phrases (each with all the ways it was said) kept aside: how sure the model may say it
    # is (the temperature) is measured on sentences it has not learnt, then it learns them all
    aside = set(np.random.default_rng(SEED).permutation(len(phrases))[:int(len(phrases) * ASIDE)].tolist())
    is_aside = np.array([k in aside for k in phrase])
    weight = np.where(phrase >= 0, EVERYDAY_WEIGHT, 1.0).astype(np.float32)
    first = np.flatnonzero(~is_aside)
    val = np.flatnonzero(is_aside & np.array([data[i][0] == phrases[data[i][2]][0] for i in range(len(data))]))
    w, b = fit(X[first], y[first], weight[first], len(labels))
    best_t = temperature(X[val] @ w + b, y[val], labels)
    w, b = fit(X, y, weight, len(labels))
    old = json.loads((OUT / "model.json").read_text(encoding="utf-8"))
    descriptions = {label: old["descriptions"][label] for label in labels if label in old["descriptions"]}
    descriptions.update({label: said for label, said in words.items() if label in index})
    for label in labels:
        if label not in descriptions:  # a new label: its first example, or the shortest sentence the rules give it
            pid = label.partition(":")[2]
            e = problems.entry(pid) if label.startswith("fix_pc:") else None
            text = (e["examples"][0] if e and e.get("examples") else
                    min((s for s, lab, _ in data if lab == label and s.islower()), key=len, default=label))
            descriptions[label] = text[:1].upper() + text[1:]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "emb.i8").write_bytes(emb_i8.tobytes())
    dim = emb_q.shape[1]
    (OUT / "w.f32").write_bytes(w[:dim].astype("<f4").tobytes())
    (OUT / "ws.f32").write_bytes(w[dim:].astype("<f4").tobytes())
    (OUT / "b.f32").write_bytes(b.astype("<f4").tobytes())
    meta = {"source": "minishlab/blink-multilingual-64M", "vocab": pieces, "labels": labels, "temperature": best_t,
            "dim": int(dim), "stems": roots, "scale": [float(s) for s in scale], "threshold": classifier.SURE,
            "risky": sorted(classifier.RISKY), "descriptions": descriptions}
    (OUT / "model.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    print(f"scritto {OUT} ({len(pieces)} pezzi di parola) [{time.time() - start:.0f} s]")


if __name__ == "__main__":
    main()
