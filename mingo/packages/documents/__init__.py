"""Documenti: correggere e riscrivere testi, il documento aperto, i file, la dettatura e «come si scrive». Leggi README.md."""
import logging
import os
import re
import threading
import time
from datetime import datetime
from pathlib import Path

from mingo.audio.voice import voice_message
from mingo.core.answer import btn, reply
from mingo.core.config import IS_WINDOWS, data_dir
from mingo.core.intent import Intent
from mingo.core.memory import normalize
from mingo.desktop import winsys
from mingo.engines.engine import EngineUnavailable
from mingo.engines.llm import unavailable_message
from mingo.tools import docfix, files, writing

from . import office, review, slides, textdocs, word_tab, writers

NAME = "documents"
TITLE = "Documenti"
EXAMPLES = ["correggi il file relazione.docx", "correggi il documento che ho aperto", "sistemami gli appunti",
            "come si scrive Chanel?", "scrivimi Chanel"]
SETTINGS = {}  # «Correzione anche con l'IA» is not a guard: it stays in Settings.ai_correction
JOBS = {}
TOOLS = {}  # filled at the end of the file: places_to_write, writer_for (the live transcription of study uses them)
USES = []
SKILLS = [{"id": "dictation", "does": "accendere la dettatura: la persona scrive parlando"},
          {"id": "show_slides", "does": "aprire e far partire una presentazione PowerPoint; in arg il nome", "arg": "name"},
          {"id": "doc_live_stop", "does": "smettere di correggere il testo mentre la persona scrive"}]

log = logging.getLogger(__name__)


def state(core) -> dict:
    """In core.state: the correction while you write (live_fix) and a document being worked on (busy).
    The core reads both for the island and the home."""
    return core.state.setdefault(NAME, {"live_fix": None, "busy": False})


def start(core) -> None:
    # the «Mingo» tab in Word (word_tab.py): put in or brought up to date, off the start's way
    if IS_WINDOWS:
        threading.Thread(target=word_tab.install, daemon=True).start()


def fix(core, text: str):
    """Only the sure corrections, at once (measured on 10 000 sentences: no right sentence spoiled), unless
    you turned on the AI too in the settings."""
    if core.settings.ai_correction:
        return review.fix(core.llm, text)
    return review.sure_fix(text)


AI_ON_A_FILE = 200.0  # seconds; less than docfix.correct_file's 240, where it stops reading the paragraphs
LATE = " Il file è lungo: con l'IA ho riletto solo la prima parte, il resto l'ho corretto solo per gli errori sicuri."


def _file_fixer(core, late: list):
    """fix() for a whole file: the AI while there is time, then the sure corrections (instant) to the end (seen on the
    real PC: with the AI on, after 4 minutes the second half of the notes was left as it was, not a word said)."""
    end = time.time() + AI_ON_A_FILE

    def correct(text: str):
        if not core.settings.ai_correction or time.time() < end:
            return fix(core, text)
        late.append(text)
        return review.sure_fix(text)
    return correct


# ---- rules (their order is in router.RULES) ----------------------------------

OPEN_DOC = r"(?:il |la |questo |quel |questa |quella |sul |nel |l )?(?:file|documento|doc|testo|word|pagina|relazione|tesina)"
HERE = r"(?: (?:aperto|aperta|che ho aperto|che sto scrivendo|su cui (?:sto lavorando|lavoro)|attuale|di word|in word|qui|davanti))"


_SLIDE = r"(?:slide|slides|diapositiv[ae])"
_DECK = r"(?:presentazion[ei]|proiezione|slide\s*show|slides?|diapositive|power\s*point)"
_NUMBERS = {w: i for i, w in enumerate("uno due tre quattro cinque sei sette otto nove dieci undici dodici tredici quattordici quindici sedici "
                                       "diciassette diciotto diciannove venti".split(), 1)} | {
    w: i for i, w in enumerate("prima seconda terza quarta quinta sesta settima ottava nona decima".split(), 1)}


def rule_slides(raw, n, said, original):
    """«fai partire la presentazione della tesi», «prossima slide», «vai alla slide 5», «avanti» while one is full screen."""
    n = re.sub(r"^(?:(?:hey|ehi|mingo|ok|allora|adesso|ora|puoi|per\s+favore)\s+)+|\s+(?:per\s+favore|grazie)$", "", " ".join(re.findall(r"\w+", n)))
    full = re.fullmatch(r"(?:vai\s+|va\s+)?(avanti|indietro)|(prossima|successiva)|torna\s+(indietro)|(precedente)", n)
    if full and slides.showing():
        return Intent("slides", {"to": "prev" if re.search("indietro|precedente", n) else "next"})
    if re.fullmatch(rf"(?:(?:vai|passa|metti|mostra\w*|manda|cambia)\s+)?(?:avanti\s+)?(?:(?:al|di|con|la|una|alla)\s*)*(?:(?:prossima|successiva)\s+{_SLIDE}|{_SLIDE}\s+(?:successiva|dopo|seguente|avanti))|"
                    rf"(?:cambia|manda\s+avanti|vai\s+avanti\s+(?:di\s+una|con\s+la|con\s+le)|avanti\s+(?:di\s+una|con\s+le))\s+(?:la\s+)?{_SLIDE}", n):
        return Intent("slides", {"to": "next"})
    if re.fullmatch(rf"(?:(?:vai|torna|passa|metti|mostra\w*)\s+)?(?:indietro\s+)?(?:(?:al|di|la|una|alla)\s*)*(?:precedente\s+{_SLIDE}|{_SLIDE}\s+(?:precedente|prima|di\s+prima|indietro))|"
                    rf"torna\s+indietro\s+di\s+una\s+{_SLIDE}", n):
        return Intent("slides", {"to": "prev"})
    m = re.fullmatch(rf"(?:vai|torna|passa|salta|metti|mostra\w*|apri)\s+(?:all|al|la|alla)\s+(?:(?P<first>\w+)\s+{_SLIDE}|{_SLIDE}\s+(?:numero\s+)?(?P<n>\w+))", n)
    if m:
        word = m["first"] or m["n"]
        to = "last" if word in ("ultima", "finale") else int(word) if word.isdigit() else _NUMBERS.get(word)
        if to:
            return Intent("slides", {"to": to})
    if re.fullmatch(rf"(?:chiudi|ferma|termina|finisci|interrompi|esci\s+dall?a?)\s+(?:l?a\s+|le\s+)?(?:presentazione|proiezione|slide\s*show|diapositive|slides?)", n):
        return Intent("slides", {"to": "end"})
    m = re.fullmatch(rf"(?P<verb>avvia\w*|fa(?:i|mmi)\s+partire|lancia|inizia\w*|comincia\w*|proietta\w*|presenta|apri\w*)\s+(?:(?:la|le|una|il|mia|mie|con)\s+)*{_DECK}"
                     rf"(?P<name>\s+.+)?", n)
    if m and not (m["verb"].startswith("apri") and (not m["name"] or re.search(r"power\s*point", n))) and not re.fullmatch(r".*power\s*point", n):
        name = re.sub(r"^\s*(?:(?:che\s+si\s+chiama|chiamat\w|di|del|della|dello|dell|dei|degli|delle|su|sul|sulla|sui)\s+)?|\s+(?:a\s+tutto\s+schermo|in\s+power\s*point)$", "", m["name"] or "")
        return Intent("show_slides", {"name": name.strip(), "run": not m["verb"].startswith("apri")})


def rule_documents(raw, n, said, original):
    """The document you are working on: correct it, turn the notes into study notes, correct while you write."""
    n = re.sub(r"[,.!?;]", " ", n)
    n = re.sub(r"\s+", " ", n).strip()
    if re.search(r"\b(ferma|fermati|basta|stop|smetti|termina|spegni|disattiva|togli)\b.*\bcorre(zione|ggere|ggermi)\b", n):
        return Intent("doc_live_stop")
    if re.search(r"\bcorrezion[ei] (live|dal vivo|in diretta|automatica|mentre scrivo)\b|"
                 r"\bcorreggi(mi)?\b.*\b(mentre scrivo|mentre sto scrivendo|dal vivo|in diretta|live)\b|"
                 r"\b(attiva|avvia|accendi) (la )?correzione\b", n):
        return Intent("doc_work", {"mode": "live"})
    if re.fullmatch(r"(?:mingo )?(?:fai|fammi|crea|creami|prepara|preparami) (?:lo |uno |un )?schema(?: per favore)?", n) \
            or re.search(r"\b(?:trasforma|metti|converti)\w* (?:\w+ ){0,4}?in (?:uno |un )?schema\b", n) \
            or re.search(r"\bschematizz|\b(fai|fammi|crea|prepara) (lo |uno )?schema (del|dei|degli|della|di) (?:questo |quel |mio |miei )?"
                 r"(documento|file|appunti|testo|tesina|relazione)|"
                 r"\b(sistema|sistemami|ordina|riordina|metti in ordine|trasforma|riscrivi|sistemare)\b.*\bappunti\b|"
                 r"\bappunti (in ordine|da studiare|per studiare)\b|"
                 # a change whose result is notes: «modifica il file facendo degli appunti», «rifai il file come
                 # appunti ordinati», «riordina il documento in punti», «fammi gli appunti del file»
                 r"\b(?:modific|cambi|rifa|riscriv|trasform|sistem|riorganizz|organizz|riordin|ordin)\w* (?:\w+ ){0,4}?"
                 r"(?:facendo(?:ne)?|come|in) (?:(?:degli|gli|dei|uno|un|lo) )?(?:appunti|schema|punti)\b|"
                 r"\b(?:fa(?:i|mmi)|prepara(?:mi)?|scrivi(?:mi)?) (?:(?:gli|degli|i) )?appunti (?:del|dal|dello|della|dalla|"
                 r"di questo|da questo) (?:file|documento|testo|pdf|word)\b", n):
        # «trasforma il file appunti sul desktop»: that file, not the window used last
        named = re.search(r"\bfile\s+(.+)", raw, re.I)
        query = re.sub(r"(?:^|\s+)(?:in|come|negli|per|da|facendo(?:ne)?)\s+(?:(?:degli\s+|uno\s+|gli\s+)?appunti\b.*|ordine\b.*|(?:uno\s+|un\s+|lo\s+)?schema\b.*|studiare\b.*)$",
                       "", named.group(1), flags=re.I).strip(" .?!\"'«»") if named else ""
        if query:
            return Intent("doc_work", {"mode": "outline", "query": query})
        # «…e trasformalo in uno schema»: the file just talked about (made, read, found), not the last window
        if IT_REF.search(n):
            return Intent("doc_work", {"mode": "outline", "it": True})
        return Intent("doc_work", {"mode": "outline"})
    if re.fullmatch(rf"(?:mingo )?(?:correggi|correggimi|controlla gli errori (?:del|nel|di)|rileggi) {OPEN_DOC}{HERE}{{0,2}}(?: per favore)?", n) \
            or re.fullmatch(r"(?:mingo )?(?:correggi|correggimi|rileggi) (?:questo|quello che (?:ho|sto) scritt\w*|cio che ho scritto|"
                            r"il mio testo|tutto)(?: per favore)?", n) \
            or re.fullmatch(r"(?:mingo )?correggi(?:lo|la|melo|mela)?(?: per favore)?", n):  # the document in front
        return Intent("doc_work", {"mode": "correct"})


# «detta nel documento», «avvia la dettatura», «fine dettatura»: what Ctrl+Alt+D does, asked in words
DICTATION_START = re.compile(r"(?:mingo,?\s+)?(?:(?:avvia|inizia|attiva|fai partire|accendi|comincia|parti con|apri)\s+"
                             r"(?:la\s+)?dettatura|dettatura|detta(?:mi)?\s+(?:nel|in|sul)\s+(?:documento|word|programma|"
                             r"file|foglio|mail|email|blocco note)|(?:voglio|fammi|lasciami)\s+dettare(?:\s+(?:un[oa]?|la|il|una)\s+\w+)?|"
                             r"scrivi\s+(?:quello|cio|ciò)\s+che\s+(?:ti\s+)?dico|"
                             # «voglio scrivere parlando», «posso scrivere con la voce?»: writing by speaking
                             r"(?:(?:voglio|vorrei|fammi|lasciami|posso|devo|come faccio a)\s+)?scriv(?:ere|i|o)\s+(?:parlando|a voce|"
                             r"con la (?:mia )?voce|dettando))(?:\s+(?:nel|in)\s+(?:documento|word|"
                             r"programma|file))?\W*")
DICTATION_STOP = re.compile(r"(?:mingo,?\s+)?(?:fine|ferma|fermati con la|stop|basta|chiudi|termina|smetti)\s+"
                            r"(?:(?:la|con la|di)\s+)?(?:dettatura|dettare)\W*")


def rule_dictation(raw, n, said, original):
    if DICTATION_STOP.fullmatch(n):
        return Intent("dictation", {"stop": True})
    if DICTATION_START.fullmatch(n):
        return Intent("dictation", {"stop": False})


def do_dictation(core, stop: bool = False) -> dict:
    if stop and not core.dictation.active:
        return reply("La dettatura non è attiva. Per cominciare premi Ctrl+Alt+D o dimmi «detta nel documento».")
    if not stop and core.dictation.active:
        return reply("Sto già scrivendo sotto dettatura: parla pure. Per finire di' «fine dettatura» o premi Ctrl+Alt+D.")
    answer = act_dictation_toggle(core, from_menu=True)  # back to the program where you were writing
    if answer.get("silent") and not stop:
        return reply("Detta pure: scrivo nel programma che avevi aperto. Per finire di' «fine dettatura» o premi Ctrl+Alt+D.",
                     kind="ok")
    if answer.get("silent"):
        return reply("Fine della dettatura.", kind="ok")
    return answer


# the words to write: in quotes as they are («"un po'"», «"la vita"»), else as said; a quote closes only one that
# was opened, so «po'» keeps its apostrophe
WORDS = r"(?:[«\"“](?P<quoted>[^«»\"“”]{1,60})[»\"”]|(?P<said>.{1,60}?))"


def rule_type_here(raw, n, said, original):
    # «scrivimi Chanel», «scrivi qui "d'accordo"», «scrivi la frase "a me piace"»: words written where you were
    # writing (not a mail to compose)
    m = re.fullmatch(r"(?:mingo,?\s+)?(?:scrivi(?:mi)?|digita(?:mi)?|metti(?:mi)?|inserisci)\s+(?:(?:qui|qua|li|lì|là)\s+)?"
                     r"(?:(?:la|questa)\s+(?:parola|frase)\s+|le\s+parole\s+|il\s+nome\s+)?(?:(?:qui|qua|li|lì|là)\s+)?"
                     rf"{WORDS}[.!?]*", raw, re.I)
    if m and m.group("quoted"):
        return Intent("type_here", {"text": m.group("quoted").strip()})
    if m and re.match(r"\W*(?:mingo\W+)?metti", raw, re.I) and re.search(r"\s(?:a|al|alla|in|nel|nella|su|sul|sulla|come|tra)\s", m.group("said"), re.I):
        return None  # «metti Chrome a tutto schermo»: something to put somewhere, not words to write
    if m and len(m.group("said").split()) <= 4 and not re.match(
            r"(?:una?|un'|il|lo|la|le|i|gli|del|della|qualcosa|che|di|a|al|alla|in|nel|nella|su|per|questo|questa)\b",
            m.group("said"), re.I) and not re.search(r"\b(mail|email|messaggio|lettera|testo|post|riassunto|appunt)",
                                                     m.group("said"), re.I):
        return Intent("type_here", {"text": m.group("said").strip()})


def rule_spell(raw, n, said, original):
    m = re.fullmatch(rf"(?:mingo,?\s+)?come si scrive\s+{WORDS}[?.!]*", raw, re.I)
    if m:
        return Intent("spell", {"text": (m.group("quoted") or m.group("said")).strip()})


def _as_written(text: str) -> str:
    """The words without the quotes and the stops around them; an apostrophe at the end is part of the word («po'»)."""
    word = text.strip().strip(" .!?«»\"“”")
    return word[1:-1] if len(word) > 2 and word[0] == word[-1] == "'" else word


def rule_correct_file(raw, n, said, original):
    m = re.search(r"\b(?:correggi|controlla gli errori (?:del|nel)|sistema gli errori (?:del|nel))\s+(?:il\s+|nel\s+|dentro\s+(?:il\s+)?)?(?:file|documento|doc)\s+(.+)", raw, re.I) \
        or re.search(r"\bcorreggi\s+(?:il\s+|la\s+)?(.+?\.(?:docx|odt|ods|odp|pptx|xlsx|pdf|txt|md|markdown))\b", raw, re.I) \
        or re.search(KIND_OF_FILE, raw, re.I) \
        or (":" not in raw and re.search(CONTENT_OF, raw, re.I))
    if m:
        query = re.sub(r"^(?:(?:tutto\s+)?(?:il\s+)?(?:testo|contenuto)\s+(?:di|del|dello|della|dell'\s*|dentro)\s+(?:il\s+)?(?:file\s+)?)",
                       "", m.group(1).strip(" .?!\"'«»"), flags=re.I)
        query = re.sub(r"^(?:dell'|(?:della|delle|dello|degli|dei|del|di|sulla|sulle|sui|sul)\s+)", "", query, flags=re.I)
        return Intent("correct_file", {"query": query or m.group(1).strip()})


# «correggi l'excel delle spese», «controlla gli errori nel pdf contratto», «correggi la presentazione vendite»
KIND_OF_FILE = (r"\b(?:correggi(?:\s+gli\s+errori)?|(?:controlla|sistema|trova)\s+gli\s+errori)\s+"
                r"(?:il\s+|la\s+|lo\s+|l'\s*|del\s+|nel\s+|nella\s+|dello\s+|nello\s+|dell'\s*|della\s+)?"
                r"(?:pdf|excel|foglio(?:\s+(?:excel|di\s+calcolo))?|presentazione|powerpoint|slide)\s+(.+)")


# «correggi il contenuto di appunti sul desktop», «correggi gli errori in relazione nei documenti»: a file by name
# (not «correggi gli errori in questo testo», «correggi il testo della mail che ho scritto»: those are texts)
CONTENT_OF = (r"\bcorreggi(?:mi)?\s+(?:(?:tutto\s+)?il\s+contenuto|il\s+testo|gli\s+errori|tutto)\s+"
              r"(?:di|del|dello|della|dell'\s*|dentro|in|nel|nello|nella)\s+(?:al\s+|il\s+|la\s+)?(?:file\s+)?"
              r"(?!(?:questo|questa|quest'|quello|quella|quel|ci[oò]|una?|un'|testo|frase|messaggio|mail|e-?mail|"
              r"lettera|risposta|post|documento\s+(?:aperto|che))\b)(.+)")


# «scrivimi una mail…», «preparami una lettera…»: writing something new, not rewriting a pasted text
COMPOSE = re.compile(r"\b(?:scriv|prepar|butt)\w*\b(?: \w+){0,2}? (?:una|un|la|il) (?:\w+ )?"
                     r"(?:mail|email|e-mail|lettera|messaggio|risposta|comunicazione|circolare|annuncio|offerta)\b")


def rule_write(raw, n, said, original):
    # body first: on Python 3.14 a function's first string is kept apart, and heard would read the modes' words
    # the text as it was written: the cleaning of the voice («niente», «tipo», words said twice, swapped letters)
    # is for reading the request, never for the text to correct
    body = (original.split(":", 1)[1].strip() if ":" in original else raw.split(":", 1)[1].strip()) if ":" in raw else ""
    if not body and COMPOSE.search(n):
        return Intent("chat")  # «scrivimi una mail formale per…»: a new text, written by the AI with its notes
    write_modes = [
        (r"\b(fraintend|ambigu|chiar)", "chiarisci"), (r"\b(formale|professional|cortese|gentil|educat)", "formale"),
        (r"\b(semplific|piu semplice)", "semplifica"), (r"\b(riassum|riassunto)", "riassumi"),
        (r"\b(correggi|correzione|errori|sistema il testo|rileggi)", "correggi"),
    ]
    asked = normalize(raw.split(":", 1)[0]) if body else n
    for pattern, mode in write_modes:
        if re.search(pattern, asked):
            if not body and mode == "correggi" and re.search(rf"\b{OPEN_DOC}{HERE}|\b(?:quello|cio) che (?:ho|sto) scri", n):
                # the document in front, not a pasted text («ci sono errori in quello che ho scritto?»: as
                # «correggi quello che ho scritto» in rule_documents)
                return Intent("doc_work", {"mode": "correct"})
            if not body and re.search(r"\b(?:file|si chiama|chiamato|chiamata)\b", n):
                return None  # «c'è un file che si chiama lettera alla banca, me lo correggi?»: a file, not a text here
            if not body and not re.search(r"\b(?:testo|questo|questa|frase|messaggio|mail|email|lettera|scritto)\b", n):
                # «guarda se ci sono errori in appunti»: no text given and none pointed at, so it is about something
                # else (a file, the document in front): the next rules or the AI say what
                return None
            return Intent("write", {"mode": mode, "text": body})


# ---- a word: «come si scrive», «scrivimi» -------------------------------------------------

def do_type_here(core, text: str) -> dict:
    """«Scrivimi Chanel»: the word goes where you were writing (Word, the browser, a chat), not into Mingo."""
    word = _as_written(text)
    if not word:
        return reply("Cosa scrivo?", kind="warn")
    if not IS_WINDOWS or not core.foreground.last:
        return reply(f"Si scrive così: «{word}». Clicca dove vuoi scriverlo e chiedimelo di nuovo.",
                     {"type": "buttons", "buttons": [btn("Copia", "copy_text", {"text": word})]})
    core.foreground.focus_last()
    if not winsys.type_text(word):
        return reply(f"Non sono riuscito a scrivere lì. Si scrive così: «{word}».", kind="warn")
    return reply(f"Scritto: «{word}».", kind="ok")


def act_type_here(core, text: str) -> dict:
    return do_type_here(core, text)


def do_spell(core, text: str) -> dict:
    """«Come si scrive Chanel?»: the word, its letters one by one, and a button to write it where you were."""
    word = _as_written(text)
    letters = " - ".join(ch.upper() if ch.isalpha() else ("spazio" if ch == " " else ch) for ch in word)
    return reply(f"Si scrive «{word}»: {letters}.",
                 {"type": "buttons", "buttons": [btn("Scrivilo dove stavo scrivendo", "type_here", {"text": word},
                                                     style="primary")]})


# ---- a text pasted in the chat ------------------------------------------------------------

def do_write(core, mode: str = "correggi", text: str = "") -> dict:
    if not text:
        return reply("Incolla qui il testo e scegli cosa fare. Per un documento intero scrivimi "
                     "«correggi il file» e il nome: lo correggo direttamente dentro il file.",
                     {"type": "editor", "mode": mode})
    return act_write(core, text, mode)


def act_write(core, text: str, mode: str = "correggi") -> dict:
    if mode not in writing.PROMPTS:
        raise ValueError("Modalità non valida.")
    text = text.strip()
    if not text:
        raise ValueError("Il testo è vuoto.")
    result = writing.rewrite(core.llm, text, mode)
    block = {"type": "compare", "label": writing.MODE_LABELS[mode], "result": result}
    if mode in ("correggi", "formale", "semplifica"):
        block["diff_html"] = writing.diff_html(text, result)
    return reply("Ecco qui:", block, {"type": "buttons", "buttons": [
        btn("Salva come nota", "save_note", {"title": text[:40], "text": result}),
    ]})


# ---- writing with the voice, correcting in any program --------------------------

def act_dictation_toggle(core, from_menu: bool = False) -> dict:
    """Ctrl+Alt+D: what you say is written into the program in front, phrase by phrase."""
    if core.dictation.active:
        core.dictation.stop()
        return {"text": "", "blocks": [], "silent": True}
    if not IS_WINDOWS:
        return reply("La dettatura nei documenti funziona su Windows.", kind="warn")
    if core.whisper.status()["state"] in ("missing", "download"):
        core.whisper.download.start()
        text = voice_message("missing", core.whisper.model.get("size", ""))
        core.notify("Prima scarico la voce", text)
        return reply(text, {"type": "progress", "engine": "voice"})
    if core.recorder.active:
        return reply("Il microfono è già in uso: finisci prima la domanda a Mingo.", kind="warn")
    if from_menu:
        core.foreground.focus_last()
    core.dictation.start()
    return {"text": "", "blocks": [], "silent": True}


def act_correct_selection(core, from_menu: bool = False) -> dict:
    """Ctrl+Alt+C: the text selected in any program is replaced by its corrected version (Ctrl+Z undoes it)."""
    if not IS_WINDOWS:
        return reply("La correzione nei programmi funziona su Windows.", kind="warn")
    if core.llm.status()["state"] not in ("ready", "running"):
        core.notify("Mi serve il cervello IA", "Per correggere i testi scarica il cervello IA dalla chat di Mingo.")
        return core.llm_missing("missing")
    threading.Thread(target=correct_selection, args=(core, from_menu), name="correct-selection", daemon=True).start()
    return {"text": "", "blocks": [], "silent": True}


def correct_selection(core, from_menu: bool) -> None:
    if from_menu:
        core.foreground.focus_last()
    user32, kernel32 = winsys._dlls()
    saved = winsys.read_clipboard(user32, kernel32)
    seq = user32.GetClipboardSequenceNumber()
    window = user32.GetForegroundWindow()
    winsys.press_ctrl("c")
    left = False  # True when the corrected text is left in the clipboard instead of pasted
    try:  # whatever happens, the user gets back what they had copied
        left = _correct_copied(core, user32, kernel32, seq, window)
    except Exception:
        log.exception("correcting the selection failed")
        core.notify("Non riesco a correggere", "Qualcosa è andato storto: riprova tra poco.")
    finally:
        if not left and saved is not None and user32.GetClipboardSequenceNumber() != seq:
            winsys.write_clipboard(user32, kernel32, saved)


def _correct_copied(core, user32, kernel32, seq: int, window) -> bool:
    for _ in range(40):  # the program needs a moment to copy
        if user32.GetClipboardSequenceNumber() != seq:
            break
        time.sleep(0.025)
    text = winsys.read_clipboard(user32, kernel32) if user32.GetClipboardSequenceNumber() != seq else None
    if not text or not text.strip():
        core.notify("Niente da correggere", "Seleziona prima il testo (anche solo una frase), poi premi Ctrl+Alt+C.")
        return
    if len(text) > 12000:
        core.notify("Testo troppo lungo", "Seleziona un pezzo più corto, o usa «correggi il file …» nella chat.")
        return
    try:
        fixed = writing.rewrite(core.llm, text, "correggi")
    except EngineUnavailable as exc:
        core.notify("Non riesco a correggere", unavailable_message(str(exc)))
        return
    changed = writing.changed_words(text, fixed)
    if not changed:
        core.notify("Nessun errore", "Il testo selezionato mi sembra già corretto.")
    else:
        winsys.write_clipboard(user32, kernel32, fixed)
        if user32.GetForegroundWindow() != window:
            # the AI took a while and another program is in front now: pasting would replace something else there
            core.notify("Testo corretto", "Sei passato a un'altra finestra: te l'ho messo negli appunti, "
                                          "incollalo tu con Ctrl+V.")
            return True
        winsys.press_ctrl("v")
        time.sleep(0.5)  # let the program paste before giving the clipboard back
        core.notify("Testo corretto", f"Ho sistemato {changed} {'parola' if changed == 1 else 'parole'}. "
                                      "Se non ti piace, premi Ctrl+Z nel programma.")


# ---- the document you are working on: correct it, turn it into study notes, correct while you write ------

DOC_MODES = {
    "correct": "Correggo ortografia, grammatica, frasi poco chiare e concetti sbagliati. Cambio solo le parole che "
               "servono; i concetti che correggo li evidenzio in giallo con un commento che dice cosa avevi scritto.",
    "outline": "Trasformo gli appunti in appunti ordinati da studiare: titoli, punti e dettagli, senza perdere niente "
               "di quello che hai scritto. Dove avevi capito male un concetto lo correggo e lo segno, e in fondo "
               "trovi «Da ricontrollare» con tutte le correzioni. Il testo di prima lo salvo a parte.",
    "live": "Mentre scrivi, ogni frase che finisci viene corretta appena ti fermi un attimo. Non tocco mai la frase "
            "che stai scrivendo; i concetti corretti li evidenzio in giallo con un commento.",
}
# with «Correzione anche con l'IA» off (Settings.ai_correction, off at first) only the sure corrections are made:
# no promise of grammar or wrong concepts (seen on the real PC: «e il processo», «Darwin» stayed as written)
AI_IN_SETTINGS = "Per la grammatica e i concetti sbagliati accendi «Correzione anche con l'IA» nelle Impostazioni."
SURE_MODES = {
    "correct": "Correggo gli errori sicuri: ortografia, accenti ed errori classici (a/ha, perché, qual è…), cambiando "
               "solo le parole che servono. " + AI_IN_SETTINGS,
    "outline": "Trasformo gli appunti in appunti ordinati da studiare: titoli, punti e dettagli, senza perdere niente "
               "di quello che hai scritto, e correggo gli errori sicuri. Il testo di prima lo salvo a parte. "
               + AI_IN_SETTINGS,
    "live": "Mentre scrivi, ogni frase che finisci viene corretta appena ti fermi un attimo (gli errori sicuri). Non "
            "tocco mai la frase che stai scrivendo. " + AI_IN_SETTINGS,
}


def _how(core, mode: str) -> str:
    return (DOC_MODES if core.settings.ai_correction else SURE_MODES)[mode]


OUTLINE_FILES = {".txt", ".md", ".markdown", ".docx"}  # changed on disk by doc_file
# «trasformalo», «correggilo», «sistemamelo», «lo trasformi»: a file already talked about
IT_REF = re.compile(r"\b(?:trasforma|correggi|sistema|schematizza|riordina|ordina|metti|rendi|fai)(?:me|ce)?(?:lo|la)\b|"
                    r"\b(?:lo|la) (?:trasformi|correggi|sistemi|schematizzi|metti|rendi)\b")


def do_doc_work(core, mode: str = "correct", query: str = "", it: bool = False) -> dict:
    if _name_words(query) and mode == "outline":  # «lo schema del file aperto» names no file: the one in front
        return _doc_named(core, mode, query)
    last = core.conversation.latest_file() if it and hasattr(core, "conversation") and not _from_word(core) else None
    if last and Path(last).suffix.lower() in OUTLINE_FILES:  # «trasformalo»: the file of the conversation
        return act_doc_ask(core, mode, last)
    return act_doc_pick(core, mode)


def act_doc_ask(core, mode: str, path: str) -> dict:
    """«Vuoi modificare «appunti.docx»?» for one file already known (from the conversation)."""
    p = Path(path)
    if not p.is_file():
        return reply(f"Non trovo più «{p.name}».", kind="warn")
    if p.suffix.lower() not in OUTLINE_FILES and mode == "outline":
        return reply(f"«{p.name}» lo sistemo dal programma aperto: aprilo, fai clic dentro e chiedimelo di nuovo.",
                     {"type": "buttons", "buttons": [btn("Apri il file", "open_file", {"path": str(p)})]}, kind="warn")
    return _ask_file(core, mode, [{"path": str(p), "name": p.name, "folder": str(p.parent)}])


def _doc_named(core, mode: str, query: str) -> dict:
    """The file the user named («il file appunti sul desktop»): found by name, asked before touching it."""
    results = core.index.search(query)
    found = [r for r in results if Path(r["path"]).suffix.lower() in OUTLINE_FILES]
    if not found:
        if results:  # a Word file and the like: through its window, as before
            return reply(f"Ho trovato «{results[0]['name']}»: aprilo, fai clic dentro e chiedimelo di nuovo "
                         "(questi appunti li sistemo dal programma aperto).",
                         {"type": "buttons", "buttons": [btn("Apri il file", "open_file", {"path": results[0]["path"]})]},
                         kind="warn")
        return _or_open_document(core, mode, f"Non trovo un file di appunti per «{query}» (Word, .txt o .md).")
    return _ask_file(core, mode, found)


def _or_open_document(core, mode: str, missing: str) -> dict:
    """«Non trovo …», and the document you were working on offered instead: the words may not have been a name at
    all («dai una controllata agli errori»)."""
    offer = act_doc_pick(core, mode)
    if any(b.get("action") == "doc_run" for block in offer.get("blocks", []) for b in block.get("buttons", [])):
        return {**offer, "text": f"{missing} {offer['text']}"}
    return reply(f"{missing} Prova con un'altra parola del nome.", kind="warn")


def _ask_file(core, mode: str, found: list[dict]) -> dict:
    """«Vuoi modificare «appunti.docx»?» with «Sì, vai» and the other files with a similar name."""
    if core.llm.status()["state"] not in ("ready", "running"):
        return core.llm_missing("missing")

    def run(r, label: str, style: str = "ghost") -> dict:
        return btn(label, "doc_run", {"mode": mode, "hwnd": 0, "title": r["name"], "word": False,
                                      "path": r["path"], "program": ""}, style=style)
    first = found[0]
    buttons = [run(first, "Sì, vai", "primary")] + [run(r, f"No, «{r['name']}»") for r in found[1:4]]
    return reply(f"Vuoi modificare «{first['name']}» ({first['folder']})?\n\n{_how(core, mode)}",
                 {"type": "buttons", "buttons": buttons})


def _editor_file(core, t: office.Target) -> tuple[Path | None, str]:
    """(the file, the program) of a window of a text editor (Obsidian, VS Code, Notepad++...)."""
    program = winsys.window_program(t.hwnd)
    if t.word or program not in textdocs.EDITORS:
        return None, program
    return textdocs.find_open_file(t.title, program, core.index.by_name), program


def act_doc_pick(core, mode: str = "correct", from_menu: bool = False) -> dict:
    """Finds the document you were working on (the last window you used) and asks before touching it."""
    if not IS_WINDOWS:
        return reply("Questa funzione lavora sui programmi di Windows (Word, Obsidian, Blocco note…).", kind="warn")
    if core.llm.status()["state"] not in ("ready", "running"):
        return core.llm_missing("missing")
    live_fix = state(core)["live_fix"]
    if mode == "live" and live_fix:
        return reply(f"Sto già correggendo «{live_fix.name}» mentre scrivi.",
                     {"type": "buttons", "buttons": [btn("Ferma la correzione live", "doc_live_stop", style="primary")]})
    found = []
    for t in office.targets(core.foreground.history):
        path, program = _editor_file(core, t)
        reloads = bool(path) and textdocs.EDITORS[program][1]
        if mode != "live" or t.word or reloads:
            found.append((t, path, program, reloads))
    if mode != "live":
        best = _likely_documents(core, mode, found, words=[] if from_menu else _request_words(core))
        if best:
            return _ask_candidates(core, mode, best)
    if not found:
        if mode == "live":
            return reply("La correzione mentre scrivi funziona in Word e nei programmi che salvano e ricaricano il file da soli "
                         "(Obsidian, Typora, MarkText): apri il documento, scrivi qualcosa e "
                         "riprova. Negli altri programmi usa «Correggi il file aperto» quando hai finito.", kind="warn")
        return reply("Non vedo nessun documento aperto. Apri il file su cui stai lavorando (Word, Obsidian, Blocco "
                     "note…), fai clic dentro, poi riprova.", kind="warn")

    def run(item, label: str, style: str = "ghost") -> dict:
        t, path, program, reloads = item
        return btn(label, "doc_run", {"mode": mode, "hwnd": t.hwnd, "title": t.title, "word": t.word,
                                      "path": str(path) if reloads else "", "program": program}, style=style)
    first, others = found[0], found[1:4]
    name = lambda item: item[1].name if item[3] else item[0].name  # noqa: E731
    buttons = [run(first, "Sì, vai", "primary")] + [run(item, f"No, «{name(item)}»") for item in others]
    how = _how(core, mode)
    t, path, program, reloads = first
    if reloads:
        how += (f" Lavoro direttamente sul file ({path.parent.name}\\{path.name}): "
                f"{textdocs.EDITORS[program][0]} lo ricarica da solo.")
    elif not t.word:
        how += (" Qui non sono in Word: prendo tutto il testo, lo correggo e lo rimetto al suo posto "
                "(senza formattazione speciale). Non scrivere nel frattempo.")
    return reply(f"Vuoi modificare «{name(first)}»?\n\n{how}", {"type": "buttons", "buttons": buttons})


# Words of a request that say nothing about which document («fammi uno schema degli appunti»: only «appunti» does)
_NOT_NAMES = set("""fammi fai fare faccio puoi potresti mi ti ci lo la gli le il un uno una dei degli delle del della
dello di da in con su per tra fra e o poi ora adesso ok okey okay dai allora anche se che non piu po questo questa
quello quella questi mio mia miei mie tuo correggi correggere correggimi correzione errori errore sistema sistemami
sistemare sistemalo trasforma trasformalo trasformare schema schemi schematizza schematizzare riordina riordinare
ordina ordine metti mettere mettilo studiare studio documento documenti file testo aperto aperta word pagina rileggi
rileggere controlla presenti presente ci sono tutto tutti bene meglio grazie favore per favore trascrivi
trascrivimi trascrivere trascrizione vivo live diretta ascolta ascoltare registra registrare prendi prendimi""".split())


def _name_words(text: str) -> list[str]:
    """The words that may be part of a file's name: «tesina storia»; none in «il file aperto», «errori»."""
    return [w for w in re.findall(r"[a-z0-9]+", normalize(text)) if len(w) >= 3 and w not in _NOT_NAMES]


def _request_words(core) -> list[str]:
    """The words of the last request that may be part of a file's name («appunti», «tesina storia»)."""
    return [w for w in _name_words(core.recent[-1]) if len(w) >= 4] if getattr(core, "recent", None) else []


# more what is done than a name («fammi gli appunti del file», «sistema gli appunti»): a file so called comes after
# the documents you have open, unless said after «file» («correggi il file appunti»)
WEAK_NAMES = {"appunti", "appunto"}


def _likely_documents(core, mode: str, windows: list, words: list[str]) -> list[dict]:
    """Every clue for «which document?» at once, the most likely first: a window or a file whose name has the most
    words of the request; then the file just talked about (unless you went to a document after it), the documents
    you were working on (Word, an editor) in the order you used them, the documents changed in the last two days,
    and only then the other windows (a browser, a chat). People say «fammi uno schema», not the file's path."""
    usable = OUTLINE_FILES if mode in ("outline", "transcribe") else docfix.IN_PLACE
    out: list[dict] = []
    seen: set[str] = set()
    said = normalize(core.recent[-1]) if getattr(core, "recent", None) else ""
    names = [w for w in words if w not in WEAK_NAMES or re.search(rf"\b(?:file|documento) {w}\b", said)]

    def hits(name: str, among: list[str] = names) -> int:
        low = normalize(name)  # where a word of the name starts: «punti» is not in «appunti biologia»
        return sum(bool(re.search(rf"(?<![a-z0-9]){w}", low)) for w in among)

    def add_file(path: str, score: int) -> None:
        p = Path(path)
        key = str(p).lower()
        if key in seen or p.suffix.lower() not in usable or not p.is_file():
            return
        seen.add(key)
        out.append({"score": score, "name": p.name, "where": p.parent.name, "file": str(p)})

    for t, path, program, reloads in windows:
        notepad = mode == "transcribe" and program == "notepad.exe"  # written through its box (writers.py)
        name = path.name if reloads else t.name
        score = 70 if t.word or program in textdocs.EDITORS else 20  # a document; a browser or a chat: last
        if path:
            seen.add(str(path).lower())  # its file is this window
        elif t.word or notepad:
            seen.update(str(p).lower() for p in core.index.by_name(t.name)[:1])  # open in Word: through Word
        out.append({"score": score, "name": name, "window": (t, path, program, reloads)})
    last = core.conversation.latest_file() if hasattr(core, "conversation") else None
    if last:
        # the file of the conversation («ora fammi uno schema» right after making it); but if you went to a document
        # after it, «correggi gli errori del file» is that one: the last one you were on
        on = getattr(getattr(core, "foreground", None), "on", {})
        went = max((on.get(w[0].hwnd, 0.0) for w in windows if w[0].word or w[2] in textdocs.EDITORS), default=0.0)
        add_file(last, 100 if getattr(core.conversation, "file_at", 0.0) >= went else 65)
    if words:
        for r in core.index.search(" ".join(words))[:6]:
            if hits(Path(r["path"]).stem, words):
                add_file(r["path"], 80 if hits(Path(r["path"]).stem) else 60)  # by «appunti» alone: after the open ones
    from mingo.core.config import vault_dir
    own = str(vault_dir()).lower() + os.sep  # Mingo's own memory (Luoghi.md, Memoria.md…) is not your document
    for r in core.index.recent(sorted(usable), limit=8):
        if not r["path"].lower().startswith(own) and time.time() - Path(r["path"]).stat().st_mtime < 2 * 86400:
            add_file(r["path"], 50)
    asked = _from_word(core)
    if asked:
        t = office.Target(asked["hwnd"], asked["title"], True)
        out = [c for c in out if "window" not in c or (c["window"][0].hwnd != t.hwnd and c["name"] != t.name)]
        out.append({"score": 110, "name": t.name, "window": (t, None, "winword.exe", False)})
    # the file you named first («correggi la tesina» from Word on another document: the tesina), then by score and
    # by «appunti»; a tie keeps the order above, so the windows stay in the order you used them
    out.sort(key=lambda c: (hits(c["name"]), c["score"], hits(c["name"], words)), reverse=True)
    if out and out[0]["score"] <= 20 and not hits(out[0]["name"], words):
        return []  # only browsers and chats: the old answer («apri il documento») says it better
    return out[:4]


def _ask_candidates(core, mode: str, found: list[dict]) -> dict:
    def run(c, label: str, style: str = "ghost") -> dict:
        if "file" in c:
            return btn(label, "doc_run", {"mode": mode, "hwnd": 0, "title": c["name"], "word": False, "path": c["file"],
                                          "program": ""}, style=style)
        t, path, program, reloads = c["window"]
        return btn(label, "doc_run", {"mode": mode, "hwnd": t.hwnd, "title": t.title, "word": t.word,
                                      "path": str(path) if reloads else "", "program": program}, style=style)
    first = found[0]
    buttons = [run(first, "Sì, vai", "primary")] + [run(c, f"No, «{c['name']}»") for c in found[1:]]
    how = _how(core, mode)
    if "file" in first:
        where = f" ({first['where']})"
        how += " Lavoro direttamente sul file: con «Annulla» torni a com'era."
    else:
        where = ""
        t, path, program, reloads = first["window"]
        if reloads:
            how += (f" Lavoro direttamente sul file ({path.parent.name}\\{path.name}): "
                    f"{textdocs.EDITORS[program][0]} lo ricarica da solo.")
        elif not t.word:
            how += (" Qui non sono in Word: prendo tutto il testo, lo correggo e lo rimetto al suo posto "
                    "(senza formattazione speciale). Non scrivere nel frattempo.")
    return reply(f"Vuoi modificare «{first['name']}»{where}?\n\n{how}", {"type": "buttons", "buttons": buttons})


FROM_WORD_FOR = 30 * 60  # after «Chiedi a Mingo» in Word, for half an hour «correggilo» means that document


def act_doc_from_word(core, hwnd: int, title: str) -> dict:
    """«Chiedi a Mingo» in Word's tab: the chat opens on that document, the one the next «correggi» or «fammi uno
    schema» changes, unless you name another file."""
    state(core)["from_word"] = {"hwnd": int(hwnd), "title": title, "at": time.time()}
    args = {"hwnd": int(hwnd), "title": title, "word": True, "path": "", "program": "winword.exe"}
    return reply(f"Sono su «{office.Target(int(hwnd), title, True).name}»: dimmi cosa faccio.",
                 {"type": "buttons", "buttons": [btn("Correggilo", "doc_run", {"mode": "correct", **args}),
                                                 btn("Fammi lo schema", "doc_run", {"mode": "outline", **args})]})


def _from_word(core) -> dict | None:
    asked = state(core).get("from_word")
    if asked and time.time() - asked["at"] < FROM_WORD_FOR and winsys.window_info(asked["hwnd"]):
        return asked
    return None


def act_doc_run(core, mode: str, hwnd: int, title: str, word: bool = False, path: str = "", program: str = "") -> dict:
    target = office.Target(int(hwnd), title, bool(word))
    file = Path(path) if path else None
    if file and not file.is_file():
        return reply(f"Non trovo più il file «{file.name}».", kind="warn")
    if not file and not winsys.window_info(target.hwnd):
        return reply(f"«{target.name}» non è più aperto.", kind="warn")
    if mode == "live":
        return _live_fix_start(core, target, file)
    s = state(core)
    if s["busy"]:
        return reply("Sto già lavorando su un documento: aspetta che finisca.", kind="warn")
    s["busy"] = True
    threading.Thread(target=_doc_job, args=(core, mode, target, file), name="doc-work", daemon=True).start()
    what = "Correggo" if mode == "correct" else "Sistemo gli appunti di"
    shown = file.name if file else target.name
    return reply(f"{what} «{shown}»… Con un testo lungo ci vuole qualche minuto: ti avviso quando ho finito. "
                 "Puoi continuare a usare il PC, ma non modificare il documento nel frattempo.", kind="ok")


def _doc_progress(core, name: str):
    """Every few paragraphs, a line in the chat: a long document must not look stuck."""
    last = [0.0]

    def progress(done: int, total: int, words: int) -> None:
        if time.time() - last[0] > 20 or done == total:
            last[0] = time.time()
            core.events.push({"type": "doc_info", "text": f"Correggo «{name}»: paragrafo {done} di {total}, "
                                                          f"{words} parole sistemate finora…"})
    return progress


def _doc_job(core, mode: str, target: office.Target, file: Path | None = None) -> None:
    try:
        if file and _held_open(file):  # open in Word, which locks it: the work goes through Word, on that document
            target, file = office.Target(0, file.name, True, str(file)), None
        done = doc_file(core, mode, file) if file else _doc_word(core, mode, target) if target.word else None
        if done is None and target.path:
            done = reply(f"«{target.name}» è aperto in un programma che non mi lascia modificarlo: chiudilo e riprova.",
                         kind="warn")
        if done is None:  # not Word, or Word cannot be reached: through the clipboard
            done = _doc_other(core, mode, target)
    except EngineUnavailable as exc:
        done = core.llm_missing(str(exc))
    except office.DocumentGone:
        done = reply(f"«{target.name}» non è più aperto: non ho cambiato niente.", kind="warn")
    except Exception as exc:
        log.exception("document work failed")
        done = reply(f"Non sono riuscito a modificare «{target.name}»: {exc}. Il documento è in sola lettura?", kind="error")
    finally:
        state(core)["busy"] = False
    core.events.push({"type": "doc_done", "reply": done})
    core.notify("Documento sistemato" if done.get("kind") == "ok" else "Documento", done["text"].split("\n")[0][:200])


def _held_open(path: Path) -> bool:
    """Another program holds the file and it cannot be written now (Word with the document open)."""
    try:
        with open(path, "r+b"):  # opened to write, nothing written
            return False
    except PermissionError:
        return True
    except OSError:
        return False


def _doc_word(core, mode: str, target: office.Target) -> dict | None:
    try:
        if mode == "correct":
            return _correct_reply(office.in_word(
                target, lambda doc: office.correct_word(doc, lambda t: fix(core, t), _doc_progress(core, target.name))))
        return office.in_word(target, lambda doc: _outline_word(core, doc))
    except office.DocumentGone as exc:
        if str(exc) in ("no_word", "not_found"):
            return None
        raise


def doc_file(core, mode: str, path: Path) -> dict:
    """A Markdown or text file open in an editor that reloads it: changed on disk, with Annulla."""
    mtime = path.stat().st_mtime
    if mode == "correct":
        concepts: list[dict] = []
        late: list[str] = []
        new, changes = docfix.correct_file(path, _file_fixer(core, late), concepts=concepts)
        if not changes:
            return reply(f"«{path.name}» mi sembra già corretto.", kind="ok")
        words = sum(writing.changed_words(b, a) for b, a in changes)
        result = {"name": path.name, "paragraphs": len(changes), "words": words, "concepts": concepts, "skipped": 0,
                  "late": bool(late)}
    else:
        word_file = path.suffix.lower() == ".docx"  # a Word file closed: its text, and a Word file back
        if word_file:
            text = "\n".join(docfix.docx_paragraphs(path, lists=True))
        else:
            text = path.read_bytes().decode("utf-8-sig", errors="replace").replace("\r\n", "\n")
        if not review.worth_checking(text):
            return reply(f"In «{path.name}» non c'è abbastanza testo da sistemare.")
        data = review.outline(core.llm, text, correct=lambda t: fix(core, t))
        if not data["sezioni"]:
            return reply("Non sono riuscito a trasformare questi appunti: riprova, o dividili in pezzi più corti.", kind="warn")
        lines = review.outline_lines(data)
        if word_file:
            new = docfix.outline_docx(lines)  # real Word headings and bulleted lists
        else:
            out = review.outline_markdown(lines) if path.suffix.lower() in (".md", ".markdown") else review.outline_text(lines)
            new = out.encode("utf-8")
    if path.stat().st_mtime != mtime:
        return reply(f"Hai modificato «{path.name}» mentre lavoravo: non ho cambiato niente. Riprova quando hai finito.",
                     kind="warn")
    batch = core.log.begin("docfix", f"Ho {'corretto' if mode == 'correct' else 'messo in ordine gli appunti di'} «{path.name}»")
    batch.replace_file(path, new)
    action_id = batch.commit()
    undo = {"type": "buttons", "buttons": [btn("Annulla", "undo", {"id": action_id})]}
    if mode == "correct":
        done = _correct_reply(result, word=False)
        done["text"] = done["text"].replace("premi Ctrl+Z nel documento.", "premi «Annulla».")
    else:
        done = _outline_reply(path.name, data, None, in_word=False)
    done["blocks"].append(undo)
    return done


def _outline_word(core, doc: office.WordDoc) -> dict:
    text = doc.notes_text()
    if not review.worth_checking(text):
        return reply(f"In «{doc.name}» non c'è abbastanza testo da sistemare.")
    data = review.outline(core.llm, text, correct=lambda t: fix(core, t))
    if not data["sezioni"]:
        return reply("Non sono riuscito a trasformare questi appunti: riprova, o dividili in pezzi più corti.", kind="warn")
    if doc.notes_text() != text:
        return reply(f"Hai modificato «{doc.name}» mentre lavoravo: non ho cambiato niente. Riprova quando hai finito.",
                     kind="warn")
    backup = _save_original(doc.name, text)
    with doc.one_undo("Appunti di Mingo"):
        doc.replace_all(review.outline_lines(data))
    return _outline_reply(doc.name, data, backup, in_word=True)


def _doc_other(core, mode: str, target: office.Target) -> dict:
    program = office.OtherProgram(target)
    text = program.read()
    if not text or not review.worth_checking(text):
        return reply(f"Non riesco a leggere il testo di «{target.name}». Fai clic dentro il testo e riprova.", kind="warn")
    if len(text) > 60000:
        return reply("Il testo è troppo lungo per farlo tutto insieme: selezionane un pezzo e premi Ctrl+Alt+C.", kind="warn")
    if mode == "correct":
        new, words, concepts = office.correct_text(text, lambda t: fix(core, t))
        if not words:
            return reply(f"«{target.name}» mi sembra già corretto.", kind="ok")
        result = {"name": target.name, "paragraphs": 0, "words": words, "concepts": concepts, "skipped": 0}
    else:
        data = review.outline(core.llm, text, correct=lambda t: fix(core, t))
        if not data["sezioni"]:
            return reply("Non sono riuscito a trasformare questi appunti: riprova, o dividili in pezzi più corti.", kind="warn")
        new, backup = review.outline_text(review.outline_lines(data)), _save_original(target.name, text)
    if not program.write(text, new):
        return reply(f"Il testo di «{target.name}» è cambiato mentre lavoravo (o non riesco a tornarci): non l'ho toccato. "
                     "Riprova quando hai finito di scrivere.", kind="warn")
    if mode == "correct":
        return _correct_reply(result, word=False)
    return _outline_reply(target.name, data, backup, in_word=False)


def _save_original(name: str, text: str) -> Path:
    folder = data_dir() / "originali"
    folder.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r'[<>:"/\\|?*]', "", name).strip() or "documento"
    path = folder / f"{datetime.now():%Y-%m-%d %H.%M} {safe}.txt"
    path.write_text(text, encoding="utf-8")
    return path


def _concept_items(concepts: list[dict]) -> dict:
    return {"type": "list", "title": "Concetti corretti (controllali)", "items": [
        {"icon": "alert", "title": f"«{c['sbagliato']}» → «{c['giusto']}»", "subtitle": c["perche"]} for c in concepts[:12]]}


def _correct_reply(result: dict, word: bool = True) -> dict:
    words, concepts = result["words"], result["concepts"]
    if not words:
        return reply(f"«{result['name']}» mi sembra già corretto.", kind="ok")
    text = f"Ho corretto «{result['name']}»: {words} {'parola cambiata' if words == 1 else 'parole cambiate'}."
    if concepts:
        text += (f" {len(concepts)} {'concetto era sbagliato' if len(concepts) == 1 else 'concetti erano sbagliati'}"
                 + (": li ho evidenziati in giallo con un commento." if word else ": eccoli qui sotto."))
    if result["skipped"]:
        text += f" {result['skipped']} paragrafi li hai cambiati mentre lavoravo, quindi li ho lasciati stare."
    if result.get("late"):
        text += LATE
    undos = result.get("undos", 0)  # in Word: the sure corrections are one Ctrl+Z, then one per paragraph the AI fixed
    times = " (una volta)" if undos == 1 else f" ({undos} volte, una per paragrafo)" if undos > 1 else ""
    text += " Se qualcosa non ti piace, premi Ctrl+Z nel documento" + (f"{times}." if word else ".")
    return reply(text, *([_concept_items(concepts)] if concepts else []), kind="ok")


def _outline_reply(name: str, data: dict, backup: Path, in_word: bool) -> dict:
    points = sum(len(s["punti"]) for s in data["sezioni"])
    text = f"Ecco gli appunti di «{name}» in ordine: {len(data['sezioni'])} parti e {points} punti."
    fixes = data["correzioni"]
    if fixes:
        text += (f" Ho corretto {len(fixes)} {'concetto' if len(fixes) == 1 else 'concetti'} capiti male: "
                 + ("sono evidenziati in giallo con un commento, " if in_word else "sono segnati con ⚠, ")
                 + "e li trovi tutti in fondo in «Da ricontrollare».")
    if backup:
        text += " Per tornare a com'era premi Ctrl+Z" + (" (una volta sola)" if in_word else "") + ", o apri il testo originale."
    else:
        text += " Per tornare a com'era premi «Annulla»."
    blocks = ([_concept_items(fixes)] if fixes else []) + (
        [{"type": "buttons", "buttons": [btn("Apri il testo originale", "open_file", {"path": str(backup)})]}] if backup else [])
    return reply(text, *blocks, kind="ok")


# ---- correcting while you write --------------------------------------------------------

def _live_fix_start(core, target: office.Target, file: Path | None = None) -> dict:
    s = state(core)
    if s["live_fix"]:
        return reply(f"Sto già correggendo «{s['live_fix'].name}» mentre scrivi.")
    on_fix, on_end, on_ready = (lambda *a: _on_live_fix(core, *a)), (lambda *a: _on_live_fix_end(core, *a)), \
        (lambda c: _on_live_fix_ready(core, c))
    if file:
        s["live_fix"] = textdocs.FileLiveCorrector(file, lambda t: fix(core, t), on_fix, on_end, on_ready=on_ready)
    elif target.word:
        s["live_fix"] = office.LiveCorrector(target, lambda t: fix(core, t), on_fix, on_end, on_ready=on_ready)
    else:
        return reply("La correzione mentre scrivi funziona in Word, Obsidian, Typora e MarkText.",
                     kind="warn")
    s["live_fix"].start()
    core.events.push({"type": "doc_live", "active": True, "name": target.name})
    return reply(f"Mi collego a «{target.name}»… Scrivi pure: quando finisci una frase (con il punto) e ti fermi "
                 "un attimo, la sistemo; la frase che stai scrivendo non la tocco. Ctrl+Z annulla l'ultima correzione.",
                 {"type": "buttons", "buttons": [btn("Ferma la correzione live", "doc_live_stop", style="primary")]},
                 kind="ok")


def _on_live_fix_ready(core, corrector: office.LiveCorrector) -> None:
    where = "in Word" if isinstance(corrector, office.LiveCorrector) else "(seguo il file)"
    text = f"Collegato a «{corrector.name}» {where}: ti seguo mentre scrivi."
    core.events.push({"type": "doc_info", "text": text})
    core.notify("Correzione live accesa", text)


def _on_live_fix(core, before: str, after: str, concepts: list[dict]) -> None:
    core.events.push({"type": "doc_info", "text": f"Corretto: «{before.strip()}» → «{after.strip()}»"})
    for c in concepts:
        note = f"«{c['sbagliato']}» → «{c['giusto']}». {c['perche']}".strip()
        core.notify("Concetto corretto", note[:250])
        core.events.push({"type": "doc_info", "text": f"Concetto corretto: {note}"})


def _on_live_fix_end(core, corrector: office.LiveCorrector, reason: str) -> None:
    s = state(core)
    if s["live_fix"] is corrector:
        s["live_fix"] = None
    problem = {"closed": f"Hai chiuso «{corrector.name}».", "no_word": "Non riesco a collegarmi a Word.",
               "not_found": f"Non trovo più «{corrector.name}» in Word.", "error": "Qualcosa è andato storto."}.get(
        reason, unavailable_message(reason) if reason else "")
    fixed = corrector.fixed
    text = f"Correzione live finita su «{corrector.name}»: {fixed} {'frase corretta' if fixed == 1 else 'frasi corrette'}."
    if problem:
        text = f"{problem} {text}"
    core.events.push({"type": "doc_live", "active": False, "name": corrector.name})
    core.events.push({"type": "doc_info", "text": text})
    core.notify("Correzione live finita", text)


def do_doc_live_stop(core) -> dict:
    live_fix = state(core)["live_fix"]
    if not live_fix:
        return reply("La correzione live è già spenta.")
    live_fix.stop()
    return {"text": "", "blocks": [], "silent": True}


def act_doc_live_stop(core) -> dict:
    return do_doc_live_stop(core)


# ---- correcting a document file in place ---------------------------------------------------

def do_correct_file(core, query: str) -> dict:
    if not _name_words(query):  # «correggi gli errori del file»: no name, so the document you are working on
        return do_doc_work(core, "correct")
    results = files.without_printouts([r for r in core.index.search(query)
                                       if Path(r["path"]).suffix.lower() in docfix.SUPPORTED], query)
    if not results:
        return _or_open_document(core, "correct", f"Non trovo documenti per «{query}» ({docfix.KINDS}).")
    # «appunti sul desktop»: the file called just «appunti» is the one meant, no list to choose from
    base = re.sub(r"\s+(?:sul|sulla|nel|nella|nei|negli|in)\s+(?:desktop|scrivania|download|documenti|immagini)\b.*$",
                  "", query, flags=re.I)
    same = [r for r in results if normalize(Path(r["name"]).stem) == normalize(Path(base).stem)]
    if len(results) == 1 or (len(same) >= 1 and same[0] is results[0] and len(same) == 1):
        return act_correct_file(core, results[0]["path"])
    items = [{"icon": "file", "title": r["name"], "subtitle": f"{r['folder']} · {r['modified']}",
              "buttons": [btn("Correggi questo", "correct_file", {"path": r["path"]}, style="primary")]}
             for r in results[:5]]
    return reply("Quale documento correggo?", {"type": "list", "items": items})


def act_correct_file(core, path: str) -> dict:
    p = Path(path)
    if not p.is_file() or not files.is_allowed(p, core.roots()):
        raise PermissionError("Posso correggere solo documenti delle tue cartelle personali.")
    if p.stat().st_size > 10 * 1024 * 1024:
        raise PermissionError("Il documento è troppo grande per correggerlo qui (più di 10 MB).")
    core.llm.ensure_running()
    concepts: list[dict] = []
    late: list[str] = []
    try:
        new_bytes, changes = docfix.correct_file(p, _file_fixer(core, late), concepts=concepts)
    except docfix.NoText as exc:
        why = ("è protetto da una password" if str(exc) == "encrypted"
               else "è una scansione o una foto: dentro non c'è testo da leggere, solo immagini")
        return reply(f"Non riesco a correggere «{p.name}»: {why}.", kind="warn")
    if not changes:
        return reply(f"Ho riletto «{p.name}»: non ho trovato errori da correggere.", kind="ok")
    shown = changes[:8]
    block = {"type": "changes", "title": f"{len(changes)} {'paragrafo' if len(changes) == 1 else 'paragrafi'} da correggere",
             "items": [writing.diff_html(before, after) for before, after in shown]}
    more = f" (te ne mostro {len(shown)})" if len(changes) > len(shown) else ""
    more += f".{LATE[:-1]}" if late else ""  # «… (te ne mostro 8). Il file è lungo: … sicuri.»
    if p.suffix.lower() == ".pdf":  # a PDF is never changed: the corrected text goes into a new Word file
        out = docfix.corrected_copy_name(p)
        pid = core.make_plan("docfix", path=str(p), data=new_bytes, mtime=p.stat().st_mtime, out=str(out))
        return reply(
            f"Ecco le correzioni per «{p.name}»{more}. Un PDF non si può correggere dentro senza rovinarlo: il PDF "
            f"resta com'è e il testo corretto lo metto in un file Word nuovo, «{out.name}», nella stessa cartella. "
            "Le immagini, le tabelle e l'impaginazione del PDF non vengono copiate: solo il testo.",
            block, _concept_items(concepts) if concepts else None,
            {"type": "buttons", "buttons": [btn("Crea il file Word corretto", "apply_file_fix", {"plan": pid}, style="primary"),
                                            btn("Apri il PDF", "open_file", {"path": str(p)})]},
        )
    pid = core.make_plan("docfix", path=str(p), data=new_bytes, mtime=p.stat().st_mtime)
    return reply(
        f"Ecco le correzioni per «{p.name}»{more}. Se il file è aperto in un programma che non lo ricarica da solo "
        "(Word, Excel, PowerPoint, LibreOffice), chiudilo prima di applicarle: tengo una copia dell'originale, quindi "
        "puoi sempre annullare.",
        block, _concept_items(concepts) if concepts else None,
        {"type": "buttons", "buttons": [btn("Applica le correzioni al file", "apply_file_fix", {"plan": pid}, style="primary"),
                                        btn("Apri il file", "open_file", {"path": str(p)})]},
    )


def act_apply_file_fix(core, plan: str) -> dict:
    data = core.take_plan(plan, "docfix")
    p = Path(data["path"])
    if not p.exists() or abs(p.stat().st_mtime - data["mtime"]) > 1:
        return reply("Il file è cambiato da quando l'ho letto: chiedimi di nuovo di correggerlo.", kind="warn")
    if data.get("out"):  # a PDF: a new Word file next to it, the PDF untouched (nothing to undo: it is a new file)
        from mingo.core.actions import unique_path

        out = unique_path(Path(data["out"]))
        out.write_bytes(data["data"])
        return reply(f"Fatto: il testo corretto è in «{out.name}», nella cartella del PDF. Il PDF non l'ho toccato.",
                     {"type": "buttons", "buttons": [btn("Apri il file Word", "open_file", {"path": str(out)}, style="primary")]},
                     kind="ok")
    batch = core.log.begin("docfix", f"Ho corretto gli errori in «{p.name}»")
    try:
        batch.replace_file(p, data["data"])
    except PermissionError:
        return reply(f"Non riesco a scrivere «{p.name}»: probabilmente è aperto in un programma. Chiudilo e riprova.",
                     {"type": "buttons", "buttons": [btn("Riprova", "correct_file", {"path": str(p)})]}, kind="warn")
    action_id = batch.commit()
    return reply(f"Fatto: ho corretto «{p.name}» direttamente nel file.",
                 {"type": "buttons", "buttons": [btn("Apri il file", "open_file", {"path": str(p)}, style="primary"),
                                                 btn("Annulla", "undo", {"id": action_id})]}, kind="ok")


# The «come si fa» guides of this area (they were mingo/tools/howto.py's GUIDE): the core's engine tries them in
# howto.ORDER, do_howto answers. (id, what the question is about, the answer, extra: {"settings": page} or
# {"do": request for Mingo}).
HOWTO = [
    ("page_numbers", r"numer\w*\s+(?:di\s+|alle\s+|le\s+)?pagin\w*|numerare\s+le\s+pagine",
     "In Word: Inserisci › «Numero di pagina» e scegli dove (in basso al centro è il classico). Per non numerare la "
     "prima pagina: doppio clic sul piè di pagina › «Diversa per la prima pagina».", None),
    ("toc", r"sommario|indice\s+(?:automatico|in\s+word|del\s+documento)|indice\s+nella\s+tesi|indice\s+della\s+tesi",
     "In Word: dai ai titoli lo stile «Titolo 1» (e «Titolo 2» ai sottotitoli), poi Riferimenti › «Sommario». Quando "
     "cambi il testo: clic sul sommario › «Aggiorna sommario».", None),
    ("save_pdf", r"(?:salv\w*|trasform\w*|convert\w*|esport\w*|fare|fa)\s+.*\bpdf\b|\bin\s+pdf\b|\bpdf\s+da\s+word",
     "Da Word (o Excel, PowerPoint): File › «Salva con nome» › come tipo scegli «PDF». Da qualsiasi programma: Ctrl+P "
     "› stampante «Microsoft Print to PDF». Per mandarlo per email: nella nuova mail premi la graffetta (Allega) e "
     "scegli il PDF.", None),
    ("excel_sum", r"(?:somm\w*|totale|sommare).*(?:excel|colonna|celle|foglio)|excel.*(?:somm\w*|totale)",
     "In Excel: clicca sotto i numeri e premi Alt+= (somma automatica), poi Invio. Oppure scrivi =SOMMA(A1:A10).", None),
    ("excel_average", r"\bmedia\b.*\bexcel\b|\bexcel\b.*\bmedia\b|=\s*media",
     "Clicca nella cella sotto i numeri e scrivi =MEDIA(A1:A10) (con le tue celle), poi Invio. Oppure: Home › "
     "freccia accanto a Σ › «Media».", None),
    ("excel_percent", r"percentual\w*.*excel|excel.*percentual\w*",
     "In Excel: =A1/B1 dà la parte sul totale; poi Home › «%» per vederla in percentuale. Per aggiungere il 22%: =A1*1,22.", None),
    ("excel_freeze", r"blocc\w*\s+(?:la\s+)?(?:prima\s+)?riga|blocc\w*\s+(?:le\s+)?colonn\w*|blocca\s+riquadri|riga\s+fissa|"
                     r"intestazione\s+ferma|ferm\w*\s+(?:l\s+)?intestazione",
     "In Excel: Visualizza › «Blocca riquadri» › «Blocca riga superiore» (o «Blocca prima colonna»).", None),
    ("dictation", r"dettatura|dettare|scrivere\s+(?:con|a)\s+voce|parlare\s+e\s+(?:lui\s+)?scrive",
     "Premi Ctrl+Alt+D: detti e io scrivo nel programma aperto (o Win+H, la dettatura di Windows).", None),
]


# ---- where the live transcription writes (the tools of the study package) -----------------------------------

def places_to_write(core) -> list[dict]:
    """The documents the live transcription can write into, the most likely first: the one open in Word, the note
    open in Obsidian or Typora, the file just talked about, the documents changed in the last two days. A file open
    in Notepad is written through Notepad itself. A file open in another editor that does not reload it (VS Code,
    Notepad++) is left out: you would not see the lines, and saving would wipe them. The windows used since Mingo
    started come first, then the other open ones. Each: {"kind": "word", "name", "hwnd", "title"},
    {"kind": "notepad", "name", "hwnd", "title", "program"} or {"kind": "file", "name", "where", "path", "program"}."""
    windows, busy = [], set()
    if IS_WINDOWS:
        history = list(core.foreground.history)
        history += [h for h in winsys.open_windows() if h not in history]
        for t in office.targets(history):
            path, program = _editor_file(core, t)
            reloads = bool(path) and textdocs.EDITORS[program][1]
            if program == "notepad.exe":
                if textdocs.file_name_from_title(t.title, program):
                    windows.append((t, path, program, False))
                if path:
                    busy.add(str(path).lower())
            elif t.word or reloads:
                windows.append((t, path, program, reloads))
            elif path:
                busy.add(str(path).lower())
    out = []
    for c in _likely_documents(core, "transcribe", windows, _request_words(core)):
        if "file" in c:
            if c["file"].lower() not in busy:
                out.append({"kind": "file", "name": c["name"], "where": c["where"], "path": c["file"], "program": ""})
            continue
        t, path, program, reloads = c["window"]
        if reloads:
            out.append({"kind": "file", "name": path.name, "where": path.parent.name, "path": str(path),
                        "program": textdocs.EDITORS[program][0]})
        elif program == "notepad.exe":
            out.append({"kind": "notepad", "name": textdocs.file_name_from_title(t.title, program), "hwnd": t.hwnd,
                        "title": t.title, "program": textdocs.EDITORS[program][0]})
        else:
            out.append({"kind": "word", "name": t.name, "hwnd": t.hwnd, "title": t.title})
    return out[:4]


def writer_for(core, place: dict):
    """The writer for a place of places_to_write (see writers.py); ValueError if it cannot be written into."""
    if place.get("kind") == "word":
        return writers.WordWriter(office.Target(int(place["hwnd"]), str(place["title"]), True))
    if place.get("kind") == "notepad":
        if winsys.window_title(int(place["hwnd"])) is None:
            raise ValueError(f"Il Blocco note con «{place.get('name')}» è stato chiuso.")
        return writers.NotepadWriter(int(place["hwnd"]), str(place["name"]))
    path = Path(place.get("path") or "")
    if place.get("kind") != "file" or not path.is_file():
        raise ValueError(f"Non trovo più «{place.get('name') or path.name}».")
    writer = writers.for_file(path)
    if writer is None:
        raise ValueError(f"In «{path.name}» non so scrivere: va bene un documento Word, Markdown o di testo.")
    return writer


TOOLS.update({"places_to_write": places_to_write, "writer_for": writer_for})


# ---- PowerPoint (slides.py) ----------------------------------------------------------------------------------------

DECKS = ["pptx", "ppt", "ppsx", "pps", "odp"]
NO_POWERPOINT = "Non riesco a comandare PowerPoint: su questo PC non c'è, o ti sta chiedendo qualcosa in una sua finestra."


def _slides(do, *args):
    """A command to PowerPoint; None when it does not answer."""
    if not IS_WINDOWS:
        return None
    try:
        return do(*args)
    except Exception:  # pythoncom.com_error: no PowerPoint, or busy with a question of its own
        log.exception("PowerPoint did not do %s", do.__name__)
        return None


def do_slides(core, to: str | int) -> dict:
    if to == "end":
        if _slides(slides.end):
            return reply("Ho chiuso la presentazione.", kind="ok") | {"hush": True}
        return reply("Non c'è nessuna presentazione a tutto schermo.")
    now = _slides(slides.go, to)
    if not now:
        return reply("Non c'è nessuna presentazione aperta. Dimmi «fai partire la presentazione» e come si chiama.")
    return reply(f"Slide {now[0]} di {now[1]}.", kind="ok") | {"hush": True}  # nobody wants it read aloud over their own talk


def do_show_slides(core, name: str = "", run: bool = True) -> dict:
    found = []
    if name:
        for look in (core.index.search, core.index.similar):
            found = found or [r for r in look(name) if Path(r["path"]).suffix.lower().lstrip(".") in DECKS]
        if not found:
            return reply(f"Non trovo presentazioni che si chiamano «{name}».", kind="warn")
    opened = _slides(slides.show, Path(found[0]["path"]) if found else None, run)
    if opened is None:
        return reply(NO_POWERPOINT, kind="warn")
    if not opened:  # none named and none open
        recent = core.index.recent(DECKS)
        if not recent:
            return reply("Non trovo presentazioni sul tuo PC.", kind="warn")
        return reply("Quale presentazione?", {"type": "list", "items": [
            {"title": r["name"], "subtitle": f"{r['folder']} · {r['modified']}",
             "buttons": [btn("Avvia", "start_slides", {"path": r["path"]}, style="primary")]} for r in recent]})
    others = [{"title": r["name"], "subtitle": r["folder"], "buttons": [btn("Avvia", "start_slides", {"path": r["path"]})]} for r in found[1:5]]
    blocks = [{"type": "list", "title": "Ce ne sono altre con un nome simile", "items": others}] if others else []
    said = "Ecco" if run else "Ho aperto"
    return reply(f"{said} «{opened}». Per cambiare slide dimmi «avanti» o «indietro».", *blocks, kind="ok") | ({"hush": True} if run else {})


def act_start_slides(core, path: str) -> dict:
    p = Path(path)
    if p.suffix.lower().lstrip(".") not in DECKS or not p.exists():
        return reply("Questa presentazione non c'è più.", kind="warn")
    return reply(f"Ecco «{p.name}».", kind="ok") if _slides(slides.show, p, True) else reply(NO_POWERPOINT, kind="warn")
