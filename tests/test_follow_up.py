"""A request that leans on the conversation is written whole first, then understood as if said so (2026-12-23):
«e domani?» after the weather, «ancora» after the volume, «no, intendevo il desktop» after a tidy. The AI only
writes the request; the rules, the tiny model and the AI that chooses then read it as always. Only with the big AI."""
import pytest

from mingo.core.assistant import Assistant
from mingo.core.config import user_folders
from mingo.understanding import catalog, classifier, context, router
from mingo.core.intent import Intent


def _mingo(monkeypatch, completes: str = ""):
    a = Assistant()
    asked, ran = [], []

    def chat(system, user, **k):
        if system != catalog.COMPLETE:  # the AI that reads a request alone: nothing to do on the PC
            return '{"intent": "chat", "arg": ""}'
        asked.append(user)
        assert k.get("start") == catalog.COMPLETE_START
        return completes
    monkeypatch.setattr(a.llm, "status", lambda: {"state": "running", "chooses": True})
    monkeypatch.setattr(a.llm, "next_token", lambda *args: {})  # the AI that chooses gives no answer: the rules
    monkeypatch.setattr(a, "llm_if_ready", lambda: a.llm)
    monkeypatch.setattr(a.llm, "chat", chat)
    monkeypatch.setattr(a, "_run", lambda intent, text, *more: ran.append(intent) or {"text": "fatto", "kind": "ok"})
    return a, asked, ran


def test_ancora_after_the_volume_is_the_volume_again(monkeypatch):
    a, asked, ran = _mingo(monkeypatch, "alza il volume")
    a.conversation.add("alza il volume", {"text": "Volume al 60%."}, "pc_do")
    a.handle("ancora")
    assert "Utente: alza il volume" in asked[0] and "«ancora»" in asked[0]
    assert ran[0].name == "pc_do" and ran[0].args["action"] == "volume_up"
    assert a.conversation.turns[-1]["you"] == "alza il volume"  # what the next request leans on, whole


@pytest.mark.parametrize("done,said,action", [
    ("volume_up", "ancora", "volume_up"), ("volume_up", "ancora un po'", "volume_up"), ("volume_set", "Un filo di meno.", "volume_down"),
    ("volume_set", "un po' di più", "volume_up"), ("volume_up", "Troppo!", "volume_down"), ("volume_down", "ora è troppo basso", "volume_up"),
    ("brightness_down", "ancora più scuro", "brightness_down"), ("brightness_up", "un pochino meno chiaro", "brightness_down"),
    ("volume_down", "di più", None), ("volume_set", "ancora", None), ("media_next", "ancora", None), ("volume_up", "ancora domani?", None),
])
def test_a_bit_more_or_less_after_the_volume(done, said, action):
    assert context.a_bit(said, done) == action


def test_a_bit_less_and_back_as_it_was_without_the_ai(monkeypatch):
    from mingo.packages import audio_video, screen

    a, level, light = Assistant(), [50], [90]

    def volume(core, change=None, level_=None, **more):
        before, level[0] = level[0], more.get("level", level[0] + round((change or 0) * 100))
        return {"text": f"Volume al {level[0]}%.", "blocks": [], "kind": "ok", "back": {"action": "volume_set", "args": {"level": before}}}

    def set_brightness(percent, change=0):
        before, light[0] = light[0], percent if percent is not None else light[0] + change
        return before, light[0]
    monkeypatch.setattr(audio_video.windows, "volume", volume)
    monkeypatch.setattr(screen.windows, "set_brightness", set_brightness)
    monkeypatch.setattr("mingo.tools.pcdo.IS_WINDOWS", True)
    a.handle("abbassa il volume")
    assert "back" not in a.handle("ancora un po'") and level == [30]
    a.handle("Si è alzato, rimettilo com'era.")
    assert level == [40]
    a.handle("abbassa la luminosità")
    a.handle("ancora")
    assert light == [20]
    a.handle("no, com'era prima")
    assert light == [40]


def test_another_name_takes_the_place_of_the_folder_just_made(monkeypatch):
    a = Assistant()
    monkeypatch.setattr(a, "_goes_on", lambda text: text.startswith("No"))  # the AI is there, and writes it whole
    monkeypatch.setattr(a, "_complete", lambda text: "crea sul desktop la cartella Ricette")
    a.handle("crea sul desktop la cartella Ricette di cucina")
    a.handle("No, chiamala solo Ricette.")
    assert [p.name for p in user_folders()["Desktop"].iterdir() if p.name.startswith("Ricette")] == ["Ricette"]


@pytest.mark.parametrize("said,yes", [("No, chiamala solo Ricette.", True), ("Ma no! Volevo dire il dentista.", True), ("anzi, giovedì", True),
                                      ("no, fammene anche una Papà", False), ("dentro fanne un'altra", False), ("e domani?", False)])
def test_what_takes_the_place_of_the_last_thing_done(said, yes):
    assert context.takes_back(said) is yes


def test_a_correction_is_the_request_put_right(monkeypatch):
    a, asked, ran = _mingo(monkeypatch, "riordina il desktop")
    a.conversation.add("riordina la cartella documenti", {"text": "Ho messo in ordine Documenti."}, "organize")
    a.handle("no, intendevo il desktop")
    assert ran[0].name == "organize" and ran[0].args["folder"] == "Desktop"


def test_a_request_that_says_it_all_is_not_written_again(monkeypatch):
    a, asked, ran = _mingo(monkeypatch, "non deve servire")
    a.conversation.add("che tempo fa a Roma?", {"text": "A Roma sole."}, "weather")
    a.handle("che ore sono")
    assert not asked and ran[0].name == "time"


def test_without_a_conversation_nothing_is_written_again(monkeypatch):
    a, asked, ran = _mingo(monkeypatch, "non deve servire")
    a.handle("ancora")
    assert not asked


def test_follow_ups_and_corrections_are_told_apart():
    assert context.follows_on("e a Milano?") and context.follows_on("di più") and not context.follows_on("che ore sono")
    assert context.corrects("no, la cartella download") and not context.corrects("no grazie")


def test_the_open_document_has_the_catalog_labels():
    assert classifier.label_of(Intent("doc_work", {"mode": "outline"})) == "doc_outline"
    assert classifier.label_of(Intent("doc_work", {"mode": "correct"})) == "doc_correct"


def test_the_ai_can_pick_every_action_people_ask_for():
    ids = {s.id for s in catalog.available(Assistant())}
    assert {"set_city", "reminders_cancel", "read_page", "check_url", "send_to_phone", "drive_upload", "privacy",
            "what_i_did", "empty_folder", "dictation", "doc_live_stop"} <= ids


def test_and_also_is_written_whole_even_when_the_rules_read_something(monkeypatch):
    # alone «e anche il bluetooth» is a bluetooth problem for the rules; after «accendi il wifi» it is switching it on
    a, asked, ran = _mingo(monkeypatch, "accendi il bluetooth")
    a.conversation.add("accendi il wifi", {"text": "Wi-Fi acceso."}, "pc_do")
    a.handle("e anche il bluetooth")
    assert asked and ran[0].name == "pc_do" and ran[0].args["action"] == "bluetooth_on"


def test_do_it_yourself_after_a_guide_does_it(monkeypatch):
    a, asked, ran = _mingo(monkeypatch)
    a.conversation.add("come si attiva la luce notturna?", {"text": "Apri Impostazioni…"}, "howto")
    done = []
    monkeypatch.setattr(a, "_do_it", lambda request: done.append(request) or {"text": "fatto"})
    a.handle("fallo tu")
    assert done == ["come si attiva la luce notturna?"]


def test_do_it_yourself_after_doing_it_says_so(monkeypatch):
    a, asked, ran = _mingo(monkeypatch)
    a.conversation.add("metti i pdf del desktop in una cartella", {"text": "Fatto: 2 file in «File PDF»."}, "group_files")
    answer = a.handle("fallo tu")
    assert not ran and "già fatto" in answer["text"] and "File PDF" in answer["text"]


# ---- Mingo asks, the person answers in a word ----

EVENTS = [{"type": "list", "items": [
    {"title": "Dentista", "subtitle": "martedì 30 dicembre alle 10:00", "buttons": [{"label": "Sposta questo", "action": "move", "args": {"id": 1}}]},
    {"title": "Cena da Paolo", "subtitle": "venerdì 2 gennaio alle 20:00", "buttons": [{"label": "Sposta questo", "action": "move", "args": {"id": 2}}]},
    {"title": "Dentista", "subtitle": "giovedì 8 gennaio alle 9:30", "buttons": [{"label": "Sposta questo", "action": "move", "args": {"id": 3}}]}]}]
FORMATS = [{"type": "buttons", "buttons": [{"label": "Word", "action": "to", "args": {"id": 1}}, {"label": "PDF", "action": "to", "args": {"id": 2}},
                                           {"label": "Cancella tutto", "action": "to", "args": {"id": 9}, "confirm": "Sicuro?"}]}]


@pytest.mark.parametrize("said,blocks,picked", [
    ("la seconda", EVENTS, 2), ("Il primo.", EVENTS, 1), ("l'ultimo, grazie", EVENTS, 3), ("sposta la terza", EVENTS, 3),
    ("la cena", EVENTS, 2), ("quella di martedì", EVENTS, 1), ("quella con Paolo", EVENTS, 2), ("il dentista di giovedì", EVENTS, 3),
    ("il dentista", EVENTS, None), ("la quinta", EVENTS, None), ("il calcetto", EVENTS, None), ("sì", EVENTS, None), ("", EVENTS, None),
    ("che tempo fa domani", EVENTS, None), ("la cena spostala a domenica alle nove di sera", EVENTS, None),
    ("PDF", FORMATS, 2), ("in Word, per favore", FORMATS, 1), ("cancella tutto", FORMATS, None), ("la seconda", [], None),
])
def test_a_word_picks_among_what_mingo_showed(said, blocks, picked):
    button = context.choice(said, blocks)
    assert (button and button["args"]["id"]) == picked


@pytest.mark.parametrize("text,asks", [
    ("Quale sposto?", True), ("A quando lo sposto? Dimmi il giorno o l'ora, per esempio «sposta il dentista a giovedì alle 11».", True),
    ("Non so ancora quali fare in «Desktop» (le cartelle): dimmi i nomi, per esempio «crea le cartelle storia e inglese».", True),
    ("In che formato lo converto? Per esempio: «converti il contratto in pdf».", True), ("Per il meteo mi serve la città. Dimmi dove abiti.", True),
    ("Ho spento il Wi-Fi. Per riaccenderlo dimmi «accendi il Wi-Fi».", False), ("Fatto.", False),
    ("Non ho ancora trascritto niente: dimmi «trascrivi la lezione» quando inizia.", False),
    ("Ti chiamo Anna. Se preferisci un altro modo, dimmi per esempio «chiamami Anna».", False),
])
def test_when_mingo_asks(text, asks):
    assert context.asks(text) is asks


@pytest.mark.parametrize("text,wants", [
    ("Spengo il PC adesso? Salva prima il lavoro aperto.", True), ("Svuoto il Cestino? I file dentro spariranno per sempre.", True), ("Lo tolgo?", True),
    ("Ho trovato 4 doppioni.", False), ("Ho cercato «chi è Garibaldi?» su Google.", False)])
def test_when_yes_is_an_answer(text, wants):
    assert context.wants_yes(text) is wants


@pytest.mark.parametrize("said", ["va bene", "sì, va bene", "ok"])
def test_va_bene_to_a_question_with_an_explanation_presses_it(said, monkeypatch):
    """«Ok, spengo il PC», said, and nothing done: the «?» was not at the end."""
    from mingo.core.answer import btn, reply
    from mingo.core.assistant import Assistant

    a, done = Assistant(), []
    sure = {"type": "buttons", "buttons": [btn("Spegni adesso", "off", {}, "danger")]}
    a.act_off = lambda: done.append("off") or reply("Lo spengo.")
    monkeypatch.setattr(a, "_answer", lambda text: reply("Spengo il PC adesso? Salva prima il lavoro aperto.", sure, kind="warn"))
    a.handle("spegni il pc")
    a.handle(said)
    assert done == ["off"]
    a.handle("spegni il pc")
    a.handle("no, lascia stare")
    assert done == ["off"]


def test_the_few_choices_are_read_out():
    assert context.read_out(EVENTS[:1]) == ""  # two of them have the same name
    assert context.read_out([{"type": "list", "items": EVENTS[0]["items"][:2]}]) == "Dentista o Cena da Paolo?"
    assert context.read_out(FORMATS) == "Word o PDF?"
    assert context.read_out([{"type": "buttons", "buttons": [{"label": "Sì"}, {"label": "No"}]}]) == ""


def _shows(a, monkeypatch, answer: dict):
    """Mingo answers this to the first request; the buttons pressed after it, and what is understood as a request."""
    pressed, asked = [], []
    monkeypatch.setattr(a, "_answer", lambda text: asked.append(text) or answer)
    monkeypatch.setattr(a, "act", lambda name, args: pressed.append((name, args)) or {"text": "Fatto.", "blocks": [], "kind": "ok"})
    a.handle("sposta l'appuntamento")
    return pressed, asked


def test_the_answer_to_quale_presses_its_button(monkeypatch):
    a = Assistant()
    pressed, asked = _shows(a, monkeypatch, {"text": "Quale sposto?", "blocks": EVENTS, "kind": "info"})
    a.handle("la seconda")
    assert pressed == [("move", {"id": 2})] and len(asked) == 1 and a.conversation.turns[-1]["did"] == "move"
    a.handle("la seconda")  # the question is answered: a new request
    assert len(pressed) == 1 and len(asked) == 2


def test_what_is_only_shown_is_not_pressed(monkeypatch):
    a = Assistant()
    pressed, asked = _shows(a, monkeypatch, {"text": "Ecco gli appuntamenti:", "blocks": EVENTS, "kind": "info"})
    a.handle("la cena")
    assert not pressed and len(asked) == 2


def test_ok_after_an_answer_that_asks_nothing_does_nothing(monkeypatch):
    a = Assistant()
    pressed, _ = _shows(a, monkeypatch, {"text": "Ho trovato il file.", "kind": "ok", "blocks": [{"type": "buttons", "buttons": [
        {"label": "Apri", "action": "open_file", "args": {}, "style": "primary", "confirm": None}]}]})
    a.handle("ok perfetto")
    assert not pressed
    a.handle("sposta l'appuntamento")
    a.handle("sì vai")
    assert pressed == [("open_file", {})]


def test_a_missing_word_is_put_in_the_request_before(monkeypatch):
    a, asked, ran = _mingo(monkeypatch, "ricordami di comprare il pane alle sei")
    a.conversation.add("crea una cartella sul desktop", {"text": "Non so ancora quali fare: dimmi i nomi."}, "make_folders")
    a.handle("vacanze")
    assert "«vacanze»" in asked[0] and "crea una cartella" in asked[0]
    a.conversation.add("come sta il pc", {"text": "Bene. Cosa facciamo?"}, "chat")  # the chat has the conversation anyway
    a.handle("il gelato al limone")
    assert len(asked) == 1


def test_a_reminder_without_the_hour_asks_it():
    a = Assistant()
    first = a.handle("ricordami di chiamare Luca")
    assert first["text"].startswith("Me lo segno: «chiamare Luca». Quando te lo ricordo?") and "ask" not in first
    assert a.handle("domani alle 9")["text"].endswith("ti ricordo: chiamare Luca.")
    assert [r["text"] for r in a.state["everyday"]["reminders"].pending()] == ["chiamare Luca"]
    a.handle("ricordami di pagare la bolletta")
    assert a.handle("che ore sono")["text"].startswith("Sono le")  # another request: nothing is lost, it is in the notes
    assert "?" not in a.handle("ricordati che la chiave è sotto il vaso")["text"]  # a thing to know, not to do


@pytest.mark.parametrize("said", ["no, cancellalo", "annulla", "anzi non segnarlo", "me lo togli?", "ho sbagliato, elimina",
                                  "lascia stare", "ho cambiato idea, annullalo"])
def test_right_after_an_action_its_annulla_can_be_said(said):
    """«domani alle 10 ho il dentista» › «no, cancellalo»: the button of that answer, not the last file operation."""
    a = Assistant()
    pressed = []
    a.act_agenda_delete = lambda **args: pressed.append(args) or {"text": "tolto"}
    answer = a.handle("domani alle 10 ho il dentista")
    button = next(b for block in answer["blocks"] for b in block["buttons"] if b["label"] == "Annulla")
    assert a.handle(said)["text"] == "tolto" and pressed == [button["args"]]
    assert a.undo_button is None  # once: a second «annulla» is about something else


@pytest.mark.parametrize("said", ["cancella la cena di sabato", "elimina il file bolletta", "no, alle 16", "ho sbagliato password",
                                  "come faccio a cancellarlo?", "togli il muto", "scusa, che ore sono?"])
def test_another_request_does_not_undo(said):
    a = Assistant()
    a.act_agenda_delete = lambda **args: pytest.fail("undone, and nobody said so")
    a.handle("domani alle 10 ho il dentista")
    a.handle(said)


@pytest.mark.parametrize("said, done", [
    ("cancellala", True), ("ok cancellala", True), ("sì, elimina", True), ("sì", True), ("no", False), ("no, non cancellarla", False),
    ("no, lasciala", False), ("annulla", False), ("lascia stare", False)])
def test_cancellala_after_lo_tolgo_is_a_yes(said, done):
    a, gone = Assistant(), []
    a.act_agenda_delete = lambda **args: gone.append(args) or {"text": "tolto"}
    asked = {"text": "In agenda c'è **Riunione**, lunedì alle 10:00. Lo tolgo?", "blocks": [
        {"type": "buttons", "buttons": [{"label": "Sì, toglilo", "action": "agenda_delete", "args": {"id": 1}, "style": "danger"}]}]}
    a.rules_answer = a._answer
    a._answer = lambda text: asked
    a.handle("che impegni ho lunedì")
    a._answer = a.rules_answer
    a.handle(said)
    assert bool(gone) is done


def test_the_order_said_again_is_a_yes(monkeypatch):
    monkeypatch.setattr("mingo.tools.pcdo.IS_WINDOWS", True)
    for said, off in (("sì, spegni", True), ("sì, spegnilo", True), ("sì, spegni il pc", True), ("no, non spegnerlo", False)):
        a, pressed = Assistant(), []
        a.act_power = lambda **args: pressed.append(args) or {"text": "ok"}
        a.handle("spegni il computer")
        a.handle(said)
        assert bool(pressed) is off, said


@pytest.mark.parametrize("asked, said, yes", [
    ("Lo sposto a giovedì alle 10:00?", "spostala", True), ("Lo sposto a giovedì alle 10:00?", "sì, spostalo pure", True), ("Lo sposto a giovedì?", "spostala a venerdì", False),
    ("Spengo il PC adesso?", "spegni la musica", False), ("Spengo il PC adesso?", "sì, annulla", False), ("Segno in agenda: Dentista?", "sì, cancellalo", False),
    ("Metto in ordine i Download?", "sì, riordinali", True), ("Lo converto in PDF?", "convertilo", True), ("Lo tolgo?", "sì, lascialo", False),
    ("Lo tolgo?", "sì, annullala", True), ("Lo tolgo?", "annulla", False), ("Segno in agenda: Dentista?", "sì, annullalo", False)])
def test_the_verb_of_the_question_is_a_yes(asked, said, yes):
    assert context.says_again(router.normalize(said), asked) is yes


@pytest.mark.parametrize("asked, words, told", [
    ("cancella la piscina", "Ho cancellato l'appuntamento alla piscina. Ora non sarà più nella tua agenda.", True), ("facciamo un'ora dopo", "Ok, ho aggiornato: la piscina è alle 19.", True),
    ("mettila in rosso", "Fatto! Ora è in rosso.", True), ("avvisa Marta", "Certo, ti avviserò io quando risponde.", True), ("falla durare due ore", "È stata spostata alle 20.", True),
    # nothing is said to be done
    ("chi era Garibaldi?", "Era un generale. È stato chiamato eroe dei due mondi.", False), ("scrivi a Luca che la cena è venerdì", "Ciao Luca, ho spostato la cena a venerdì.", False),
    ("hai spento il bluetooth?", "Sì, ho spento il Bluetooth.", False), ("mi sento solo", "Ho capito, mi dispiace.", False), ("racconta una barzelletta", "Un signore dice: ho chiuso la porta!", False)])
def test_words_that_say_something_was_done(asked, words, told):
    assert context.claims(words, asked) is told


def test_what_the_ai_only_says_it_did_is_done_or_told(monkeypatch):
    """«Ho cancellato l'appuntamento», and it was still in the agenda."""
    a = Assistant()
    a.do_chat = lambda text: {"text": "Ok, ho aggiornato tutto."}
    read = []
    monkeypatch.setattr(a, "_llm_route", lambda text, with_context=False, act=False: read.append((text, with_context, act)))
    out = a._run(Intent("chat"), "mettila in rosso")
    assert read == [("mettila in rosso", True, True)] and "non lo so ancora fare" in out["text"]


def test_annulla_answers_what_mingo_asked(monkeypatch):
    monkeypatch.setattr("mingo.tools.pcdo.IS_WINDOWS", True)
    a = Assistant()
    a.act_undo = lambda id: {"text": "annullato"}
    a.log.recent = lambda n=10: [{"id": 7, "undoable": True, "ts": 0, "summary": "Ho riordinato Download"}]
    a.handle("spegni il computer")
    assert a.handle("annulla")["text"].startswith("Va bene, non lo faccio")  # it was only asked
    for yes in ("sì", "annulla"):
        assert "La annullo?" in a.handle("annulla")["text"]
        assert a.handle(yes)["text"] == "annullato"
    a.handle("annulla")
    assert a.handle("no, lascia stare")["text"].startswith("Va bene, non lo faccio")
    a.handle("crea sul desktop un file nota.txt con scritto ciao")  # its button is «Apri»: nothing was asked
    assert "non lo faccio" not in a.handle("no, cancellalo")["text"]
