"""A big test of the correction: real Italian sentences (Tatoeba), everyday mistakes put into them on purpose, and
right sentences left as they are. Measures, for each kind of mistake, how many are fixed, and how many right
sentences get spoiled; prints the misses and the spoiled sentences to improve mingo/tools/italian.py.

Usage:
  python packaging/italian_corpus.py make <ita_sentences.tsv> <out.jsonl> [n]   10 000 test pairs by default
  python packaging/italian_corpus.py train <ita_sentences.tsv> <pairs.jsonl>  learns e/è, a/ha, li/gli... from the
                                                                                sentences not in the test
  python packaging/italian_corpus.py rules <pairs.jsonl>                        rules + word list (no AI), all
  python packaging/italian_corpus.py languagetool <pairs.jsonl> [n]             LanguageTool alone and after Mingo
  python packaging/italian_corpus.py ai <llama-server> <model.gguf> <pairs.jsonl> <shard> <shards> <n>
"""
import base64
import collections
import gzip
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
    ("sia→è (congiuntivo)", r"(\bche\b[^.?!]*?)\bsia\b", r"\1è"),
    ("abbia→ha (congiuntivo)", r"(\bche\b[^.?!]*?)\babbia\b", r"\1ha"),
    ("fosse→era (congiuntivo)", r"\bse fosse\b", "se era"),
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


# ---- learning the words that sound the same ----------------------------------------------------------------

def count_contexts(sentences) -> tuple[dict, dict]:
    """For each word that sounds like another (è/e, ha/a...): which one is written between these two words, and
    next to each of them alone."""
    from mingo.tools.italian import WRITTEN_AS, tokens

    pairs, sides = collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter)
    for s in sentences:
        words = [m.group(0) for m in tokens(s)]
        for i, w in enumerate(words):
            before = words[i - 1] if i else "<s>"
            after = words[i + 1] if i + 1 < len(words) else "</s>"
            for written in WRITTEN_AS.get(w, ()):
                pairs[f"{written}\t{before}\t{after}"][w] += 1
                sides[f"{written}\t{before}\t*"][w] += 1
                sides[f"{written}\t*\t{after}"][w] += 1
    return pairs, sides


# verbs that are right in both forms in many places ("so che è", "penso che sia"): only a pair of words seen many
# times, always the same way, decides (measured: with the sides they spoiled right sentences)
STRICT = {"è", "ha", "era"}
STRICT_MIN, STRICT_SHARE = 10, 0.995


def build_table(pairs: dict, sides: dict, pair_min: int, pair_share: float, side_min: int, side_share: float) -> dict:
    """Only the decisions: a pair seen enough times decides; else one strong side decides, unless the other side
    says that word is rare there."""
    from mingo.tools.italian import SoundAlike

    def best(key: str, counts: collections.Counter) -> tuple[str | None, float, int]:
        written, total = key.split("\t")[0], sum(counts.values())
        others = [(n, w) for w, n in counts.items() if w != written]
        if not others:
            return None, 0.0, total
        n, w = max(others)
        return w, n / total, total

    table = {"sides": {}, "against": [], "pairs": {}}
    strong = collections.defaultdict(set)
    for key, counts in sides.items():
        w, share, total = best(key, counts)
        if w and total >= side_min and share >= side_share and key.split("\t")[0] not in STRICT:
            table["sides"][key] = w
            strong[key.split("\t")[0]].add(w)
    for key, counts in sides.items():
        written, total = key.split("\t")[0], sum(counts.values())
        if total >= 10:
            table["against"] += [f"{key}\t{w}" for w in strong[written] if counts[w] / total < 0.5]
    model = SoundAlike({**table, "pairs": {}})  # the sides alone
    for key, counts in pairs.items():
        written, before, after = key.split("\t")
        w, share, total = best(key, counts)
        need_n, need_share = (STRICT_MIN, STRICT_SHARE) if written in STRICT else (pair_min, pair_share)
        if w and total >= need_n and share >= need_share:
            table["pairs"][key] = w
        elif model.choice(written, before, after) and (total >= pair_min or counts[written] == total):
            table["pairs"][key] = ""  # seen here as it is written: the sides alone would change it
    table["pairs"] = {k: v for k, v in table["pairs"].items() if v != (model.choice(*k.split("\t")) or "")}
    return table


def score(table: dict, sentences) -> tuple[int, int, int, int]:
    """On right sentences: each e/è, a/ha... written the plain way, is it put back right? (fixed, to fix, spoiled,
    already right)."""
    from mingo.tools.italian import SOUND_ALIKE, WRITTEN_AS, SoundAlike, tokens

    model = SoundAlike(table)
    fixed = need = spoiled = plain = 0
    for s in sentences:
        words = [m.group(0) for m in tokens(s)]
        for i, w in enumerate(words):
            for written in WRITTEN_AS.get(w, ()):
                got = model.choice(written, words[i - 1] if i else "<s>", words[i + 1] if i + 1 < len(words) else "</s>")
                got = got or written
                if w == written:
                    plain += 1
                    spoiled += got != w
                else:
                    need += 1
                    fixed += got == w
    assert set(WRITTEN_AS) >= set(SOUND_ALIKE)
    return fixed, need, spoiled, plain


def train(src: str, pairs_path: str) -> None:
    from mingo.tools.italian import TABLE_FILE

    test = {p["right"] for p in load(pairs_path)}
    sentences = [s for s in load_sentences(src) if s not in test]
    random.Random(11).shuffle(sentences)
    dev, sentences = sentences[:10000], sentences[10000:]  # to choose the thresholds: the test stays unseen
    print(f"learning from {len(sentences)} sentences (the {len(test)} of the test and {len(dev)} to tune left out)")
    pairs, sides = count_contexts(sentences)
    best = None
    for pair_min in (2, 3, 5):
        for pair_share in (0.9, 0.95, 0.98):
            for side_min, side_share in ((20, 0.98), (50, 0.99), (100, 0.995), (10**9, 1.0)):
                table = build_table(pairs, sides, pair_min, pair_share, side_min, side_share)
                fixed, need, spoiled, plain = score(table, dev)
                size = len(table["pairs"]) + len(table["sides"]) + len(table["against"])
                print(f"  pair>={pair_min} {pair_share:.0%}  side>={side_min} {side_share:.1%}: fixed {fixed}/{need} "
                      f"= {fixed / need:.1%}, spoiled {spoiled}/{plain} = {spoiled / plain:.2%}, {size} entries")
                # never a right word made wrong; if no setting manages it, the one that spoils least
                if best is None or (spoiled, -fixed) < (best[3], -best[0]):
                    best = (fixed, (pair_min, pair_share, side_min, side_share), table, spoiled)
    print(f"chosen: {best[1]}, spoiled {best[3]}")
    data = gzip.compress(json.dumps(best[2], ensure_ascii=False, sort_keys=True).encode("utf-8"), mtime=0)
    TABLE_FILE.write_bytes(data)
    text = base64.b64encode(data).decode()
    print(f"table: {len(data)} bytes; base64 below")
    for i in range(0, len(text), 4000):
        print("OMOFONI " + text[i:i + 4000])


def main() -> None:
    cmd = sys.argv[1]
    if cmd == "make":
        make(sys.argv[2], sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else 10000)
    elif cmd == "train":
        train(sys.argv[2], sys.argv[3])
    elif cmd == "rules":
        from mingo.tools import italian

        evaluate(load(sys.argv[2]), italian.tidy, "regole + dizionario (senza IA)", show=60)
    elif cmd == "languagetool":  # a ready-made checker, to compare: is it worth putting in Mingo?
        import language_tool_python
        from mingo.tools import italian

        pairs = load(sys.argv[2])[:int(sys.argv[3]) if len(sys.argv) > 3 else None]
        tool = language_tool_python.LanguageTool("it")
        evaluate(pairs, tool.correct, "LanguageTool da solo", show=30)
        evaluate(pairs, lambda s: tool.correct(italian.tidy(s)), "regole Mingo + LanguageTool", show=30)
        tool.close()
    elif cmd == "ai":
        server, model, path, shard, shards, n = sys.argv[2], sys.argv[3], sys.argv[4], *map(int, sys.argv[5:8])
        from brain_bench import Client, start_server

        pairs = load(path)[shard::shards][:n]
        proc, port = start_server(server, model)
        try:
            client = Client(port, qwen="qwen3" in model.lower())
            from mingo.packages.documents import review

            evaluate(pairs, lambda s: (review.fix(client, s) or (review.quick(s), []))[0],
                     f"Mingo con IA ({os.path.basename(model)}), parte {shard + 1} di {shards}", show=40)
        finally:
            proc.terminate()


if __name__ == "__main__":
    main()
