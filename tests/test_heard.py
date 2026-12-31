import pytest

from mingo.understanding import heard, router


@pytest.mark.parametrize("said, meant", [
    ("ehm trovami la bolletta della luce", "trovami la bolletta della luce"),
    ("Cioè... mingo il blutut non trova le cuffie.", "mingo il bluetooth non trova le cuffie."),
    ("Il maus non va più.", "Il mouse non va più."),
    ("metti in ordine i daunload", "metti in ordine i download"),
    ("il uai fai non va", "il wifi non va"),
    ("come si si scrive schwarzenegger", "come si scrive schwarzenegger"),
    ("Aiuto la u s b non va", "Aiuto la usb non va"),
    ("l audio non va", "l'audio non va"),
    ("non ce connessione", "non c'è connessione"),
    ("il wifi e spento", "il wifi è spento"),
    ("apri tipo crom", "apri chrome"),
    ("per faovre apri word", "per favore apri word"),
    ("ehi mango chiudi spotify", "ehi mingo chiudi spotify"),
    ("trova il file Luca Zanella civi", "trova il file Luca Zanella cv"),  # «CV» said «ci vi»
    ("trova il file Luca Zanella ci vi", "trova il file Luca Zanella cv"),
    ("mandami il ci vi di Giulia", "mandami il cv di Giulia"),
    ("trova il C.V. aggiornato", "trova il cv aggiornato"),
])
def test_what_speaking_adds_is_taken_away(said, meant):
    assert heard.fix(said) == meant


@pytest.mark.parametrize("said", [
    "non sento niente", "che tipo di file è", "crea un file di tipo txt", "si è bloccato chrome",
    "Ascolta la lezione e scrivi tutto", "non ce la faccio", "ciao ciao", "il mango è buono",
    "ci vi siete tutti?", "ci vi porto io",
])
def test_the_words_that_matter_stay(said):
    assert heard.fix(said) == said


@pytest.mark.parametrize("said, meant", [
    ("tra dieci minuti", "tra 10 minuti"), ("alle sette", "alle 7"), ("quanto fa trentasette per dodici", "quanto fa 37 per 12"),
    ("calcola il dieci per cento di ottanta", "calcola il 10 per cento di 80"), ("duemilaventisei", "2026"),
    ("sei sicuro", "sei sicuro"), ("alle sei", "alle 6"), ("grazie mille", "grazie mille"), ("un file", "un file"),
])
def test_numbers_in_letters(said, meant):
    assert heard.numbers(said) == meant


@pytest.mark.parametrize("said, intent", [
    ("ehm, il uai fai è spento", "fix_pc"), ("Il maus non va più.", "fix_pc"), ("non mi connetto", "fix_pc"),
    ("il pc non suona", "fix_pc"), ("metti a posto le immagini", "organize"), ("quali file sono più pesanti", "space"),
    ("simula un'interrogazione", "quiz_start"), ("Graize mille.", "thanks"), ("metti un timer di cinque minuti", "reminder"),
    ("ehi ehm mango termina edge", "close_program"), ("spiegami cosa è la democrazia", "explain"),
])
def test_spoken_requests_are_understood(said, intent):
    got = router.route(said)
    assert got is not None and got.name == intent, (said, got)


def test_a_new_file_keeps_its_words_as_said():
    got = router.route("crea un file chiamato spesa e scrivi dentro dentro la scatola ci sono i cavi")
    assert got.name == "create_file" and got.args["content"] == "dentro la scatola ci sono i cavi"


@pytest.mark.parametrize("said, problem", [  # as Whisper wrote them on the voice test
    ("Mimbo di wifi spento e non riesco a connettemi", "internet"), ("Lo schermosi e girato al contrario", "display_rotated"),
    ("Prome si è doccato e non risponte", "frozen_app"), ("La chiavetta MSB non si vede", "usb"),
])
def test_what_whisper_really_wrote(said, problem):
    got = router.route(said)
    assert got.name == "fix_pc" and got.args["problem"] == problem, got


@pytest.mark.parametrize("said, meant", [
    ("la vetnola fa rumore", "la ventola fa rumore"), ("Winodws non si aggiorna", "Windows non si aggiorna"),
    ("un timer di cinque minuit", "un timer di cinque minuti"), ("le immagiin please", "le immagini please"),
    ("fa freddo a torino", "fa freddo a torino"),  # a town is not a typo of «tornio»
    ("ricordati che Marco è allergico", "ricordati che Marco è allergico"), ("cosa hai slavato", "cosa hai salvato"),  # a real word, but «salvato» starts a command
    ("fa freddo a tornio", "fa freddo a tornio"), ("la garanzia della lvaatrice", "la garanzia della lavatrice"),
])
def test_two_swapped_letters(said, meant):
    assert heard.swaps(said) == meant


@pytest.mark.parametrize("said, forbidden", [  # a wrong action here would hurt: «non» must never be lost
    ("non alzare il volume", "volume_up"), ("non niente alzare il volume", "volume_up"), ("non spegnere il computer", "shutdown"),
    ("non riavviare il pc", "restart"), ("non svuotare il cestino", "empty_bin"), ("non bloccare il computer", "lock"),
    ("riavvia chrome", "restart"), ("riavvia il router", "restart"), ("chiudi la finestra", "shutdown"),
    ("spegni lo schermo", "shutdown"), ("come si spegne il computer", "shutdown"), ("il computer si spegne da solo", "shutdown"),
    ("ricordami di spegnere il computer alle sei", "shutdown"), ("ho svuotato il cestino per sbaglio", "empty_bin"),
    # found by the elderly-phrases test (docs/piani/modelli-specifici.md)
    ("metti a dormire il bambino", "sleep"), ("metti a dormire il cane", "sleep"),
    ("la televisione ha detto spegni il computer", "shutdown"), ("dove si svuota il cestino", "empty_bin"),
    ("quale tasto blocca il computer", "lock"),
])
def test_never_the_wrong_action(said, forbidden):
    got = router.route(said)
    assert not (got and got.name == "pc_do" and got.args.get("action") == forbidden), (said, got)


def test_stop_a_shutdown_by_saying_not_to():
    assert router.route("non spegnere più il pc").args == {"action": "shutdown_cancel"}
    assert router.route("metti a dormire il computer").args["action"] == "sleep"


@pytest.mark.parametrize("said", ["non svuotare il cestino", "non abbassare la luminosità", "non spegnere il wifi"])
def test_an_order_not_to_do_is_not_a_problem(said):
    got = router.route(said)
    assert got is None or got.name == "dont_act", said  # «Va bene, non tocco niente»: no check, no action


@pytest.mark.parametrize("said, kept", [
    ("non trovo niente nel desktop", "niente"), ("che tipo di file è", "tipo"), ("se niente funziona", "niente"),
    ("non c'è niente da fare", "niente"), ("il tipo strano", "tipo"),
])
def test_pause_words_that_mean_something_stay(said, kept):
    assert kept in heard.fix(said)


def test_vocabulary_is_only_mingos_words():
    words = heard._vocab()
    assert {"stampante", "nevica"} <= words  # read from the rules
    assert not {"builtins", "dataclass", "pycache", "windowserror"} & words  # not Python's names, not the folder


@pytest.mark.parametrize("said, name, action", [  # a double letter written once or the other way round, an order cut in two
    ("abasa il volume", "pc_do", "volume_down"), ("alza il vollume", "pc_do", "volume_up"),
    ("ri avvia il computer", "pc_do", "restart"), ("a pri la calcolatrice", "pc_do", "open_app"),
    ("fami uno screnshot", "pc_do", "screenshot"), ("apri uozzap", "pc_do", "open_app"), ("apri exel", "pc_do", "open_app"),
])
def test_doubles_and_split_orders(said, name, action):
    intent = router.route(said)
    assert intent and (intent.name, intent.args.get("action")) == (name, action), (said, intent)


def test_a_double_letter_never_makes_a_word_mingo_does_not_use():
    assert heard.swaps("trova la fattua del gas") == "trova la fattua del gas"  # not «fatua»
    assert heard.fix("il pane e la pala") == "il pane e la pala" and heard.swaps("la pala e il casello") == "la pala e il casello"
