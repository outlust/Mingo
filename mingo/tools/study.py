"""Studying from a transcript with the local AI: summary and key points, difficult words explained,
questions like an oral exam and a fair judgement of the answers. Long lessons are handled in pieces,
because the local model reads about 3000 words at a time."""
import json
import re

from mingo.tools.finder import STOP

CHUNK_WORDS = 1100
NOTE_SYSTEM = ("Sei un tutor italiano. Ti do un pezzo della trascrizione automatica di una lezione o riunione: "
               "può contenere errori di ascolto, correggili a senso. Scrivi i concetti principali come punti brevi "
               "e chiari, senza inventare niente che non sia detto. /no_think")
NOTE_SCHEMA = {"type": "object", "properties": {"punti": {"type": "array", "items": {"type": "string"}}},
               "required": ["punti"]}
SUMMARY_SYSTEM = ("Sei un tutor italiano. Ti do gli appunti di una lezione o riunione. Scrivi: un riassunto di 4-8 "
                  "frasi semplici, i punti chiave (al massimo 10) e le parole difficili o tecniche usate con una "
                  "spiegazione breve (al massimo 8). Non inventare niente. /no_think")
SUMMARY_SCHEMA = {
    "type": "object",
    "properties": {
        "riassunto": {"type": "string"},
        "punti_chiave": {"type": "array", "items": {"type": "string"}},
        "parole": {"type": "array", "items": {"type": "object", "properties": {
            "parola": {"type": "string"}, "spiegazione": {"type": "string"}}, "required": ["parola", "spiegazione"]}},
    },
    "required": ["riassunto", "punti_chiave", "parole"],
}
QUESTIONS_SYSTEM = ("Sei un professore italiano che prepara un'interrogazione orale. Dagli appunti della lezione scrivi "
                    "{n} domande chiare, una per concetto importante, dalla più semplice alla più difficile. Solo "
                    "domande a cui si risponde con quello che c'è negli appunti. /no_think")
QUESTIONS_SCHEMA = {"type": "object", "properties": {"domande": {"type": "array", "items": {"type": "string"}}},
                    "required": ["domande"]}
GRADE_SYSTEM = ("Sei un professore italiano gentile ma onesto. Valuta la risposta dello studente usando solo il "
                "materiale della lezione. Dì se è giusta, parziale o sbagliata, cosa c'era di buono e cosa manca, "
                "in 2-4 frasi semplici. /no_think")
GRADE_SCHEMA = {"type": "object", "properties": {
    "esito": {"type": "string", "enum": ["giusta", "parziale", "sbagliata"]}, "commento": {"type": "string"}},
    "required": ["esito", "commento"]}
EXPLAIN_SYSTEM = ("Sei un tutor italiano. Spiega il termine in modo semplice, in 2-4 frasi, come lo spiegheresti a "
                  "un amico. Se il pezzo di lezione aiuta a capire in che senso è stato usato, tienine conto. /no_think")


def chunks(text: str, size: int = CHUNK_WORDS) -> list[str]:
    words = text.split()
    return [" ".join(words[i:i + size]) for i in range(0, len(words), size)] or [""]


def notes(llm, text: str, on_progress=None) -> list[str]:
    """Key points of the whole transcript, piece by piece."""
    points: list[str] = []
    parts = [c for c in chunks(text) if c.strip()]
    for i, part in enumerate(parts, 1):
        if on_progress:
            on_progress(i, len(parts))
        raw = llm.chat(NOTE_SYSTEM, part, max_tokens=500, temperature=0.2, schema=NOTE_SCHEMA)
        points += [p.strip() for p in json.loads(raw).get("punti", []) if p.strip()]
    return points


def summarize(llm, text: str, on_progress=None) -> dict:
    """{"riassunto": str, "punti_chiave": [...], "parole": [{"parola", "spiegazione"}]}"""
    points = notes(llm, text, on_progress)
    material = "\n".join(f"- {p}" for p in points)[:9000]
    data = json.loads(llm.chat(SUMMARY_SYSTEM, material, max_tokens=900, temperature=0.2, schema=SUMMARY_SCHEMA))
    data["appunti"] = points
    return data


def summary_markdown(data: dict) -> str:
    out = ["## Riassunto", "", data.get("riassunto", "").strip(), "", "## Punti chiave", ""]
    out += [f"- {p}" for p in data.get("punti_chiave", [])]
    words = data.get("parole", [])
    if words:
        out += ["", "## Parole da sapere", ""]
        out += [f"- **{w['parola']}**: {w['spiegazione']}" for w in words]
    return "\n".join(out) + "\n"


def questions(llm, material: str, n: int = 5) -> list[str]:
    raw = llm.chat(QUESTIONS_SYSTEM.format(n=n), material[:9000], max_tokens=600, temperature=0.4, schema=QUESTIONS_SCHEMA)
    return [q.strip() for q in json.loads(raw).get("domande", []) if q.strip()][:n]


def relevant(text: str, query: str, limit: int = 1800) -> str:
    """The sentences of the transcript that talk about the same things as the query."""
    words = {w for w in re.findall(r"\w{3,}", query.lower()) if w not in STOP and w not in ("cos", "che", "come", "cosa")}
    sentences = re.split(r"(?<=[.?!])\s+", text)
    scored = sorted(((sum(w in s.lower() for w in words), i) for i, s in enumerate(sentences)), reverse=True)
    keep = sorted(i for score, i in scored if score)[:12]
    out = " ".join(sentences[i] for i in keep)
    return out[:limit]


def grade(llm, question: str, answer: str, material: str) -> dict:
    context = relevant(material, question + " " + answer) or material[:1800]
    prompt = f"Materiale della lezione: {context}\n\nDomanda: {question}\nRisposta dello studente: {answer}"
    return json.loads(llm.chat(GRADE_SYSTEM, prompt, max_tokens=300, temperature=0.2, schema=GRADE_SCHEMA))


def explain(llm, term: str, material: str = "") -> str:
    context = relevant(material, term, 1200) if material else ""
    prompt = f"Termine: {term}" + (f"\nPezzo della lezione in cui compare: {context}" if context else "")
    return llm.chat(EXPLAIN_SYSTEM, prompt, max_tokens=300, temperature=0.3)
