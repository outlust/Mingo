"""What Mingo does by itself with what is said in the room (everyday package), with the real rules of overheard.py and
aloud.py and the fake ear of test_ambient.py."""
import logging
import time
from datetime import datetime, timedelta

import pytest
from test_ambient import room as fake_room  # noqa: F401 (a fixture: Mingo with «Ascolta sempre» on and a fake ear)
from test_ambient import until

from mingo.packages import everyday
from mingo.packages.everyday import aloud, overheard

RULES = overheard.appointment  # the fixture puts simpler ones in their place


@pytest.fixture
def room(fake_room, monkeypatch):  # noqa: F811
    """room.hear(...): phrases said one after the other, each after what Mingo did; room.calm(): the wait goes by."""
    monkeypatch.setattr(overheard, "appointment", RULES)

    def hear(*phrases):
        time.sleep(0.02)  # the clock of Windows moves every 16 ms: «after» must be after
        fake_room.say(*phrases)
        fake_room.calm()
    fake_room.hear = hear
    fake_room.no = lambda: (time.sleep(0.02), fake_room.press(1))
    return fake_room


def test_after_a_no_it_is_asked_again_only_if_said_from_scratch(room):
    said = "ci vediamo domani alle 15 al bar"
    room.hear(said)
    assert room.asks() == "Segno in agenda: Incontro al bar, domani alle 15:00?"
    room.no()
    room.hear("va bene", "allora alle 15", "che bel tempo")  # only talked about
    assert room.asks() is None
    for _ in range(everyday.AGAIN):
        room.hear(said)
        assert room.asks() and len(room.news()) == 1
        room.no()
    room.hear(said)
    assert room.asks() is None and not room.news()  # enough
    room.hear("ci vediamo domani alle 16 al bar")  # another hour, whole: another question
    assert room.asks() == "Segno in agenda: Incontro al bar, domani alle 16:00?"


def test_an_hour_without_its_day_is_the_next_one(room):
    now = datetime.now()
    room.hear(f"ci vediamo alle {now.hour}:{now.minute:02d} al bar" if now.minute else "ci vediamo alle 15 al bar")
    assert room.asks() is None or "Incontro al bar" in room.asks()  # exactly now: nothing to write down
    soon = now + timedelta(hours=2)
    room.hear(f"ci vediamo alle {soon.hour}:30 al bar")
    assert room.inside().event["start"] > now and room.inside().event["start"] - now < timedelta(days=1, minutes=1)


def test_a_question_nobody_answered_comes_back_when_said_again(room):
    said = "ci vediamo domani alle 15 al bar"
    room.hear(said)
    room.core.island_question["until"] = time.time() - 1  # its thirty seconds are over
    assert room.core.island_view()["kind"] == "idle"
    room.hear("comunque che freddo")
    assert room.core.island_view()["kind"] == "idle"
    room.hear(said)
    assert room.core.island_view()["kind"] == "ask" and len(room.news()) == 1


def test_what_is_already_in_the_agenda_is_said_in_the_island(room):
    said = "ci vediamo domani alle 15 al bar"
    room.hear(said)
    room.press(0)
    room.core.island_question = room.core.island_message = None
    room.hear("ok a domani")
    assert room.core.island_view()["kind"] == "idle"
    room.hear(said)
    assert room.core.island_view()["text"] == "È già in agenda: Incontro al bar, domani alle 15:00."
    assert len(room.events()) == 1 and not room.news() and not room.aloud
    room.core.island_message = None
    everyday._agenda(room.core).delete(room.inside().asked[-1]["saved"])  # taken away: it can be asked again
    room.hear(said)
    assert room.asks() == "Segno in agenda: Incontro al bar, domani alle 15:00?"


def test_another_appointment_of_the_same_day_does_not_take_the_name_of_the_first(room):
    room.hear("domani alle 11 ho il dentista")
    room.press(0)
    room.hear("ci vediamo domani alle 18 al bar")
    assert room.asks() == "Segno in agenda: Incontro al bar, domani alle 18:00?"
    room.press(0)
    room.hear("anzi facciamo alle 19")
    assert room.asks() == "Sposto in agenda: Incontro al bar, a domani alle 19:00?"
    room.press(0)
    assert room.events() == [("Dentista", "11:00"), ("Incontro al bar", "19:00")]


def test_the_ai_that_said_no_looks_again_when_it_is_said_again(room, monkeypatch):
    looks = []
    monkeypatch.setattr(overheard, "agreed", lambda llm, phrases, event: looks.append(1) or (event if len(looks) > 1 else None))
    monkeypatch.setattr(room.core, "llm_if_ready", lambda: type("AI", (), {"status": lambda self: {"chooses": True}})())
    room.hear("ci vediamo domani alle 15 al bar")
    room.hear("certo che fa freddo")
    assert room.asks() is None and looks == [1]
    room.hear("ci vediamo domani alle 15 al bar")
    assert room.asks() and looks == [1, 1]


# ---- what Mingo says first ---------------------------------------------------------------------

class Listens:
    """The big AI that reads what is said in the room: this number, and these words."""

    def __init__(self, n="1", day="domani", hour="alle quattro", name="Caffè con Pina"):
        self.n, self.words, self.asked = n, f'{day}", "ora": "{hour}", "nome": "{name}"', 0

    def status(self):
        return {"chooses": True}

    def next_token(self, system, user, start=""):
        if system != overheard.LISTENS:
            return {"1": 1.0}
        self.asked += 1
        return {self.n: 1.0}

    def chat(self, system, user, **more):
        return self.words


@pytest.fixture
def ai(room, monkeypatch):
    from mingo.engines import background

    ai = Listens()
    monkeypatch.setattr(room.core, "llm_if_ready", lambda: ai)
    monkeypatch.setattr(background, "pc_is_busy", lambda: False)
    return ai


UNREAD = "domani verso le quattro caffettino, la Pina ci tiene"  # the rules make nothing of it


def test_an_agreement_only_the_ai_reads(room, ai):
    assert RULES([UNREAD]) is None
    room.hear(UNREAD)
    assert room.asks() == "Segno in agenda: Caffè con Pina, domani alle 16:00?" and ai.asked == 1
    room.press(0)
    room.hear("che bel tempo", "eh sì")
    assert ai.asked == 1  # once each


def test_a_proposal_is_read_again_with_its_answer(room, ai):
    ai.n = "2"
    room.hear(UNREAD)
    assert room.asks() is None
    ai.n = "1"
    room.hear("volentierissimo")
    assert "Caffè con Pina" in room.asks()


def test_what_the_ai_reads_for_nothing_is_not_asked(room, ai, monkeypatch):
    from mingo.engines import background

    ai.n = "3"
    room.hear(UNREAD, "povera lei")
    room.hear("che si fa con quel tavolo")
    assert room.asks() is None and ai.asked <= 2
    ai.n = "1"
    monkeypatch.setattr(background, "pc_is_busy", lambda: True)
    room.hear("dopodomani verso le cinque caffettino, la Pina ci tiene")
    assert room.asks() is None


def test_no_more_of_its_questions_when_they_are_wrong(room, ai):
    for hour, said in ((3, "tre"), (4, "quattro"), (5, "cinque"), (6, "sei")):
        ai.words = f'domani", "ora": "alle {said}", "nome": "Caffè con Pina"'
        room.hear(f"domani verso le {said} caffettino, la Pina ci tiene")
        assert bool(room.asks()) is (hour < 6), said
        if hour < 6:
            room.no()


def test_only_words_that_were_said_make_the_day_and_the_hour(room, ai):
    now = datetime(2026, 10, 14, 9, 20)  # a Wednesday
    said = ["Allora mercoledì prossimo dal notaio.", "Alle tre e un quarto, mi raccomando."]
    ai.words = 'giovedì", "ora": "alle nove", "nome": "Notaio"'
    assert overheard.read(ai, said, now) is None  # a day nobody said: today would be a guess
    ai.words = 'mercoledì prossimo", "ora": "alle nove", "nome": "Notaio"'  # the hour is the one that was said
    assert overheard.read(ai, said, now) == {"title": "Notaio", "start": datetime(2026, 10, 21, 15, 15), "end": datetime(2026, 10, 21, 16, 15),
                                             "all_day": False, "remind": None, "heard": " ".join(said) + " "}
    ai.words = 'sabato", "ora": "otto e mezza", "nome": "Pizza"'
    assert overheard.read(ai, ["Per le pizze facciamo sabato sera da noi?", "Ok, otto e mezza."], now)["start"] == datetime(2026, 10, 17, 20, 30)
    ai.words = 'mercoledì", ["ora'
    assert overheard.read(ai, said, now) is None
    ai.n = "2"
    assert overheard.read(ai, said, now) == "open"


@pytest.mark.parametrize("said", [
    ["Mio marito stasera torna alle otto.", "Ah, tardi."],  # somebody else's
    ["parola " * 30 + "alle cinque"] * 3,  # who talks on and on: the television
])
def test_what_is_not_worth_the_time_of_the_ai(room, ai, said):
    assert overheard.when_told(said) and overheard.read(ai, said) is None and not ai.asked


@pytest.fixture
def alone(room):
    """Who lives there is alone and wants the answers. room.answered(): what Mingo said, once it has done thinking."""
    room.inside().ear.alone = lambda: True
    room.core.set_setting("chime_in", True)
    room.core.island_message = None

    def answered(*phrases):
        room.aloud.clear()
        room.say(*phrases)
        assert until(lambda: not room.inside().looking)
        return list(room.aloud)
    room.answered = answered
    return room


def test_a_question_to_nobody_is_answered_once_a_minute(alone):
    (said,) = alone.answered("Uffa.", "Ma che ore sono?")
    assert said.startswith(("Sono le ", "È l'una")) and alone.core.island_view()["text"].startswith(said[:6])
    assert alone.answered("Quanto fa 15 per 12?") == []
    alone.inside().spoke -= everyday.OFTEN
    assert alone.answered("Quanto fa 15 per 12?") == ["Fa 180, signore."]


@pytest.mark.parametrize("change", [
    lambda room: setattr(room.inside().ear, "alone", lambda: False),  # somebody else is there
    lambda room: setattr(room.inside().ear, "alone", lambda: None),  # not known yet
    lambda room: room.core.set_setting("chime_in", False),
    lambda room: room.say("Pronto, ciao!", "Come stai?", "Ma dai, e quando torni?"),  # on the phone
    lambda room: setattr(room.core, "voice_state", "thinking"),  # busy with something asked to it
])
def test_no_answer(alone, change):
    change(alone)
    assert alone.answered("Che ore sono?") == [] and alone.core.island_message is None


def test_the_weather_only_where_the_person_lives(alone, monkeypatch):
    asked = []
    monkeypatch.setattr(everyday.everyday.Weather, "forecast", lambda self, city: asked.append(city) or {"place": city})
    monkeypatch.setattr(everyday.everyday, "describe_weather", lambda data, text, today: f"A {data['place']} piove.")
    assert alone.answered("Chissà che tempo fa domani.") == [] and not asked  # no city yet: not the moment to ask for it
    alone.core.settings.city = "Padova"
    assert alone.answered("Chissà che tempo fa domani.") == ["A Padova piove, signore."]


class Brain:
    def __init__(self, sure=0.99, answer="Il Monte Bianco è alto 4.806 metri."):
        self.sure, self.answer, self.read = sure, answer, []

    def status(self): return {"state": "running", "chooses": True}
    def next_token(self, system, user, start): return {"1": self.sure, "0": 1 - self.sure}

    def chat(self, system, user, **_):
        self.read.append(user)
        return self.answer


PAGE = [{"title": "Monte Bianco", "url": "https://it.wikipedia.org/wiki/Monte_Bianco", "text": "Il Monte Bianco è alto 4.806 metri."}]


def test_on_the_internet_goes_only_the_question(alone, monkeypatch):
    searched = []
    brain = Brain()
    monkeypatch.setattr(alone.core, "llm_if_ready", lambda: brain)
    monkeypatch.setattr(alone.core, "llm", brain)
    monkeypatch.setattr(everyday.browser, "search", lambda q: searched.append(q) or PAGE)
    assert alone.answered("Che noia oggi.", "Boh, ma quanto è alto il Monte Bianco?") == ["Il Monte Bianco è alto 4.806 metri, signore."]
    assert searched == ["Quanto è alto il Monte Bianco?"]
    assert alone.core.last_answer["blocks"][0]["items"][0]["subtitle"] == "it.wikipedia.org"  # the page it comes from, in the chat
    for silent in (Brain(sure=0.5), Brain(answer="Purtroppo i risultati non lo dicono."), Brain(answer="È alto 9.999 metri.")):
        alone.inside().spoke -= everyday.OFTEN
        alone.core.island_message = None
        monkeypatch.setattr(alone.core, "llm_if_ready", lambda: silent)
        monkeypatch.setattr(alone.core, "llm", silent)
        assert alone.answered("Quanto è alto il Monte Bianco?") == [] and alone.core.island_message is None
    assert len(searched) == 3  # not when the AI does not take it for a general question
    alone.inside().spoke -= everyday.OFTEN
    monkeypatch.setattr(alone.core, "llm_if_ready", lambda: brain)
    assert alone.answered("Ma quanti anni ha Bianchi?") == [] and len(searched) == 3  # nor, ever, when somebody is named


def test_without_internet_it_keeps_quiet_and_the_log_has_no_words(alone, monkeypatch, caplog):
    monkeypatch.setattr(alone.core, "llm_if_ready", lambda: Brain())
    monkeypatch.setattr(everyday.browser, "search", lambda q: (_ for _ in ()).throw(OSError(q)))
    with caplog.at_level(logging.DEBUG):
        assert alone.answered("Quanto è alto il Monte Bianco?") == [] and alone.core.island_message is None
    assert "not answered" in caplog.text and "Bianco" not in caplog.text


def test_be_quiet_for_an_hour_and_the_second_time_how_to_turn_it_off(alone):
    assert alone.answered("Che ore sono?")
    assert alone.answered("Non ce l'avevo con te.") == [] and "Per un'ora" in alone.core.island_view()["text"]
    assert alone.answered("Che ore sono?") == []
    alone.inside().silent -= everyday.HUSHED + 1  # an hour later
    assert alone.answered("Che ore sono?")
    alone.say("Zitto!")
    alone.core.island_message = None
    assert alone.core.island_view()["text"] == "Vuoi che non parli più per primo?"
    alone.press(0)
    assert alone.core.settings.job("chime_in") is False and alone.core.settings.job("always_listen") is True


def test_the_question_aloud_and_yes_aloud(alone):
    said = "ci vediamo domani alle 15 al bar"
    alone.hear(said)
    assert alone.aloud == ["Segno in agenda, signore: Incontro al bar, domani alle 15:00?"] and alone.core.island_view()["kind"] == "ask"
    orders = []
    alone.core.handle = lambda *a, **k: orders.append(a)
    alone.say("Che poi devo anche chiudere tutto.")  # no answer, and never an order
    assert not orders and alone.asks()
    alone.say("Sì, grazie.")
    assert until(lambda: alone.events() == [("Incontro al bar", "15:00")])
    assert until(lambda: any("Segnato" in x for x in alone.aloud))


def test_no_aloud(alone):
    alone.hear("ci vediamo domani alle 15 al bar")
    alone.say("No, lascia stare.")
    assert until(lambda: not alone.news()) and alone.asks() is None and not alone.events()


def test_with_others_the_question_is_only_written(room):
    room.inside().ear.alone = lambda: False
    room.hear("ci vediamo domani alle 15 al bar")
    room.say("Sì.")  # to the other one
    assert room.asks() and not room.aloud and not room.events()


# ---- what Mingo offers, in writing -------------------------------------------------------------

def test_a_trouble_of_the_pc_is_offered_and_done_only_after_yes(room, monkeypatch):
    room.inside().ear.alone = lambda: False  # good also with others: it is only written
    done = []
    monkeypatch.setattr(room.core, "do_fix_pc", lambda problem: done.append(problem) or everyday.reply("L'audio era muto: l'ho riacceso.", kind="ok"))
    room.say("Ma perché non si sente niente?")
    view = room.core.island_view()
    assert (view["text"], view["tail"]) == ("«Ma perché non si sente niente?»", "Vuoi che ci guardi io, signore?") and not done and not room.aloud
    room.press(0)
    assert done == ["audio"] and room.core.island_view()["text"] == "L'audio era muto, signore: l'ho riacceso."
    room.core.island_message = None
    room.say("Uffa, non si sente niente.")
    assert room.core.island_view()["kind"] == "idle"  # once an hour


def test_a_file_not_found(room, monkeypatch):
    searched = []
    monkeypatch.setattr(room.core, "handler", lambda name: lambda **args: searched.append((name, args)) or everyday.reply("Trovato."))
    room.say("Non trovo più il file della tesi.")
    assert room.core.island_view()["tail"] == "Vuoi che lo cerchi io, signore?"
    room.press(0)
    assert searched[0][0] == "find_file" and "tesi" in searched[0][1]["query"]


@pytest.mark.parametrize("hour,when", [(10, "oggi alle 18:00?"), (20, "domani alle 9:00?")])
def test_a_reminder_is_offered(room, monkeypatch, hour, when):
    now = datetime.now().replace(hour=hour, minute=0)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None): return now
    monkeypatch.setattr(everyday, "datetime", Clock)
    monkeypatch.setattr(everyday.everyday, "datetime", Clock)
    room.say("Devo ricordarmi di comprare il latte.")
    view = room.core.island_view()
    assert (view["text"], view["tail"]) == ("Ti ricordo, signore: comprare il latte,", when)
    kept = everyday.state(room.core)["reminders"]
    assert not kept.items
    room.press(0)
    assert [(i["text"], datetime.fromtimestamp(i["due"]).hour) for i in kept.items] == [("comprare il latte", int(when.split()[2][:-4]))]


def test_an_offer_never_takes_the_place_of_a_question(room):
    room.hear("ci vediamo domani alle 15 al bar")
    room.say("La stampante non va.")
    assert room.core.island_view()["text"].startswith("Segno in agenda")


def test_the_question_of_a_request_is_not_taken_away(room):
    """«Spengo il PC?» became «Segno in agenda…?» just before the «sì»."""
    done = []
    room.core.act_off = lambda: done.append("off") or everyday.reply("Lo spengo.")
    room.core.say_aloud("Spengo il PC?", "warn", [{"type": "buttons", "buttons": [everyday.btn("Spegni adesso", "off")]}])
    room.hear("ci vediamo domani alle 15 al bar")
    assert room.asks().startswith("Spengo il PC") and room.inside().timer
    room.press(0)
    room.core.island_message = None
    room.calm()
    assert done == ["off"] and room.asks() == "Segno in agenda: Incontro al bar, domani alle 15:00?"


def test_nor_while_the_ai_looks_at_what_was_heard(room, monkeypatch):
    """It takes a second: the question asked meanwhile was covered, and its «sì» wrote the appointment down."""
    shown, busy = [], iter([False, True, True, False])  # before the look, and after it until the other one is answered
    monkeypatch.setattr(everyday, "_taken", lambda core, r: shown.append(room.asks()) or next(busy))
    monkeypatch.setattr(everyday.time, "sleep", lambda seconds: None)
    room.hear("ci vediamo domani alle 15 al bar")
    room.calm()
    assert shown == [None] * 4 and room.asks() == "Segno in agenda: Incontro al bar, domani alle 15:00?"


def test_yes_is_for_the_question_mingo_was_waiting_for(room):
    done = []
    room.core.act_off = lambda: done.append("off") or everyday.reply("Lo spengo.")
    room.core.say_aloud("Spengo il PC?", "warn", [{"type": "buttons", "buttons": [everyday.btn("Spegni adesso", "off")]}])
    asked = room.core.island_question
    room.core.island_ask("other", "Segno in agenda: Incontro,", "domani?", [everyday.btn("Sì", "overheard_yes", {"id": "x"})])
    room.core._answer_question("sì", asked)
    assert done == ["off"] and room.core.island_question["id"] == "other"


def test_no_to_an_offer_and_the_ear_that_closes(room):
    room.say("La stampante non va.")
    room.press(1)
    assert room.core.island_view()["kind"] == "idle"
    room.say("Questo computer è lentissimo.")
    room.core.set_setting("always_listen", False)
    room.core.island_message = None
    assert room.core.island_view()["kind"] == "idle"  # their words are not left there


def test_yes_aloud_to_an_offer_only_when_alone(alone, monkeypatch):
    done = []
    monkeypatch.setattr(alone.core, "handler", lambda name: lambda **_: done.append(name) or everyday.reply("Tutto a posto."))
    alone.say("Questo computer è lentissimo.")
    assert not alone.aloud  # it never speaks first about it
    alone.say("Sì, grazie.")
    assert until(lambda: done == ["performance"]) and until(lambda: alone.aloud == ["Tutto a posto, signore."])


# ---- «cosa hai sentito?» -----------------------------------------------------------------------

def test_what_did_you_hear(room):
    ask = lambda: room.core.handle("Cosa hai sentito?")  # noqa: E731
    assert "non ho sentito niente" in ask()["text"]
    room.say("Che fame.", "Ci mangiamo una pizza?")
    answer = ask()
    assert answer["text"] == "L'ultima cosa che ho sentito è «Ci mangiamo una pizza?»."
    assert [i["title"] for i in answer["blocks"][0]["items"]] == ["Che fame.", "Ci mangiamo una pizza?"]
    phrases = room.inside().phrases
    phrases[0] = (phrases[0][0] - everyday.WINDOW - 1, phrases[0][1])
    assert [i["title"] for i in ask()["blocks"][0]["items"]] == ["Ci mangiamo una pizza?"]
    room.core.set_setting("always_listen", False)
    assert "non ti sto ascoltando" in ask()["text"]


@pytest.mark.parametrize("text,asked", [
    ("mingo, che cosa hai sentito finora?", True), ("fammi vedere cosa hai sentito", True), ("mi hai sentito?", True), ("hai sentito quello che ho detto?", True),
    ("hai sentito che ha vinto la Juve?", False), ("cosa hai capito?", False), ("cosa hai fatto?", False), ("hai sentito Marco?", False),
])
def test_what_did_you_hear_is_understood(text, asked):
    from mingo.understanding import router

    intent = router.route(text)
    assert bool(intent and intent.name == "overheard") is asked
