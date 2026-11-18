"""The problem engine (mingo/understanding/problems.py): every problem has one entry in the one ORDER, an answer, and examples
that lead to it. See docs/architettura-pacchetti.md, section 10."""
from mingo import packages
from mingo.understanding import problems
from mingo.core.assistant import Assistant


def test_order_and_entries_are_the_same_problems():
    ids = [e["id"] for e in problems.entries()]
    assert len(ids) == len(set(ids)), "a problem with two entries"
    assert len(problems.ORDER) == len(set(problems.ORDER)), "a problem twice in ORDER"
    assert set(ids) == set(problems.ORDER)


def test_every_problem_is_answered():
    for e in problems.entries():
        answered_by = problems.entry(e.get("same_as", e["id"]))  # cert_error is answered by the time check
        assert answered_by.get("fix") or answered_by.get("guide"), e["id"]


def test_package_problems_have_examples_that_lead_to_them():
    for p in packages.ALL:
        for e in getattr(p, "PROBLEMS", []):
            assert len(e["examples"]) >= 3, e["id"]
            for example in e["examples"]:  # cert_error leads to the time check (same_as)
                assert problems.match(example) == e.get("same_as", e["id"]), (p.NAME, example)


def test_a_guide_and_a_check_answer_through_the_engine(monkeypatch):
    out = Assistant().do_fix_pc("offscreen_window")
    assert out["kind"] == "info" and out["blocks"][0]["buttons"][0]["style"] == "primary"
    monkeypatch.setattr("mingo.tools.fixit.IS_WINDOWS", True)
    monkeypatch.setitem(problems.entry("battery"), "fix", lambda core: {"text": "batteria ok"})
    assert Assistant().do_fix_pc("battery")["text"] == "batteria ok"
    assert "Non conosco" in Assistant().do_fix_pc("nothing_like_this")["text"]


def test_a_problem_of_a_package_switched_off(monkeypatch):
    from mingo.packages.devices import windows

    monkeypatch.setattr("mingo.tools.fixit.IS_WINDOWS", True)
    monkeypatch.setattr("mingo.tools.pcdo.IS_WINDOWS", True)
    monkeypatch.setattr(windows, "service_running", lambda name: None)
    monkeypatch.setattr(windows, "printers", lambda: [])
    monkeypatch.setattr(windows, "bluetooth", lambda core, on: {"text": f"bluetooth {on}"})
    a = Assistant()
    assert "stampante" in a.handle("la stampante non stampa")["text"].lower()
    assert a.handle("accendi il bluetooth")["text"] == "bluetooth True"
    a.settings.packages["devices"] = False
    off = "Questo è nel pacchetto Periferiche, spento: accendilo da Impostazioni → Pacchetti"
    for said in ("la stampante non stampa", "non riesco a espellere la chiavetta", "accendi il bluetooth"):
        assert a.handle(said)["text"] == off, said


def test_the_internet_package_switched_off(monkeypatch):
    from mingo.packages.internet import windows

    monkeypatch.setattr("mingo.tools.fixit.IS_WINDOWS", True)
    monkeypatch.setattr("mingo.tools.pcdo.IS_WINDOWS", True)
    monkeypatch.setattr(windows, "fix_internet", lambda core: {"text": "internet ok"})
    monkeypatch.setitem(problems.entry("internet"), "fix", windows.fix_internet)
    monkeypatch.setattr(windows, "wifi_off", lambda core: {"text": "wifi spento"})
    a = Assistant()
    assert a.handle("non mi va internet")["text"] == "internet ok"
    assert a.handle("chrome dice err name not resolved")["text"] == "internet ok"  # dns_error is answered as internet
    asked = a.handle("spegni il wifi")  # only asks: the button switches it off
    assert asked["blocks"][0]["buttons"][0]["action"] == "wifi_off_now"
    assert a.act("wifi_off_now", {})["text"] == "wifi spento"
    assert "Ctrl+0" in a.handle("la pagina web è diventata gigante")["text"]
    a.settings.packages["internet"] = False
    off = "Questo è nel pacchetto Internet, spento: accendilo da Impostazioni → Pacchetti"
    for said in ("non mi va internet", "chrome dice err name not resolved", "la pagina web è diventata gigante",
                 "spegni il wifi", "accendi il wifi"):
        assert a.handle(said)["text"] == off, said
    # cert_error is answered by the time check, still in the core: it works with the package off
    assert "Data e ora" in str(a.handle("i siti danno errore connessione non privata"))


def test_the_audio_video_package_switched_off(monkeypatch):
    from mingo.packages.audio_video import windows

    monkeypatch.setattr("mingo.tools.fixit.IS_WINDOWS", True)
    monkeypatch.setattr("mingo.tools.pcdo.IS_WINDOWS", True)
    monkeypatch.setitem(problems.entry("mic"), "related", [])  # the Bluetooth check is not what this test looks at
    monkeypatch.setitem(problems.entry("mic"), "fix", lambda core: {"text": "microfono ok"})
    monkeypatch.setattr(windows, "volume", lambda core, **how: {"text": f"volume {how}"})
    monkeypatch.setattr(windows, "center_balance", lambda: True)
    a = Assistant()
    assert a.handle("il microfono non funziona")["text"] == "microfono ok"
    assert a.handle("alza il volume")["text"] == "volume {'change': 0.1}"
    assert "lato solo" in a.handle("sento solo da una cuffia")["text"]
    assert a.act("fix_balance", {})["kind"] == "ok"
    a.settings.packages["audio_video"] = False
    off = "Questo è nel pacchetto Audio e video, spento: accendilo da Impostazioni → Pacchetti"
    for said in ("il microfono non funziona", "le cuffie non si sentono", "la webcam non va", "sento solo da una cuffia",
                 "alza il volume", "muto"):
        assert a.handle(said)["text"] == off, said
    assert a.act("fix_balance", {})["text"] == off


def test_the_screen_package_switched_off(monkeypatch):
    from mingo.packages.screen import windows

    monkeypatch.setattr("mingo.tools.fixit.IS_WINDOWS", True)
    monkeypatch.setattr("mingo.tools.pcdo.IS_WINDOWS", True)
    monkeypatch.setattr(windows, "screens", lambda: [])
    monkeypatch.setattr(windows, "set_brightness", lambda percent: True)
    monkeypatch.setattr(windows, "windows_off_screen", lambda: 1)
    a = Assistant()
    assert "già dritto" in a.handle("lo schermo è girato")["text"]
    assert a.handle("alza la luminosità")["text"] == "Luminosità al 90%."
    assert "Alt+Spazio" in a.handle("la finestra di word è fuori dallo schermo")["text"]
    assert a.act("fix_offscreen", {})["kind"] == "ok"
    assert a.act("fix_brightness", {"percent": 80})["text"] == "Luminosità al 80%."
    a.settings.packages["screen"] = False
    off = "Questo è nel pacchetto Schermo, spento: accendilo da Impostazioni → Pacchetti"
    for said in ("lo schermo è girato", "lo schermo è sgranato", "il secondo monitor non si vede", "lo schermo è troppo scuro",
                 "la finestra di word è fuori dallo schermo", "spotify si apre ma è bianco", "lo schermo sfarfalla",
                 "il monitor dice nessun segnale", "alza la luminosità", "abbassa la luminosità"):
        assert a.handle(said)["text"] == off, said
    for name, args in (("fix_offscreen", {}), ("fix_brightness", {"percent": 80}), ("fix_resolution", {"device": "x"})):
        assert a.act(name, args)["text"] == off, name


def test_the_pc_package_switched_off(monkeypatch):
    from mingo.packages.pc import windows

    monkeypatch.setattr("mingo.tools.fixit.IS_WINDOWS", True)
    monkeypatch.setattr(windows, "frozen_programs", lambda: [])
    monkeypatch.setattr("mingo.tools.fixit.restart_explorer", lambda: True)
    a = Assistant()
    assert "nessun programma risulta bloccato" in a.handle("word si è bloccato")["text"]
    assert "Data e ora" in str(a.handle("l'ora del pc è sbagliata"))
    a.settings.packages["pc"] = False
    off = "Questo è nel pacchetto PC e Windows, spento: accendilo da Impostazioni → Pacchetti"
    for said in ("l'ora del pc è sbagliata", "word si è bloccato", "non riesco a disinstallare un programma",
                 "il pc ci mette tanto ad accendersi", "word è in inglese", "windows non accetta la password"):
        assert a.handle(said)["text"] == off, said
    # the moved problems are in their own packages: still on
    assert "Windows Update" in str(a.handle("gli aggiornamenti sono bloccati"))
    assert "Esplora risorse" in a.handle("la barra delle applicazioni è bloccata")["text"]


def test_the_updates_package_switched_off():
    a = Assistant()
    assert "Windows Update" in str(a.handle("gli aggiornamenti sono bloccati"))
    a.settings.packages["updates"] = False
    off = "Questo è nel pacchetto Aggiornamenti, spento: accendilo da Impostazioni → Pacchetti"
    for said in ("gli aggiornamenti sono bloccati", "windows update non funziona", "il pc non si aggiorna"):
        assert a.handle(said)["text"] == off, said


def test_the_battery_package_switched_off():
    a = Assistant()
    assert "Risparmio batteria" in a.handle("la batteria si scarica subito")["text"]
    a.settings.packages["battery"] = False
    off = "Questo è nel pacchetto Batteria, spento: accendilo da Impostazioni → Pacchetti"
    for said in ("la batteria si scarica subito", "il portatile non si carica", "la batteria resta al 80"):
        assert a.handle(said)["text"] == off, said


def test_the_desktop_package_switched_off(monkeypatch):
    from mingo.packages.desktop import windows

    monkeypatch.setattr("mingo.tools.fixit.IS_WINDOWS", True)
    monkeypatch.setattr(windows, "show_desktop_icons", lambda: True)
    monkeypatch.setattr("mingo.tools.fixit.restart_explorer", lambda: True)  # never the real Explorer
    a = Assistant()
    assert "Esplora risorse" in a.handle("la barra delle applicazioni è bloccata")["text"]
    assert a.act("show_desktop_icons", {})["kind"] == "ok"
    a.settings.packages["desktop"] = False
    off = "Questo è nel pacchetto Personalizzazione, spento: accendilo da Impostazioni → Pacchetti"
    for said in ("la barra delle applicazioni è bloccata", "il menu start non si apre", "le icone del desktop sono sparite"):
        assert a.handle(said)["text"] == off, said
    assert a.act("show_desktop_icons", {})["text"] == off
    # the file_in_use guide (not in this package) keeps its «Riavvia Esplora risorse» button working
    assert a.act("restart_explorer", {})["text"] != off


def test_related_problems_are_checked_in_cascade(monkeypatch):
    """«non mi si collegano le cuffie»: the sound and the Bluetooth, both checked, in one answer."""
    from mingo.core.answer import btn, reply

    monkeypatch.setattr("mingo.tools.fixit.IS_WINDOWS", True)
    monkeypatch.setitem(problems.entry("audio"), "fix", lambda core: reply(
        "Fatto: l'audio era muto.", {"type": "buttons", "buttons": [btn("Impostazioni audio", "fix_settings")]}, kind="ok"))
    monkeypatch.setitem(problems.entry("bluetooth"), "fix", lambda core: reply(
        "Le cuffie non risultano collegate.", {"type": "buttons", "buttons": [
            btn("Impostazioni audio", "fix_settings"), btn("Bluetooth", "fix_settings")]}, kind="warn"))
    a = Assistant()
    assert a.handle("non mi si collegano le cuffie")["text"]  # the rules send it to the audio check
    out = a.do_fix_pc("audio")
    assert "muto" in out["text"] and "non risultano collegate" in out["text"] and out["kind"] == "warn"
    labels = [b["label"] for blk in out["blocks"] for b in blk["buttons"]]
    assert labels == ["Impostazioni audio", "Bluetooth"]  # each button once
    a.settings.packages["devices"] = False  # the Bluetooth check is in a package switched off: only the sound
    assert a.do_fix_pc("audio")["text"] == "Fatto: l'audio era muto."


def test_the_files_package_switched_off(tmp_path):
    a = Assistant()
    assert "Windows ha un limite" in a.handle("il percorso è troppo lungo")["text"]
    assert a.handle("trova i file doppi")["kind"] == "ok"  # nothing to find in the test folders
    a.settings.packages["files"] = False
    off = "Questo è nel pacchetto File e cartelle, spento: accendilo da Impostazioni → Pacchetti"
    for said in ("trovami il pdf del contratto", "dove ho messo le bollette", "metti in ordine la cartella download",
                 "trova i file doppi", "libera spazio sul disco", "il percorso è troppo lungo", "il cestino non si svuota",
                 "il file è in uso e non si cancella", "il rar non si apre", "il pdf si apre con il browser"):
        assert a.handle(said)["text"] == off, said
    for action, args in (("open_location", {"path": str(tmp_path)}), ("open_file", {"path": str(tmp_path / "a.txt")}),
                         ("organize_apply", {"plan": "x"}), ("dup_apply", {"plan": "x"})):  # never opens Explorer here
        assert a.act(action, args)["text"] == off, action
    a.last_files = [str(tmp_path / "a.txt")]
    assert a.handle("aprilo")["text"] == off


def test_the_security_package_switched_off(tmp_path):
    a = Assistant()
    assert "indirizzo" in a.handle("questo sito è sicuro? www.poste-italiane-verifica.com")["text"]
    a.settings.packages["security"] = False
    off = "Questo è nel pacchetto Sicurezza, spento: accendilo da Impostazioni → Pacchetti"
    for said in ("questo sito è sicuro? www.poste-italiane-verifica.com", "www.poste-italiane-verifica.com",
                 "controlla i download", "il mio pc è protetto?", "l'antivirus è attivo?"):
        assert a.handle(said)["text"] == off, said
    for action, args in (("quarantine_file", {"path": str(tmp_path / "a.exe")}), ("defender_scan", {"path": str(tmp_path / "a.exe")}),
                         ("clickfix_allow", {"command": "cmd"}), ("restore_clipboard", {})):
        assert a.act(action, args)["text"] == off, action
    assert a.act("quarantine_apply", {"plan": "x"})["text"] != off  # the old installers' button is in the files package
    assert a.act("undo", {"id": 999})["kind"]  # «Annulla» goes on without the Download watch


def test_the_memory_package_switched_off():
    a = Assistant()
    assert a.handle("ricordati che il commercialista si chiama Rossi")["kind"] == "ok"
    a.settings.packages["memory"] = False
    off = "Questo è nel pacchetto Memoria, spento: accendilo da Impostazioni → Pacchetti"
    for said in ("ricordati che il commercialista si chiama Rossi", "cosa sai del commercialista?",
                 "ricordati che le fatture sono in Documenti", "ricordati il link della banca www.bancaditalia.it"):
        assert a.handle(said)["text"] == off, said
    for action, args in (("open_vault", {}), ("save_note", {"title": "x", "text": "y"})):
        assert a.act(action, args)["text"] == off, action


def test_the_phone_package_switched_off():
    a = Assistant()
    a.settings.packages["phone"] = False
    off = "Questo è nel pacchetto Telefono, spento: accendilo da Impostazioni → Pacchetti"
    for said in ("carica su drive il contratto", "manda al telefono: comprare il latte"):
        assert a.handle(said)["text"] == off, said
    for action, args in (("drive_upload", {"path": "x"}), ("google_connect", {}), ("google_disconnect", {})):
        assert a.act(action, args)["text"] == off, action


def test_the_conversation_package_switched_off():
    import json

    a = Assistant()
    assert a.handle("ciao")["text"].startswith("Ciao!")
    a.settings.packages["conversation"] = False
    off = "Questo è nel pacchetto Conversazione, spento: accendilo da Impostazioni → Pacchetti"
    for said in ("ciao", "cosa sai fare?", "grazie mille", "come stai?"):
        assert a.handle(said)["text"] == off, said
    assert a.handle("zxqv blorp")["text"].startswith("Non ho capito bene")  # the core still says it did not understand
    assert a.act("chat", {"text": "ciao"})["text"] == off  # buttons that send a sentence are the core's

    class Brain:  # the AI picks «just talk»
        def status(self):
            return {"state": "ready"}

        def chat(self, system, user, schema=None, **kw):
            return json.dumps({"intent": "chat", "arg": ""}) if schema else "Garibaldi era un generale."
    a.llm = Brain()
    assert a.handle("chi era garibaldi")["text"] == off
    a.settings.packages["conversation"] = True
    assert a.handle("chi era garibaldi")["text"] == "Garibaldi era un generale."


def test_the_documents_package_switched_off():
    a = Assistant()
    assert a.handle("come si scrive Chanel?")["text"].startswith("Si scrive «Chanel»")
    a.settings.packages["documents"] = False
    off = "Questo è nel pacchetto Documenti, spento: accendilo da Impostazioni → Pacchetti"
    for said in ("come si scrive Chanel?", "scrivimi Chanel", "correggi il file relazione", "correggi il documento che ho aperto",
                 "sistemami gli appunti", "correggi questo testo: ieri sono andatto al mare", "ferma la correzione", "correzione live"):
        assert a.handle(said)["text"] == off, said
    for action, args in (("doc_pick", {"mode": "correct"}), ("doc_run", {"mode": "correct", "hwnd": 1, "title": "x"}),
                         ("doc_live_stop", {}), ("correct_file", {"path": "x"}), ("apply_file_fix", {"plan": "x"}),
                         ("write", {"text": "x"}), ("type_here", {"text": "x"}), ("dictation_toggle", {}),
                         ("correct_selection", {})):
        assert a.act(action, args)["text"] == off, action  # also the Ctrl+Alt+D and Ctrl+Alt+C shortcuts
    assert a.act("copy_text", {"text": "x"})["text"] != off  # «Copia» stays in the core


def test_the_study_package_switched_off():
    a = Assistant()
    assert a.handle("ferma la trascrizione")["text"] == "Non sto trascrivendo niente."
    a.state["study"]["quiz"] = {"title": "t", "material": "m", "questions": ["Cos'è?"], "i": 0, "results": []}
    a.settings.packages["study"] = False
    off = "Questo è nel pacchetto Studio, spento: accendilo da Impostazioni → Pacchetti"
    for said in ("trascrivi la lezione di storia", "ferma la trascrizione", "riassumi la lezione", "interrogami",
                 "cosa vuol dire entropia?"):
        assert a.handle(said)["text"] == off, said
    for action, args in (("live_start", {"source": "mic", "title": "Lezione"}), ("live_stop", {})):
        assert a.act(action, args)["text"] == off, action
    assert a.handle("ciao")["text"].startswith("Ciao!")  # an oral exam left open does not take the chat
    assert a.live_status() is None  # the core goes on without a transcription
