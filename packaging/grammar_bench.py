"""How good is the correction on REAL mistakes? Sentences written by people, corrected by native speakers.

packaging/italian_corpus.py puts mistakes into right sentences on purpose: the kinds Mingo's rules were written for,
so it says how well those rules work, not how many real mistakes are left. Here the mistakes are real: VALICO-UD
(398 sentences by learners of Italian, each corrected by a native speaker; CC BY-SA 4.0,
https://github.com/UniversalDependencies/UD_Italian-Valico). Learners make more grammar mistakes than office workers
(agreements, prepositions, verbs) and fewer «qual'è» or «perchè»: the two benches together say where Mingo stands.

The score is the standard one of grammar checkers: every change is a word-level edit (difflib on words and
punctuation) between the sentence written and the one corrected.
  - corretti (recall): of the real mistakes, how many the checker fixed exactly as the native speaker did;
  - giuste (precision): of the checker's changes, how many are right — a wrong change is worse than a missed one;
  - F0.5: one number that weighs precision twice as much as recall (the usual measure, CoNLL-2014).
Each mistake is also given a kind, worked out from the words (capitals, punctuation, accent or apostrophe, a word
not in the dictionary, another form of the same word — agreements and verbs —, another word).

Usage:
  python packaging/grammar_bench.py <valico.conllu> [--languagetool] [--ai <llama-server> <model.gguf> [n]] [--show N]
The .conllu file: https://raw.githubusercontent.com/UniversalDependencies/UD_Italian-Valico/master/it_valico-ud-test.conllu
"""
import collections
import difflib
import os
import re
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.stdout.reconfigure(encoding="utf-8")

TOKEN = re.compile(r"\w+(?:'\w*)?|[^\w\s]", re.UNICODE)
# one correction: <TAG><i>written</i><c>right</c></TAG>; after an inner one is solved, its result stays in front of <i>
EDIT = re.compile(r"<(?P<tag>[A-Za-z]+)>[^<]*<i>(?P<wrong>[^<]*)</i><c>(?P<right>[^<]*)</c></(?P=tag)>")


# ---- the sentences -------------------------------------------------------------------------------------------

def load_valico(path: str) -> list[dict]:
    """[{"id", "text", "right"}]: what was written and the native speaker's correction (the «err» line)."""
    out, cur = [], {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("# sent_id = "):
                cur = {"id": line.split("=", 1)[1].strip()}
            elif line.startswith("# text = "):
                cur["text"] = line.split("=", 1)[1].strip()
            elif line.startswith("# err = ") and "text" in cur:
                err = line.split("=", 1)[1].strip()
                for _ in range(5):  # nested edits: the inner ones first
                    err = EDIT.sub(lambda m: "" if m.group("right") == "_" else m.group("right"), err)
                cur["right"] = re.sub(r"\s+([,.;:!?])", r"\1", re.sub(r"\s{2,}", " ", err)).strip()
                out.append(cur)
    return [s for s in out if "right" in s]


# ---- edits and their kinds --------------------------------------------------------------------------------------

def tokens(text: str) -> list[str]:
    return TOKEN.findall(text)


def edits(before: str, after: str) -> set[tuple]:
    """The word-level changes from one sentence to the other: (start, end, new words).

    Changes next to each other are split as finely as the words allow: in «perchè « Lei» → «: "perché lei» the
    words that are the same but for accents and capitals (perchè/perché, Lei/lei) are aligned first, so «perchè →
    perché» is a change of its own and a checker that makes only that one gets it right."""
    a, b = tokens(before), tokens(after)
    out = set()
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        if i2 - i1 == j2 - j1 and op == "replace":  # word for word
            out |= {(i1 + k, i1 + k + 1, (b[j1 + k],)) for k in range(i2 - i1)}
            continue
        sub = difflib.SequenceMatcher(None, [_plain(w).lower() for w in a[i1:i2]],
                                      [_plain(w).lower() for w in b[j1:j2]], autojunk=False)
        for sop, s1, s2, t1, t2 in sub.get_opcodes():
            if sop == "equal":  # the same word but for accents or capitals: one change per word that differs
                out |= {(i1 + s1 + k, i1 + s1 + k + 1, (b[j1 + t1 + k],)) for k in range(s2 - s1)
                        if a[i1 + s1 + k] != b[j1 + t1 + k]}
            else:
                out.add((i1 + s1, i1 + s2, tuple(b[j1 + t1:j1 + t2])))
    return out


def _plain(word: str) -> str:
    import unicodedata

    return "".join(c for c in unicodedata.normalize("NFKD", word) if not unicodedata.combining(c)).replace("'", "")


def kind(source: list[str], edit: tuple) -> str:
    i1, i2, new = edit
    old = source[i1:i2]
    a, b = " ".join(old), " ".join(new)
    if a.lower() == b.lower():
        return "maiuscole"
    if all(not re.match(r"\w", t) for t in old + list(new)):
        return "punteggiatura"
    if _plain(a).lower() == _plain(b).lower():
        return "accenti e apostrofi"
    if len(old) == 1 and len(new) == 1:
        from mingo.tools import italian

        if not italian.known(old[0]):
            return "ortografia"
        if old[0][:3].lower() == new[0][:3].lower():
            return "forma della parola (accordi, verbi)"
    if not old or not new:
        return "parola mancante o di troppo"
    return "parola diversa"


# ---- the score -----------------------------------------------------------------------------------------------------

def evaluate(sentences: list[dict], correct, label: str, show: int = 10) -> dict:
    tp = fp = fn = 0
    by_kind = collections.defaultdict(lambda: [0, 0])  # kind -> [fixed, real mistakes]
    spoiled_kinds = collections.Counter()
    wrong_changes, start = [], time.time()
    for s in sentences:
        source = tokens(s["text"])
        gold = edits(s["text"], s["right"])
        try:
            out = correct(s["text"])
        except Exception as exc:  # a checker that fails on a sentence: it changed nothing
            print(f"  errore su {s['id']}: {exc}")
            out = s["text"]
        system = edits(s["text"], out)
        tp += len(gold & system)
        fp += len(system - gold)
        fn += len(gold - system)
        for e in gold:
            k = kind(source, e)
            by_kind[k][1] += 1
            by_kind[k][0] += e in system
        for e in system - gold:
            spoiled_kinds[kind(source, e)] += 1
            if len(wrong_changes) < show:
                i1, i2, new = e
                wrong_changes.append(f"{' '.join(source[i1:i2]) or '∅'} → {' '.join(new) or '∅'}   «{s['text'][:90]}»")
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f05 = 1.25 * p * r / (0.25 * p + r) if p + r else 0.0
    print(f"\n===== {label}: {len(sentences)} frasi, {time.time() - start:.0f} s")
    print(f"errori veri corretti: {tp}/{tp + fn} = {r:.1%}   correzioni giuste: {tp}/{tp + fp} = {p:.1%}   F0.5 = {f05:.3f}")
    print("per tipo di errore (corretti / veri)   e cambi sbagliati fatti su quel tipo:")
    for k, (fixed, total) in sorted(by_kind.items(), key=lambda kv: -kv[1][1]):
        print(f"  {k:38} {fixed:4}/{total:<4} {fixed / total:6.1%}   cambi sbagliati {spoiled_kinds.get(k, 0)}")
    if wrong_changes:
        print("cambi diversi dal madrelingua (alcuni sono solo un'altra correzione possibile):")
        for line in wrong_changes:
            print("  " + line)
    return {"recall": r, "precision": p, "f05": f05}


# ---- the checkers ----------------------------------------------------------------------------------------------------

def mingo_rules(text: str) -> str:
    from mingo.packages.documents import review

    return review.quick(text)


def main() -> None:
    args = sys.argv[1:]
    show = int(args[args.index("--show") + 1]) if "--show" in args else 10
    sentences = load_valico(args[0])
    print(f"{len(sentences)} frasi vere (VALICO-UD), {sum(len(edits(s['text'], s['right'])) for s in sentences)} errori")
    evaluate(sentences, lambda t: t, "nessuna correzione (controllo: deve fare 0)", show=0)
    evaluate(sentences, mingo_rules, "Mingo oggi: regole + dizionario (senza IA)", show)
    if "--languagetool" in args:
        import language_tool_python

        tool = language_tool_python.LanguageTool("it")
        try:
            evaluate(sentences, tool.correct, "LanguageTool da solo", show)
            evaluate(sentences, lambda t: tool.correct(mingo_rules(t)), "regole Mingo + LanguageTool", show)
        finally:
            tool.close()
    if "--ai" in args:
        i = args.index("--ai")
        server, model = args[i + 1], args[i + 2]
        n = int(args[i + 3]) if len(args) > i + 3 and args[i + 3].isdigit() else 80
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from brain_bench import Client, start_server
        from mingo.packages.documents import review

        proc, port = start_server(server, model)
        try:
            client = Client(port, qwen="qwen3" in model.lower())
            evaluate(sentences[:n], lambda t: (review.fix(client, t) or (review.quick(t), []))[0],
                     f"Mingo con IA ({os.path.basename(model)}), prime {n} frasi", show)
            evaluate(sentences[:n], mingo_rules, f"Mingo senza IA sulle stesse {n} frasi", 0)
        finally:
            proc.terminate()


if __name__ == "__main__":
    main()
