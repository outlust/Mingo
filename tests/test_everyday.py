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
    ("tra quanti giorni è Pasqua?", "countdown"),
    ("quando è Pasqua?", "date"),
    ("quand'è l'Immacolata", "date"),
    ("in che anno siamo?", "date"),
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
    assert everyday.answer_date("quando arriva la befana", NOW) == "La Befana sarà mercoledì 6 gennaio 2027 (tra 73 giorni)."
    assert everyday.answer_time(NOW) == "Sono le 14:32."


def test_sums_and_conversions():
    assert everyday.calculate("quanto fa il 20% di 350") == "Il 20% di 350 fa 70."
    assert everyday.calculate("quanto fa venticinque per quattro") == "Fa 100."
    assert everyday.calculate("1.500 diviso 3") == "Fa 500."
    assert everyday.calculate("ciao come stai") is None
    for said, fa in (("dividi cento per otto", "12,5"), ("quanto fa cento diviso per otto", "12,5"), ("quant'è il doppio di trenta", "60"),
                     ("la metà di settantacinque", "37,5"), ("sottrai nove da dodici", "3"), ("fammi la somma di dodici, trenta e otto", "50"),
                     ("80 euro meno il 30%", "56"), ("il doppio di dodici e mezzo", "25"), ("la radice quadrata di 81", "9")):
        assert everyday.calculate(said) == f"Fa {fa}.", said
        assert route(said).name == "calc", said
    for said in ("quanto viene il volo del 12 per 2", "dividi il video in 3 parti da 10 minuti", "10/12/2026", "un quarto alle tre"):
        assert getattr(route(said), "name", None) != "calc", said
    assert everyday.calculate("Quanto fa il venti per cento di trecentocinquanta?") == "Il 20% di 350 fa 70."
    assert [everyday.word_number(w) for w in ("centottanta", "duemilaventisei", "trentotto", "cento")] == [180, 2026, 38, 100]
    for said, answer in (("due ore e mezza quanti minuti sono", "2,5 ore sono 150 minuti."), ("un metro e ottanta quanti centimetri sono", "1,8 metri sono 180 centimetri."),
                         ("quanti minuti sono un'ora e venti", "80 minuti"), ("tre quarti di litro in millilitri", "750 millilitri"),
                         ("mille metri quanti chilometri sono", "1.000 metri sono 1 chilometro.")):
        assert answer in everyday.convert(said), said
    assert everyday.convert("quanti minuti sono tre giorni e quattro ore") is None  # not those of 3 days
    assert everyday.convert("10 miglia in km") == "10 miglia sono 16,09 km."
    assert everyday.convert("quanti gradi celsius sono 100 gradi fahrenheit") == "100 °F sono 37,8 °C."
    assert everyday.convert("2 etti in grammi") == "2 etti sono 200 grammi."


def test_reminders_are_read_kept_and_ring(tmp_path):
    due, what = everyday.parse_reminder("Ricordami tra mezz'ora di chiamare la mamma", NOW)
    assert due == NOW + timedelta(minutes=30) and what == "chiamare la mamma"
    assert everyday.parse_reminder("domani alle 9 ricordami di chiamare Luca", NOW) == (datetime(2026, 10, 26, 9, 0), "chiamare Luca")
    assert everyday.parse_reminder("domani alle 10 ho il dottore, me lo ricordi mezz'ora prima?", NOW) == (datetime(2026, 10, 26, 9, 30), "ho il dottore")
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


def test_a_holiday_is_no_town():
    assert everyday.find_city("Che tempo farà a Capodanno?") is None and everyday.find_city("che tempo fa a San Donato") == "San Donato"
    assert everyday.find_city("A Natale che tempo farà a Milano?") == "Milano"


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


def test_the_same_reminder_said_twice_rings_once():
    a = Assistant()
    for _ in range(2):
        a.handle("ricordami domani alle 9 la pastiglia")
    a.handle("ricordami domani alle 10 la pastiglia")
    assert [datetime.fromtimestamp(i["due"]).hour for i in everyday_package.state(a)["reminders"].pending()] == [9, 10]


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
    ("ricordami tra un'ora e venti di partire", NOW + timedelta(minutes=80), "partire"),  # it rang after one hour, with «20 di partire»
    ("tra due ore e tre quarti ricordami la torta", NOW + timedelta(minutes=165), "torta"),
    ("ricordami tra tre quarti d'ora la lavatrice", NOW + timedelta(minutes=45), "lavatrice"),
    ("tra un paio d'ore ricordami il bucato", NOW + timedelta(hours=2), "bucato"),
    ("fra una mezz'oretta dimmi di spegnere il forno", NOW + timedelta(minutes=30), "spegnere il forno"),
    ("fammi un timer di un'ora e un quarto", NOW + timedelta(minutes=75), ""),
    ("il 3 dicembre devo pagare la bolletta della luce, me lo ricordi?", datetime(2026, 12, 3, 9), "pagare la bolletta della luce"),
    ("suona tra un'ora, che devo tirare fuori il pane", NOW + timedelta(minutes=60), "tirare fuori il pane"),
    ("mi conti venti minuti per la torta?", NOW + timedelta(minutes=20), "torta"),
    ("conta mezz'ora", NOW + timedelta(minutes=30), ""),
    ("dimmi quando sono passati dieci minuti", NOW + timedelta(minutes=10), ""),
    ("fammi suonare qualcosa fra venti minuti", NOW + timedelta(minutes=20), ""),
    ("mi ricordi giovedì che c'è la visita dal cardiologo alle dieci e mezza", datetime(2026, 10, 29, 10, 30),
     "c'è la visita dal cardiologo"),
    # how long it lasts is not when it rings: it rang two hours later, today
    ("ricordami domani alle 15 di studiare 2 ore", datetime(2026, 10, 26, 15), "studiare 2 ore"),
    ("ricordami domani alle 9 di fare un'ora di ginnastica", datetime(2026, 10, 26, 9), "fare un'ora di ginnastica"),
    ("ricordami domani alle 9 di comprare un paio di scarpe", datetime(2026, 10, 26, 9), "comprare un paio di scarpe"),
    ("avvisami quando sono le cinque e mezza", datetime(2026, 10, 25, 17, 30), ""),
    ("avvertimi quando è mezzanotte", datetime(2026, 10, 26, 0), ""),
    ("tra un quarto d'ora fammi alzare", NOW + timedelta(minutes=15), "alzare"),
])
def test_reminders_said_as_people_say_them(text, due, what, monkeypatch):
    parse = everyday.parse_reminder  # the rule asks it with today's date: the same day as the test
    monkeypatch.setattr(everyday, "parse_reminder", lambda t, now=None: parse(t, now or NOW))
    assert route(text).name == "reminder", text
    assert everyday.parse_reminder(text, NOW) == (due, what)


@pytest.mark.parametrize("text, due, what", [  # said on a Sunday at 14:32
    ("ricordami alle 8 di sera di chiamare la mamma", (25, 20, 0), "chiamare la mamma"),
    ("stasera alle 8 ricordami la pillola", (25, 20, 0), "pillola"),
    ("ricordami questa sera alle 9 di chiudere il gas", (25, 21, 0), "chiudere il gas"),
    ("ricordami questa sera di chiudere il gas", (25, 20, 0), "chiudere il gas"),
    ("ricordami alle 4 del pomeriggio di stendere i panni", (25, 16, 0), "stendere i panni"),
    ("oggi pomeriggio alle 5 ricordami la riunione", (25, 17, 0), "riunione"),
    ("ricordami domani alle 7 di sera di chiamare Luca", (26, 19, 0), "chiamare Luca"),
    ("ricordami domani mattina alle 7 e mezza le analisi", (26, 7, 30), "le analisi"),
    ("ricordami a mezzogiorno di spegnere il sugo", (26, 12, 0), "spegnere il sugo"),
    ("ricordami stanotte alle 2 di spegnere", (26, 2, 0), "spegnere"),
    ("ricordami alle 8 di mattina la pillola", (26, 8, 0), "pillola"),
    ("ricordami la pillola alle 8", (25, 20, 0), "pillola"),  # no part of the day: the next time it is eight
    ("ricordami alle 3 la torta", (25, 15, 0), "torta"),
    ("ricordami alle 20 la pillola", (25, 20, 0), "pillola"),
    ("svegliami alle 7", (26, 7, 0), ""),  # an alarm rings as said
    ("svegliami domattina alle 5", (26, 5, 0), ""),
    ("ricordami tutti i giorni alle 8 di sera la pastiglia", (25, 20, 0), "pastiglia"),
    ("ricordami ogni mattina alle 8 la pastiglia", (26, 8, 0), "pastiglia"),
    ("ricordami tra un'ora e mezza di uscire", (25, 16, 2), "uscire"),
    ("domani alle 10 ho il dottore, me lo ricordi un'ora prima?", (26, 9, 0), "ho il dottore"),
    # a timer rings when its time is over, whatever hour or day it is for
    ("metti un timer di 20 minuti per la torta di domani", (25, 14, 52), "torta di domani"),
    ("metti un timer di mezz'ora, alle 5 devo uscire", (25, 15, 2), "alle 5 devo uscire"),
    ("avvisami dopo 20 minuti, stasera ho ospiti", (25, 14, 52), "stasera ho ospiti"),
    ("ricordami tra 10 minuti che domani ho il dentista", (25, 14, 42), "domani ho il dentista"),
    ("ricordami domani dopo pranzo di chiamare Anna", (26, 14, 0), "chiamare Anna"),
    ("ricordami dopo cena di prendere la pastiglia", (25, 21, 0), "prendere la pastiglia"),
    ("ricordami tra circa 40 minuti che domani ho la visita", (25, 15, 12), "domani ho la visita"),
    ("ricordami alle ore 18 la pastiglia", (25, 18, 0), "pastiglia"),
    # why, and not when
    ("ricordami venerdì alle 9 di pagare la multa perché lunedì ero via", (30, 9, 0), None),
])
def test_a_reminder_rings_at_the_part_of_the_day_said(text, due, what):
    day, hour, minute = due
    rings, said = everyday.parse_reminder(text, NOW)
    assert rings == datetime(2026, 10, day, hour, minute) and what in (None, said)


@pytest.mark.parametrize("said, rings", [
    ("facciamo alle 10", ["+1 10:00"]), ("un'ora dopo", ["+1 10:00"]), ("no, dopodomani", ["+2 09:00"]), ("anche dopodomani", ["+1 09:00", "+2 09:00"]),
    ("anzi prima di cena", ["+1 19:00"]), ("che ore sono?", ["+1 09:00"]), ("fammelo sapere alle 10 invece", ["+1 10:00"]), ("l'ho già chiamata, toglilo", [])])
def test_what_follows_a_reminder_is_about_that_one(said, rings):
    a, today = Assistant(), datetime.now().date()
    a.handle("ricordami domani alle 9 di chiamare Anna")
    a.handle(said)
    left = a.state["everyday"]["reminders"].pending()
    due = [datetime.fromtimestamp(i["due"]) for i in left]
    assert [f"+{(d.date() - today).days} {d:%H:%M}" for d in due] == rings and {i["text"] for i in left} <= {"chiamare Anna"}


def test_more_minutes_go_to_the_timer():
    a = Assistant()
    a.handle("metti un timer di 20 minuti")
    first = a.state["everyday"]["reminders"].pending()[0]["due"]
    for said in ("aggiungi 5 minuti", "altri dieci minuti"):
        a.handle(said)
    assert [round((i["due"] - first) / 60) for i in a.state["everyday"]["reminders"].pending()] == [15]
    a.handle("no, erano 25 minuti")
    assert [round((i["due"] - first) / 60) for i in a.state["everyday"]["reminders"].pending()] == [5]


def test_an_appointment_with_its_reminder_goes_in_the_agenda():
    # it was a reminder at 9 «ho il dottore»; now the dottore is at 10 in the agenda (and in the phone's calendar,
    # if connected), and its notice still comes at 9
    from mingo.packages.everyday import agenda

    text = "domani alle 10 ho il dottore, me lo ricordi un'ora prima?"
    assert route(text).name == "agenda_add"
    event = agenda.stored(agenda.parse_event(text, NOW))
    assert (event["title"], event["start"], agenda.notice_at(event)) == ("Dottore", "2026-10-26T10:00", datetime(2026, 10, 26, 9))


def test_a_daily_reminder_rings_again_the_next_day(tmp_path):
    rang = []
    reminders = everyday.Reminders(lambda text, late: rang.append(text), tmp_path / "r.json")
    item = reminders.add(datetime.now() - timedelta(seconds=5), "cardioaspirina", daily=True)
    reminders.check()
    assert rang == ["cardioaspirina"] and reminders.pending()[0]["due"] == pytest.approx(item["due"] + 86400)
