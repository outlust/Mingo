"""A big test of the correction: real Italian sentences (Tatoeba), everyday mistakes put into them on purpose, and
right sentences left as they are. Measures, for each kind of mistake, how many are fixed, and how many right
sentences get spoiled; prints the misses and the spoiled sentences to improve mingo/tools/italian.py.

Usage:
  python packaging/italian_corpus.py make <ita_sentences.tsv> <out.jsonl> [n]   10 000 test pairs by default
  python packaging/italian_corpus.py rules <pairs.jsonl>                        rules + word list (no AI), all
  python packaging/italian_corpus.py ai <llama-server> <model.gguf> <pairs.jsonl> <shard> <shards> <n>
"""
import collections
import json
import random
import re
import sys
import time
import os

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.stdout.reconfigure(encoding="utf-8")

ACCENTS = {"è": "e", "perché": "perchè", "poiché": "poichè", "affinché": "affinchè", "più": "piu", "già": "gia",
           "così": "cosi", "però": "pero", "città": "citta", "università": "universita", "perché?": "perchè?",
           "lunedì": "lunedi", "martedì": "martedi", "venerdì": "venerdi", "papà": "papa'", "né": "nè", "sé": "se",
           "cioè": "cioe", "là": "la'", "lì": "li'", "può": "puo", "giù": "giu", "su": "sù", "qui": "quì", "qua": "quà",
           "fa": "fà", "sta": "stà", "va": "và", "tè": "te"}
DOUBLES = {"acqua": "aqua", "soprattutto": "sopratutto", "proprio": "propio", "guerra": "guera", "settimana": "setimana",
           "attenzione": "atenzione", "appena": "apena", "oggetto": "ogetto", "eccezione": "eccezzione",
           "abbastanza": "abastanza", "cappotto": "capotto", "pizza": "piza", "scuola": "squola", "cuore": "quore",
           "coscienza": "coscenza", "scienza": "scenza", "efficiente": "efficente", "piuttosto": "piutosto",
           "obbligo": "obligo", "macchina": "machina", "ospedale": "ospedalle", "aereo": "areo", "provare": "provvare",
           "accanto": "acanto", "subito": "subbito", "fabbrica": "fabrica", "camera": "cammera", "Roma": "Roma"}
_PART = r"(\w+(?:ato|uto|ito)|fatto|detto|letto|scritto|visto|preso|messo|chiesto|risposto|perso|vinto|aperto|chiuso|deciso)"
SWAPS = [  # (kind, pattern in the right sentence, how it is written wrong)
    ("ha→a", rf"\bha {_PART}\b", r"a \1"),
    ("ho→o", rf"\b[Hh]o {_PART}\b", r"o \1"),
    ("hanno→anno", rf"\bhanno {_PART}\b", r"anno \1"),
    ("c'è→cè", r"\bc'è\b", "cè"),
    ("c'è→ce", r"\b[Cc]'è\b", "ce"),
    ("qual è→qual'è", r"\b([Qq])ual è\b", r"\1ual'è"),
    ("un altro→un'altro", r"\bun altro\b", "un'altro"),
    ("po'→pò", r"\bpo'", "pò"),
    ("d'accordo→daccordo", r"\bd'accordo\b", "daccordo"),
    ("sono→è (accordo)", r"\b(loro|ragazzi|bambini|studenti|amici|genitori|tutti) sono\b", r"\1 è"),
    ("hanno→ha (accordo)", r"\b(loro|ragazzi|bambini|studenti|amici|genitori) hanno\b", r"\1 ha"),
    ("gli→li", r"\bgli (\w)", r"li \1"),
]
KINDS = ["accento", "doppie", "battitura", "minuscola"] + [k for k, _, _ in SWAPS]


def load_sentences(path: str) -> list[str]:
    out, seen = [], set()
    with open(path, encoding="utf-8") as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 3:
                continue
            s = parts[2].strip()
            words = s.split()
            if 4 <= len(words) <= 30 and s[:1].isupper() and s[-1:] in ".?!" and s not in seen and '"' not in s:
                seen.add(s)
                out.append(s)
    return out


def _typo(word: str, rng: random.Random) -> str:
    i = rng.randrange(1, len(word) - 1)
    op = rng.choice(["swap", "drop", "double"])
    if op == "swap":
        return word[:i] + word[i + 1] + word[i] + word[i + 2:]
    if op == "drop":
        return word[:i] + word[i + 1:]
    return word[:i] + word[i] + word[i:]


def inject(right: str, rng: random.Random) -> tuple[str, list[str]] | None:
    """One or two everyday mistakes put into a right sentence; None if none fits."""
    options = []
    for kind, pat, repl in SWAPS:
        if re.search(pat, right):
            options.append((kind, lambda s, p=pat, r=repl: re.sub(p, r, s, count=1)))
    for good, bad in ACCENTS.items():
        if re.search(rf"(?<!\w){re.escape(good)}(?!\w)", right) and good != bad:
            options.append(("accento", lambda s, g=good, b=bad: re.sub(rf"(?<!\w){re.escape(g)}(?!\w)", b, s, count=1)))
    for good, bad in DOUBLES.items():
        if good != bad and re.search(rf"\b{good}\b", right, re.I):
            options.append(("doppie", lambda s, g=good, b=bad: re.sub(rf"\b{g}\b", lambda m: b if m.group(0)[0].islower()
                                                                          else b.capitalize(), s, count=1, flags=re.I)))
    long_words = [w for w in re.findall(r"\b[a-zàèéìòù]{6,}\b", right)]
    if long_words:
        w = rng.choice(long_words)
        options.append(("battitura", lambda s, w=w: re.sub(rf"\b{w}\b", _typo(w, rng), s, count=1)))
    if right[:1].isupper() and right.split()[0].isalpha() and rng.random() < 0.15:
        options.append(("minuscola", lambda s: s[:1].lower() + s[1:]))
    if not options:
        return None
    picked = rng.sample(options, k=min(len(options), rng.choice([1, 1, 2])))
    wrong, kinds = right, []
    for kind, f in picked:
        new = f(wrong)
        if new != wrong:
            wrong, kinds = new, kinds + [kind]
    return (wrong, kinds) if kinds else None


def make(src: str, out: str, n: int = 10000) -> None:
    rng = random.Random(7)
    sentences = load_sentences(src)
    rng.shuffle(sentences)
    pairs, clean = [], 0
    for s in sentences:
        if len(pairs) >= n:
            break
        if clean < n * 0.25 and rng.random() < 0.3:  # a quarter is already right: it must stay as it is
            pairs.append({"wrong": s, "right": s, "kinds": []})
            clean += 1
            continue
        got = inject(s, rng)
        if got:
            pairs.append({"wrong": got[0], "right": s, "kinds": got[1]})
    with open(out, "w", encoding="utf-8") as f:
        for p in pairs:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    print(f"{len(pairs)} pairs ({clean} already right) from {len(sentences)} sentences")


def same(a: str, b: str) -> bool:
    """Equal for a reader: spaces and the final full stop do not count."""
    norm = lambda s: " ".join(s.split()).rstrip(" .")  # noqa: E731
    return norm(a) == norm(b)


def evaluate(pairs: list[dict], correct, label: str, show: int = 25) -> None:
    by_kind = collections.Counter()
    fixed_kind = collections.Counter()
    spoiled, misses, total_wrong, fixed, clean_ok, clean = [], [], 0, 0, 0, 0
    t0 = time.time()
    for p in pairs:
        out = correct(p["wrong"])
        if not p["kinds"]:
            clean += 1
            if same(out, p["right"]):
                clean_ok += 1
            else:
                spoiled.append((p["wrong"], out))
            continue
        total_wrong += 1
        ok = same(out, p["right"])
        fixed += ok
        for k in p["kinds"]:
            by_kind[k] += 1
            fixed_kind[k] += ok
        if not ok:
            misses.append((p["kinds"], p["wrong"], out, p["right"]))
    secs = (time.time() - t0) / max(1, len(pairs))
    print(f"\n===== {label}: {len(pairs)} sentences, {secs * 1000:.0f} ms each")
    print(f"WRONG FIXED: {fixed}/{total_wrong} = {fixed / max(1, total_wrong):.1%}   "
          f"RIGHT KEPT: {clean_ok}/{clean} = {clean_ok / max(1, clean):.1%}")
    for k in KINDS:
        if by_kind[k]:
            print(f"   {k:22} {fixed_kind[k]:5}/{by_kind[k]:<5} {fixed_kind[k] / by_kind[k]:.0%}")
    print(f"--- right sentences spoiled (first {show}):")
    for w, o in spoiled[:show]:
        print(f"   {w!r}\n     → {o!r}")
    print(f"--- mistakes not fixed (first {show}):")
    for kinds, w, o, r in misses[:show]:
        print(f"   [{', '.join(kinds)}] {w!r}\n     → {o!r}\n     ✓ {r!r}")


def load(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def main() -> None:
    cmd = sys.argv[1]
    if cmd == "make":
        make(sys.argv[2], sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else 10000)
    elif cmd == "rules":
        from mingo.tools import italian

        evaluate(load(sys.argv[2]), italian.tidy, "regole + dizionario (senza IA)", show=60)
    elif cmd == "ai":
        server, model, path, shard, shards, n = sys.argv[2], sys.argv[3], sys.argv[4], *map(int, sys.argv[5:8])
        from brain_bench import Client, start_server

        pairs = load(path)[shard::shards][:n]
        proc, port = start_server(server, model)
        try:
            client = Client(port, qwen="qwen3" in model.lower())
            from mingo.tools import review

            evaluate(pairs, lambda s: (review.fix(client, s) or (review.quick(s), []))[0],
                     f"Mingo con IA ({os.path.basename(model)}), parte {shard + 1} di {shards}", show=40)
        finally:
            proc.terminate()


if __name__ == "__main__":
    main()
