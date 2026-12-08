import pytest
import json
from mingo.core.assistant import Assistant


def test_windows_search_query_is_safe_and_only_on_windows(monkeypatch, tmp_path):
    from pathlib import Path

    from mingo.packages.files import winsearch

    words = winsearch.terms("trova il documento che parla del preventivo 2024'; DROP")
    assert words == ["preventivo", "2024", "drop"]  # no quotes, no little words
    sql = winsearch.build_sql(words, [Path("C:/Users/Ada/Documents")])
    assert "CONTAINS(*, '\"preventivo*\" AND \"2024*\" AND \"drop*\"', 1040)" in sql
    assert "SCOPE='file:C:/Users/Ada/Documents'" in sql
    monkeypatch.setattr(winsearch, "IS_WINDOWS", False)
    assert winsearch.search("preventivo", [tmp_path]) == []


def test_pc_security_in_plain_words(monkeypatch):
    from mingo.tools import security

    ok = {"defender": {"on": True, "realtime": True, "days": 1}, "antivirus": [], "uac": 1,
          "firewall": [{"name": "Domain", "on": True}, {"name": "Private", "on": True}]}
    assert [c["level"] for c in security.judge_status(ok)] == ["ok", "ok"]
    off = dict(ok, defender={"on": True, "realtime": False, "days": 1}, uac=0)
    assert [c["level"] for c in security.judge_status(off)] == ["pericolo", "ok", "attenzione"]
    other = dict(ok, defender=None, antivirus=[{"name": "Avast", "state": 266240}])  # another antivirus, on
    assert security.judge_status(other)[0]["text"] == "Antivirus attivo: Avast."
    a = Assistant()
    monkeypatch.setattr(security, "pc_status", lambda: off)
    out = a.handle("il mio pc è protetto?")
    assert "non è del tutto protetto" in json.dumps(out, ensure_ascii=False)


def test_memory_finds_by_meaning():
    a = Assistant()
    a.memory.remember_fact("il commercialista si chiama Rossi e riceve il martedì")
    a.memory.remember_fact("la password del wifi è sul frigo")
    assert "Rossi" in json.dumps(a.handle("cosa sai dei commercialisti?"), ensure_ascii=False)  # another form

    class Brain:
        def status(self):
            return {"state": "ready"}

        def chat(self, system, user, **kw):
            assert "ragioniere" in user and "1. il commercialista" in user
            return json.dumps({"righe": [1, 1, 7]})  # a repeat and a number that does not exist are dropped
    a.llm = Brain()
    out = json.dumps(a.handle("cosa ti avevo detto sul ragioniere?"), ensure_ascii=False)
    assert "Rossi" in out and "frigo" not in out


def test_what_follows_a_list_of_files(tmp_path, monkeypatch):
    from mingo.packages import files as files_package

    a = Assistant()
    files = [tmp_path / "bolletta marzo.pdf", tmp_path / "bolletta aprile.pdf"]
    for f in files:
        f.write_text("x")
    a.reply_files = files_package.file_list(a, [files_package.file_row(f) for f in files])
    opened = []
    monkeypatch.setattr(files_package, "act_open_file", lambda core, path: opened.append(("file", path)) or {"text": "ok"})
    monkeypatch.setattr(files_package, "act_open_location", lambda core, path: opened.append(("folder", path)) or {"text": "ok"})
    a.handle("apri la seconda")
    a.handle("aprilo")
    a.handle("fammi vedere dov'è")
    assert opened == [("file", str(files[1])), ("file", str(files[0])), ("folder", str(files[0]))]
    assert "quale apro" in json.dumps(a.handle("apri il quinto"), ensure_ascii=False)


def test_said_aloud_mingo_does_it_and_answers_in_a_few_words(tmp_path, monkeypatch):
    from mingo.core import assistant as assistant_module
    from mingo.packages import files as files_package

    a = Assistant()
    bill = tmp_path / "bolletta luce marzo.pdf"
    bill.write_text("x")
    said, opened = [], []
    monkeypatch.setattr(a, "listen", lambda quick=False: {"text": "trovami la bolletta della luce"})
    monkeypatch.setattr(a.index, "search", lambda q, priority=None: [files_package.file_row(bill)])
    monkeypatch.setattr(files_package, "act_open_location", lambda core, path: opened.append(path) or {"text": "ok"})
    monkeypatch.setattr(a.speaker, "say", lambda text: said.append(text) or True)
    a.voice_turn()
    assert opened == [str(bill)] and a.last_files == [str(bill)]  # the folder opened, «aprilo» still works
    assert said and said[0].startswith("Trovato «bolletta luce marzo.pdf»") and "ti ho aperto la cartella" in said[0]
    assert a.island_view()["text"] == said[0] and a.voice_state == ""
    assert assistant_module.spoken("Fatto. Ecco la lista:\n- uno\n- due") == "Fatto. Ecco la lista:"


def test_write_me_a_word_where_you_were_writing(monkeypatch):
    from mingo.packages import documents

    a = Assistant()
    typed, focused = [], []
    monkeypatch.setattr(documents, "IS_WINDOWS", True)
    monkeypatch.setattr(documents.winsys, "type_text", lambda text: typed.append(text) or True)
    a.foreground.last = 1234
    monkeypatch.setattr(a.foreground, "focus_last", lambda: focused.append(a.foreground.last) or True)
    assert a.handle("scrivimi Chanel.")["text"] == "Scritto: «Chanel»."
    assert typed == ["Chanel"] and focused == [1234]
    spell = a.handle("come si scrive Chanel?")
    assert "C - H - A - N - E - L" in spell["text"]
    assert a.handle("scrivimi una mail per chiedere le ferie").get("text") != "Scritto: «una mail per chiedere le ferie»."
    a.handle("scrivi 'un po''")  # the apostrophe of «po'» is the word's, not a quote
    assert typed[-1] == "un po'"
    assert "«po'»" in a.handle("come si scrive po'?")["text"]


def test_a_word_file_is_a_real_word_file():
    import zipfile

    from mingo.core.config import user_folders
    from mingo.tools import docfix

    out = Assistant().handle("crea un file word chiamato appunti con scritto la fotosintesi")
    made = user_folders()["Desktop"] / "appunti.docx"
    assert out["text"].startswith("Ho creato «appunti.docx»") and zipfile.is_zipfile(made)
    assert docfix.docx_paragraphs(made) == ["la fotosintesi"]


def test_web_search_uses_your_browser_engine(monkeypatch):
    from mingo.tools import browser

    assert browser.engine_for("auto", "BraveHTML") == "brave"
    assert browser.engine_for("auto", "ChromeHTML") == "google"
    assert browser.engine_for("auto", "MSEdgeHTM") == "google"  # Edge opens the search, but not on Bing
    assert browser.engine_for("bing", "ChromeHTML") == "bing"  # only if you choose it
    assert browser.engine_for("auto", "") == "google"
    assert browser.engine_for("duckduckgo", "BraveHTML") == "duckduckgo"  # a choice of yours wins
    assert browser.search_url("orari farmacia", "brave") == "https://search.brave.com/search?q=orari+farmacia"
    opened = []
    monkeypatch.setattr(browser, "open_in_browser", opened.append)
    monkeypatch.setattr(browser, "default_browser_id", lambda: "BraveHTML")
    a = Assistant()
    assert a.handle("cerca su internet gli orari della farmacia")["text"].endswith("su Brave Search, nel tuo browser.")
    assert opened[0].startswith("https://search.brave.com/")
    # the quotes of «cerca su google "…"» only say where the words are (seen on the real PC: an exact-phrase search)
    assert a.handle('cerca su google "fotosintesi clorofilliana"')["text"].startswith("Ho cercato «fotosintesi clorofilliana»")
    assert opened[1].endswith("q=fotosintesi+clorofilliana")
    a.handle('cerca su google "fotosintesi" pdf')
    assert opened[2].endswith("q=%22fotosintesi%22+pdf")  # quotes on a part: the exact phrase you asked for


def test_long_answers_said_short_and_read_whole(monkeypatch):
    a = Assistant()

    class Brain:
        def status(self):
            return {"state": "ready"}

        def chat(self, system, user, schema=None, **kw):
            if schema is not None:  # which action: none, just talk
                return json.dumps({"intent": "chat", "arg": ""})
            assert "una o due frasi brevi" in user  # asked aloud: a short answer (in the user turn: the system prompt never changes)
            return "Prima frase. Seconda frase. Terza frase lunghissima con tanti dettagli."
    a.llm = Brain()
    monkeypatch.setattr(a, "listen", lambda quick=False: {"text": "come si fa il pane in casa"})
    monkeypatch.setattr(a.speaker, "say", lambda text: True)
    a.voice_turn()
    view = a.island_view()
    assert view["text"] == "Prima frase. Seconda frase." and view["more"]
    whole = a.act_last_answer()
    assert "Terza frase" in whole["text"] and whole["text"].startswith("Mi hai chiesto: «come si fa il pane in casa»")


def test_create_a_file_with_your_words_and_what_mingo_adds(monkeypatch):
    from mingo.core.config import user_folders
    from mingo.packages import everyday

    a = Assistant()
    monkeypatch.setattr(everyday.state(a)["weather"], "forecast", lambda city: {"current": {"temperature_2m": 14.4}, "place": city})
    said = ("Crea un file sul desktop chiamato test in formato txt e all'interno del file scrivi oggi è il 31 del 10 "
            "2026, sono le 14:21. Questo è il mio primo test con Mingo. Sono a Verona. E la temperatura è, non lo so "
            "Mingo, scrivicela tu.")
    out = a.handle(said)
    made = user_folders()["Desktop"] / "test.txt"
    assert made.read_text(encoding="utf-8") == ("oggi è il 31 del 10 2026, sono le 14:21. Questo è il mio primo test "
                                                "con Mingo. Sono a Verona. E la temperatura è di 14 °C.\n")
    assert out["text"].startswith("Ho creato «test.txt» in Desktop.")
    a.handle("crea un file sul desktop chiamato test e dentro scrivi ciao")  # never over your file
    assert (user_folders()["Desktop"] / "test (2).txt").read_text(encoding="utf-8") == "ciao\n"
    a.handle("creami una nota nei documenti di nome idee.md con scritto comprare il latte")
    assert (user_folders()["Documenti"] / "idee.md").read_text(encoding="utf-8") == "comprare il latte\n"


def test_a_new_file_is_made_also_without_the_weather(monkeypatch):
    # no weather (offline): the file is made all the same, with the sentence as said
    from mingo.core.config import user_folders
    from mingo.packages import everyday

    a = Assistant()
    asked = []
    monkeypatch.setattr(everyday, "temperature", lambda core, city: asked.append(city))  # None: no weather
    out = a.handle("crea un file sul desktop chiamato prova e dentro scrivi sono a Verona e la temperatura è, scrivicela tu")
    assert out["kind"] == "ok" and asked == ["Verona"]
    assert (user_folders()["Desktop"] / "prova.txt").read_text(encoding="utf-8") == "sono a Verona e la temperatura è.\n"


def test_create_a_file_when_the_recogniser_mishears_it():
    """What whisper made of real requests (packaging/voice_scenarios.py): the file is still created."""
    from mingo.packages.everyday import compose

    p = compose.parse_create("Prea un file sul desktop chiamato Test Informato Utilisti e all'interno scrivi. Oggi è "
                             "il 31. Sono a Verona. E la temperatura ret, non lo so Mingo, scrivi ce la tu")
    assert (p["name"], p["folder"], p["content"][:11]) == ("Test", "Desktop", "Oggi è il 3")
    assert compose.fill(p["content"], lambda t, s: ("di 14 °C", "x"))[0].endswith("temperatura ret di 14 °C.")
    p = compose.parse_create("Che è un file sul desktop chiamato Promemoria. E dentro scrivi alle 15 devo chiamare "
                             "Luca. Mingo aggiungitula data di oggi")
    assert p["name"] == "Promemoria"
    assert compose.fill(p["content"], lambda t, s: (t, t))[0] == "alle 15 devo chiamare Luca. Date."
    p = compose.parse_create('Creami un documento nei documenti chiamato "idee" ed ento scrivi. Comprare il pane')
    assert (p["name"], p["folder"], p["content"]) == ("idee", "Documenti", "Comprare il pane")
    for other in ("apri un file chiamato bollette", "che è un file?", "trova un file chiamato test",
                  "cancella il file chiamato prova"):
        assert compose.parse_create(other) is None, other


def test_a_question_about_a_file_is_not_a_new_file():
    from mingo.packages.everyday import compose

    for question in ("che ha un file chiamato bollette?", "chi ha un file?", "che è un file chiamato test?"):
        assert compose.parse_create(question) is None, question
    p = compose.parse_create('Che ha un file sul desktop chiamato "Spesa"? E dentro "Scrivi", latte e pane')
    assert (p["name"], p["content"]) == ("Spesa", "latte e pane")
    p = compose.parse_create("61. Crea un documento nei documenti chiamato idee. Ed entro a scrivi, il pane")
    assert (p["name"], p["folder"], p["content"]) == ("idee", "Documenti", "il pane")


def test_create_a_file_with_glued_words():
    from mingo.packages.everyday import compose

    p = compose.parse_create("Crea un file sul desktop chiamato TESTI FORMATOTESTI e all'interno scrivi ciao")
    assert (p["name"], p["content"]) == ("TESTI", "ciao")
    p = compose.parse_create("Prea un file sul desktop chiamato Spesa ed intoscrivi uova, pane")
    assert (p["name"], p["content"]) == ("Spesa", "uova, pane")
    assert compose.parse_create("crea un file chiamato giro intorno al lago")["name"] == "giro intorno al lago"


@pytest.mark.parametrize("said", [
    "Crea un file sul desktop chiamato test.txt e scrivi ciao a tutti",
    "crea un file sul desktop che si chiama test.txt e al suo interno scrivi ciao a tutti",
    "crea un file sul desktop di nome test punto txt con dentro ciao a tutti",
    "Crea sul desktop un file test.txt con scritto ciao a tutti",
    "fammi un file sul desktop, chiamalo test.txt e dentro scrivi ciao a tutti",
    "crea un file sul desktop. Il nome è test.txt e il contenuto è ciao a tutti",
    "crea un file sul desktop con nome test.txt e scrivici ciao a tutti",
    "voglio un file sul desktop chiamato test.txt con dentro scritto ciao a tutti",
    "mi serve un file di testo chiamato test sul desktop, scrivici ciao a tutti",
    "crea il file test.txt sul desktop e scrivi ciao a tutti",
    "crea test.txt sul desktop con scritto ciao a tutti",
    "nuovo file sul desktop chiamato test, dentro scrivi ciao a tutti",
    "crea un file chiamato test.txt sul desktop. Scrivi dentro: ciao a tutti",
    "puoi crearmi un file sul desktop? Si deve chiamare test.txt e dentro scrivi ciao a tutti",
    "crea un file sul desktop chiamato test txt e scrivi ciao a tutti",
    "crea un file test sul desktop, il testo è ciao a tutti",
    "scrivi ciao a tutti in un file chiamato test sul desktop",
])
def test_the_name_is_the_name_and_the_text_is_the_text(said):
    """The name you give goes on the file, what you dictate goes inside (packaging/create_corpus.py: 99.5% of 50,000)."""
    from mingo.understanding import router

    intent = router.route(said)
    assert intent and intent.name == "create_file", said
    a = intent.args
    assert (a["name"].lower(), a["ext"], a["folder"], a["content"].strip(" .").lower()) == ("test", ".txt", "Desktop", "ciao a tutti")


def test_live_correction_does_not_rewrite_files_of_editors_that_save_only_with_ctrl_s(monkeypatch, tmp_path):
    from mingo.packages import documents
    from mingo.packages.documents import office, textdocs
    from mingo.desktop import winsys

    a = Assistant()
    note = tmp_path / "relazione.md"
    note.write_text("x", encoding="utf-8")
    monkeypatch.setattr(documents, "IS_WINDOWS", True)
    monkeypatch.setattr(a.llm, "status", lambda: {"state": "ready"})
    monkeypatch.setattr(office, "targets", lambda history: [office.Target(1, "relazione.md - Visual Studio Code", False)])
    monkeypatch.setattr(winsys, "window_program", lambda hwnd: "code.exe")
    monkeypatch.setattr(textdocs, "find_open_file", lambda title, program, by_name: note)
    assert a.act("doc_pick", {"mode": "live"})["kind"] == "warn"  # VS Code keeps unsaved text: nothing live
    assert "Lavoro direttamente sul file" not in a.act("doc_pick", {"mode": "correct"})["text"]


def test_the_open_site_button_reaches_the_package(monkeypatch):
    from mingo.tools import browser
    opened = []
    monkeypatch.setattr(browser, "open_in_browser", opened.append)
    a = Assistant()
    assert a.act("open_url", {"url": "www.wikipedia.org"})["kind"] in ("ok", "warn")
    assert opened
    a.settings.packages["everyday"] = False
    assert "spento" in a.act("open_url", {"url": "www.wikipedia.org"})["text"]


def test_riprova_asks_the_last_request_again():
    # «riprova» after an error: the whole request again, not the word «riprova» to understand
    from mingo.core.assistant import RETRY, Assistant

    core = Assistant()
    assert core.handle("quanto fa 6 per 7")["text"] == "Fa 42."
    again = core.handle("riprova")
    assert again["text"] == "Riprovo: «quanto fa 6 per 7».\n\nFa 42."
    assert core.handle("l'ho chiuso, riprova")["text"].endswith("Fa 42.")  # and again, the same request
    for said in ["riprova", "ok riprova", "prova di nuovo", "riprovaci dai", "ho chiuso word, riprova", "rifallo",
                 "fallo di nuovo adesso"]:
        assert RETRY.fullmatch(said), said
    for said in ["riprova a cercare il file della tesi", "prova a spegnere il wifi", "di nuovo il wifi non va"]:
        assert not RETRY.fullmatch(said), said  # a request of its own
    core.act_clear_context()
    assert not core.last_request  # the chat's bin forgets it too
