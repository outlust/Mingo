"""Studio: trascrive lezioni e riunioni, fa il riassunto, spiega le parole e ti interroga. Leggi README.md."""
import json
import logging
import re
import threading
import time
from pathlib import Path

from mingo.audio.voice import voice_message
from mingo.core.answer import btn, reply
from mingo.core.config import user_folders
from mingo.core.intent import Intent
from mingo.core.memory import normalize
from mingo.tools import glossary
from mingo.tools.finder import STOP
from mingo.audio.live import MARKS, SOURCES, LiveSession, loopback_available, picture_name, stamp

NAME = "study"
TITLE = "Studio"
EXAMPLES = ["trascrivi la lezione di storia", "riassumi la lezione", "interrogami", "cosa vuol dire entropia?",
            "ferma la trascrizione"]
SETTINGS = {}
JOBS = {}
TOOLS = {}
USES = ["places_to_write", "writer_for"]  # of documents: the transcription written into your document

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
# «4-8 frasi» made a 5-sentence lesson longer, with things never said (seen on the real PC): shorter than the notes
SUMMARY_SYSTEM = ("Sei un tutor italiano. Ti do gli appunti di una lezione o riunione. Scrivi: un riassunto in frasi "
                  "semplici, più corto degli appunti (al massimo 8 frasi), i punti chiave (ognuno una frase breve, "
                  "al massimo 10, meno se la lezione è breve) e le parole difficili o tecniche usate con una spiegazione breve (al massimo 8). "
                  "Nel riassunto e nei punti chiave metti solo quello che è stato detto, niente di più, nemmeno se lo "
                  "sai. /no_think")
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
UNCLEAR_SYSTEM = ("Sei un tutor italiano. Durante la lezione lo studente ha segnato questo passaggio come «non ho "
                  "capito». Ti do il passaggio e quello che è stato detto subito prima e dopo (trascrizione automatica, "
                  "può avere errori di ascolto). Spiega in modo semplice, in 3-5 frasi, cosa voleva dire il passaggio. "
                  "Se una parola sembra sentita male, dillo. Non inventare cose che la lezione non dice.")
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
    return _ask_place(core, title, source)


# how each kind of document gets the transcription, said in the question
_LOOKS = {"word": "un titolo, poi un paragrafo per frase con il minuto in grigio",
          ".md": "un titolo ##, poi ogni frase con il minuto in grassetto",
          ".markdown": "un titolo ##, poi ogni frase con il minuto in grassetto",
          ".txt": "una riga con data e ora, poi una riga per frase con il minuto davanti",
          ".docx": "un titolo, poi un paragrafo per frase con il minuto in grigio"}


def _ask_place(core, title: str, source: str | None) -> dict:
    """«Scrivo la trascrizione in «appunti.docx»?»: the document you are working on (Word, Obsidian, the file just
    talked about…), with «Sì, scrivi lì», the other likely ones and «In un file nuovo». No document: straight on."""
    find = core.tool("places_to_write")  # the documents package; switched off: a new file, as before
    try:
        places = find(core) if find else []
    except Exception:
        log.exception("looking for the documents to write the transcription into failed")
        places = []
    if not places:
        return act_live_start(core, source, title, None)

    def go(place: dict, label: str, style: str = "ghost") -> dict:
        return btn(label, "live_start", {"source": source, "title": title, "place": place}, style=style)
    first = places[0]
    where = (" (aperto in Word)" if first["kind"] == "word" else f" ({first['program']})" if first.get("program")
             else f" (cartella {first['where']})" if first.get("where") else "")
    looks = _LOOKS.get("word" if first["kind"] == "word" else
                       Path(first.get("path") or first.get("name") or "").suffix.lower(), "")
    buttons = ([go(first, "Sì, scrivi lì", "primary")] + [go(p, f"No, in «{p['name']}»") for p in places[1:3]]
               + [go({"kind": "new"}, "In un file nuovo")])
    return reply(f"Scrivo la trascrizione in «{first['name']}»{where}?\n\nLa aggiungo in fondo, senza toccare quello "
                 f"che c'è già: prima la data e l'ora, poi {looks or 'ogni frase con il minuto'}.",
                 {"type": "buttons", "buttons": buttons})


def _ask_source(title: str, place: dict | None) -> dict:
    def go(source: str, label: str, style: str = "ghost") -> dict:
        return btn(label, "live_start", {"source": source, "title": title, "place": place}, style=style)
    return reply("Cosa devo ascoltare?", {"type": "buttons", "buttons": [
        go("mic", "Il microfono (lezione in aula)", "primary"),
        go("pc", "L'audio del PC (video, lezione online)"),
        go("both", "Tutti e due (riunione online)")]})


def act_live_start(core, source: str | None = None, title: str = "Lezione", place: dict | None = None) -> dict:
    """Starts listening; `place` is the document chosen to write into (None or {"kind": "new"}: only Mingo's file)."""
    if source is None:
        return _ask_source(title, place)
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
                         {"type": "buttons", "buttons": [btn("Usa il microfono", "live_start",
                                                             {"source": "mic", "title": title, "place": place},
                                                             style="primary")]},
                         kind="warn")
        source, note = "mic", " (l'audio del PC qui non riesco ad ascoltarlo, quindi uso solo il microfono)"
    if core.recorder.active or core.dictation.active:
        return reply("Il microfono è già in uso: finisci prima la domanda o la dettatura.", kind="warn")
    writer = None
    if place and place.get("kind") in ("word", "file"):
        make = core.tool("writer_for")
        try:
            writer = make(core, place) if make else None
        except ValueError as exc:
            return reply(f"{exc} Scrivo in un file nuovo?", {"type": "buttons", "buttons": [
                btn("Sì, in un file nuovo", "live_start", {"source": source, "title": title, "place": {"kind": "new"}},
                    style="primary")]}, kind="warn")
    st["quiz"] = None
    session = LiveSession(lambda: core.whisper, source, title, core.memory.root / "Trascrizioni",
                          lambda seconds, text: _on_live_line(core, seconds, text),
                          lambda session, reason: _on_live_end(core, session, reason),
                          writer=writer, on_writer_lost=lambda w, reason: _on_writer_lost(core, w, reason))
    st["live"] = session
    session.start()
    threading.Thread(target=_course_words, args=(core, session, place), name="course-words", daemon=True).start()
    core.events.push({"type": "live_state", "active": True, "title": title})
    core.on_dictation(True)
    heard = {"mic": "il ", "pc": "l'"}.get(source, "") + SOURCES[source] + note  # «l'audio», it said «laudio»
    buttons = [btn("Ferma", "live_stop", style="primary")]
    if writer:
        text = (f"Ascolto {heard} e scrivo in «{writer.name}»: in fondo ho messo la data e l'ora, sotto arriva ogni "
                f"frase. Una copia resta in «{session.path.name}», nella memoria di Mingo, anche se chiudi il documento.")
        if writer.kind == "notepad":
            text += (f" Nel Blocco note scrivo quando davanti c'è la scheda di «{writer.name}»: se passi a un'altra "
                     "scheda, le frasi aspettano che torni.")
        elif writer.kind != "word" and writer.path:
            buttons.append(btn("Apri il file", "open_file", {"path": str(writer.path)}))
    else:
        text = f"Ascolto {heard} e scrivo tutto qui sotto e nel file «{session.path.name}», nella memoria di Mingo."
        buttons.append(btn("Apri il file", "open_file", {"path": str(session.path)}))
        if place is None and core.tool("places_to_write"):
            text += " Se vuoi che scriva in un tuo documento, aprilo prima e chiedimelo di nuovo."
    return reply(text + " Mentre ascolto puoi chiedermi «cosa vuol dire …».",
                 {"type": "live", "title": title, "file": str(session.path)},
                 {"type": "buttons", "buttons": buttons}, kind="ok")


COURSE_FILES_TIME = 15.0  # seconds at most spent reading the course's files


def _course_words(core, session: LiveSession, place: dict | None) -> None:
    """In the background, while it already listens: the names and difficult words of the chosen document, of the
    slides and notes in its folder (or, with no document, of the files named like the lesson: «biologia»), given
    to the recogniser so it writes them as in your material (mingo/tools/glossary.py)."""
    try:
        doc = None
        if place and place.get("kind") == "file":
            doc = Path(place["path"])
        elif place and place.get("kind") in ("word", "notepad"):  # the file of the window, if it was saved
            doc = next(iter(core.index.by_name(place.get("name", ""))), None)
        files = [doc] if doc and doc.is_file() else []
        generic = set(user_folders().values()) | {Path.home(), core.memory.root}
        files += glossary.course_files(doc, generic) if files else _named_like(core, session.title)
        texts, read = [session.title], []
        deadline = time.time() + COURSE_FILES_TIME
        for f in files:
            if time.time() > deadline:
                break
            text = glossary.read(f)
            if text.strip():
                texts.append(text)
                read.append(f.name)
        session.glossary = glossary.terms(texts)
    except Exception:
        log.exception("reading the course's words failed")
        return
    if session.glossary and read:
        others = len(read) - 1
        where = f"«{read[0]}»" + (" e da un altro file della cartella" if others == 1 else
                                  f" e da altri {others} file della cartella" if others else "")
        core.events.push({"type": "live_info", "text": f"Ho preso {len(session.glossary)} parole del corso da {where}, "
                                                       f"per scriverle giuste: {', '.join(session.glossary[:6])}…"})


def _named_like(core, title: str) -> list[Path]:
    """«Lezione di biologia»: the slides and notes whose name says «biologia» (at most 3)."""
    subject = [w for w in re.findall(r"\w{4,}", title.lower())
               if w not in ("lezione", "riunione", "conferenza", "trascrizione", "seminario", "incontro", "corso",
                            "della", "dello", "delle", "degli", "sulla")]
    if not subject:
        return []
    found = []
    for r in core.index.search(" ".join(subject))[:10]:
        p = Path(r["path"])
        if p.suffix.lower() in glossary.TYPES and any(w in p.stem.lower() for w in subject):
            found.append(p)
    return found[:3]


def _on_writer_lost(core, writer, reason: str) -> None:
    why = {"closed": f"hai chiuso «{writer.name}»", "no_word": "non riesco più a raggiungere Word",
           "not_found": f"non trovo più «{writer.name}» in Word",
           "other_tab": f"le ultime frasi non sono entrate in «{writer.name}» perché nel Blocco note era davanti "
                        "un'altra scheda"}.get(reason, f"non riesco più a scrivere in «{writer.name}»")
    live = state(core)["live"]
    copy = f"«{live.path.name}»" if live else "la mia copia"
    text = f"Trascrizione: {why}. Continuo a scrivere in {copy}, nella memoria di Mingo: non perdi niente."
    core.events.push({"type": "live_info", "text": text})
    core.notify("Trascrizione", text)


def _on_live_line(core, seconds: float, text: str) -> None:
    live = state(core)["live"]
    core.events.push({"type": "live_line", "t": stamp(seconds), "text": text, "behind": live.behind if live else 0})


def _on_live_end(core, session: LiveSession, reason: str) -> None:
    st = state(core)
    st["live"] = None
    core.on_dictation(False)
    marks = getattr(session, "marks", [])
    unclear = [(stamp(w), text, _around(session.lines, w)) for kind, w, text in marks if kind == "unclear"]
    st["last_lesson"] = {"title": session.title, "path": str(session.path), "text": session.text(), "summary": None,
                         "unclear": unclear}
    core.events.push({"type": "live_state", "active": False, "title": session.title})
    if reason:
        problem = {"no_mic": "Non trovo il microfono.", "no_loopback": "Non riesco ad ascoltare l'audio del PC."}.get(
            reason, voice_message(reason))
        core.notify("Trascrizione interrotta", problem)
    words = len(session.text().split())
    open_file = btn("Apri il file", "open_file", {"path": str(session.path)})
    written = getattr(session, "written", 0)
    into = ""
    if written:  # your document got the phrases too
        into = f" Le ho scritte anche in «{session.target}»"
        into += ": ricordati di salvarlo (Ctrl+S)." if getattr(session.writer, "kind", "") in ("word", "notepad") else "."
    important = sum(kind == "important" for kind, _, _ in marks)
    pictures = len(getattr(session, "pictures", []))
    extra = [f"{important} {'punto importante' if important == 1 else 'punti importanti'} (⭐)" if important else "",
             f"{len(unclear)} {'punto' if len(unclear) == 1 else 'punti'} da capire (❓)" if unclear else "",
             f"{pictures} {'foto' if pictures == 1 else 'foto'} delle slide" if pictures else ""]
    extra = [e for e in extra if e]
    if extra:
        into += " Nel testo trovi " + (", ".join(extra[:-1]) + " e " + extra[-1] if len(extra) > 1 else extra[0]) + "."
    unclear_btn = [btn("Spiegami i punti che non ho capito", "live_unclear", style="primary")] if unclear else []
    if words < 40:
        done = reply(f"Trascrizione finita: {words} parole, troppo poche per un riassunto.{into}",
                     {"type": "buttons", "buttons": unclear_btn + [open_file]})
    elif core.llm.status()["state"] not in ("ready", "running"):
        done = reply(f"Trascrizione finita: {words} parole, salvate nel file.{into} Per il riassunto, le parole "
                     "difficili, i punti da capire e l'interrogazione mi serve il cervello IA.",
                     {"type": "buttons", "buttons": [open_file]}, core.llm_download_block())
    else:
        core.events.push({"type": "live_info",
                          "text": f"Trascrizione finita ({words} parole).{into} Preparo il riassunto…"})
        try:
            done = _lesson_summary_reply(core)
            for block in done.get("blocks", []):
                if block.get("type") == "buttons":
                    block["buttons"][1:1] = unclear_btn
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


# ---- while it listens: marks and pictures (buttons in the chat, Ctrl+Alt+I / N / F from anywhere) ----------

def _feedback(core, text: str, from_key: bool) -> dict:
    """A short confirmation: in the chat's live box, and as a notice when the key was pressed in another program."""
    core.events.push({"type": "live_note", "text": text})
    if from_key:
        core.notify("Trascrizione", text)
    return {"text": "", "blocks": [], "silent": True}


def act_live_mark(core, kind: str = "important", from_key: bool = False) -> dict:
    live = state(core)["live"]
    if kind not in MARKS:
        raise ValueError("Segno sconosciuto.")
    if not live or not live.mark(kind):
        if from_key:
            core.notify("Trascrizione", "Non sto trascrivendo niente: il segno serve durante una trascrizione dal vivo.")
        return reply("Non sto trascrivendo niente: il segno serve durante una trascrizione dal vivo.")
    symbol, _, name = MARKS[kind]
    return _feedback(core, f"{symbol} Segnato «{name}» alle {stamp(live.elapsed)}", from_key)


def slides_window(core, live: LiveSession) -> int | None:
    """The window with the slides: the last one you looked at that is not Mingo nor the document being written."""
    from mingo.desktop import winsys

    target = Path(live.target).stem.lower() if live.target else ""
    for hwnd in getattr(core.foreground, "history", []):
        info = winsys.window_info(hwnd)
        if not info:
            continue
        cls, title = info
        if live.writer and getattr(live.writer, "kind", "") == "word" and cls == "OpusApp":
            continue
        if target and target in title.lower():
            continue
        return hwnd
    return None


def act_live_picture(core, from_key: bool = False) -> dict:
    """A picture of the slide on screen, into the transcription at this minute."""
    live = state(core)["live"]
    if not live or not live.active:
        return reply("Non sto trascrivendo niente: la foto della slide va nella trascrizione dal vivo.")
    when = live.elapsed
    folder = live.picture_folder()
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / picture_name(when)
    picture = None
    hwnd = slides_window(core, live)
    if hwnd:
        from mingo.desktop import winsys

        picture = winsys.window_picture(hwnd)
    if picture is None:  # no window to take: the whole screen
        from PIL import ImageGrab

        picture = ImageGrab.grab()
    picture.save(path, optimize=True)
    live.add_picture(path, when)
    return _feedback(core, f"📷 Foto della slide alle {stamp(when)}", from_key)


def act_live_unclear(core) -> dict:
    """The phrases you marked «Non ho capito», explained by the local AI with what was said around them."""
    lesson = state(core)["last_lesson"]
    points = (lesson or {}).get("unclear") or []
    if not points:
        return reply("Nell'ultima trascrizione non hai segnato punti «non ho capito».")
    if core.llm.status()["state"] not in ("ready", "running"):
        return core.llm_missing("missing")
    parts = []
    for at, text, around in points[:8]:
        prompt = f"Passaggio non capito: {text}\n\nDetto prima e dopo: {around}"
        answer = core.llm.chat(UNCLEAR_SYSTEM, prompt, max_tokens=350, temperature=0.3).strip()
        parts.append(f"**[{at}]** «{text}»\n\n{answer}")
    return reply("\n\n".join(parts), kind="ok")


def _around(lines: list[tuple[float, str]], when: float, chars: int = 900) -> str:
    """What was said just before and after a phrase (its neighbours, about 900 characters)."""
    i = next((k for k, (w, _) in enumerate(lines) if w == when), None)
    if i is None:
        return ""
    return " ".join(t for _, t in lines[max(0, i - 3):i + 3])[:chars]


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
    return reply(f"Ti interrogo su «{title}»: {len(asked)} {'domanda' if len(asked) == 1 else 'domande'}. Rispondi scrivendo o col microfono; "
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
