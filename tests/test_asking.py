"""The way a request is asked, apart from what it asks (mingo/understanding/asking.py), and several requests in one
sentence (router.route_many). Measured: docs/piani/modelli-specifici.md, «La forma della richiesta», 2026-12-03."""
import time

import pytest

from mingo.core.assistant import Assistant
from mingo.understanding import asking, classifier, context, router


@pytest.mark.parametrize("said, order", [
    # «puoi…», «potresti…», «ti dispiacerebbe…»: a question to you that asks
    ("potresti cercarmi la bolletta della luce?", "cerca la bolletta della luce"),
    ("ti dispiacerebbe trovarmi il documento delle tasse?", "trova il documento delle tasse"),
    ("riusciresti a spegnere il wifi?", "spegni il wifi"),
    ("mi faresti la cortesia di alzare la luminosità?", "alza la luminosità"),
    ("mi sai dire che ore sono?", "dimmi che ore sono"),
    ("puoi farmi sapere che tempo fa domani?", "fammi sapere che tempo fa domani"),
    ("ti va di interrogarmi sulla lezione?", "interrogami sulla lezione"),
    ("me lo puoi aprire?", "aprimelo"),
    ("ti puoi ricordare che il codice è 1234?", "ricordati che il codice è 1234"),
    # «vorrei…», «ho bisogno di…», «devi…»: what the person wants
    ("vorrei aprire word", "apri word"),
    ("vorrei abbassare un po' la musica", "abbassa un po' la musica"),
    ("devi bloccare lo schermo", "blocca lo schermo"),
    ("dovresti chiudere excel", "chiudi excel"),
    ("ho bisogno di fare uno screenshot", "fai uno screenshot"),
    ("devi ricordarti che mia figlia arriva il 20", "ricordati che mia figlia arriva il 20"),
    # what is known, seen, learnt: what Mingo does for it
    ("vorrei sapere l'ora", "dimmi l'ora"),
    ("vorrei sapere se domani piove", "se domani piove"),
    ("mi piacerebbe sapere quanti giorni mancano a pasqua", "quanti giorni mancano a pasqua"),
    ("vorrei imparare a fare una videochiamata", "insegnami a fare una videochiamata"),
    ("vorrei vedere le foto", "fammi vedere le foto"),
    # «vorrei che tu…», «ho bisogno che mi…»
    ("vorrei che correggessi il documento della lettera", "correggi il documento della lettera"),
    ("ho bisogno che tu mi trovi le foto del matrimonio", "trova le foto del matrimonio"),
    ("vorrei che ti ricordassi che il dentista si chiama Ferrari", "ricordati che il dentista si chiama Ferrari"),
    ("avrei bisogno che mi ricordassi di innaffiare le piante alle 8", "ricordami di innaffiare le piante alle 8"),
    # «mi trovi…?», «me la apri…?», «mi apriresti…?»
    ("mi trovi il contratto dell'affitto?", "trova il contratto dell'affitto"),
    ("me la apri la cartella dei documenti?", "apri la cartella dei documenti"),
    ("me lo alzi un po' il volume?", "alza un po' il volume"),
    ("mi ricorderesti tra mezz'ora di spegnere il forno?", "ricordami tra mezz'ora di spegnere il forno"),
    ("mi dici l'ora?", "dimmi l'ora"),
    ("mi faresti uno screenshot?", "fammi uno screenshot"),
    ("lo puoi chiudere?", "chiudilo"),
    ("apriresti la calcolatrice?", "apri la calcolatrice"),
    ("non è che mi trovi la bolletta del gas?", "trova la bolletta del gas"),
    # the infinitive alone, as typed in a search box
    ("cercare il file della tesi", "cerca il file della tesi"),
    ("aumentare la luminosità", "aumenta la luminosità"),
    # polite words and a second sentence stay as they are; the «?» of the way of asking goes with it
    ("per piacere, mi trovi la cartella delle vacanze?", "per piacere, trova la cartella delle vacanze"),
    ("ci sono dei file doppi? me li trovi?", "ci sono dei file doppi? trovameli"),
    ("ti volevo chiedere: che giorno è il 25 aprile?", "che giorno è il 25 aprile?"),
    # an order not to: as the rules know it
    ("non voglio che apri word", "non aprire word"),
    ("non devi cancellare niente", "non cancellare niente"),
])
def test_the_way_of_asking_becomes_the_order(said, order):
    assert asking.as_order(said) == order


@pytest.mark.parametrize("said", [
    "ti ricordi come si chiama il dentista?",  # what Mingo remembers, not «ricordati»
    "devo spegnere il computer ogni sera?",  # a question to know
    "devo mandare la foto a mio figlio ma non so come si fa",  # a story: the guide
    "vorrei mandarla a mia figlia ma non so come",
    "sai aprire i file pdf?",  # what Mingo can do
    "spegnere il pc ogni sera fa male?",
    "devo uscire, mi serve l'ombrello?",
    "mi aiuti a cambiare la lingua della tastiera?",  # help to do it oneself: the guide
    "mi chiamo Marco", "chiudi word", "alza il volume", "il computer è lento",
])
def test_what_is_not_asked_another_way_stays(said):
    assert asking.as_order(said) == said


@pytest.mark.parametrize("said, name, detail", [
    ("potresti cercarmi la bolletta della luce di settembre?", "find_file", None),
    ("mi trovi il contratto dell'affitto?", "find_file", None),
    ("vorrei che mi trovassi il file della banca", "find_file", None),
    ("potresti aprirmi la cartella download?", "pc_do", "open_folder"),
    ("puoi accendere il bluetooth?", "pc_do", "bluetooth_on"),  # was «the bluetooth is broken»
    ("riusciresti a spegnere il wifi?", "pc_do", "wifi_off"),  # was «internet is broken»
    ("mi porti sul sito delle poste?", "open_site", None),
    ("vorrei aprire word", "pc_do", "open_app"),  # was a search for a file called «word»
    ("potresti svuotare il cestino?", "pc_do", "empty_bin"),  # was the guide; it still asks before emptying
    ("mi abbassi il volume?", "pc_do", "volume_down"),
    ("mi chiuderesti chrome per favore?", "close_program", None),
    ("vorrei che ti ricordassi che il dentista si chiama Ferrari", "remember_fact", None),
    ("mi ricorderesti tra mezz'ora di spegnere il forno?", "reminder", None),
    ("vorrei sapere l'ora", "time", None),
    ("potresti dirmi quanto fa 350 diviso 7?", "calc", None),
    ("mi spiegheresti cosa significa la parola spread?", "explain", None),
    ("ti va di interrogarmi su quello che abbiamo fatto oggi a lezione?", "quiz_start", None),
    ("puoi smettere di trascrivere?", "live_stop", None),
    ("voglio togliere quel programma dei giochi che ha messo il nipote, occupa spazio", "howto", "uninstall"),
])
def test_asked_another_way_is_understood_as_the_order(said, name, detail):
    intent = router.route(said)
    assert intent is not None and intent.name == name, intent
    if detail:
        assert detail in intent.args.values()


def test_what_the_person_said_is_kept_as_said():
    assert router.route("potresti cercarmi la bolletta della luce di settembre?").args["query"] == \
        "la bolletta della luce di settembre"
    assert router.route("vorrei che ti ricordassi che il dentista si chiama Ferrari").args["fact"] == \
        "il dentista si chiama Ferrari"


@pytest.mark.parametrize("said", [
    "non voglio che apri word", "non voglio che spegni il computer", "non devi alzare il volume",
    "non aprire word", "non vorrei che cancellassi niente",
    "non voglio che fai uno screenshot", "non leggere il file", "non mandare la foto sul telefono",
])
def test_an_order_not_to_does_nothing(said):
    intent = router.route(said)
    assert intent is not None and intent.name in ("dont_act", "pc_do") and \
        intent.args.get("action") in (None, "shutdown_cancel"), intent


@pytest.mark.parametrize("said", [
    "mia figlia mi ha detto di spegnere il computer la sera", "mio figlio vorrebbe che spegnessi il computer",
    "devo spegnere il computer ogni sera?", "è meglio spegnere il computer o lasciarlo acceso di notte?",
    "non voglio che spegni il computer",
])
def test_never_switched_off_by_the_way_of_asking(said):
    for intent in [router.route(said), *router.route_many(said)]:
        assert intent is None or intent.args.get("action") not in ("shutdown", "restart", "sleep", "empty_bin")


@pytest.mark.parametrize("said, labels", [
    ("apri spotify e alza il volume", ["pc_do:open_app", "pc_do:volume_up"]),
    ("fai uno screenshot e poi blocca lo schermo", ["pc_do:screenshot", "pc_do:lock"]),
    ("alza il volume, poi apri spotify", ["pc_do:volume_up", "pc_do:open_app"]),
    ("che ore sono e che tempo fa?", ["time", "weather"]),
    ("chiudi chrome e apri word", ["close_program", "pc_do:open_app"]),
    ("dimmi che ore sono e ricordami tra un'ora di uscire", ["time", "reminder"]),
    ("quanto fa 3 per 4 e quanto fa 5 per 6", ["calc", "calc"]),
    # the verb said once is meant for both
    ("alza il volume e la luminosità", ["pc_do:volume_up", "pc_do:brightness_up"]),
    ("spegni il wifi e il bluetooth", ["pc_do:wifi_off", "pc_do:bluetooth_off"]),
    ("apri la calcolatrice e anche word", ["pc_do:open_app", "pc_do:open_app"]),
])
def test_two_requests_in_one_sentence(said, labels):
    assert [classifier.label_of(i) for i in router.route_many(said)] == labels


@pytest.mark.parametrize("said", [
    "ricordami alle 5 di chiamare Anna e di comprare il latte",  # the «e» is part of what is asked
    "ricordami di comprare il pane e il latte",
    "cerca su internet come si fa il pane e come si fa la pizza",
    "segnati che il codice è 4581 e che la password è pippo",
    "cerca il file di mario e luigi",
    "trova la bolletta della luce e del gas",
    "metti in ordine il desktop e i download",  # one request for two folders
    "togli l'audio e il video",  # «togli il video» is not the same kind of request: not «empty a folder»
    "fai uno screenshot e mandalo sul telefono",  # «-lo» is what the first gives: one request
    "ciao mingo e alza il volume",
    "apri word e scrivi una lettera",
    "apri chrome e scrivi ciao",  # «ciao» would go in the window that was in front before Chrome
    "che tempo fa a milano e a roma",
    "spegni il bluetooth e il wifi non va",  # a problem goes on, not «spegni il wifi»
    "alza il volume e lo schermo è nero",
    "è comparsa una schermata blu, poi riavvia il computer",  # not an order to take a screenshot
])
def test_one_request_stays_one(said):
    assert router.route_many(said) == []


@pytest.mark.parametrize("said, label", [
    ("metti in pausa la musica e il video", "pc_do:media_pause"),  # one key: pressed twice the music would start again
    ("torna indietro, annulla l'ultima cosa", "undo_last"),  # one request said twice
])
def test_the_same_request_twice_is_done_once(said, label):
    assert [classifier.label_of(i) for i in router.route_many(said)] == [label]


def test_not_to_say_is_not_to_leave_the_pc_alone():
    intent = router.route("non dire niente a nessuno, il codice è 4581")
    assert intent is None or intent.name != "dont_act"


@pytest.mark.parametrize("said, name", [
    ("cerca chi ha vinto lo scudetto", "web_search"), ("cerca quando apre la posta", "web_search"),
    ("cerca cosa rallenta il computer", "performance"), ("cerca quale cartella occupa più spazio", "space"),
])
def test_a_question_to_look_for_is_the_internet_after_the_pcs_own_checks(said, name):
    assert router.route(said).name == name


def test_two_requests_are_both_done_and_answered_together(monkeypatch):
    core = Assistant.__new__(Assistant)
    done = []
    monkeypatch.setattr(Assistant, "_run", lambda self, intent, text, *more: done.append(intent.args["action"]) or
                        {"text": f"Fatto: {intent.args['action']}.", "blocks": [], "kind": "ok"})
    answer = core._run_many(router.route_many("spegni il wifi e il bluetooth"), "spegni il wifi e il bluetooth")
    assert done == ["wifi_off", "bluetooth_off"]
    assert answer["text"] == "Fatto: wifi_off.\n\nFatto: bluetooth_off." and answer["kind"] == "ok"


def test_the_words_that_join_requests_do_not_lean_on_the_conversation(monkeypatch):
    # after a first answer, «e poi», «e anche» are not «the one from before»: no AI with the conversation, both run
    core = Assistant()
    core.conversation.add("che ore sono?", {"text": "Sono le 10.", "blocks": [], "kind": "info"}, "time")
    monkeypatch.setattr(Assistant, "_llm_route", lambda *a, **k: pytest.fail("the AI was asked"))
    monkeypatch.setattr(Assistant, "llm_if_ready", lambda self: True)
    assert core.handle("quanto fa 12 diviso 4 e poi quanto fa 7 per 8")["text"] == "Fa 3.\n\nFa 56."
    assert core.handle("quanto fa 9 per 9 e anche quanto fa 2 per 2")["text"] == "Fa 81.\n\nFa 4."
    assert asking.unjoined("apri word e anche l'altro") == "apri word | l'altro"  # what is left may lean on it


def test_fast():
    said = ["potresti cercarmi la bolletta della luce di settembre?", "vorrei che mi trovassi il file della banca",
            "me lo alzi un po' il volume?", "chiudi word", "il computer è lento e non so perché"]
    asking.as_order(said[0])
    start = time.perf_counter()
    for _ in range(200):
        for s in said:
            asking.as_order(s)
            asking.splits(s)
    assert (time.perf_counter() - start) / 1000 < 0.001  # under a millisecond a sentence


@pytest.mark.parametrize("favour, question", [  # the same things of the PC, asked to do them and asked to know
    ("mi accendi il bluetooth?", "il bluetooth acceso scarica la batteria?"),
    ("riesci a mettermi le foto in una cartella?", "le foto in una cartella occupano di più?"),
    ("puoi abbassare la luminosità?", "abbassare la luminosità fa bene agli occhi?"),
    ("chiudi chrome, per favore?", "chiudere chrome fa perdere le schede?"),
    ("svuoti il cestino?", "svuotando il cestino recupero spazio?"),
    ("non è che mi alzeresti il volume?", "alzare il volume al massimo rovina le casse?"),
    ("potresti gentilmente riavviare il pc?", "riavviare il pc risolve i problemi?"),
    ("mi faresti la cortesia di togliere i file doppi?", "se tolgo i file doppi perdo qualcosa?"),
    ("domani alle 8 mi svegli?", "la sveglia suona anche con il pc spento?"),
    ("i pdf me li puoi raggruppare?", "conviene raggruppare i pdf"),
    ("ho il dentista domani alle 9, me lo segni?", "come mai non mi segni gli appuntamenti sul telefono?"),
    ("perché non metti la modalità scura?", "perché la modalità scura stanca meno gli occhi?"),
    ("domani alle 10 ho il dentista, ok?", "il dentista delle 10 è già in agenda?"),
    ("vorrei che mettessi in ordine i download", "vorrei capire se mettere in ordine i download libera spazio"),
    ("mi metti il tema scuro?", "mi chiedevo se il tema scuro stanca meno"),
    ("puoi dare una sistemata alle cose che ho sul desktop?", "dare una sistemata al desktop lo rende più veloce?"),
    ("ti volevo chiedere se mi apri la calcolatrice", "volevo sapere se la calcolatrice è già aperta"),
    ("volevo chiederti se mi alzi il volume", "volevo chiederti se alzare il volume rovina le casse"),
    ("mi chiedevo se potessi mettere i pdf in una cartella", "chissà se i pdf in una cartella occupano meno"),
])
def test_a_favour_is_told_from_a_question_to_know(favour, question):
    assert not router.to_know(favour)
    assert router.to_know(question) and not router.asks(question)


def test_what_is_told_is_not_asked():
    for said in ("ho provato a spostare i pdf in una cartella ma non ci riesco", "mio marito ha messo le foto in una cartella",
                 "mia sorella mette sempre il volume al massimo", "vorrei mettere i pdf in una cartella ma non so come"):
        assert not router.asks(said) and not router.to_know(said), said
    for said in ("orgnaizza i download", "sposta i pdf in una cartella", "tra mezz'ora ricordami la lavatrice", "i pdf mettili in una cartella",
                 "mettere tutti i pdf del desktop insieme in una cartella", "mi serve una cartella per le ricette", "il file del bilancio lo voglio in pdf", "guarda se ci sono errori nella tesina"):
        assert router.asks(said), said  # typos of the voice and of the fingers put right first


# «il cestino è pieno, svuotalo»: the thing first, then an order that has only its pronoun
@pytest.mark.parametrize("said, order", [
    ("il cestino è pieno, svuotalo", "svuota il cestino"),
    ("la calcolatrice, me la apri?", "apri la calcolatrice"),
    ("ho perso il file della tesi, trovamelo", "trova il file della tesi"),
    ("spotify è bloccato, chiudilo", "chiudi spotify"),
    ("il documento che ho scritto ieri, aprimelo", "apri il documento che ho scritto ieri"),
    ("la foto della patente è in heic, me la fai in jpg?", "fammi la foto della patente in jpg"),
    ("la scrivania è un macello, sistemala un po' tu", "sistema la scrivania un po' tu"),
])
def test_the_thing_named_first(said, order):
    assert asking.named_first(asking.as_order(said)) == order


@pytest.mark.parametrize("said", ["mi hanno mandato un file, aprilo",  # which one?
                                  "la mamma ha un cane, portalo fuori", "sei gentile, grazie", "apri word", "che ore sono, scusa?"])
def test_nothing_named_first(said):
    assert asking.named_first(asking.as_order(said)) is None


@pytest.mark.parametrize("said, name, detail", [
    ("la cartella download è piena di roba, sistemala", "organize", "Download"),
    ("word non risponde, chiudilo", "close_program", "word"),
    ("il bluetooth, spegnilo", "pc_do", "bluetooth_off"),
    ("il promemoria della pastiglia, toglilo", "reminders_cancel", None),
    # these take the whole sentence: the code, the day are said first
    ("il codice del cancello è 4581, ricordatelo", "remember_fact", "4581"),
    ("domani alle 10 ho il dentista, segnalo", "agenda_add", "domani alle 10"),
    ("il computer è lento, sistemalo", "performance", None),
])
def test_the_thing_named_first_is_done(said, name, detail):
    intent = router.route(said)
    assert intent.name == name and (detail is None or detail in str(intent.args)), intent
    assert name in ("remember_fact", "agenda_add", "performance") or context.stands_alone(said, intent)
