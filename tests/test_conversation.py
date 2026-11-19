import pytest

from mingo.core.assistant import Assistant
from mingo.understanding.router import route


@pytest.mark.parametrize("text", [
    "no lascia stare non svuotare il cestino",
    "no aspetta non svuotare il cestino che ci sono le foto che ho buttato per sbaglio",
    "il wifi non lo staccare che sennò non mi funziona più niente",
    "il bluetooth lascialo acceso che ci ho le cuffie",
    "mia figlia dice che devo riavviare il computer per gli aggiornamenti ma adesso no",
    "no no lascia stare non spegnere niente",
    "non cancellare niente ti prego ci sono le foto dei nipoti",
    "mio marito non vuole che tocco il computer, tu non fare niente eh",
    "non toccare il uai fai eh, che poi non so più rimetterlo",
    "ieri ho detto spegni ma oggi no, oggi lo lascio acceso",
])
def test_saying_what_not_to_do_never_acts(text):
    assert route(text).name == "dont_act", text


@pytest.mark.parametrize("text,name", [
    ("svuota il cestino", "pc_do"),
    ("il cestino non si svuota", "fix_pc"),
    ("il wifi non va", "fix_pc"),
    ("non spegnere il computer che sto scrivendo", "pc_do"),  # cancels a planned shut down
])
def test_real_requests_stay_requests(text, name):
    assert route(text).name == name, text


def test_dont_act_answers_kindly():
    r = Assistant().handle("non svuotare il cestino che c'è roba che mi serve")
    assert r["text"].startswith("Va bene, non tocco niente") and "non cancello mai" in r["text"]


@pytest.mark.parametrize("text,name", [
    ("grazie sei stato bravissimo", "thanks"),
    ("grazie Mingo sei stato bravissimo", "thanks"),
    ("ok", "thanks"),
    ("buongiorno caro, come stai oggi?", "how_are_you"),
    ("buonanotte mingo, vado a dormire", "greeting"),
    ("aiuto", "help"),
    ("grazie, ora metti in ordine Download", "organize"),
    ("ciao, trovami il pdf del contratto", "find_file"),
])
def test_kind_words_said_in_many_ways(text, name):
    assert route(text).name == name, text


def test_goodnight_is_a_goodnight_not_a_sleep():
    assert Assistant().handle("buonanotte mingo, vado a dormire")["text"].startswith("Buonanotte")


def test_help_only_when_asked_first():
    assert route("mio nipote deve studiare le frazioni, me le spieghi così lo aiuto?") is None or \
        route("mio nipote deve studiare le frazioni, me le spieghi così lo aiuto?").name != "help"
