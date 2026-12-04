from datetime import date, datetime, timedelta

import pytest

from mingo.core.assistant import Assistant
from mingo.core.config import Settings
from mingo.packages import everyday as everyday_package
from mingo.understanding.router import route
from mingo.packages.everyday import everyday

NOW = datetime(2026, 10, 25, 14, 32)  # a Sunday


@pytest.mark.parametrize("text,name", [
    ("che ore sono?", "time"),
    ("Mingo, mi dici l'ora?", "time"),
    ("che giorno è oggi", "date"),
    ("quanti ne abbiamo oggi", "date"),
    ("ma oggi è martedi o mercoledi che non mi ricordo", "date"),
    ("in che giorno cade il 15 agosto?", "date"),
    ("quanti giorni mancano a Natale?", "countdown"),
    ("che tempo fa domani a Milano?", "weather"),
    ("domani piove?", "weather"),
    ("mi serve l'ombrello?", "weather"),
    ("ricordami tra 10 minuti di togliere la pasta", "reminder"),
    ("metti un timer di 5 minuti", "reminder"),
    ("sveglia alle 7", "reminder"),
    ("quanto fa il 20% di 350?", "calc"),
    ("12 per 7", "calc"),
    ("quanti km sono 10 miglia?", "convert"),
    ("abito a Bologna", "set_city"),
    ("quali promemoria ho?", "reminders_list"),
    ("annulla il timer", "reminders_cancel"),
])
def test_everyday_requests_are_understood(text, name):
    assert route(text).name == name, text


@pytest.mark.parametrize("text,name", [
    ("trova la foto della pioggia", "find_file"),
    ("ricordami di chiamare il commercialista", "remember_fact"),
    ("il pc fa caldo ed è lento", "performance"),
])
def test_work_requests_stay_work_requests(text, name):
    assert route(text).name == name, text


def test_dates_holidays_and_countdowns():
    assert everyday.easter(2027) == date(2027, 3, 28)
    assert everyday.answer_date("che giorno è domani", NOW) == "Domani è lunedì 26 ottobre."
    assert everyday.answer_date("ma oggi è martedi o mercoledi", NOW).startswith("Oggi è domenica 25 ottobre")
    assert everyday.answer_date("in che giorno cade il 3/11", NOW) == "Il 3 novembre sarà martedì (tra 9 giorni)."
    assert everyday.answer_countdown("quanto manca a natale", NOW).startswith("Mancano 61 giorni")
    assert "Pasqua è domenica 28 marzo 2027" in everyday.answer_countdown("quanto manca a pasqua", NOW)
    assert everyday.answer_time(NOW) == "Sono le 14:32."


def test_sums_and_conversions():
    assert everyday.calculate("quanto fa il 20% di 350") == "Il 20% di 350 fa 70."
    assert everyday.calculate("quanto fa venticinque per quattro") == "Fa 100."
    assert everyday.calculate("1.500 diviso 3") == "Fa 500."
    assert everyday.calculate("ciao come stai") is None
    assert everyday.calculate("Quanto fa il venti per cento di trecentocinquanta?") == "Il 20% di 350 fa 70."
    assert [everyday.word_number(w) for w in ("centottanta", "duemilaventisei", "trentotto", "cento")] == [180, 2026, 38, 100]
    assert everyday.convert("10 miglia in km") == "10 miglia sono 16,09 km."
    assert everyday.convert("quanti gradi celsius sono 100 gradi fahrenheit") == "100 °F sono 37,8 °C."
    assert everyday.convert("2 etti in grammi") == "2 etti sono 200 grammi."


def test_reminders_are_read_kept_and_ring(tmp_path):
    due, what = everyday.parse_reminder("Ricordami tra mezz'ora di chiamare la mamma", NOW)
    assert due == NOW + timedelta(minutes=30) and what == "chiamare la mamma"
    assert everyday.parse_reminder("domani alle 9 ricordami di chiamare Luca", NOW) == (datetime(2026, 10, 26, 9, 0), "chiamare Luca")
    rang = []
    reminders = everyday.Reminders(lambda text, late: rang.append((text, late)), tmp_path / "r.json")
    item = reminders.add(datetime.now() - timedelta(seconds=5), "togliere la pasta")
    reminders.add(datetime.now() + timedelta(hours=1), "dopo")
    again = everyday.Reminders(lambda *a: None, tmp_path / "r.json")  # survives a restart
    assert {i["id"] for i in again.pending()} >= {item["id"]}
    reminders.check()
    assert rang == [("togliere la pasta", False)] and len(reminders.pending()) == 1


def test_reminder_command_and_ring_reach_the_user():
    a = Assistant()
    notes = []
    a.notify = lambda title, text: notes.append((title, text))
    r = a.handle("ricordami tra 10 minuti di togliere la pasta")
    assert "togliere la pasta" in r["text"] and r["blocks"][0]["buttons"][0]["action"] == "reminder_cancel"
    reminders = everyday_package.state(a)["reminders"]
    assert len(reminders.pending()) == 1
    reminders.check(now=reminders.pending()[0]["due"] + 1)
    assert notes == [("Promemoria", "Togliere la pasta")]
    assert a.events.since(0)[-1]["type"] == "reminder"


FAKE_PLACES = {"results": [{"name": "Bologna", "latitude": 44.5, "longitude": 11.3, "country_code": "IT"}]}


def _fake_forecast(today):
    days = [(today + timedelta(i)).isoformat() for i in range(7)]
    return {"current": {"temperature_2m": 14.2, "weather_code": 2},
            "daily": {"time": days, "weather_code": [2, 63, 0, 0, 3, 61, 0],
                      "temperature_2m_max": [16, 13, 18, 19, 17, 12, 15], "temperature_2m_min": [8, 9, 7, 6, 9, 8, 5],
                      "precipitation_probability_max": [10, 80, 0, 5, 20, 70, 0]}}


def test_weather_remembers_the_town(monkeypatch):
    today = date.today()
    calls = []

    def fake(url, timeout=8):
        calls.append(url)
        return FAKE_PLACES if "geocoding" in url else _fake_forecast(today)

    monkeypatch.setattr(everyday, "_get_json", fake)
    a = Assistant()
    assert "abiti" in a.handle("che tempo fa?")["text"] or "città" in a.handle("che tempo fa?")["text"]
    a.handle("abito a Bologna")
    assert Settings.load().city == "Bologna"
    text = a.handle("che tempo fa oggi?")["text"]
    assert text.startswith("Oggi a Bologna: poco nuvoloso, tra 8 e 16 °C")
    assert a.handle("domani piove?")["text"] == "Sì: domani a Bologna le previsioni dicono pioggia (probabilità di pioggia: 80%)."
    assert len([c for c in calls if "geocoding" in c]) == 1  # cached


def test_no_internet_is_said_plainly(monkeypatch):
    def offline(url, timeout=8):
        raise OSError("no network")

    monkeypatch.setattr(everyday, "_get_json", offline)
    r = Assistant().handle("meteo a Torino")
    assert r["kind"] == "warn" and "internet" in r["text"]


def test_towns_with_an_official_longer_name(monkeypatch):
    def fake(url, timeout=8):
        if "geocoding" in url:
            if "Reggio+Emilia" in url or "Reggio%20Emilia" in url:
                return {}
            return {"results": [{"name": "Reggio di Calabria", "admin1": "Calabria", "latitude": 38.1, "longitude": 15.6},
                                {"name": "Reggio nell'Emilia", "admin1": "Emilia-Romagna", "latitude": 44.7, "longitude": 10.6}]}
        return _fake_forecast(date.today())

    monkeypatch.setattr(everyday, "_get_json", fake)
    assert everyday.Weather().forecast("Reggio Emilia")["place"] == "Reggio nell'Emilia"


def test_weekend_is_the_coming_one():
    monday = date(2026, 10, 26)
    data = {"place": "Roma", "daily": _fake_forecast(monday)["daily"]}
    text = everyday.describe_weather(data, "meteo del weekend", monday)
    assert text.startswith("Meteo a Roma: sabato") and "domenica" in text and "lunedì" not in text


@pytest.mark.parametrize("heard,name", [  # real transcriptions from the voice test (synthetic voices)
    ("Cetca su internet i orari della farmacia di turno a Bologna", "web_search"),
    ("Metti in ordinie la cartella da download e il desktop", "organize"),
    ("E cordati che le fatture del condominio sono nella catella Documenti", "remember_place"),
    ("I corda mi da mezz'ora di togliere la totta dal fuono", "reminder"),
    ("Ricorda metà mezz'ora di togliere la totta dal fono", "reminder"),
    ("E tento farà domani a Milano", "weather"),
    ("Che ora sono?", "time"),
    ("Quanto fai 20% di 350?", "calc"),
])
def test_slightly_misheard_commands_are_still_understood(heard, name):
    got = route(heard)
    assert got is not None and got.name == name, (heard, got)


def test_names_and_notes_are_not_corrected():
    from mingo.understanding.router import fix_command_words

    assert fix_command_words("trovami la tesi di Carla") == "trovami la tesi di Carla"
    assert fix_command_words("ricordami tra 5 minuti di chiamare Cesca") == "ricordami tra 5 minuti di chiamare Cesca"


def test_cancelling_one_reminder_keeps_the_others():
    a = Assistant()
    reminders = everyday_package.state(a)["reminders"]
    for what in ("togliere la torta dal forno", "prendere la pastiglia", "chiamare Luca"):
        reminders.add(datetime.now() + timedelta(hours=1), what)
    r = a.handle("togli il promemoria della torta che l'ho già tolta")
    assert "torta" in r["text"] and [i["text"] for i in reminders.pending()] == ["prendere la pastiglia", "chiamare Luca"]
    r = a.handle("cancella il promemoria")  # which one? ask, cancel nothing
    assert r["text"].startswith("Quale") and len(reminders.pending()) == 2
    a.handle("annulla tutti i promemoria")
    assert reminders.pending() == []


@pytest.mark.parametrize("text,due,what", [
    ("mi ricordi tutti i giorni alle 9 di prendere la cardioaspirina", datetime(2026, 10, 26, 9), "prendere la cardioaspirina"),
    ("ricordami domani di chiamare il nipote per il compleanno", datetime(2026, 10, 26, 9), "chiamare il nipote per il compleanno"),
    ("il 3 dicembre devo pagare la bolletta della luce, me lo ricordi?", datetime(2026, 12, 3, 9), "devo pagare la bolletta della luce"),
    ("domani alle 10 ho il dottore, me lo ricordi un'ora prima?", datetime(2026, 10, 26, 9), "ho il dottore"),
    ("mi ricordi giovedì che c'è la visita dal cardiologo alle dieci e mezza", datetime(2026, 10, 29, 10, 30),
     "c'è la visita dal cardiologo"),
])
def test_reminders_said_as_people_say_them(text, due, what, monkeypatch):
    parse = everyday.parse_reminder  # the rule asks it with today's date: the same day as the test
    monkeypatch.setattr(everyday, "parse_reminder", lambda t, now=None: parse(t, now or NOW))
    assert route(text).name == "reminder", text
    assert everyday.parse_reminder(text, NOW) == (due, what)


def test_a_daily_reminder_rings_again_the_next_day(tmp_path):
    rang = []
    reminders = everyday.Reminders(lambda text, late: rang.append(text), tmp_path / "r.json")
    item = reminders.add(datetime.now() - timedelta(seconds=5), "cardioaspirina", daily=True)
    reminders.check()
    assert rang == ["cardioaspirina"] and reminders.pending()[0]["due"] == pytest.approx(item["due"] + 86400)
