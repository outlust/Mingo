"""The simple orders for the PC said in other words, with a typo, or not orders at all (pcdo._frame, _typo_fixed,
_SOMEONE_DOES; problems._OTHER_DEVICE; Assistant._doubt). Measured: docs/piani/modelli-specifici.md, 2026-12-03."""
import pytest

from mingo.core.assistant import Assistant
from mingo.tools import pcdo
from mingo.understanding import classifier, problems, router


@pytest.mark.parametrize("said, action", [
    # a verb and what it acts on, in words no regex lists
    ("aumenta la luce dello schermo", "brightness_up"),
    ("diminuisci la luce dello schermo", "brightness_down"),
    ("puoi alzare la voce del computer", "volume_up"),
    ("è troppo forte, abbassa", "volume_down"),
    ("lo schermo è troppo luminoso abbassalo", "brightness_down"),
    ("lo schermo è troppo scuro, alzalo", "brightness_up"),
    ("non sento niente alza", "volume_up"),
    ("non sento bene, alzalo un po'", "volume_up"),
    ("più luce", "brightness_up"),
    ("meno luce", "brightness_down"),
    ("metti più forte", "volume_up"),
    ("fai più scuro lo schermo", "brightness_down"),  # the thing said after
    ("metti meno forte l'audio", "volume_down"),
    ("fai più piano", "volume_down"),
    # «mi»: the same order
    ("attivami il bluetooth", "bluetooth_on"),
    ("spegnimi il bluetooth", "bluetooth_off"),
    ("mostrami le immagini", "open_folder"),
    # typos in the command words
    ("alsa il volume", "volume_up"),
    ("abasa il volume", "volume_down"),
    ("abbasa l'audio", "volume_down"),
    ("volumme alto", "volume_up"),
    ("blocca il compiuter", "lock"),
    ("blocca lo schremo", "lock"),
    ("svuota il cestinno", "empty_bin"),
    ("fai uno screnshot", "screenshot"),
    ("apri la calcolatrcie", "open_app"),
    # other words for the usual ones
    ("vai alla scrivania", "show_desktop"),
    ("svuota la cartella cestino", "empty_bin"),
    ("fammi vedere i download", "open_folder"),
    ("salva quello che vedo sullo schermo", "screenshot"),
])
def test_simple_orders(said, action):
    found = pcdo.match(said)
    assert found and found["action"] == action, found
    intent = router.route(said)
    assert intent.name == "pc_do" and intent.args["action"] == action


@pytest.mark.parametrize("said", [
    "apri la porta",  # a true word is never a typo («posta»)
    "abbassa la luce in salotto", "riduci la bolletta della luce", "la luce della cucina non funziona",
    "il vicino alza sempre la musica", "mia figlia abbassa sempre il volume",
    "mio marito dice sempre di abbassare il volume", "mia madre dice sempre alza il volume",
    "il mio capo ha detto alza il volume", "non riesco ad abbassare il volume", "come si alza il volume?",
    "ho alzato il volume ma non sento", "non svuotarlo il cestino", "non mi spegnere il computer",
    "abbassa il gas", "alza la serranda", "riduci la foto", "più tardi ti chiamo", "meno male che ci sei",
    "voglio più luce in casa", "schermo più alto", "alla fine ho risolto", "spegni la luce",
])
def test_not_orders(said):
    assert pcdo.match(said) is None or said.startswith("non mi spegnere")  # that one cancels a shutdown, if any
    intent = router.route(said)
    assert intent is None or intent.name != "pc_do" or intent.args["action"] == "shutdown_cancel"


def test_the_typo_fix_needs_the_other_half_written_right():
    assert pcdo._typo_fixed("alsa la porta") == "alsa la porta"  # no command thing: the verb is not touched
    assert pcdo._typo_fixed("alsa il volume") == "alza il volume"
    assert pcdo._typo_fixed("riavvio il computer") == "riavvio il computer"  # a true word stays


@pytest.mark.parametrize("said, problem", [
    ("il volume del telefono è basso", None),
    ("la batteria del cellulare dura poco", None),
    ("l'hotspot del telefono non funziona", "internet"),  # the PC's internet
    ("il televisore collegato col cavo hdmi resta nero", "second_monitor"),
    ("il volume del computer è basso", "audio"),
])
def test_another_devices_problem_is_not_the_pcs(said, problem):
    assert problems.match(said) == problem


def test_a_plain_order_is_not_doubted(monkeypatch):
    a = Assistant()
    monkeypatch.setattr(classifier, "doubts", lambda text, intent: "fix_pc:audio")
    intent = router.route("diminuisci l'audio")
    assert intent.args["action"] == "volume_down" and a._doubt("diminuisci l'audio", intent) is None
    asked = router.route("che percentuale ha la batteria")  # a question, not an order: the doubt still asks
    assert asked.name == "pc_do" and a._doubt("che percentuale ha la batteria", asked) is not None


@pytest.mark.parametrize("said, action", [
    ("togli completamente l'audio", "mute"),
    ("mi apri word che devo scrivere", "open_app"),
    ("aprimi il programma della calcolatrice", "open_app"),
    ("apri la cartella con le cose scaricate", "open_folder"),
])
def test_words_that_do_not_change_the_order(said, action):
    intent = router.route(said)
    assert intent.name == "pc_do" and intent.args["action"] == action, intent


def test_che_says_why_not_which_file():
    assert router.route("apri word che parla della tesi").name == "find_file"


# ---- the table: a verb at the start and its thing (pcdo._table) ----------------------------------------------------

@pytest.mark.parametrize("said, action", [
    ("abilita il wireless", "wifi_on"), ("disconnettiti dal wifi", "wifi_off"), ("disabilita il wi-fi", "wifi_off"),
    ("riattiva il bluetooth", "bluetooth_on"), ("leva il bluetooth", "bluetooth_off"), ("stacca il bluetooth", "bluetooth_off"),
    ("passa alla modalità notte", "dark_mode"), ("togli il tema scuro", "light_mode"), ("torna alla modalità chiara", "light_mode"),
    ("scattami uno screenshot", "screenshot"), ("fotografa lo schermo", "screenshot"),
    ("chiudi a chiave il computer", "lock"), ("metti il blocco schermo", "lock"),
    ("spegniti", "shutdown"), ("chiudi il pc che ho finito", "shutdown"),
    ("annulla il riavvio", "shutdown_cancel"), ("togli lo spegnimento automatico", "shutdown_cancel"),
    ("riaccendi il computer", "restart"), ("riavvia il sistema", "restart"),
    ("iberna il computer", "sleep"), ("metti il pc in pausa", "sleep"), ("metti il portatile a dormire", "sleep"),
    ("cancella tutto quello che c'è nel cestino", "empty_bin"), ("ripulisci il cestino", "empty_bin"),
    ("nascondi tutte le finestre", "show_desktop"), ("riduci a icona tutto", "show_desktop"),
    ("apri il desktop", "open_folder"), ("vai nei download", "open_folder"),
    ("fammi partire spotify", "open_app"), ("apri il programma excel", "open_app"), ("apri l'app di whatsapp", "open_app"),
    ("quanta carica ho", "battery_level"), ("come sta la batteria", "battery_level"), ("che ip ho", "ip_address"),
    ("prossimo brano", "media_next"), ("salta questa canzone", "media_next"), ("vai avanti di una canzone", "media_next"),
    ("rimetti la canzone di prima", "media_prev"), ("metti in pausa spotify", "media_pause"),
    ("spegni la musica", "media_pause"), ("mi togli la musica un attimo?", "media_pause"), ("togli la musica", "media_pause"),
    ("accendi la musica", "media_play"), ("fai dormire il computer", "sleep"), ("metti il pc a riposo", "sleep"),
    ("disattiva l'audio", "mute"), ("spegni le casse", "mute"), ("riaccendi l'audio", "unmute"),
    ("aumentalo", "volume_up"), ("abbassa lo schermo", "brightness_down"), ("schiarisci lo schermo", "brightness_up"),
    ("schermo al massimo della luminosità", "brightness_set"), ("volume al minimo", "volume_set"),
    ("attiva il wfi", "wifi_on"), ("riavvia il copmuter", "restart"),
])
def test_the_table(said, action):
    intent = router.route(said)
    assert intent is not None and intent.name == "pc_do" and intent.args["action"] == action, intent


def test_the_table_gives_the_detail():
    assert pcdo.match("spegni il pc tra mezz'ora") == {"action": "shutdown", "minutes": 30}
    assert pcdo.match("fammi partire spotify") == {"action": "open_app", "app": "spotify"}
    assert pcdo.match("vai nella cartella documenti") == {"action": "open_folder", "folder": "Documenti"}


@pytest.mark.parametrize("said", [
    # a verb of the table, but not its thing, or something after it that is not a harmless tail
    "abbassa tutto", "stacca il computer", "spegni lo schermo", "accendi il computer", "pulisci il computer",
    "metti a dormire il bambino", "metti il computer sul tavolo", "passa al computer di mio figlio", "riavvia il modem",
    "metti in pausa il lavoro", "salta il pranzo", "salta la fila", "riaccendi il riscaldamento", "apri la foto del mare",
    "fai una foto ai bambini", "accendi il forno", "attiva la lavatrice", "togli la canzone", "metti la giacca",
    # an opinion, a question, someone else, another device
    "mi piace la modalità scura", "non mi piace il tema scuro", "la modalità scura fa bene agli occhi?",
    "mio marito ha spento il wifi", "ieri ho svuotato il cestino", "metti in pausa il film in tv",
    "alza il volume della tv", "blocca lo schermo del telefono", "metti la musica in macchina",
    "non riavviare il pc", "non disattivare il bluetooth", "non aprire spotify",
])
def test_not_orders_for_the_table(said):
    intent = router.route(said)
    assert intent is None or intent.name != "pc_do" or intent.args["action"] == "shutdown_cancel", intent


@pytest.mark.parametrize("playing, pressed", [(True, 1), (None, 1), (False, 0)])  # None: not known
def test_pause_never_starts_the_music(monkeypatch, playing, pressed):
    from mingo.audio import voices
    from mingo.packages import audio_video

    keys = []
    monkeypatch.setattr(pcdo, "media", keys.append)  # never the real key in a test
    monkeypatch.setattr(voices, "sound_in_use", lambda: playing)
    said = audio_video.act_media_pause(None)["text"]
    assert len(keys) == pressed and (said == "Pausa.") == bool(pressed)


@pytest.mark.parametrize("heard, said", [([False, True], "Riparte."), ([None], "Riparte."), ([False] * 99, "Non è ripartito niente")])
def test_play_says_whether_something_started(monkeypatch, heard, said):
    from mingo.audio import voices
    from mingo.packages import audio_video

    left = iter(heard)
    monkeypatch.setattr(pcdo, "media", lambda key: True)
    monkeypatch.setattr(voices, "sound_in_use", lambda: next(left))
    monkeypatch.setattr(audio_video.time, "sleep", lambda seconds: None)
    assert audio_video.act_media_play(None)["text"].startswith(said)


def test_a_program_that_is_not_there_is_not_said_to_open(monkeypatch):
    """«Apro teams.» with no Teams on the PC. What Windows answers (pcdo._there) was tried by hand: no DLL in a test."""
    from mingo.packages import desktop

    opened = []
    monkeypatch.setattr(pcdo, "IS_WINDOWS", True)
    monkeypatch.setattr(pcdo.os, "startfile", opened.append, raising=False)
    monkeypatch.setattr(pcdo, "_there", lambda target: target != "msteams:")
    monkeypatch.setattr(pcdo, "similar_apps", lambda name: [])  # not those of the PC that runs the test
    assert desktop.act_open_app(None, "teams")["text"].startswith("Non riesco ad aprire «teams»") and not opened
    assert desktop.act_open_app(None, "spotify")["text"] == "Apro spotify." and opened == ["spotify:"]


def test_a_program_is_looked_for_in_the_start_menu(monkeypatch):
    """The new Outlook, and any program: «apri zoom» listed the files, with Zoom on the PC."""
    from types import SimpleNamespace
    from mingo.packages import desktop, files

    opened = []
    monkeypatch.setattr(pcdo, "IS_WINDOWS", True)
    monkeypatch.setattr(pcdo.os, "startfile", opened.append, raising=False)
    monkeypatch.setattr(pcdo, "_there", lambda target: False)
    monkeypatch.setattr(pcdo, "_start_menu", lambda ten_minutes: [
        {"Name": "Outlook", "AppID": "Microsoft.Outlook!App"}, {"Name": "Zoom Workplace", "AppID": "zoom.us"},
        {"Name": "Disinstalla Zoom", "AppID": "zoom.off"}, {"Name": "Zoom", "AppID": "https://zoom.us/guida"}])
    assert desktop.act_open_app(None, "posta")["text"] == "Apro posta." and opened == ["shell:AppsFolder\\Microsoft.Outlook!App"]
    answer = files.do_find_file(SimpleNamespace(request="mi apri zoom?"), "zoom")
    assert answer["text"] == "Apro zoom." and opened[1:] == ["shell:AppsFolder\\zoom.us"]
    for said, query in [("trova zoom", "zoom"), ("apri la zoom", "la zoom"), ("apri l'ultima zoom", "ultima zoom")]:
        with pytest.raises(AttributeError):  # on to the files, that this core has not
            files.do_find_file(SimpleNamespace(request=said), query)
    assert len(opened) == 2


def test_the_table_is_fast():
    import time
    said = ["disattiva la connessione wifi per favore", "metti il portatile a dormire tra dieci minuti",
            "mia moglie ha acceso il wifi ieri sera dopo cena", "apri il programma della calcolatrice"] * 250
    start = time.perf_counter()
    for s in said:
        pcdo.match(s)
    assert (time.perf_counter() - start) / len(said) < 0.005  # well under 5 ms a request (measured: ~0.2 ms)
