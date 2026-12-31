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


@pytest.mark.parametrize("jobs, true, false", [
    ({"always_listen": False}, "SPENTO", "ACCESO"),
    ({"always_listen": True, "chime_in": False}, "ACCESO", "internet solo la domanda"),
    ({"always_listen": True, "chime_in": True}, "internet solo la domanda", "SPENTO"),
])
def test_the_ai_is_told_whether_the_microphone_is_open(jobs, true, false):
    """Asked «lo sai cosa dico a mio marito?» it made the answer up."""
    from mingo.packages import conversation

    a = Assistant()
    a.settings.jobs.update({**jobs, "web_answers": False})
    seen = []
    a.llm.chat = lambda system, user, *args, **more: seen.append(user) or "va bene"
    conversation.do_chat(a, "ma lo sai cosa dico a mio marito?")
    conversation.do_chat(a, "chi era Garibaldi?")
    assert true in seen[0] and false not in seen[0] and "microfono" not in seen[1]


@pytest.mark.parametrize("answer, letter", [
    ("Oggetto: ritardo\n\nBuongiorno Carla,\n\narrivo tardi.\n\nUn saluto", True),
    ("Gentile dottor Bianchi,\nle scrivo per la visita.", True), ("Ciao Marco,\nva bene.", True),
    ("Ciao! Come posso aiutarti?\nDimmi pure.", False), ("Garibaldi era un generale,\nnato a Nizza.", False),
    ("Non posso mandare una mail: apri la tua posta e scrivi a Carla.", False),
])
def test_a_letter_on_the_screen_is_said_not_sent(answer, letter):
    """«Manda una mail a Carla»: the AI only writes it, and nobody said it had not gone."""
    from mingo.packages import conversation

    a = Assistant()
    a.settings.jobs["web_answers"] = False
    a.llm.chat = lambda *args, **more: answer
    said = conversation.do_chat(a, "manda una mail a Carla che arrivo tardi")
    assert said["text"] == answer and ("non l'ho mandato" in str(said["blocks"])) == letter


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


@pytest.mark.parametrize("text", [
    "la lavatrice fa un rumore strano",
    "la caldaia fa un rumore strano, chi devo chiamare",
    "sai cucinare la pasta e fagioli?",
])
def test_things_outside_the_pc_get_a_kind_word(text):
    r = Assistant().handle(text)
    assert r["text"].startswith("Io mi occupo del computer"), text


def test_good_news_and_privacy():
    a = Assistant()
    assert a.handle("mio nipote si sposa a maggio sono tanto contenta")["text"].startswith("Che bella notizia!")
    assert a.handle("ma tu leggi le mie cose? mandi tutto su internet?")["text"].startswith("No: tutto resta")
    assert a.handle("zxqv blorp frammi")["text"].startswith("Non ho capito")  # nonsense is still not understood
    assert a.handle("e se non lo è cosa devo fare?")["text"].startswith("Non ho capito")  # a follow-up, not chit-chat


@pytest.mark.parametrize("text", ["a domani", "ciao, a lunedì", "vado a casa, ci sentiamo domani", "per oggi basta così, a presto",
                                  "adesso vado a dormire, a domani"])
def test_a_goodbye_with_a_day_is_no_appointment(text):
    """«vado a letto, a domani» was written in the agenda (2026-12-25)."""
    assert route(text).name == "greeting", text


def test_goodbye_is_answered_as_a_goodbye():
    assert Assistant().handle("ci vediamo domani")["text"].startswith("A presto")
    assert route("vado a letto presto, domani alle 8 ho il treno").name == "agenda_add"  # with a time and a thing it is one


def test_how_something_else_works_is_not_the_help():
    assert route("come funzioni?").name == route("come funziona questo programma?").name == "help"
    for text in ("come funziona il bancomat?", "come funziona la dichiarazione dei redditi?"):
        assert route(text) is None or route(text).name != "help", text
