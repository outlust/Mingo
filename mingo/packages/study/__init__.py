"""Studio: trascrive lezioni e riunioni, fa il riassunto, spiega le parole e ti interroga. Leggi README.md."""
import json
import logging
import re

from mingo.audio.voice import voice_message
from mingo.core.answer import btn, reply
from mingo.core.intent import Intent
from mingo.core.memory import normalize
from mingo.tools.finder import STOP
from mingo.audio.live import SOURCES, LiveSession, loopback_available, stamp

NAME = "study"
TITLE = "Studio"
EXAMPLES = ["trascrivi la lezione di storia", "riassumi la lezione", "interrogami", "cosa vuol dire entropia?",
            "ferma la trascrizione"]
SETTINGS = {}
JOBS = {}
TOOLS = {}
USES = []

log = logging.getLogger(__name__)


# ---- rules (their order is in router.RULES) ----------------------------------

def rule_study(raw, n, said, original):
    """Lessons, meetings and oral exams: live transcription, summary, questions, difficult words."""
    events = (r"(lezione|lezioni|riunione|conferenza|call|videochiamata|webinar|interrogazione|seminario|incontro|"
              r"corso|video|audio del pc|dal vivo|in diretta)")
    if re.search(r"\b(ferma|fermati|stoppa|termina|basta|chiudi|smetti|finisci)\b.*\b(trascrizione|trascrivere|registrazione|"
                 r"ascolto|ascoltare|lezione|riunione)\b", n):
        return Intent("live_stop")
    if re.search(r"\b(riassunto|riassumi|riassumimi|punti chiave|sintesi)\b.*\b(lezione|riunione|conferenza|trascrizione|"
                 r"call|incontro|seminario)\b", n) and not re.match(r"[^:]{0,40}:\s*\S", raw):  # "riassumi: <text>"
        return Intent("live_summary")
    if re.search(rf"\b(trascrivi|trascrivimi|trascrivere|ascolta|registra|prendi appunti|prendimi appunti)\b.*\b{events}\b", n) \
            or re.search(r"\b(avvia|inizia|attiva|fai partire|parti con) (la )?trascrizione\b|^trascrivi( dal vivo)?[.!]?$", n):
        return Intent("live_start", {"text": raw})
    if re.search(r"\binterrogami\b|\bfammi (delle |qualche |un paio di |alcune |una )?domand[ae]\b|\bsimula(mi)? (un |una |l |l')?"
                 r"interrogazione\b|\bsimula(?:mi)? un'?interrogazione\b|\bmettimi alla prova\b", n):
        return Intent("quiz_start")
    m = re.match(r"(?:mingo,?\s+)?(?:cosa|che cosa|che) (?:vuol dire|vuole dire|significa)\s+(.+?)[?.!]*$", raw, re.I) \
        or re.match(r"(?:mingo,?\s+)?(?:spiegami|mi spieghi|spiega)\s+(?:cos['’ ]?(?:e|è)\s+|cosa (?:e|è)\s+|cosa (?:vuol dire|significa)\s+|"
                    r"il significato di\s+|la parola\s+)(.+?)[?.!]*$", raw, re.I)
    if m:
        return Intent("explain", {"term": m.group(1).strip(" «»\"'")})


# ---- studying from a transcript with the local AI: summary and key points, difficult words explained, questions
# like an oral exam and a fair judgement of the answers. Long lessons go in pieces: the model reads ~3000 words at a time.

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


def state(core) -> dict:
    """In core.state: the transcription running (live), the last one finished (last_lesson) and the oral exam (quiz).
    The core reads live: the microphone is one, and the island, the home and the menu show it."""
    return core.state.setdefault(NAME, {"live": None, "last_lesson": None, "quiz": None})


def lesson_title(text: str) -> str:
    """'trascrivi la lezione di storia' -> 'Lezione di storia'."""
    m = re.search(r"\b(lezione|riunione|conferenza|call|videochiamata|webinar|interrogazione|seminario|incontro|corso)"
                  r"(\s+(?:di|del|della|dello|dei|delle|sul|sulla|sui|con|per)\s+[^.,;!?]{1,60})?", text, re.I)
    if not m:
        return "Trascrizione"
    title = (m.group(1) + (m.group(2) or "")).strip()
    return title[0].upper() + title[1:]


# ---- lessons, meetings ---------------------------------------------------------------------

def do_live_start(core, text: str = "", source: str | None = None) -> dict:
    live = state(core)["live"]
    if live:
        return reply(f"Sto già trascrivendo «{live.title}».",
                     {"type": "buttons", "buttons": [btn("Ferma la trascrizione", "live_stop", style="primary")]})
    n = normalize(text)
    title = lesson_title(text)
    if source is None:
        if re.search(r"\b(call|videochiamata|zoom|teams|meet|skype|riunione online|webinar)\b", n):
            source = "both"
        elif re.search(r"\b(video|youtube|audio del pc|videolezione|lezione online|diretta streaming)\b", n):
            source = "pc"
        elif re.search(r"\b(in aula|in classe|in presenza|microfono|interrogazione)\b", n):
            source = "mic"
    if source not in SOURCES:
        return reply(
            "Cosa devo ascoltare?",
            {"type": "buttons", "buttons": [
                btn("Il microfono (lezione in aula)", "live_start", {"source": "mic", "title": title}, style="primary"),
                btn("L'audio del PC (video, lezione online)", "live_start", {"source": "pc", "title": title}),
                btn("Tutti e due (riunione online)", "live_start", {"source": "both", "title": title}),
            ]})
    return act_live_start(core, source, title)


def act_live_start(core, source: str, title: str = "Lezione") -> dict:
    if source not in SOURCES:
        raise ValueError("Sorgente audio sconosciuta.")
    st = state(core)
    if st["live"]:
        return do_live_start(core)
    if core.whisper.status()["state"] in ("missing", "download"):
        core.whisper.download.start()
        return reply(voice_message("missing", core.whisper.model.get("size", "")), {"type": "progress", "engine": "voice"})
    note = ""
    if source != "mic" and not loopback_available():
        if source == "pc":
            return reply("Non riesco ad ascoltare l'audio del PC su questo computer. Posso usare il microfono:",
                         {"type": "buttons", "buttons": [btn("Usa il microfono", "live_start", {"source": "mic", "title": title}, style="primary")]},
                         kind="warn")
        source, note = "mic", " (l'audio del PC qui non riesco ad ascoltarlo, quindi uso solo il microfono)"
    if core.recorder.active or core.dictation.active:
        return reply("Il microfono è già in uso: finisci prima la domanda o la dettatura.", kind="warn")
    st["quiz"] = None
    session = LiveSession(lambda: core.whisper, source, title, core.memory.root / "Trascrizioni",
                          lambda seconds, text: _on_live_line(core, seconds, text),
                          lambda session, reason: _on_live_end(core, session, reason))
    st["live"] = session
    session.start()
    core.events.push({"type": "live_state", "active": True, "title": title})
    core.on_dictation(True)
    return reply(
        f"Ascolto {'il ' if source == 'mic' else 'l' if source == 'pc' else ''}{SOURCES[source]}{note} e scrivo tutto qui sotto "
        f"e nel file «{session.path.name}», nella memoria di Mingo. Mentre ascolto puoi chiedermi «cosa vuol dire …».",
        {"type": "live", "title": title, "file": str(session.path)},
        {"type": "buttons", "buttons": [btn("Ferma", "live_stop", style="primary"),
                                        btn("Apri il file", "open_file", {"path": str(session.path)})]},
        kind="ok")


def _on_live_line(core, seconds: float, text: str) -> None:
    live = state(core)["live"]
    core.events.push({"type": "live_line", "t": stamp(seconds), "text": text, "behind": live.behind if live else 0})


def _on_live_end(core, session: LiveSession, reason: str) -> None:
    st = state(core)
    st["live"] = None
    core.on_dictation(False)
    st["last_lesson"] = {"title": session.title, "path": str(session.path), "text": session.text(), "summary": None}
    core.events.push({"type": "live_state", "active": False, "title": session.title})
    if reason:
        problem = {"no_mic": "Non trovo il microfono.", "no_loopback": "Non riesco ad ascoltare l'audio del PC."}.get(
            reason, voice_message(reason))
        core.notify("Trascrizione interrotta", problem)
    words = len(session.text().split())
    open_file = btn("Apri il file", "open_file", {"path": str(session.path)})
    if words < 40:
        done = reply(f"Trascrizione finita: {words} parole, troppo poche per un riassunto.",
                     {"type": "buttons", "buttons": [open_file]})
    elif core.llm.status()["state"] not in ("ready", "running"):
        done = reply(f"Trascrizione finita: {words} parole, salvate nel file. Per il riassunto, le parole difficili e "
                     "l'interrogazione mi serve il cervello IA.", {"type": "buttons", "buttons": [open_file]},
                     core.llm_download_block())
    else:
        core.events.push({"type": "live_info", "text": f"Trascrizione finita ({words} parole): preparo il riassunto…"})
        try:
            done = _lesson_summary_reply(core)
        except Exception:
            log.exception("lesson summary failed")
            done = reply("Trascrizione salvata, ma il riassunto non è riuscito. Riprova con «riassumi la lezione».",
                         {"type": "buttons", "buttons": [open_file]}, kind="warn")
    core.events.push({"type": "live_done", "reply": done})
    core.notify("Trascrizione salvata", f"«{session.title}»: {words} parole.")


def do_live_stop(core) -> dict:
    live = state(core)["live"]
    if not live:
        return reply("Non sto trascrivendo niente.")
    live.stop()
    return reply("Fermo la trascrizione: finisco le ultime frasi e poi preparo il riassunto.", kind="ok") | {"silent": True}


def act_live_stop(core) -> dict:
    return do_live_stop(core)


# ---- summary, oral exam, words -------------------------------------------------------------

def _lesson_material(core) -> tuple[str, str] | None:
    """(title, text) of the lesson being transcribed, or of the last one."""
    st = state(core)
    if st["live"] and st["live"].lines:
        return st["live"].title, st["live"].text()
    if st["last_lesson"] and st["last_lesson"]["text"]:
        return st["last_lesson"]["title"], st["last_lesson"]["text"]
    return None


def _lesson_summary_reply(core) -> dict:
    st = state(core)
    title, text = _lesson_material(core)
    data = summarize(core.llm, text)
    md = summary_markdown(data)
    last = st["last_lesson"] if not st["live"] else None
    if last:
        last["summary"] = data
        with open(last["path"], "a", encoding="utf-8") as f:
            f.write("\n---\n\n" + md)
    blocks = [{"type": "list", "title": "Punti chiave", "items": [{"title": p} for p in data.get("punti_chiave", [])]}]
    if data.get("parole"):
        blocks.append({"type": "list", "title": "Parole da sapere",
                       "items": [{"title": w["parola"], "subtitle": w["spiegazione"]} for w in data["parole"]]})
    buttons = [btn("Interrogami", "chat", {"text": "interrogami"}, style="primary")]
    if last:
        buttons.append(btn("Apri il file", "open_file", {"path": last["path"]}))
    blocks.append({"type": "buttons", "buttons": buttons})
    return reply(f"**{title}**: {data.get('riassunto', '').strip()}", *blocks, kind="ok")


def do_live_summary(core) -> dict:
    if not _lesson_material(core):
        return reply("Non ho ancora trascritto niente: dimmi «trascrivi la lezione» quando inizia.")
    if core.llm.status()["state"] not in ("ready", "running"):
        return core.llm_missing("missing")
    return _lesson_summary_reply(core)


def do_quiz_start(core) -> dict:
    st = state(core)
    material = _lesson_material(core)
    if not material:
        return reply("Prima mi serve una lezione: dimmi «trascrivi la lezione» e, alla fine, «interrogami».")
    if core.llm.status()["state"] not in ("ready", "running"):
        return core.llm_missing("missing")
    title, text = material
    summary = st["last_lesson"].get("summary") if st["last_lesson"] and not st["live"] else None
    notes = "\n".join(summary["appunti"]) if summary and summary.get("appunti") else text
    asked = questions(core.llm, notes)
    if not asked:
        return reply("Non sono riuscito a preparare le domande: riprova tra poco.", kind="warn")
    st["quiz"] = {"title": title, "material": text, "questions": asked, "i": 0, "results": []}
    return reply(f"Ti interrogo su «{title}»: {len(asked)} domande. Rispondi scrivendo o col microfono; "
                 "«salta» per passare alla prossima, «basta» per finire.\n\n**Domanda 1:** " + asked[0])


def do_quiz_answer(core, text: str) -> dict | None:
    """Not an intent: the core asks it first while an oral exam is on. None: not an answer, route the sentence."""
    q = state(core)["quiz"]
    if not q or rule_study(text, normalize(text), text, text):
        return None
    n = normalize(text).strip(" .!")
    if n in ("basta", "fine", "stop", "smetti", "basta cosi", "finisci", "basta domande", "esci"):
        return _quiz_end(core)
    question = q["questions"][q["i"]]
    if n in ("salta", "prossima", "passo", "non lo so", "non so", "boh"):
        q["results"].append("saltata")
        feedback = "Ok, la saltiamo."
        if n in ("non lo so", "non so", "boh"):
            feedback = "Nessun problema: ecco la risposta. " + explain(core.llm, question, q["material"])
    else:
        judged = grade(core.llm, question, text, q["material"])
        q["results"].append(judged.get("esito", "parziale"))
        label = {"giusta": "Giusto!", "parziale": "Quasi.", "sbagliata": "Non proprio."}.get(judged.get("esito"), "")
        feedback = f"{label} {judged.get('commento', '').strip()}"
    q["i"] += 1
    if q["i"] >= len(q["questions"]):
        return _quiz_end(core, feedback)
    return reply(f"{feedback}\n\n**Domanda {q['i'] + 1}:** {q['questions'][q['i']]}")


def _quiz_end(core, feedback: str = "") -> dict:
    st = state(core)
    q, st["quiz"] = st["quiz"], None
    right = q["results"].count("giusta")
    partial = q["results"].count("parziale")
    done = len(q["results"])
    if not done:
        return reply("Interrogazione chiusa. Quando vuoi, dimmi «interrogami».")
    verdict = (f"Hai risposto bene a {right} domande su {done}" + (f", in parte a {partial}" if partial else "") + ".")
    tip = " Ripassa i punti chiave e riprova: le domande cambiano ogni volta." if right < done else " Ottimo lavoro!"
    return reply((feedback + "\n\n" if feedback else "") + verdict + tip,
                 {"type": "buttons", "buttons": [btn("Ancora domande", "chat", {"text": "interrogami"})]},
                 kind="ok" if right >= done / 2 else "info")


def do_explain(core, term: str) -> dict:
    if core.llm.status()["state"] not in ("ready", "running"):
        return core.llm_missing("missing")
    material = _lesson_material(core)
    return reply(f"**{term}**: " + explain(core.llm, term, material[1] if material else ""))
