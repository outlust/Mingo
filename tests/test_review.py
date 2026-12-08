import json
import threading
import time

import pytest

from mingo.packages.documents import office, review
from mingo.understanding.router import route


# ---- a tiny Word: the text of the document and what Mingo did to it ------------------------------

# positions are counted like Word does (UTF-16: an emoji is 2)
class FakeRange:
    def __init__(self, doc, start, end):
        self.doc, self.Start, self.End = doc, start, end

    @property
    def Text(self):
        return self.doc.text[self.doc.py(self.Start):self.doc.py(self.End)]

    @Text.setter
    def Text(self, value):
        self.doc.edit(self.Start, self.End, value)

    def __setattr__(self, key, value):
        if key == "HighlightColorIndex":
            self.doc.highlights.append((self.Text, value))
        elif key == "Style":
            self.doc.styles.append((self.Text, value))
        else:
            super().__setattr__(key, value)

    @property
    def LanguageID(self):
        return self.doc.language

    @property
    def SpellingErrors(self):
        """Word's red underlines: the words of doc.typos found in this range, with Word's first suggestion."""
        import re as _re

        errors, text = [], self.Text
        for m in _re.finditer(r"\w+", text):
            if m.group(0) in self.doc.typos:
                start = self.Start + office.wlen(text[:m.start()])
                suggestion = self.doc.typos[m.group(0)]
                suggestions = type("S", (), {"Count": 1 if suggestion else 0,
                                             "Item": lambda self, i, n=suggestion: type("N", (), {"Name": n})()})()
                errors.append(type("E", (), {"Text": m.group(0), "Start": start,
                                             "GetSpellingSuggestions": lambda self, s=suggestions: s})())
        return errors

    @property
    def Paragraphs(self):
        doc, pos = self.doc, self.Start

        class Items:
            def Item(self, i):
                return FakeParagraph(doc, pos)
        return Items()


class FakeParagraph:
    def __init__(self, doc, pos):
        pos = doc.py(pos)
        start = doc.text.rfind("\r", 0, pos) + 1
        end = doc.text.find("\r", pos)
        end = len(doc.text) if end < 0 else end + 1
        self.doc, self.Range = doc, FakeRange(doc, office.wlen(doc.text[:start]), office.wlen(doc.text[:end]))

    def Previous(self):
        return FakeParagraph(self.doc, self.Range.Start - 1) if self.Range.Start else None


class FakeDoc:
    Name = FullName = "Appunti.docx"

    def __init__(self, text, typos=None, language=1040):
        self.text = text + "\r"
        self.typos, self.language = typos or {}, language
        self.highlights, self.styles, self.comments, self.changes = [], [], [], 0
        doc = self

        class Comments:
            def Add(self, r, note):
                doc.comments.append((r.Text, note))
        self.Comments = Comments()

    def py(self, units):
        return office.from_wlen(self.text, units)

    def edit(self, start, end, value):
        self.text = self.text[:self.py(start)] + value + self.text[self.py(end):]
        self.changes += 1

    def Range(self, start, end):
        return FakeRange(self, start, end)

    @property
    def Content(self):
        return FakeRange(self, 0, office.wlen(self.text))

    @property
    def Paragraphs(self):
        starts = [0] + [i + 1 for i, c in enumerate(self.text[:-1]) if c == "\r"]
        return [FakeParagraph(self, office.wlen(self.text[:s])) for s in starts]


class FakeApp:
    def __init__(self, doc):
        self.ActiveDocument, self.undo_steps, self.open_steps = doc, 0, 0
        self.Selection = FakeRange(doc, 0, 0)
        app = self

        class Undo:
            def StartCustomRecord(self, label):
                app.open_steps += 1

            def EndCustomRecord(self):
                app.open_steps -= 1
                app.undo_steps += 1
        self.UndoRecord = Undo()


def word(text, **kw):
    doc = FakeDoc(text, **kw)
    return office.WordDoc(FakeApp(doc), doc), doc


FIXES = {
    "La terra è quadrata e gira intorno al sole.": ("La terra è rotonda e gira intorno al sole.",
                                                    [{"sbagliato": "quadrata", "giusto": "rotonda",
                                                      "perche": "la Terra è (quasi) una sfera"}]),
    "Oggi abbiamo parlato dei pianeti del sistema solare": ("Oggi abbiamo parlato dei pianeti del sistema solare.", []),
    "Il sole e una stella molto grande.": ("Il Sole è una stella molto grande.", []),
}


def fake_fix(text, before=""):
    return FIXES.get(text.strip())


class FakeLLM:
    def __init__(self, answer, fixes=None):
        self.answer, self.fixes = answer, fixes  # fixes: what the fact check says, line by line

    def chat(self, system, user, max_tokens=800, temperature=0.2, schema=None):
        if system == review.GRAMMAR_SYSTEM:  # spelling and grammar: what the answer says, or nothing to change
            answer = self.answer if isinstance(self.answer, dict) else {}
            return answer.get("grammatica", user)
        if schema is review.VERIFY_SCHEMA:  # asked again: always picks the corrected sentence
            self.asked = getattr(self, "asked", 0) + 1
            return json.dumps({"vera": "B" if self.asked % 2 else "A"})
        if self.fixes is not None and schema is review.FIX_SCHEMA:
            line = user.rsplit("Testo da correggere: ", 1)[-1]
            return json.dumps(self.fixes.get(line, {"concetti": [], "testo": line}))
        return json.dumps(self.answer(user) if callable(self.answer) else self.answer)


# ---- the pieces ----------------------------------------------------------------------------------

def test_only_the_changed_words_are_replaced():
    before, after = "Il sole e una stella  molto grande.", "Il Sole è una stella  molto grande!"
    out = before
    for a, b, new in review.edits(before, after):
        out = out[:a] + new + out[b:]
    assert out == after
    assert len(review.edits(before, after)) == 3  # "sole", "e", "." — the rest stays as it was (bold, colours...)


def test_finished_sentences_are_those_before_the_cursor():
    text = "Oggi parliamo di fisica, es. la forza. Il prof. ha detto che 1. la massa conta. Poi abbiamo vist"
    done = [text[a:b] for a, b in review.finished_sentences(text, len(text))]
    assert done == ["Oggi parliamo di fisica, es. la forza.", "Il prof. ha detto che 1. la massa conta."]
    other = "Primo punto. Secondo senza punto"
    assert [other[a:b] for a, b in review.finished_sentences(other, None)] == \
        ["Primo punto.", "Secondo senza punto"]
    assert review.finished_sentences("Sto ancora scrivendo questa frase.", 10) == []


def test_fix_keeps_corrections_and_drops_rewrites():
    llm = FakeLLM({"testo": "La Terra è rotonda.", "concetti": [{"sbagliato": "quadrata", "giusto": "rotonda", "perche": "è una sfera"}]})
    after, concepts = review.fix(llm, "La terra è quadrata.")
    assert after == "La terra è rotonda." and concepts[0]["giusto"] == "rotonda"
    chatty = FakeLLM({"testo": "Ecco a te il testo che mi hai chiesto di correggere con tutte le spiegazioni del caso e molto altro ancora.", "concetti": []})
    assert review.fix(chatty, "La terra è rotonda.") is None
    assert review.fix(FakeLLM({"testo": "ok", "concetti": []}), "ciao") is None  # too short to check


def test_a_correction_that_fails_the_second_look_is_dropped():
    class Unsure(FakeLLM):
        def chat(self, system, user, max_tokens=800, temperature=0.2, schema=None):
            if schema is review.VERIFY_SCHEMA:
                return json.dumps({"vera": "B"})  # always the second sentence: it is not sure at all
            return super().chat(system, user, max_tokens, temperature, schema)
    llm = Unsure({"concetti": [{"sbagliato": "Luigi XVI", "giusto": "Luigi XIV", "perche": "?"}],
                  "testo": "Luigi XIV convocò gli Stati generali nel 1789."})
    assert review.fix(llm, "Luigi XVI convocò gli Stati generali nel 1789.") is None


def test_wrong_concepts_are_found_in_the_corrected_text():
    spans = review.concept_spans("La terra è quadrata.", "La terra è rotonda.",
                                 [{"sbagliato": "quadrata", "giusto": "rotonda", "perche": "è una sfera"}])
    (a, b, note), = spans
    assert "La terra è rotonda."[a:b] == "rotonda"
    assert note == "Mingo: avevi scritto «quadrata», ma è «rotonda». È una sfera."


# ---- correcting a Word document ----------------------------------------------------------------------

def test_a_word_document_is_corrected_paragraph_by_paragraph():
    doc, raw = word("Oggi abbiamo parlato dei pianeti del sistema solare\r"
                    "La terra è quadrata e gira intorno al sole.\rIl sole e una stella molto grande.")
    result = office.correct_word(doc, fake_fix)
    assert raw.text == ("Oggi abbiamo parlato dei pianeti del sistema solare.\r"
                        "La terra è rotonda e gira intorno al sole.\rIl Sole è una stella molto grande.\r")
    assert ("rotonda", office.WD_YELLOW) in raw.highlights
    assert raw.comments == [("rotonda", "Mingo: avevi scritto «quadrata», ma è «rotonda». La Terra è (quasi) una sfera.")]
    assert doc.app.undo_steps == 3 and doc.app.open_steps == 0  # you see it working: one Ctrl+Z per paragraph
    assert result["paragraphs"] == 3 and len(result["concepts"]) == 1 and result["skipped"] == 0


def test_a_paragraph_changed_while_the_ai_works_is_left_alone():
    doc, raw = word("La terra è quadrata e gira intorno al sole.\rIl sole e una stella molto grande.")

    def fix_and_type(text, before=""):
        if "quadrata" in text:  # meanwhile the user changes the second paragraph
            raw.text = raw.text.replace("molto grande", "grandissima")
        return fake_fix(text)
    result = office.correct_word(doc, fix_and_type)
    assert raw.text == "La terra è rotonda e gira intorno al sole.\rIl sole e una stella grandissima.\r"
    assert result["skipped"] == 1


def test_classic_mistakes_appear_at_once_before_the_ai():
    doc, raw = word("Il professore a spiegato la lezione.\rPerchè non cè tempo per tutto?", typos={})
    seen = []
    office.correct_word(doc, lambda t: seen.append((t, raw.text)) or None)
    assert raw.text == "Il professore ha spiegato la lezione.\rPerché non c'è tempo per tutto?\r"
    assert seen[0][1] == raw.text  # already fixed when the AI starts reading
    assert doc.app.undo_steps == 1


def test_emoji_count_as_two_for_word():
    doc, raw = word("Ciao 😀 il sole e una stella molto grande.")
    office.correct_word(doc, lambda t, b="": ("Ciao 😀 il Sole è una stella molto grande.", []))
    assert raw.text == "Ciao 😀 il Sole è una stella molto grande.\r"


def test_other_programs_get_the_whole_text_back():
    text = "Oggi abbiamo parlato dei pianeti del sistema solare\n\nLa terra è quadrata e gira intorno al sole."
    new, words, concepts = office.correct_text(text, fake_fix)
    assert new == "Oggi abbiamo parlato dei pianeti del sistema solare.\n\nLa terra è rotonda e gira intorno al sole."
    assert words == 2 and concepts[0]["sbagliato"] == "quadrata"


# ---- notes taken in a hurry -> study notes -----------------------------------------------------------

PIATTA = {"concetti": [{"sbagliato": "la terra è piatta", "giusto": "La Terra è rotonda", "perche": "lo si vede dalle eclissi"}],
          "testo": "La Terra è rotonda e gira intorno al Sole."}
OUTLINE = {
    "sezioni": [
        {"titolo": "Il sistema solare", "punti": [
            {"testo": "Il Sole è una stella al centro del sistema solare.", "dettagli": ["È fatto di idrogeno ed elio."]},
            {"testo": "La Terra è rotonda e gira intorno al Sole.", "dettagli": []}]},
    ],
}


NOTES = "sole: stella al centro del sistema solare\nfatto di idrogeno, elio\nla terra è piatta gira intorno sole"


def test_notes_become_study_notes_from_your_own_lines():
    seen = []
    llm = FakeLLM(lambda user: seen.append(user) or {"sezioni": [{"titolo": "Il sistema solare", "righe": [1, 3, 2]}]},
                  fixes={"la terra è piatta gira intorno sole": PIATTA})
    data = review.outline(llm, NOTES, correct=lambda line: review.fix(llm, line))  # with the AI correction on
    assert seen == ["1. sole: stella al centro del sistema solare\n2. fatto di idrogeno, elio\n"
                    "3. La Terra è rotonda gira intorno sole"]  # grouped after the facts were checked
    lines = review.outline_lines(data)
    assert lines[:3] == [("h", "Il sistema solare", None), ("p", "Sole", None), ("d", "Stella al centro del sistema solare", None)]
    assert lines[3] == ("p", "Fatto di idrogeno, elio", None)  # in the notes' order
    assert lines[4][1] == "La Terra è rotonda gira intorno sole" and lines[4][2].startswith("Mingo: avevi scritto «la terra è piatta»")
    assert lines[-2] == ("h", review.CHECK_TITLE, None)
    text = review.outline_text(lines)
    assert text.startswith("IL SISTEMA SOLARE\n• Sole\n    – Stella al centro del sistema solare\n")
    assert "• La Terra è rotonda gira intorno sole  ⚠ (avevi scritto «la terra è piatta»" in text


def test_no_line_is_ever_lost():
    notes = "\n".join(f"riga {i} con qualche parola" for i in range(1, 46))
    calls = []

    def answer(user):
        calls.append(user)
        return {"sezioni": [{"titolo": "Qualche parola", "righe": [1, 2, 2, 99]}]}  # forgets lines, repeats one, invents one
    data = review.outline(FakeLLM(answer, fixes={}), notes)
    assert len(calls) == 2  # 40 lines per request
    texts = [p["testo"] for s in data["sezioni"] for p in s["punti"]]
    assert sorted(texts) == sorted(f"Riga {i} con qualche parola" for i in range(1, 46))
    assert [s["titolo"] for s in data["sezioni"]] == ["Qualche parola"]  # joined, a forgotten line in its place


def test_a_cut_answer_keeps_the_notes():
    class Cut(FakeLLM):
        def chat(self, system, user, max_tokens=800, temperature=0.2, schema=None):
            return '{"concetti": [], "testo": "La' if schema is review.FIX_SCHEMA else '{"sezioni": [{"titolo": "Sto'
    data = review.outline(Cut(None), "prima riga di appunti\nseconda riga di appunti")
    assert data["sezioni"] == [{"titolo": "Appunti", "punti": [{"testo": "Prima riga di appunti", "dettagli": []},
                                                                {"testo": "Seconda riga di appunti", "dettagli": []}]}]


@pytest.mark.parametrize("wrong,right,spelling", [
    ("monarchia costituz 1791", "monarchia costituzionale 1791", True), ("giuramento pallacorda", "giuramento di pallacorda", True),
    ("l'ozono e formato", "L'ozono è formato", True), ("quadrata", "rotonda", False), ("nel 1879", "nel 1789", False),
    ("la legge ordinaria prevale sulla Costituzione", "la Costituzione prevale sulla legge ordinaria", False),
])
def test_writing_fixes_are_not_wrong_concepts(wrong, right, spelling):
    assert review.only_spelling(wrong, right) is spelling


def test_the_points_of_a_word_list_stay_under_their_line():  # seen on the real PC: «fasi:» then Word's bullets
    class ListDoc(FakeDoc):  # Word's bullets are not in the text: ListFormat says which lines are a list
        ListParagraphs = type("L", (), {"Count": 2})()
        bullets = {"fase luminosa nei tilacoidi", "fase oscura nello stroma"}

        @property
        def Paragraphs(self):
            out = super().Paragraphs
            for p in out:
                p.Range.ListFormat = type("F", (), {"ListType": 2 if p.Range.Text.strip() in self.bullets else 0})()
            return out
    raw = ListDoc("fasi:\rfase luminosa nei tilacoidi\rfase oscura nello stroma\rclorofilla verde")
    text = office.WordDoc(FakeApp(raw), raw).notes_text()
    assert text == "fasi:\n- fase luminosa nei tilacoidi\n- fase oscura nello stroma\nclorofilla verde"
    assert word("nessun elenco")[0].notes_text() == "nessun elenco"  # no list: the whole text in one read
    assert review._units(text.split("\n"))[0] == ("fasi:", ["fase luminosa nei tilacoidi", "fase oscura nello stroma"], False)


def test_word_document_becomes_the_study_notes():
    doc, raw = word("appunti scritti male")
    with doc.one_undo():
        doc.replace_all(review.outline_lines(OUTLINE | {"correzioni": [PIATTA["concetti"][0]]}))
    assert raw.text.startswith("Il sistema solare\rIl Sole è una stella")
    assert ("Il sistema solare", office.STYLES["h"]) in raw.styles
    assert ("È fatto di idrogeno ed elio.", office.STYLES["d"]) in raw.styles
    assert ("La Terra è rotonda e gira intorno al Sole.", office.WD_YELLOW) in raw.highlights
    assert doc.app.undo_steps == 1


# ---- live correction -----------------------------------------------------------------------------

def test_live_correction_fixes_the_finished_sentence_not_the_one_you_write(monkeypatch):
    monkeypatch.setattr(office.LiveCorrector, "TICK", 0.01)
    monkeypatch.setattr(office.LiveCorrector, "IDLE", 0.03)
    doc, raw = word("Il sole e una stella molto grande.\rLa terra è quadrata e gira intorno al sole. Poi la lun")
    end = lambda: office.wlen(raw.text) - 1
    doc.app.Selection = FakeRange(raw, end(), end())  # writing at the end
    fixed, ended = [], threading.Event()
    corrector = office.LiveCorrector(office.Target(1, "Appunti.docx - Word", True), fake_fix,
                                     lambda b, a, c: fixed.append(a), lambda c, reason: ended.set(),
                                     open_doc=lambda job: job(doc))
    corrector.start()
    deadline = time.time() + 3
    while len(fixed) < 2 and time.time() < deadline:
        time.sleep(0.01)
        doc.app.Selection = FakeRange(raw, end(), end())  # the cursor follows the text
    corrector.stop()
    assert ended.wait(2)
    assert raw.text == "Il Sole è una stella molto grande.\rLa terra è rotonda e gira intorno al sole. Poi la lun\r"
    assert corrector.fixed == 2 and ("rotonda", office.WD_YELLOW) in raw.highlights
    assert doc.app.undo_steps == 2  # each correction is its own Ctrl+Z


def test_live_correction_waits_in_another_document():
    doc, raw = word("La terra è quadrata e gira intorno al sole. Poi")
    doc.app.ActiveDocument = type("Other", (), {"FullName": "Altro.docx"})()
    assert doc.where_you_write() is None


# ---- which document, and how you ask -----------------------------------------------------------------

def test_the_document_is_the_last_window_you_used():
    windows = {1: ("CabinetWClass", "Download"), 2: ("OpusApp", "Tesina.docx - Word"), 3: ("OpusApp", "Altro.docx - Word"),
               4: ("Notepad", "*lista.txt - Blocco note")}
    found = office.targets([1, 2, 5, 3, 4], info=windows.get)
    assert [t.hwnd for t in found] == [2, 3, 4]
    assert found[0].word and found[0].name == "Tesina.docx" and found[2].name == "lista.txt"
    assert office.Target(9, "Relazione.doc [Modalità compatibilità] - Word", True).name == "Relazione.doc"


@pytest.mark.parametrize("text,mode", [
    ("correggi il file aperto", "correct"), ("Correggi il documento che ho aperto, per favore", "correct"),
    ("correggi questo", "correct"), ("correggi quello che ho scritto", "correct"),
    ("schematizza", "outline"), ("sistemami gli appunti", "outline"), ("metti in ordine gli appunti", "outline"),
    ("attiva la correzione live", "live"), ("correggimi mentre scrivo", "live"),
])
def test_asking_for_the_open_document(text, mode):
    assert route(text).name == "doc_work" and route(text).args == {"mode": mode}


@pytest.mark.parametrize("text,query", [
    ("trasforma il file appunti sul desktop", "appunti sul desktop"),
    ("sistemami il file lezione3.md in appunti ordinati", "lezione3.md"),
    ("trasforma il file storia negli appunti da studiare", "storia"),
    ("trasforma il file appunti in uno schema", "appunti"),
    ("fai uno schema del file appunti sul desktop", "appunti sul desktop"),
])
def test_a_named_file_is_the_one_worked_on(text, query):
    """«trasforma il file appunti sul desktop»: that file, not the window used last."""
    assert route(text).name == "doc_work" and route(text).args == {"mode": "outline", "query": query}


@pytest.mark.parametrize("text,query", [
    ("correggi il contenuto di appunti sul desktop", "appunti sul desktop"),
    ("correggi gli errori nel file appunti", "appunti"),
    ("correggi il testo di appunti.txt", "appunti.txt"),
    ("correggi tutto il contenuto del file relazione", "relazione"),
])
def test_correcting_a_file_by_name(text, query):
    """«correggi il contenuto di appunti sul desktop»: the file, not the box to paste a text in."""
    assert route(text).name == "correct_file" and route(text).args == {"query": query}


@pytest.mark.parametrize("text", ["correggi gli errori in questo testo", "correggi il testo della mail che ho scritto",
                                  "correggi gli errori in questa frase", "correggi il testo: ciao a tuti"])
def test_a_text_to_correct_is_not_a_file(text):
    assert route(text).name == "write"


def test_other_correction_requests_still_work():
    assert route("ferma la correzione").name == "doc_live_stop"
    assert route("correggi il file relazione").name == "correct_file"
    assert route("correggi: ciao come stai").name == "write"
    assert route("correggi un testo").name == "write"
    assert route("metti in ordine download").name == "organize"


# ---- in the chat: Mingo asks before touching the document ------------------------------------------

def test_mingo_asks_which_document_before_changing_it(monkeypatch):
    from mingo.core.assistant import Assistant
    from mingo.packages import documents

    a = Assistant()
    monkeypatch.setattr(documents, "IS_WINDOWS", True)
    monkeypatch.setattr(a.llm, "status", lambda: {"state": "ready"})
    windows = {7: ("OpusApp", "Tesina.docx - Word"), 8: ("Notepad", "lista.txt - Blocco note")}
    monkeypatch.setattr(office.winsys, "window_info", windows.get)
    monkeypatch.setattr(office.winsys, "window_program", {7: "winword.exe", 8: "notepad.exe"}.get)
    a.foreground.history = [7, 8]
    asked = a.handle("correggi il file aperto")
    assert asked["text"].startswith("Vuoi modificare «Tesina.docx»?")
    yes, other = asked["blocks"][0]["buttons"]
    assert yes["label"] == "Sì, vai" and yes["args"] == {"mode": "correct", "hwnd": 7, "title": "Tesina.docx - Word",
                                                         "word": True, "path": "", "program": "winword.exe"}
    assert other["label"] == "No, «lista.txt»"
    live = a.act("doc_pick", {"mode": "live"})
    assert [b["args"]["hwnd"] for b in live["blocks"][0]["buttons"]] == [7]  # live only in Word
    a.foreground.history = [8]
    assert "funziona in Word e nei programmi" in a.act("doc_pick", {"mode": "live"})["text"]


def test_a_note_open_in_obsidian_is_corrected_in_the_file(monkeypatch):
    from mingo.core.assistant import Assistant
    from mingo.packages import documents
    from mingo.core.config import user_folders

    vault = user_folders()["Documenti"] / "Appunti"
    (vault / ".obsidian").mkdir(parents=True)
    note = vault / "Lezione 3.md"
    note.write_text("# Storia\n- Il professore a spiegato la rivoluzione.\n", encoding="utf-8")
    a = Assistant()
    a.index.build()
    monkeypatch.setattr(documents, "IS_WINDOWS", True)
    monkeypatch.setattr(a.llm, "status", lambda: {"state": "ready"})
    monkeypatch.setattr(office.winsys, "window_info", {5: ("Chrome_WidgetWin_1", "Lezione 3 - Appunti - Obsidian v1.6.7")}.get)
    monkeypatch.setattr(office.winsys, "window_program", lambda h: "obsidian.exe")
    a.foreground.history = [5]
    asked = a.act("doc_pick", {"mode": "live"})
    assert asked["text"].startswith("Vuoi modificare «Lezione 3.md»?") and "Obsidian lo ricarica da solo" in asked["text"]
    yes = asked["blocks"][0]["buttons"][0]["args"]
    assert yes["path"] == str(note)
    monkeypatch.setattr(documents, "fix", lambda core, t: ("Il professore ha spiegato la rivoluzione.", []) if " a spiegato" in t else None)
    done = documents.doc_file(a, "correct", note)
    assert note.read_text(encoding="utf-8") == "# Storia\n- Il professore ha spiegato la rivoluzione.\n"
    undo = next(b for blk in done["blocks"] for b in blk.get("buttons", []) if b["action"] == "undo")
    a.act("undo", undo["args"])
    assert "a spiegato" in note.read_text(encoding="utf-8")


def test_a_spelling_fix_is_not_a_wrong_concept():
    llm = FakeLLM({"concetti": [{"sbagliato": "l'ozono e formato da tre atomi", "giusto": "L'ozono è formato da tre atomi",
                                 "perche": "accento"}], "testo": "L'ozono è formato da tre atomi di ossigeno.",
                   "grammatica": "L'ozono è formato da tre atomi di ossigeno."})
    after, concepts = review.fix(llm, "l'ozono e formato da tre atomi di ossigeno")
    assert after == "L'ozono è formato da tre atomi di ossigeno." and concepts == []
    assert list(review.FIX_SCHEMA["properties"]) == ["concetti"]  # only the list: the text is not written again


def test_a_cut_correction_changes_nothing():
    class Cut(FakeLLM):
        def chat(self, *a, **k):
            return '{"concetti": [], "testo": "La Terra'
    assert review.fix(Cut(None), "La terra è quadrata e gira intorno al sole.") is None


def test_a_title_that_speaks_of_something_else_is_replaced():
    assert review._title("Dichiarazione dei diritti dell'homo sapiens", ["dichiaraz diritti uomo e cittadino 1789 - libertà"]) \
        == "Dichiaraz diritti uomo e cittadino 1789"
    assert review._title("Rivoluzione francese 1789", ["rivoluz francese 1789: cause"]) == "Rivoluzione francese 1789"


def test_words_words_own_dictionary_fixes_typos_before_the_ai():
    seen = []
    doc, raw = word("Il propio compito è studiare la Rivoluzone di Robespiere ogni giorno.\rSecondo paragrafo giusto.",
                    typos={"propio": "proprio", "Rivoluzone": "Rivoluzione", "Robespiere": "Robespierre"})
    result = office.correct_word(doc, lambda t: seen.append(t) or None)
    # a misspelt name LibreOffice's dictionary knows («Robespiere») and a common word with its capital
    # («Rivoluzone») are fixed by Mingo's own dictionary; the AI reads the cleaner text
    assert raw.text.startswith("Il proprio compito è studiare la Rivoluzione di Robespierre ogni giorno.\r")
    assert seen[0] == "Il proprio compito è studiare la Rivoluzione di Robespierre ogni giorno."
    assert result["words"] >= 1 and doc.app.undo_steps == 1


def test_a_document_in_another_language_does_not_get_italian_suggestions():
    doc, raw = word("The propio compito is here.", typos={"propio": "proprio"}, language=1033)
    assert doc.spelled(0, "The propio compito is here.") == "The propio compito is here."


def test_live_correction_also_uses_words_dictionary(monkeypatch):
    monkeypatch.setattr(office.LiveCorrector, "TICK", 0.01)
    monkeypatch.setattr(office.LiveCorrector, "IDLE", 0.03)
    doc, raw = word("Bevo un pò d'aqua prima di uscire. Poi", typos={"aqua": "acqua", "pò": "po'"})
    end = lambda: office.wlen(raw.text) - 1
    doc.app.Selection = FakeRange(raw, end(), end())
    ended = threading.Event()
    corrector = office.LiveCorrector(office.Target(1, "Appunti.docx - Word", True), lambda t: None,
                                     lambda b, a, c: None, lambda c, reason: ended.set(), open_doc=lambda job: job(doc))
    corrector.start()
    deadline = time.time() + 3
    while corrector.fixed < 1 and time.time() < deadline:
        time.sleep(0.01)
        doc.app.Selection = FakeRange(raw, end(), end())
    corrector.stop()
    assert ended.wait(2)
    assert raw.text == "Bevo un po' d'acqua prima di uscire. Poi\r"


def test_classic_mistakes_are_fixed_without_the_ai():
    llm = FakeLLM({"concetti": [], "testo": "x"})  # the AI changes nothing
    after, concepts = review.fix(llm, "Lui a detto che qual'è il problema, perchè non cè un pò di tempo.")
    assert after == "Lui ha detto che qual è il problema, perché non c'è un po' di tempo." and concepts == []


def test_a_grammar_answer_that_rewrites_is_refused():
    llm = FakeLLM({"concetti": [], "testo": "x", "grammatica": "Ecco il testo corretto: oggi è una bella giornata di sole."})
    assert review.grammar(llm, "I ragazzi è andati al cinema ieri sera.") == "I ragazzi è andati al cinema ieri sera."
    llm = FakeLLM({"concetti": [], "testo": "x", "grammatica": "I ragazzi sono andati al cinema ieri sera."})
    assert review.fix(llm, "I ragazzi è andati al cinema ieri sera.")[0] == "I ragazzi sono andati al cinema ieri sera."


def test_word_busy_is_waited_for(monkeypatch):
    monkeypatch.setattr(office.time, "sleep", lambda s: None)
    calls = []

    def typing():
        calls.append(1)
        if len(calls) < 3:
            raise Exception(-2147418111, "Call was rejected by callee.", None, None)  # what pywin32 raises
        return "ok"
    assert office.patient(typing) == "ok" and len(calls) == 3
    with pytest.raises(Exception):
        office.patient(lambda: (_ for _ in ()).throw(Exception(-1, "other error", None, None)))


def test_a_fact_fixed_by_the_grammar_pass_is_shown_as_a_concept():
    llm = FakeLLM({"concetti": [], "testo": "x",
                   "grammatica": "La fotosintesi avviene nei cloroplasti delle cellule vegetali."})
    after, concepts = review.fix(llm, "La fotosintesi avviene nei mitocondri delle cellule vegetali.")
    assert after == "La fotosintesi avviene nei cloroplasti delle cellule vegetali."
    assert concepts == [{"sbagliato": "mitocondri", "giusto": "cloroplasti", "perche": ""}]
    assert review.note(concepts[0]) == "Mingo: avevi scritto «mitocondri», ma è «cloroplasti»."


@pytest.mark.parametrize("before,ai,expected", [  # measured on real sentences: the AI reworded right ones
    ("Ha provato a uccidersi tre volte.", "Ha provato a suicidarsi tre volte.", "Ha provato a uccidersi tre volte."),
    ("Mi sono allenato con le forze speciali.", "Mi sono allenato con le Forze Speciali.",
     "Mi sono allenato con le forze speciali."),
    ("Sono un po' sbronza.", "Sono un po' sbronzo.", "Sono un po' sbronza."),
    ("Non lesse mai il Corano.", "Non lo lesse mai il Corano.", "Non lesse mai il Corano."),
    ("Tom e Mary studiano il farncese?", "Tom e Mary studiano il francese.", "Tom e Mary studiano il francese?"),
    ("Mi a dato il coontentino.", "Mi ha dato il contenitore.", "Mi ha dato il coontentino."),
    ("Comunque sia, e solo una mia opininoe.", "Comunque sia, è solo a mia opinione.",
     "Comunque sia, è solo una mia opinione."),
    ("I ragazzi è andati a casa.", "I ragazzi sono andati a casa.", "I ragazzi sono andati a casa."),
    ("l'ozono e formato da tre atomi", "L'ozono è formato da tre atomi.", "L'ozono è formato da tre atomi."),
    ("Hanno pagtao per il vino, e se ne sono andati.", "Hanno pagato per il vino e se ne sono andati.",
     "Hanno pagato per il vino, e se ne sono andati."),
])
def test_the_ai_fixes_the_writing_not_the_words(before, ai, expected):
    assert review.guard(before, ai) == expected


def test_a_checked_wrong_fact_passes_the_guard():
    assert review.guard("La terra è quadrata.", "La Terra è rotonda.", {"rotonda"}) == "La terra è rotonda."


def test_an_elided_article_stays_and_a_judgement_is_not_a_concept():
    assert review.guard("Parla bene l'inglese.", "Parla bene inglese.") == "Parla bene l'inglese."
    assert review.guard("L'atttacco è la miglior difesa.", "L'attacco è la miglior difesa.") == \
        "L'attacco è la miglior difesa."
    assert review._concepts({"c": [{"sbagliato": "Tu picchiavi i tuoi figli", "perche": "",
                                    "giusto": "Non è vero che si picchiava i figli"}]}, "c") == []


@pytest.mark.parametrize("text,concept", [  # measured on real sentences: the AI "fixed" a question and a story
    ("Come fai a stare calmo sapendo che un asteroide sta per cadere sulla terra?",
     {"sbagliato": "un asteroide sta per cadere sulla terra", "perche": "",
      "giusto": "non c'è un asteroide che sta per cadere sulla Terra in questo momento"}),
    ("Le scarpe cambieranno la tua vita. Chiedi a Cenerentola.",
     {"sbagliato": "Le scarpe cambieranno la tua vita. Chiedi a Cenerentola", "perche": "",
      "giusto": "Il destino cambia con le scelte. Chiedi a un esperto o a un consulente"}),
])
def test_no_concept_in_a_question_or_a_longer_sentence(text, concept):
    llm = FakeLLM({"concetti": [concept]})
    assert review.fix(llm, text) is None


def test_only_sure_corrections_by_default():
    from mingo.core.assistant import Assistant
    from mingo.packages import documents

    a = Assistant()
    assert a.settings.ai_correction is False
    a.llm = None  # never asked: the sure corrections need no AI
    assert documents.fix(a, "Lui a mangiato la piza.") == ("Lui ha mangiato la pizza.", [])
    assert documents.fix(a, "Tutto giusto qui.") is None
    a.set_setting("ai_correction", True)
    assert a.settings.ai_correction and any(i["key"] == "ai_correction" and i["value"] for i in a.settings_view()["items"])


def test_an_edit_is_skipped_if_you_typed_there_meanwhile():
    w, doc = word("XIl sole e una stella.")  # "X" typed after the sentence was read: the places moved
    w.apply(0, "Il sole e una stella.", "Il Sole è una stella.", [(3, 7, "nome proprio")])
    assert doc.text == "XIl sole e una stella.\r" and doc.highlights == [] and doc.comments == []


@pytest.mark.parametrize("text", ["fammi uno schema", "fai uno schema", "fammi lo schema",
                                  "trasforma il documento in uno schema"])
def test_asking_for_a_schema_in_few_words(text):
    assert route(text).name == "doc_work" and route(text).args == {"mode": "outline"}


def test_the_last_and_of_a_list_is_one_more_item():
    from mingo.packages.documents.review import split_line
    assert split_line("Il ciclo dell'acqua ha quattro fasi: evaporazione, condensazione, precipitazione e raccolta.")[1] \
        == ["Evaporazione", "Condensazione", "Precipitazione", "Raccolta"]
    assert split_line("Le cause: crisi economica, debito dello Stato e privilegi di nobiltà e clero.")[1] \
        == ["Crisi economica", "Debito dello Stato", "Privilegi di nobiltà e clero"]
    assert split_line("Ingredienti: pane e burro")[1] == ["Pane e burro"]  # not a list: left whole


def test_a_note_with_an_arrow_or_a_bracket_is_not_cut_at_its_and():
    from mingo.packages.documents.review import split_line
    assert split_line("piu richieste: apri spotify e alza il volume, che ore sono e che tempo fa -> fa tutte e 2")[1] \
        == ["Apri spotify e alza il volume", "Che ore sono e che tempo fa -> fa tutte e 2"]
    assert split_line("resta intera: cerca file di mario e luigi, fai screenshot e mandalo (lo = il primo)")[1][-1] \
        == "Fai screenshot e mandalo (lo = il primo)"


def test_a_title_made_of_its_only_line_is_not_written_twice():
    # the AI's title says nothing of the lines: the title is the line itself, and the line is not repeated under it
    data = review.outline(FakeLLM({"sezioni": [{"titolo": "Varie cose", "righe": [1]},
                                               {"titolo": "Sistema solare", "righe": [2]}]}, fixes={}),
                          "mingo novita 4/12\nsistema solare: sole, pianeti")
    assert data["sezioni"][0] == {"titolo": "Mingo novità 4/12", "punti": []}  # accent put right
    assert data["sezioni"][1]["punti"] == [{"testo": "Sole", "dettagli": []}, {"testo": "Pianeti", "dettagli": []}]


def test_the_notes_keep_their_order_their_blocks_and_their_lists():
    seen = []

    def answer(user):
        seen.append(user)
        if len(seen) == 1:  # the causes first, and a title that is not about the notes
            return {"sezioni": [{"titolo": "Cause della rivoluzione", "righe": [2]},
                                {"titolo": "Fasi della rivoluzione", "righe": [1]}, {"titolo": "Homo sapiens", "righe": [3]}]}
        return {"sezioni": [{"titolo": "Napoleone", "righe": [1]}]}
    data = review.outline(FakeLLM(answer, fixes={}), "rivoluzione francese\nfasi:\n- monarchia 1791\n- repubblica 1792\n"
                                                     "cause: debito, privilegi\nnn si sa xke\n\nnapoleone 1799")
    assert len(seen) == 2 and "apoleone" not in seen[0]  # the blank line is a border
    assert data["sezioni"] == [
        {"titolo": "Rivoluzione francese", "punti": []},  # the notes' title stays on top
        {"titolo": "Fasi della rivoluzione", "punti": [{"testo": "Fasi", "dettagli": ["Monarchia 1791", "Repubblica 1792"]}]},
        {"titolo": "Cause della rivoluzione", "punti": [{"testo": "Cause", "dettagli": ["Debito", "Privilegi"]},
                                                        {"testo": "Non si sa perché", "dettagli": []}]},  # no heading of its own
        {"titolo": "Napoleone", "punti": [{"testo": "Napoleone 1799", "dettagli": []}]}]


@pytest.mark.parametrize("hurried,right", [("nn lo so xke", "non lo so perché"), ("cmq ok", "comunque ok"),
    ("convocati da luigi XVI x trovare soldi", "convocati da luigi XVI per trovare soldi"),
    ("energia (ATP) x la cellula", "energia (ATP) per la cellula"), ("asse x della funzione", "asse x della funzione"),
    ("3 x 4 = 12", "3 x 4 = 12"), ("una rete NN", "una rete NN")])
def test_the_abbreviations_of_notes(hurried, right):
    from mingo.tools import italian
    assert italian.common_mistakes(hurried) == right
