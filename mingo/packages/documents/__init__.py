"""Documenti: correggere e riscrivere testi, il documento aperto, i file, la dettatura e «come si scrive». Leggi README.md."""
import logging
import re
import threading
import time
from datetime import datetime
from pathlib import Path

from mingo.audio.voice import voice_message
from mingo.core.answer import btn, reply
from mingo.core.config import IS_WINDOWS, data_dir
from mingo.core.intent import Intent
from mingo.desktop import winsys
from mingo.engines.engine import EngineUnavailable
from mingo.engines.llm import unavailable_message
from mingo.tools import docfix, files, writing

from . import office, review, textdocs

NAME = "documents"
TITLE = "Documenti"
EXAMPLES = ["correggi il file relazione.docx", "correggi il documento che ho aperto", "sistemami gli appunti",
            "come si scrive Chanel?", "scrivimi Chanel"]
SETTINGS = {}  # «Correzione anche con l'IA» is not a guard: it stays in Settings.ai_correction
JOBS = {}
TOOLS = {}
USES = []

log = logging.getLogger(__name__)


def state(core) -> dict:
    """In core.state: the correction while you write (live_fix) and a document being worked on (busy).
    The core reads both for the island and the home."""
    return core.state.setdefault(NAME, {"live_fix": None, "busy": False})


def fix(core, text: str):
    """Only the sure corrections, at once (measured on 10 000 sentences: no right sentence spoiled), unless
    you turned on the AI too in the settings."""
    if core.settings.ai_correction:
        return review.fix(core.llm, text)
    return review.sure_fix(text)


# ---- rules (their order is in router.RULES) ----------------------------------

OPEN_DOC = r"(?:il |la |questo |quel |questa |quella |sul |nel |l )?(?:file|documento|doc|testo|word|pagina|relazione|tesina)"
HERE = r"(?: (?:aperto|aperta|che ho aperto|che sto scrivendo|su cui (?:sto lavorando|lavoro)|attuale|di word|in word|qui|davanti))"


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
    if re.search(r"\bschematizz|\b(fai|fammi|crea|prepara) (lo |uno )?schema (del|dei|degli|della|di) (?:questo |quel |mio |miei )?"
                 r"(documento|file|appunti|testo|tesina|relazione)|"
                 r"\b(sistema|sistemami|ordina|riordina|metti in ordine|trasforma|riscrivi|sistemare)\b.*\bappunti\b|"
                 r"\bappunti (in ordine|da studiare|per studiare)\b", n):
        return Intent("doc_work", {"mode": "outline"})
    if re.fullmatch(rf"(?:mingo )?(?:correggi|correggimi|controlla gli errori (?:del|nel|di)|rileggi) {OPEN_DOC}{HERE}?(?: per favore)?", n) \
            or re.fullmatch(r"(?:mingo )?(?:correggi|correggimi|rileggi) (?:questo|quello che (?:ho|sto) scritt\w*|cio che ho scritto|"
                            r"il mio testo|tutto)(?: per favore)?", n):
        return Intent("doc_work", {"mode": "correct"})


def rule_type_here(raw, n, said, original):
    # «scrivimi Chanel», «come si scrive Chanel»: a word written where you were writing (not a mail to compose)
    m = re.fullmatch(r"(?:mingo,?\s+)?(?:scrivi(?:mi)?|digita(?:mi)?|metti(?:mi)?|inserisci)\s+(?:la parola\s+|il nome\s+)?"
                     r"[«\"']?(.{1,60}?)[»\"']?[.!?]*", raw, re.I)
    if m and len(m.group(1).split()) <= 4 and not re.match(
            r"(?:una?|un'|il|lo|la|le|i|gli|del|della|qualcosa|che|di|a|al|alla|in|nel|nella|su|per|questo|questa)\b",
            m.group(1), re.I) and not re.search(r"\b(mail|email|messaggio|lettera|testo|post|riassunto|appunt)", m.group(1), re.I):
        return Intent("type_here", {"text": m.group(1).strip()})


def rule_spell(raw, n, said, original):
    m = re.fullmatch(r"(?:mingo,?\s+)?come si scrive\s+[«\"']?(.{1,60}?)[»\"']?[?.!]*", raw, re.I)
    if m:
        return Intent("spell", {"text": m.group(1).strip()})


def rule_correct_file(raw, n, said, original):
    m = re.search(r"\b(?:correggi|controlla gli errori (?:del|nel)|sistema gli errori (?:del|nel))\s+(?:il\s+|nel\s+|dentro\s+(?:il\s+)?)?(?:file|documento|doc)\s+(.+)", raw, re.I) \
        or re.search(r"\bcorreggi\s+(?:il\s+|la\s+)?(.+?\.(?:docx|odt|pptx|txt|md|markdown))\b", raw, re.I)
    if m:
        return Intent("correct_file", {"query": m.group(1).strip(" .?!\"'«»")})


def rule_write(raw, n, said, original):
    # body first: on Python 3.14 a function's first string is kept apart, and heard would read the modes' words
    body = raw.split(":", 1)[1].strip() if ":" in raw else ""
    write_modes = [
        (r"\b(fraintend|ambigu|chiar)", "chiarisci"), (r"\b(formale|professional|cortese)", "formale"),
        (r"\b(semplific|piu semplice)", "semplifica"), (r"\b(riassum|riassunto)", "riassumi"),
        (r"\b(correggi|correzione|errori|sistema il testo|rileggi)", "correggi"),
    ]
    for pattern, mode in write_modes:
        if re.search(pattern, n):
            if not body and mode == "correggi" and re.search(rf"\b{OPEN_DOC}{HERE}", n):
                return Intent("doc_work", {"mode": "correct"})  # the document in front, not a pasted text
            return Intent("write", {"mode": mode, "text": body})


# ---- a word: «come si scrive», «scrivimi» -------------------------------------------------

def do_type_here(core, text: str) -> dict:
    """«Scrivimi Chanel»: the word goes where you were writing (Word, the browser, a chat), not into Mingo."""
    word = text.strip().strip(" .!?«»\"'")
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
    word = text.strip().strip(" .!?«»\"'")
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


def do_doc_work(core, mode: str = "correct") -> dict:
    return act_doc_pick(core, mode)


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
    how = DOC_MODES[mode]
    t, path, program, reloads = first
    if reloads:
        how += (f" Lavoro direttamente sul file ({path.parent.name}\\{path.name}): "
                f"{textdocs.EDITORS[program][0]} lo ricarica da solo.")
    elif not t.word:
        how += (" Qui non sono in Word: prendo tutto il testo, lo correggo e lo rimetto al suo posto "
                "(senza formattazione speciale). Non scrivere nel frattempo.")
    return reply(f"Vuoi modificare «{name(first)}»?\n\n{how}", {"type": "buttons", "buttons": buttons})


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
        done = doc_file(core, mode, file) if file else _doc_word(core, mode, target) if target.word else None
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
        new, changes = docfix.correct_file(path, lambda t: fix(core, t), concepts=concepts)
        if not changes:
            return reply(f"«{path.name}» mi sembra già corretto.", kind="ok")
        words = sum(writing.changed_words(b, a) for b, a in changes)
        result = {"name": path.name, "paragraphs": len(changes), "words": words, "concepts": concepts, "skipped": 0}
    else:
        text = path.read_bytes().decode("utf-8-sig", errors="replace").replace("\r\n", "\n")
        if not review.worth_checking(text):
            return reply(f"In «{path.name}» non c'è abbastanza testo da sistemare.")
        data = review.outline(core.llm, text, correct=lambda t: fix(core, t))
        if not data["sezioni"]:
            return reply("Non sono riuscito a trasformare questi appunti: riprova, o dividili in pezzi più corti.", kind="warn")
        lines = review.outline_lines(data)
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
    text = doc.full_text()
    if not review.worth_checking(text):
        return reply(f"In «{doc.name}» non c'è abbastanza testo da sistemare.")
    data = review.outline(core.llm, text, correct=lambda t: fix(core, t))
    if not data["sezioni"]:
        return reply("Non sono riuscito a trasformare questi appunti: riprova, o dividili in pezzi più corti.", kind="warn")
    if doc.full_text() != text:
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
    text += " Se qualcosa non ti piace, premi Ctrl+Z nel documento" + (" (un paragrafo alla volta)." if word else ".")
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
    results = [r for r in core.index.search(query) if Path(r["path"]).suffix.lower() in docfix.SUPPORTED]
    if not results:
        return reply(f"Non trovo documenti per «{query}» (Word, LibreOffice, PowerPoint, Markdown o testo). "
                     "Prova con un'altra parola del nome.", kind="warn")
    if len(results) == 1:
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
    new_bytes, changes = docfix.correct_file(p, lambda t: fix(core, t), concepts=concepts)
    if not changes:
        return reply(f"Ho riletto «{p.name}»: non ho trovato errori da correggere.", kind="ok")
    pid = core.make_plan("docfix", path=str(p), data=new_bytes, mtime=p.stat().st_mtime)
    shown = changes[:8]
    block = {"type": "changes", "title": f"{len(changes)} paragrafi da correggere",
             "items": [writing.diff_html(before, after) for before, after in shown]}
    more = f" (te ne mostro {len(shown)})" if len(changes) > len(shown) else ""
    return reply(
        f"Ecco le correzioni per «{p.name}»{more}. Se il file è aperto in un programma che non lo ricarica da solo "
        "(Word, LibreOffice, PowerPoint), chiudilo prima di applicarle: tengo una copia dell'originale, quindi "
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
