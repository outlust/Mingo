"""What the person says right after an appointment, a reminder or a timer, read by the big AI (everyday/after.py). The AI is
played: here is what Mingo makes of its answer, days and hours are always worked out by the code."""
from datetime import datetime, timedelta

import pytest

from mingo.core.assistant import Assistant
from mingo.packages import everyday
from mingo.packages.everyday import after, agenda

NOW = datetime(2026, 12, 26, 10, 0)  # a Saturday
TUESDAY, WEDNESDAY = datetime(2026, 12, 29, 10, 0), datetime(2026, 12, 30, 9, 0)


class Reads:
    """The big AI, that answers with this number and these words."""

    def __init__(self, n: str, day: str = "", hour: str = "", name: str = "", sure: float = 1.0):
        self.n, self.sure, self.asked = n, sure, []
        self.rest = f'{day}", "ora": "{hour}", "nome": "{name}"' if n != "6" else f'{name}"'

    def status(self):
        return {"chooses": True}

    def next_token(self, system, user, start=""):
        self.asked.append(user)
        return {self.n if system == after.SYSTEM else "0": self.sure}

    def chat(self, system, user, stop=(), **_):
        rest = self.rest if system == after.SYSTEM else "Ti rispondo a parole."
        return next((rest[:rest.index(s)] for s in stop if s in rest), rest)


@pytest.mark.parametrize("start,day,hour,new", [
    (TUESDAY, "giovedì", "", "2026-12-31T10:00"),
    (TUESDAY, "", "alle quattro e mezza", "2026-12-29T16:30"),
    (datetime(2026, 12, 28, 20, 0), "", "alle sette e mezza", "2026-12-28T19:30"),  # of the evening, as it was
    (datetime(2026, 12, 28, 8, 0), "", "alle sette e mezza", "2026-12-28T07:30"),
    (WEDNESDAY, "il giorno prima", "", "2026-12-29T09:00"),
    (WEDNESDAY, "il giorno dopo", "all'una", "2026-12-31T13:00"),
    (WEDNESDAY, "la settimana dopo", "", "2027-01-06T09:00"),
    (datetime(2027, 1, 1, 10, 0), "il lunedì dopo", "", "2027-01-04T10:00"),
    (datetime(2027, 1, 1, 10, 0), "il lunedì prima", "", "2026-12-28T10:00"),
    (datetime(2027, 1, 4, 17, 0), "il 5", "", "2027-01-05T17:00"),
    (datetime(2026, 12, 28, 17, 0), "", "un quarto d'ora prima", "2026-12-28T16:45"),
    (TUESDAY, "", "mezz'ora più tardi", "2026-12-29T10:30"),
    (TUESDAY, "", "", None),
    (TUESDAY, "data da destinarsi", "", None),
])
def test_the_new_moment_is_worked_out_from_the_old_one(start, day, hour, new):
    found = after.new_time(start, day, hour, NOW)
    assert (found and found.strftime("%Y-%m-%dT%H:%M")) == new


@pytest.mark.parametrize("said,ai,day,hour", [
    # the AI writes what it worked out, or the old day: only the person's words count
    ("Il meccanico giovedì è chiuso, ci vado il giorno prima.", ("mercoledì", ""), "giorno prima", ""),
    ("Mi sa che era il cinque.", ("venerdì", ""), "il 5", ""),
    ("Ha scritto che si fa alle quattro e mezza.", ("martedì", "alle quattro e mezza"), "", "alle quattro e mezza"),
    ("No dai, basta mezz'ora.", ("oggi", "mezz'ora prima"), "", "No dai, basta mezz'ora."),
    ("Ah no, mercoledì lavoro. Giovedì.", ("giovedì", ""), "giovedì", ""),
])
def test_only_the_words_said_count(said, ai, day, hour):
    want, sure, words = after.wants(Reads("1", *ai), "appuntamento «X», giovedì alle 9:00", said)
    assert (want, words["giorno"], words["ora"]) == ("when", day, hour)


def test_an_answer_that_is_none_of_these_changes_nothing():
    assert after.wants(Reads("0"), "timer", "che fame!") is None
    assert after.wants(Reads("9"), "timer", "che fame!") is None
    broken = Reads("1")
    broken.rest = 'giovedì"], "ora'
    assert after.wants(broken, "timer", "giovedì") is None


@pytest.fixture
def mingo(monkeypatch):
    """An assistant with «Avvocato», in three days at 10, just written down; say(sentence, what the AI reads in it)."""
    core = Assistant()
    core.day = datetime.combine(datetime.now().date() + timedelta(days=3), datetime.min.time()).replace(hour=10)
    core.handle(f"segna l'avvocato il {core.day.day} {agenda.MONTHS[core.day.month - 1]} alle 10")

    def say(text, *read, **more):
        ai = Reads(*read, **more)
        monkeypatch.setattr(core, "llm_if_ready", lambda: ai)
        monkeypatch.setattr(core, "llm", ai)
        return core.handle(text)
    core.say = say
    return core


def booked(core):
    return [(e["title"], e["start"]) for e in everyday.state(core)["agenda"].events]


def at(day, hour="10:00"):
    return f"{day:%Y-%m-%d}T{hour}"


def test_moved_with_a_way_back(mingo):
    answer = mingo.say("Ha scritto adesso che è in ritardo, si fa alle quattro e mezza.", "1", "", "alle quattro e mezza")
    assert booked(mingo) == [("Avvocato", at(mingo.day, "16:30"))] and "16:30" in answer["text"]
    back = answer["blocks"][0]["buttons"][0]
    mingo.act(back["action"], back["args"])
    assert booked(mingo) == [("Avvocato", at(mingo.day))]


def test_taken_away_with_a_way_back_and_asked_when_not_sure(mingo):
    asked = mingo.say("Boh, forse non serve nemmeno.", "2", sure=0.6)
    assert booked(mingo) and asked["text"] == "Tolgo «Avvocato»?"
    assert "Rimettilo" in str(mingo.say("Paolo ha dato buca.", "2")["blocks"]) and not booked(mingo)


def test_one_more_and_the_same_again(mingo):
    after_day = mingo.day + timedelta(days=1)
    mingo.say("Il giorno dopo pranzo da mia madre all'una.", "3", "venerdì", "all'una", "Pranzo da mia madre")
    assert booked(mingo) == [("Avvocato", at(mingo.day)), ("Pranzo da mia madre", at(after_day, "13:00"))]


def test_asked_what_it_is_and_when(mingo):
    assert "alle 10:00" in mingo.say("Ripetimi l'ora che me la scrivo.", "4")["text"]
    assert "Te lo ricordo" in mingo.say("A che ora mi avvisi?", "5")["text"]
    assert booked(mingo) == [("Avvocato", at(mingo.day))]


def test_told_before_and_named_again(mingo):
    assert "alle 8:00" in mingo.say("Dimmelo due ore prima, che abito lontano.", "5")["text"]
    mingo.say("Ci viene anche mia sorella.", "6", name="Avvocato con mia sorella")
    assert booked(mingo) == [("Avvocato con mia sorella", at(mingo.day))]


def test_a_question_changes_nothing(mingo):
    mingo.say("Che cosa gli porto?", "6", name="Avvocato con cosa portare")
    assert booked(mingo) == [("Avvocato", at(mingo.day))]


def test_a_proposal_is_asked(mingo):
    asked = mingo.say("E se ci andassimo alle undici invece?", "1", "", "alle undici")
    assert booked(mingo) == [("Avvocato", at(mingo.day))] and "alle 11:00?" in asked["text"]
    mingo.say("sì", "0")
    assert booked(mingo) == [("Avvocato", at(mingo.day, "11:00"))]


def test_moved_and_put_back_where_it_was(mingo):
    mingo.handle("spostalo di due giorni")
    assert booked(mingo) == [("Avvocato", at(mingo.day + timedelta(days=2)))]
    mingo.say("No, no, lascialo dov'era.", "2")
    assert booked(mingo) == [("Avvocato", at(mingo.day))]


def test_taken_away_and_put_back(mingo):
    mingo.handle("toglilo, fa troppo freddo")
    assert not booked(mingo)
    mingo.say("Ma sì, rimettilo, che mi porta la Carla.", "0")
    assert booked(mingo) == [("Avvocato", at(mingo.day))]


def test_a_question_with_no_at_the_end_changes_nothing(mingo):
    assert "alle 10:00" in mingo.handle("alle dieci, giusto?")["text"]
    assert mingo.say("Alle undici ho finito, no?", "1", "", "alle undici")["text"].endswith("?")
    assert booked(mingo) == [("Avvocato", at(mingo.day))]


def test_the_one_the_sentence_names(mingo):
    mingo.handle(f"segna il patronato il {mingo.day.day} {agenda.MONTHS[mingo.day.month - 1]} alle 12")
    mingo.say("Quello dell'avvocato non serve, ci ha pensato mia figlia.", "2")
    assert booked(mingo) == [("Patronato", at(mingo.day, "12:00"))]


def test_no_time_said_is_asked(mingo):
    assert "?" in mingo.say("L'hanno rimandato a data da destinarsi.", "1", "data da destinarsi")["text"]
    assert booked(mingo) == [("Avvocato", at(mingo.day))]


def test_a_timer_and_a_reminder():
    core = Assistant()
    rings = lambda: [(i["text"], round((i["due"] - datetime.now().timestamp()) / 60), bool(i.get("daily")))
                     for i in everyday.state(core)["reminders"].pending()]
    core.handle("metti un timer di dieci minuti")
    assert "tra 10 minuti" in core.handle("quanto manca?")["text"]
    core.handle("aggiungine altri cinque")
    assert rings() == [("", 15, False)]
    ai = Reads("1", "oggi", "mezz'ora prima")
    core.llm, core.llm_if_ready = ai, lambda: ai
    core.handle("No dai, basta mezz'ora.")
    assert rings() == [("", 30, False)]
    core.handle("ricordami tra due ore di prendere la pillola")
    ai.n = "7"
    core.handle("Così ogni sera, per favore.")
    assert ("prendere la pillola", 120, True) in rings()
    ai.n = "2"
    gone = core.handle("Ci ho parlato adesso, non serve.")
    assert rings() == [("", 30, False)]
    back = gone["blocks"][0]["buttons"][0]
    core.act(back["action"], back["args"])
    assert ("prendere la pillola", 120, True) in rings()


def test_without_the_big_ai_or_long_after_it_is_not_asked(mingo):
    small = Reads("2")
    small.status = lambda: {"chooses": False}
    mingo.llm, mingo.llm_if_ready = small, lambda: small
    mingo.handle("Paolo ha dato buca.")
    everyday.state(mingo)["agenda_added"]["at"] -= 700
    mingo.say("Paolo ha dato buca.", "2")
    assert booked(mingo) == [("Avvocato", at(mingo.day))]
