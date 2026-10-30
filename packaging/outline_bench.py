"""How well "schematizza" turns messy notes into study notes: notes made of sentences from Italian Wikipedia
(three subjects mixed, written in a hurry: small letters, no full stops), grouped back by the local AI.

Measures, document by document: lines lost or invented (must be 0: the lines are never rewritten), how pure each
section is (all its lines from one subject), in how many sections a subject ends up split, titles made of the
section's own words, time.

Usage: python packaging/outline_bench.py make <docs.json> [n]
       python packaging/outline_bench.py run <llama-server> <model.gguf> <docs.json>
"""
import collections
import json
import os
import random
import re
import sys
import time
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.stdout.reconfigure(encoding="utf-8")

TOPICS = [
    "Rivoluzione francese", "Fotosintesi clorofilliana", "Mitosi", "Seconda guerra mondiale", "Prima guerra mondiale",
    "Costituzione della Repubblica Italiana", "Teorema di Pitagora", "Sistema solare", "Impero romano",
    "Dante Alighieri", "Acido desossiribonucleico", "Leonardo da Vinci", "Rinascimento", "Illuminismo", "Cellula",
    "Atomo", "Unione europea", "Galileo Galilei", "Risorgimento", "Vulcano", "Tettonica delle placche",
    "Ciclo dell'acqua", "Inflazione", "Democrazia", "Romanticismo", "Isaac Newton", "Albert Einstein",
    "Evoluzione", "Sistema nervoso", "Apparato digerente", "Napoleone Bonaparte", "Guerra fredda", "Medioevo",
    "Rivoluzione industriale", "Effetto serra", "Elettromagnetismo", "Termodinamica", "Giuseppe Garibaldi",
    "Alessandro Manzoni", "Divina Commedia", "I promessi sposi", "Giacomo Leopardi", "Francesco Petrarca",
    "Giovanni Boccaccio", "Platone", "Aristotele", "Socrate", "Immanuel Kant", "Karl Marx", "Moneta", "Statistica",
    "Derivata", "Integrale", "Fotone", "Tavola periodica", "Sistema immunitario", "Ecosistema", "Cristoforo Colombo",
    "Riforma protestante", "Guerra dei trent'anni",
]


def summary(title: str) -> str:
    url = "https://it.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(title.replace(" ", "_"))
    req = urllib.request.Request(url, headers={"User-Agent": "Mingo-outline-bench/1.0 (test, no reuse)"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read()).get("extract", "")


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.;])\s+(?=[A-ZÀ-Ù])", text)
    return [p.strip() for p in parts if 25 <= len(p.strip()) <= 220]


def hurried(sentence: str) -> str:
    """How a line of notes looks: no capital letter, no full stop."""
    s = sentence.rstrip(".;")
    return s[:1].lower() + s[1:] if s[:2] != s[:2].upper() else s


def make(out: str, n: int = 20) -> None:
    rng = random.Random(5)
    by_topic = {}
    for t in TOPICS:
        try:
            got = sentences(summary(t))
        except Exception as exc:  # a page renamed: the others are enough
            print(f"skip {t}: {exc}")
            continue
        if len(got) >= 3:
            by_topic[t] = got[:6]
        time.sleep(0.2)
    print(f"{len(by_topic)} subjects with at least 3 sentences")
    docs = []
    names = sorted(by_topic)
    for _ in range(n):
        chosen = rng.sample(names, 3)
        queues = {t: list(by_topic[t]) for t in chosen}
        lines = []
        while any(queues.values()):  # the lesson jumps between subjects, a line or two at a time
            t = rng.choice([t for t in chosen if queues[t]])
            for _ in range(rng.choice([1, 1, 2])):
                if queues[t]:
                    lines.append({"text": hurried(queues[t].pop(0)), "topic": t})
        docs.append(lines)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(docs, f, ensure_ascii=False, indent=1)
    print(f"{len(docs)} documents, {sum(map(len, docs))} lines")


def words(text: str) -> set[str]:
    from mingo.tools.review import _plain

    return set(_plain(text).split())


def run(server: str, model: str, path: str) -> None:
    from brain_bench import Client, start_server
    from mingo.tools import review

    docs = json.load(open(path, encoding="utf-8"))
    proc, port = start_server(server, model)
    totals = collections.Counter()
    try:
        client = Client(port, qwen="qwen3" in model.lower())
        for d, doc in enumerate(docs, 1):
            text = "\n".join(line["text"] for line in doc)
            t0 = time.time()
            data = review.outline(client, text)
            secs = time.time() - t0
            source_words = words(text)
            invented = set()
            for s in data["sezioni"]:
                for p in s["punti"]:
                    invented |= words(p["testo"] + " " + " ".join(p["dettagli"])) - source_words
            sections = []
            for s in data["sezioni"]:
                topics = []
                for p in s["punti"]:
                    body = _plain_join(p)
                    match = max(doc, key=lambda line: _overlap(body, line["text"]))
                    topics.append(match["topic"])
                sections.append((s["titolo"], topics))
            n_points = sum(len(t) for _, t in sections)
            pure = sum(collections.Counter(t).most_common(1)[0][1] for _, t in sections if t)
            split = sum(len({i for i, (_, t) in enumerate(sections) if topic in t}) for topic in {x["topic"] for x in doc})
            bad_titles = [title for title, t in sections if not words(title) & words(" ".join(
                x["text"] for x in doc))]
            totals.update(docs=1, lines=len(doc), points=n_points, pure=pure, invented=len(invented), split=split,
                          topics=len({x["topic"] for x in doc}), bad_titles=len(bad_titles), seconds=secs)
            print(f"\n== document {d}: {len(doc)} lines -> {len(sections)} sections, {secs:.1f}s, purity "
                  f"{pure}/{n_points}, invented words {sorted(invented) or 0}")
            for title, t in sections:
                print(f"   {title!r}: " + ", ".join(f"{k} x{v}" for k, v in collections.Counter(t).items()))
    finally:
        proc.terminate()
    print(f"\n===== SCHEMI: {totals['docs']} documents, {totals['lines']} lines of notes")
    print(f"lines kept: {totals['points']}/{totals['lines']}   invented words: {totals['invented']}")
    print(f"sections pure (lines of one subject): {totals['pure']}/{totals['points']} = "
          f"{totals['pure'] / max(1, totals['points']):.1%}")
    print(f"sections per subject: {totals['split'] / max(1, totals['topics']):.2f} (1 = each subject in one place)")
    print(f"titles not made of the notes' words: {totals['bad_titles']}")
    print(f"time: {totals['seconds'] / max(1, totals['docs']):.1f}s per document")


def _plain_join(p: dict) -> str:
    return p["testo"] + " " + " ".join(p["dettagli"])


def _overlap(a: str, b: str) -> int:
    return len(words(a) & words(b))


def main() -> None:
    if sys.argv[1] == "make":
        make(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 20)
    else:
        run(*sys.argv[2:5])


if __name__ == "__main__":
    main()
