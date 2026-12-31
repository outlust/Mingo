"""What is said aloud to nobody (packages/everyday/aloud.py): the questions Mingo may answer by itself, and what it may
offer to do. The phrases it must leave alone are the most: for who is there, about the person's own things, said for the
sake of saying."""
import pytest

from mingo.packages.everyday import aloud
from mingo.understanding import context


@pytest.mark.parametrize("words,asked", [
    ("Ma quanto è alto il Monte Bianco?", "Quanto è alto il Monte Bianco?"),
    ("Boh. Chissà quanti abitanti ha Padova.", "Quanti abitanti ha Padova?"),
    ("Mi chiedo chi abbia inventato la pizza.", "Chi abbia inventato la pizza?"),
    ("Non mi ricordo più chi ha inventato il telefono.", "Chi ha inventato il telefono?"),
    ("In che anno è caduto il muro di Berlino? Boh.", "In che anno è caduto il muro di Berlino?"),
    ("Qual è la capitale dell'Australia?", "Qual è la capitale dell'Australia?"),
    ("Quanti abitanti ha Padova?", "Quanti abitanti ha Padova?"),
    ("Chi ha scritto Pinocchio?", "Chi ha scritto Pinocchio?"),
    ("Che cos'è l'inflazione?", "Che cos'è l'inflazione?"),
    ("Ma i pinguini volano?", "I pinguini volano?"),
])
def test_a_general_question(words, asked):
    assert aloud.question(words) == asked and aloud.for_everybody(asked)


@pytest.mark.parametrize("words", [
    # for who is there, or on the phone
    "A che ora arrivi?", "Dove abitate?", "Perché piangi?", "Ma quanto sei alto?", "Vuoi un caffè?", "Scusi, quanto viene?", "Da voi piove?",
    "Quanto fa sette per otto? Dai, la sai.", "Sai chi ha vinto?", "Mamma, quanto è alto il Monte Bianco?",
    # the person's own
    "Dove ho messo le chiavi?", "Perché non mi chiama?", "Cosa mangiamo?", "Quando scade la mia patente?", "Quando arriva Luca?",
    "Quanti anni ha Giulia?", "Quanti anni compie mia nonna?", "Dove sono i miei occhiali?", "A che ora devo uscire?",
    # what is there
    "Cos'è questo rumore?", "Dov'è il telecomando?", "Quanto costa questo?", "Chi è quello lì?",
    # for the sake of saying
    "Ma perché mai?", "Chi me lo fa fare?", "E io che ne so?", "Ma quanto è bello?", "Dove andremo a finire?", "Che senso ha?", "E allora?",
    "Quanto costa vivere, eh?", "Come mai?", "Quanto?",
    # no question at all
    "Quando piove il traffico impazzisce.", "Lo so che ore sono.", "Il Monte Bianco è alto quasi cinquemila metri.", "Quanto piove!",
    # somebody else's
    "E lui mi fa: ma quanto è alto il Monte Bianco?", "Le ho detto: ma che ore sono?",
    # health, and what nobody knows yet
    "Quante gocce di tachipirina si danno a un bambino?", "Chi vincerà il campionato?",
    "", "?", "…", "🎉?", "\x00 chi ?",
])
def test_not_for_mingo(words):
    asked = aloud.question(words)
    assert asked is None or not aloud.for_everybody(asked)


NAMED = ["Quanti anni ha {}?", "Chi è {}?", "Chi era {}?", "Quando è nato {}?", "Dove abita {}?", "Quanto guadagna {}?", "Com'è morto {}?", "Cosa ha detto {}?",
         "Chi è la {}?", "Quanto è alto il {}?", "Con chi sta la {}?", "Qual è il numero di {}?", "Come va con {}?", "Quanto ha speso {} per la macchina?"]


@pytest.mark.parametrize("name", ["Bianchi", "Zanella", "Ghirardello", "Marta Ghirardello", "Kevin", "Samira Haddad", "De Santis", "Gianni Morandi", "Garibaldi"])
def test_a_person_never_goes_on_the_internet(name):
    """Not even a famous one: the AI took invented names for famous. A surname alone neither, nor a name nobody has listed."""
    for frame in NAMED:
        asked = aloud.question(frame.format(name))
        assert asked is None or not aloud.for_everybody(asked), asked


@pytest.mark.parametrize("words,asked", [
    ("Ma quanto è alto il Monte Bianco!", "Quanto è alto il Monte Bianco?"),
    ("Dove si trova il Kilimangiaro.", "Dove si trova il Kilimangiaro?"),
    ("Quando piove il traffico impazzisce.", None),
    ("Quanta neve in Trentino!", None),
])
def test_a_question_without_its_mark(words, asked):
    assert aloud.question(words) == asked


@pytest.mark.parametrize("words", ["Quanto costa l'idraulico turri?", "Quanto pesa fra caroli?", "Quanto ha speso il pasetto?",
                                   "Di chi è l'indirizzo info-chiocciolaghirardello.it?"])
def test_a_surname_written_small_does_not_go_either(words):
    asked = aloud.question(words)
    assert asked is None or not aloud.for_everybody(asked)


def test_a_place_is_no_person_but_where_a_person_is_expected():
    assert not aloud.somebody("Quanti abitanti ha Ferrara?") and not aloud.somebody("Quanto dista Ferrara da Bologna?")
    assert not aloud.somebody("Chi è il Presidente della Repubblica?") and aloud.somebody("Chi è il Presidente Ferrara?")
    assert aloud.somebody("Quanti anni ha Ferrara?") and aloud.somebody("Quanto è alto il Ferrara?") and aloud.somebody("quanti anni ha rossi?")


def test_without_capitals_a_name_would_not_be_seen():
    asked = aloud.question("quanto è lungo il po")
    assert asked == "quanto è lungo il po?" and not aloud.for_everybody(asked)  # «che ore sono» is answered all the same


class Brain:
    def __init__(self, **sure):
        self.sure = sure

    def next_token(self, system, user, start):
        assert system == aloud.JUDGE
        return {k.strip("_"): v for k, v in self.sure.items()}


def test_the_ai_must_be_sure():
    ask = "Quanto è alto il Monte Bianco?"
    assert aloud.general(Brain(_1=0.99, _0=0.01), ask)
    assert not aloud.general(Brain(_1=0.6, _0=0.4), ask) and not aloud.general(Brain(_2=0.9), ask)  # an answer that is none of the two


@pytest.mark.parametrize("words,yes,no", [
    ("Sì.", True, False), ("Sì, grazie.", True, False), ("Ok, va bene.", True, False), ("Eh sì, segnalo.", True, False), ("si", True, False),
    ("No.", False, True), ("No no, lascia stare.", False, True), ("No, grazie.", False, True), ("Non serve.", False, True),
    ("Sì ma domani non posso.", False, False), ("No, alle sei.", False, False), ("Grazie.", False, False), ("Allora ciao.", False, False),
])
def test_yes_and_no_are_the_whole_phrase(words, yes, no):
    assert bool(context.AGREES.fullmatch(words)) is yes and bool(context.REFUSES.fullmatch(words)) is no


def test_be_quiet():
    assert all(aloud.HUSH.search(w) for w in ("Zitto!", "Ma stai zitto.", "Non ce l'avevo con te.", "Basta.", "Non parlavo con te", "Chi ti ha chiesto niente?"))
    assert not any(aloud.HUSH.search(w) for w in ("Basta il pane?", "Grazie.", "Ho una fame.", "Non ce l'ho."))


@pytest.mark.parametrize("words,asked", [
    ("Ma perché non si sente niente?", "Ma perché non si sente niente?"), ("Uffa, questo computer è lentissimo.", "Uffa, questo computer è lentissimo."),
    ("La stampante non va.", "La stampante non va."), ("Il mio computer si è bloccato di nuovo.", "Il mio computer si è bloccato di nuovo."),
    ("Non trovo più il file della tesi.", "trova il file della tesi."), ("Ma dov'è finita la foto di Natale?", "trova la foto di Natale?"),
])
def test_a_trouble_of_this_pc(words, asked):
    assert aloud.complaint(words) == asked


@pytest.mark.parametrize("words", [
    "Il telefono è lentissimo.", "La lavatrice non funziona.", "Il campanello non suona.",  # another thing
    "Ieri non andava internet.", "Prima non si sentiva niente, adesso va.", "Se si blocca domani chiami il tecnico.",  # another time
    "Il computer di mio cognato è lentissimo.", "In ufficio la stampante non va mai.", "Il tuo computer è lento?",  # somebody else's
    "Non trovo le chiavi.", "Non trovo parcheggio.", "Ho comprato una stampante nuova.", "Internet va, tranquillo.", "Che lentezza, questo film.", "",
])
def test_no_trouble(words):
    assert aloud.complaint(words) is None


@pytest.mark.parametrize("words,asked", [
    ("Devo ricordarmi di comprare il latte.", "ricordami di comprare il latte"),
    ("Oddio, non devo dimenticarmi di disdire l'abbonamento!", "ricordami di disdire l'abbonamento"),
    ("Domani devo chiamare l'idraulico.", "Domani  ricordami di chiamare l'idraulico"),
    ("Stasera devo mettere fuori la spazzatura.", "Stasera  ricordami di mettere fuori la spazzatura"),
])
def test_a_thing_not_to_forget(words, asked):
    assert aloud.to_remember(words) == asked


@pytest.mark.parametrize("words", [
    "Domani devo andare a lavorare.", "Devo andare in bagno.", "Devo comprare il latte.", "Domani non devo andare in posta.",  # nothing to be reminded of
    "Devi ricordarti di chiamare la nonna.", "Domani devi pagare la bolletta.", "Marco domani deve chiamare l'idraulico.",  # not the person
    "Dovevo comprare il latte e me ne sono dimenticato.", "Mi ricordo quando andavamo al mare.", "Ricordiamoci che siamo in tanti.",
    "Se domani devo chiamare l'idraulico è un problema.", "Domani devo chiamare la banca?", "",
])
def test_nothing_to_remember(words):
    assert aloud.to_remember(words) is None
