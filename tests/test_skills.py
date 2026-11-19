"""Things done on the PC (mingo/tools/pcdo.py) and the how-to guide (mingo/tools/howto.py): recognised however
they are said, and answered (packaging/skills_corpus.py: 100% of 50,000 generated sentences)."""
import pytest

from mingo.understanding import router
from mingo.core.assistant import Assistant
from mingo.tools import howto, pcdo

HELD_OUT = [  # written apart from the generator
    ("ehi abbassa un po' che è troppo forte", ("pc_do", "volume_down")), ("metti il volume al 70 per cento", ("pc_do", "volume_set")),
    ("zitto, togli l'audio", ("pc_do", "mute")), ("salta questa canzone", ("pc_do", "media_next")),
    ("fai una cattura dello schermo", ("pc_do", "screenshot")), ("voglio il tema scuro", ("pc_do", "dark_mode")),
    ("spegni il computer fra due ore", ("pc_do", "shutdown")), ("vado via, blocca il pc", ("pc_do", "lock")),
    ("svuota il cestino che è pieno", ("pc_do", "empty_bin")), ("apri la calcolatrice per favore", ("pc_do", "open_app")),
    ("aprimi le foto", ("pc_do", "open_folder")), ("quanta batteria mi resta?", ("pc_do", "battery_level")),
    ("quanta ram ha questo computer?", ("pc_do", "pc_info")), ("abbassa la luminosità", ("pc_do", "brightness_down")),
    ("come faccio a fare uno screenshot di una parte dello schermo?", ("howto", "screenshot")),
    ("come si comprime una cartella per mandarla via mail?", ("howto", "zip")), ("come apro un file rar?", ("howto", "unzip")),
    ("come metto i numeri alle pagine in word?", ("howto", "page_numbers")), ("come faccio il sommario della tesi?", ("howto", "toc")),
    ("come trasformo un file word in pdf?", ("howto", "save_pdf")), ("come faccio la somma di una colonna in excel?", ("howto", "excel_sum")),
    ("come si cambia lo sfondo del desktop?", ("howto", "wallpaper")), ("dove trovo la password del wifi?", ("howto", "wifi_password")),
    ("come metto due finestre una accanto all'altra?", ("howto", "split_screen")), ("come faccio la @ sulla tastiera?", ("howto", "special_chars")),
    ("come riapro la scheda che ho chiuso per sbaglio?", ("howto", "reopen_tab")), ("come si collega il pc alla tv?", ("howto", "second_screen")),
    ("come si aggiunge una stampante?", ("howto", "add_printer")), ("come faccio a vedere i file nascosti?", ("howto", "hidden_files")),
    ("non mi va internet", ("fix_pc", None)), ("non si accoppia il bluetooth, come faccio?", ("fix_pc", None)),
    ("ferma spotify", ("close_program", None)), ("apri la foto del passaporto", ("find_file", None)),
    ("dove si trova l'estratto conto?", ("where_is", None)), ("come si scrive Chanel", ("spell", None)),
    ("crea un file chiamato zip e scrivi ciao", ("create_file", None)), ("che tempo fa", ("weather", None)),
]


@pytest.mark.parametrize("said,want", HELD_OUT)
def test_recognised(said, want):
    intent = router.route(said)
    assert intent and intent.name == want[0], (said, intent)
    if want[1]:
        assert (intent.args.get("action") or intent.args.get("topic")) == want[1], (said, intent)


def test_details_are_understood():
    assert pcdo.match("metti il volume al 30%") == {"action": "volume_set", "level": 30}
    assert pcdo.match("volume al massimo")["level"] == 100
    assert pcdo.match("spegni il pc tra un'ora")["minutes"] == 60
    assert pcdo.match("spegni il pc fra mezz'ora")["minutes"] == 30
    assert pcdo.match("apri il blocco note") == {"action": "open_app", "app": "blocco note"}
    assert pcdo.match("apri i download") == {"action": "open_folder", "folder": "Download"}
    assert pcdo.match("il pc è muto") is None and pcdo.match("come faccio uno screenshot") is None


def test_every_guide_answer_is_there():
    a = Assistant()
    for gid in howto.ORDER:
        out = a.do_howto(gid)
        assert out["text"].strip(), gid


def test_every_guide_is_in_one_package_and_says_when_it_is_off():
    from mingo import packages

    owners = [(g[0], p) for p in packages.ALL for g in getattr(p, "HOWTO", [])]
    assert sorted(g for g, _ in owners) == sorted(howto.ORDER)  # each guide once, and the order knows them all
    a = Assistant()
    for gid, p in owners:
        a.settings.packages = {p.NAME: False}
        assert a.do_howto(gid)["text"] == f"Questo è nel pacchetto {p.TITLE}, spento", gid
    a.settings.packages = {}
    assert "Win+Maiusc+S" in a.handle("come faccio uno screenshot?")["text"]


def test_every_action_is_in_one_package_and_says_when_it_is_off(monkeypatch):
    from mingo import packages

    owners = [(a, p) for p in packages.ALL for a, _ in getattr(p, "ACTIONS", [])]
    assert sorted(a for a, _ in owners) == sorted(pcdo.ORDER)  # each action once, and the order knows them all
    for action, p in owners:
        assert hasattr(p, f"act_{action}"), action  # done by its own package
    monkeypatch.setattr(pcdo, "IS_WINDOWS", True)
    a = Assistant()
    for action, p in owners:  # switched off: nothing is done, only the message
        a.settings.packages = {p.NAME: False}
        assert a.do_pc_do(action)["text"] == f"Questo è nel pacchetto {p.TITLE}, spento", action
    off = "Questo è nel pacchetto PC e Windows, spento"
    a.settings.packages = {"pc": False}
    for said in ("il pc è lento", "chiudi spotify", "spegni il pc", "svuota il cestino"):
        assert a.handle(said)["text"] == off, said
    for button, args in (("power", {"what": "shutdown"}), ("empty_bin_now", {}), ("close_program", {"name": "x"})):
        assert a.act(button, args)["text"] == off, button


def test_the_health_watch_says_it_once(monkeypatch):
    from mingo import packages
    from mingo.tools import system

    monkeypatch.setattr(system, "performance_report", lambda include_temp=True: {"disk_free_percent": 5, "disk_free": "2 GB",
                                                                                  "ram_percent": 95})
    monkeypatch.setattr(system, "heavy_processes", lambda limit=8: [])
    a = Assistant()
    said, stamps = [], {}
    a.notify = lambda title, text: said.append(title)
    a.throttled = lambda key, every: key in stamps or stamps.setdefault(key, True) is None
    job = packages.find(a, "job_health_watch")
    job()
    job()
    job()
    assert said == ["Disco quasi pieno", "PC in affanno"]  # the memory only after two full checks in a row, each once
    a.settings.packages = {"pc": False}
    assert packages.find(a, "job_health_watch") is None


def test_what_cannot_be_undone_is_asked(monkeypatch):
    monkeypatch.setattr(pcdo, "IS_WINDOWS", True)
    a = Assistant()
    for action in ("shutdown", "restart", "empty_bin", "wifi_off", "bluetooth_off"):
        out = a.do_pc_do(action)
        assert out["blocks"][0]["buttons"][0]["style"] == "danger", action  # a button to confirm, nothing done yet
    assert a.do_pc_do("empty_bin")["blocks"][0]["buttons"][0]["action"] == "empty_bin_now"  # the button empties it, not the request


@pytest.mark.parametrize("said,action", [  # human tests: the command said first, then why
    ("metti in pausa il computer", "sleep"), ("metti in pausa il computer che esco", "sleep"),
    ("riavvia", "restart"), ("riavvia il computer che mi ha detto il tecnico di riavviarlo", "restart"),
    ("spegni pure", "shutdown"), ("alza il volume che non sento niente", "volume_up"),
    ("alza un po' il volume che non sento niente", "volume_up"),
])
def test_the_command_said_first_wins(said, action):
    assert pcdo.match(said)["action"] == action, said


def test_not_switching_off_when_nothing_is_planned():
    assert Assistant().do_pc_do("shutdown_cancel")["text"].startswith(("Va bene, non spengo niente", "Questo lo posso"))


@pytest.mark.parametrize("said,want", [  # human tests: PC and Windows
    ("NON MI RICORDO LA PASSWORD DEL COMPUTER", ("fix_pc", "login_password")),
    ("ho dimenticato la password del computer, ma adesso sono dentro, la voglio cambiare", ("howto", "change_password")),
    ("voglio togliere quel programma dei giochi che ha messo il nipote, occupa spazio", ("howto", "uninstall")),
    ("il computer è lentissimo, ci mette mezz'ora ad accendersi, prima non era così, sarà vecchio", ("fix_pc", "boot_slow")),
    ("come si spegne il computer?", ("howto", "shutdown")),
    ("come si spegne il computer? no non spegnerlo adesso, voglio solo sapere", ("howto", "shutdown")),
    ("mingo il computer fa un rumore di ventola fortissimo e scotta", ("fix_pc", "overheat")),
    ("c'è un programma che si apre da solo e mi fa vedere pubblicità dappertutto", ("fix_pc", "adware")),
])
def test_pc_said_by_people(said, want):
    intent = router.route(said)
    assert intent and (intent.name, intent.args.get("problem") or intent.args.get("topic")) == want, (said, intent)


@pytest.mark.parametrize("said,want", [  # human tests: the screen, the bar, the browser
    ("le scritte sono troppo piccole non ci vedo", ("fix_pc", "small_text")),
    ("ehm le scritte sono troppo piccole, non ci vedo, puoi farle più grandi", ("fix_pc", "small_text")),
    ("scrivi le cose più grandi che non ci vedo bene", ("fix_pc", "small_text")),
    ("è sparita la barra sotto, quella con le iconcine, non c'è più", ("fix_pc", "taskbar")),
    ("buongiorno mingo, vorrei fare la foto di quello che vedo sul computer per mandarla a mio nipote", ("howto", "screenshot")),
    ("fai una foto dello schermo così la mando a mio nipote che mi dice se è virus", ("pc_do", "screenshot")),
    ("apri internet", ("pc_do", "open_app")), ("spegni internet", ("pc_do", "wifi_off")),
    ("stacca la rete", ("pc_do", "wifi_off")), ("accendi internet", ("pc_do", "wifi_on")),
])
def test_desktop_said_by_people(said, want):
    intent = router.route(said)
    got = intent.args.get("problem") or intent.args.get("topic") or intent.args.get("action")
    assert (intent.name, got) == want, (said, intent)


def test_a_problem_before_the_command_is_not_a_command():
    assert pcdo.match("schermata blu non riesco ad avviare") is None
    assert pcdo.match("la televisione ha detto spegni il computer") is None


@pytest.mark.parametrize("said,want", [  # human tests: devices, the phone, the TV of the house
    ("ho la chiavetta usb come ci metto dentro le foto delle vacanze", ("howto", "usb_copy")),
    ("stampa la foto del nipotino", ("howto", "print")),
    ("togli il blutut che consuma la batteria dice mio genero", ("pc_do", "bluetooth_off")),
    ("si può spegnere il bluetooth? non lo uso mai", ("howto", "bluetooth_off")),
    ("come metto le foto dal telefono al computer", ("howto", "phone_photos")),
    ("come faccio a passare le foto dal telefono al computer", ("howto", "phone_photos")),
    ("ehm la rotellina del mouse, se la giro la pagina va troppo veloce", ("fix_pc", "mouse_scroll")),
])
def test_devices_said_by_people(said, want):
    intent = router.route(said)
    got = intent.args.get("problem") or intent.args.get("topic") or intent.args.get("action")
    assert (intent.name, got) == want, (said, intent)


def test_the_tv_of_the_house_is_not_a_second_screen():
    assert router.route("il televisore in cucina non si accende più, il telecomando è nuovo") is None
    assert router.route("ho collegato il pc alla tv ma non si vede").args == {"problem": "second_monitor"}


@pytest.mark.parametrize("said,want", [  # human tests: WhatsApp, mail, documents, files, undo
    ("come si mette whatsapp sul computer", ("howto", "whatsapp")),
    ("whatsapp sul pc mi dice di inquadrare un quadrato col telefono cosa devo fare", ("howto", "whatsapp")),
    ("come si manda una foto per uozzap dal computer", ("howto", "whatsapp_photo")),
    ("mi e arrivato un allegato nella posta ma non si apre", ("fix_pc", "attachment_open")),
    ("come si fa il pdf e come lo mando per email?", ("howto", "save_pdf")),
    ("come si fa la media in excel", ("howto", "excel_average")),
    ("ma la cartella zippata come si apre poi?", ("howto", "unzip")),
    ("dove va a finire l allegato quando lo scarico", ("howto", "downloads_folder")),
    ("ma il cestino lo devo svuotare o no? ho paura di perdere roba", ("howto", "bin_explain")),
    ("no annulla, rimetti tutto com'era", ("undo_last", None)), ("torna come prima", ("undo_last", None)),
])
def test_guides_said_by_people(said, want):
    intent = router.route(said)
    assert intent and (intent.name, intent.args.get("problem") or intent.args.get("topic")) == want, (said, intent)


def test_yes_or_no_to_the_question_just_asked(monkeypatch):
    monkeypatch.setattr(pcdo, "IS_WINDOWS", True)
    done = []
    monkeypatch.setattr(pcdo, "power", lambda what, minutes: done.append(what) or True)
    a = Assistant()
    a.handle("riavvia il computer")
    assert a.handle("no aspetta non farlo")["text"] == "Va bene, non lo faccio." and done == []
    assert a.handle("sì vai")["text"].startswith("Non ho capito")  # nothing asked any more
    a.handle("spegni il pc")
    a.handle("sì vai")
    assert done == ["shutdown"]
