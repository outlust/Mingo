"""The agenda (everyday package): appointments said in words, on the PC or in the Google / Outlook calendar of the
phone, and their notices. Google and Microsoft are played by fakes: nothing leaves the PC."""
import json
import threading
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import pytest

from mingo.cloud import google, microsoft, secret_store
from mingo.core import config
from mingo.core.answer import MONTHS, say_date
from mingo.core.assistant import Assistant
from mingo.packages import everyday as everyday_package
from mingo.packages.everyday import agenda
from mingo.understanding.router import route

NOW = datetime(2026, 12, 24, 15, 0)  # a Thursday afternoon
CLIENT = {"client_id": "test-client.apps.googleusercontent.com", "client_secret": "s3cr3t"}


@pytest.mark.parametrize("text,title,start,end,all_day,remind", [
    ("segna dal dentista martedì alle 10", "Dentista", "2026-12-29T10:00", "2026-12-29T11:00", False, None),
    ("metti in agenda la cena con Luca sabato alle 8", "Cena con Luca", "2026-12-26T20:00", "2026-12-26T21:00", False, None),
    ("fissa un appuntamento col commercialista mercoledì alle 11", "Appuntamento col commercialista", "2026-12-30T11:00",
     "2026-12-30T12:00", False, None),
    ("il 3 gennaio alle 16 parrucchiere", "Parrucchiere", "2027-01-03T16:00", "2027-01-03T17:00", False, None),
    ("segnati che venerdì ho la riunione alle 15", "Riunione", "2026-12-25T15:00", "2026-12-25T16:00", False, None),
    ("domani alle 10 ho il dottore, me lo ricordi un'ora prima?", "Dottore", "2026-12-25T10:00", "2026-12-25T11:00", False, 60),
    ("giovedì 7 gennaio dalle 17:30 alle 18:30 colloquio con la maestra", "Colloquio con la maestra", "2027-01-07T17:30",
     "2027-01-07T18:30", False, None),
    ("segna il compleanno di Anna il 12 marzo", "Compleanno di Anna", "2027-03-12T00:00", "2027-03-13T00:00", True, None),
    ("metti in calendario la partita di calcetto stasera alle 9", "Partita di calcetto", "2026-12-24T21:00",
     "2026-12-24T22:00", False, None),
    ("lunedì prossimo alle 3 del pomeriggio ho il meccanico", "Meccanico", "2026-12-28T15:00", "2026-12-28T16:00", False, None),
    ("segna visita dall'oculista il 20 alle 8 e mezza", "Visita dall'oculista", "2027-01-20T08:30", "2027-01-20T09:30", False, None),
    ("domani a mezzogiorno pranzo con la nonna", "Pranzo con la nonna", "2026-12-25T12:00", "2026-12-25T13:00", False, None),
    ("tra due settimane ho l'esame di guida alle 9", "Esame di guida", "2027-01-07T09:00", "2027-01-07T10:00", False, None),
    ("aggiungi in agenda: dentista venerdì 10:30", "Dentista", "2026-12-25T10:30", "2026-12-25T11:30", False, None),
    ("domani pomeriggio vado dal medico", "Medico", "2026-12-25T15:00", "2026-12-25T16:00", False, None),
    ("il 31 alle 21 cenone di capodanno, ricordamelo il giorno prima", "Cenone di capodanno", "2026-12-31T21:00",
     "2026-12-31T22:00", False, 1440),
    ("segna che domani devo pagare la bolletta", "Pagare la bolletta", "2026-12-25T00:00", "2026-12-26T00:00", True, 0),
    ("dopodomani alle dieci e un quarto ho la visita", "Visita", "2026-12-26T10:15", "2026-12-26T11:15", False, None),
])
def test_an_appointment_said_in_words(text, title, start, end, all_day, remind):
    e = agenda.stored(agenda.parse_event(text, NOW))
    assert (e["title"], e["start"], e["end"], e["all_day"], e["remind"]) == (title, start, end, all_day, remind)


@pytest.mark.parametrize("text,start", [
    ("ci vediamo a capodanno alle nove di sera", "2026-12-31T21:00"), ("a capodanno alle nove da Luca", "2026-12-31T21:00"),
    ("segna la festa di capodanno alle 22", "2026-12-31T22:00"), ("a capodanno a mezzanotte brindisi", "2027-01-01T00:00"),
    ("l'ultimo dell'anno alle nove cena da Marta", "2026-12-31T21:00"), ("pranzo di capodanno all'una", "2027-01-01T13:00"),
    ("a capodanno alle 11 messa", "2027-01-01T11:00"), ("a capodanno alle cinque dai nonni", "2027-01-01T17:00"),
])
def test_the_evening_of_new_year_is_the_day_before(text, start):
    assert agenda.stored(agenda.parse_event(text, NOW))["start"] == start


@pytest.mark.parametrize("text,start,end", [
    ("alle otto venti", (8, 20), None), ("alle ventidue dieci", (22, 10), None), ("dalle otto dieci alle nove trenta", (8, 10), (9, 30)),
    ("alle otto venti persone a cena", (20, 0), None), ("alle 8 20 dicembre", (8, 0), None), ("alle otto due amici", (8, 0), None),
])
def test_the_minutes_said_right_after_the_hour(text, start, end):
    """«Alle ventidue dieci» went down at 22, with «10» left in the title (2026-12-26). Not how many people, nor the day."""
    assert agenda.take_times(agenda.plain(text))[1:] == (start, end)


AFTERNOON = datetime(2026, 12, 24, 15, 0)  # Thursday
ONE_AT_NIGHT = datetime(2026, 12, 25, 1, 0)  # Friday, already past midnight


@pytest.mark.parametrize("text,now,start", [
    # the part of the day before the hour
    ("domani mattina alle 7 ho il treno", AFTERNOON, "2026-12-25T07:00"),
    ("domattina alle 7 e mezza ho gli esami del sangue", AFTERNOON, "2026-12-25T07:30"),
    ("sabato mattina alle 6 partiamo", AFTERNOON, "2026-12-26T06:00"),
    ("lunedì mattina alle sei e un quarto ho il treno", AFTERNOON, "2026-12-28T06:15"),
    ("domani mattina, alle 7, ho il treno", AFTERNOON, "2026-12-25T07:00"),
    ("domani mattina ho il treno alle 5", AFTERNOON, "2026-12-25T05:00"),
    ("domani mattina alle 11 dal dentista", AFTERNOON, "2026-12-25T11:00"),
    ("domani mattina alle 12 dal notaio", AFTERNOON, "2026-12-25T12:00"),
    ("domani mattina alle 10 prenoto la cena", AFTERNOON, "2026-12-25T10:00"),
    ("lunedì mattina 7:30 prelievo", AFTERNOON, "2026-12-28T07:30"),
    ("domani pomeriggio alle 3 dal medico", AFTERNOON, "2026-12-25T15:00"),
    ("domani sera alle 9 dal medico", AFTERNOON, "2026-12-25T21:00"),
    ("la sera di sabato alle 9 da Luca", AFTERNOON, "2026-12-26T21:00"),
    ("stasera alle 8 da Luca", AFTERNOON, "2026-12-24T20:00"),
    # after the hour, attached or not
    ("domani alle 7 di mattina ho il treno", AFTERNOON, "2026-12-25T07:00"),
    ("alle 7 domattina ho il treno", AFTERNOON, "2026-12-25T07:00"),
    ("ho il treno alle 6 domani mattina", AFTERNOON, "2026-12-25T06:00"),
    ("domani alle 3 del pomeriggio dal medico", AFTERNOON, "2026-12-25T15:00"),
    ("alle 9 stasera calcetto", AFTERNOON, "2026-12-24T21:00"),
    ("domani dalle 8 alle 10 di sera ho il corso", AFTERNOON, "2026-12-25T20:00"),
    # not said: from 1 to 7 it is after noon, and «oggi» is still ahead
    ("domani alle 7 ho il treno", AFTERNOON, "2026-12-25T19:00"),
    ("domani alle 5 ho la riunione", AFTERNOON, "2026-12-25T17:00"),
    ("domani alle 9 ho la riunione", AFTERNOON, "2026-12-25T09:00"),
    ("oggi alle 9 ho il calcetto", AFTERNOON, "2026-12-24T21:00"),
    ("domani all'una pranzo", AFTERNOON, "2026-12-25T13:00"),
    # with no hour
    ("domattina dalla parrucchiera", AFTERNOON, "2026-12-25T09:00"),
    ("stasera cena da Luca", AFTERNOON, "2026-12-24T20:00"),
    # one said of another day, refused, or in a greeting is not of this hour
    ("domani mattina no, facciamo alle 5 del pomeriggio dal medico", AFTERNOON, "2026-12-25T17:00"),
    ("domani mattina non posso, alle 7 ho il medico", AFTERNOON, "2026-12-25T19:00"),
    ("domani mattina lavoro, alle 5 ho il medico", AFTERNOON, "2026-12-25T17:00"),
    ("ieri sera ho prenotato: domani alle 9 dal dentista", AFTERNOON, "2026-12-25T09:00"),
    ("buona sera, domani alle 9 ho il dentista", AFTERNOON, "2026-12-25T09:00"),
    ("domani alle 9 ho il dentista, stasera preparo i documenti", AFTERNOON, "2026-12-25T09:00"),
    # the night goes on after midnight: the day changes
    ("stanotte alle 2 ho il volo", AFTERNOON, "2026-12-25T02:00"),
    ("stanotte alle 2 ho il volo", ONE_AT_NIGHT, "2026-12-25T02:00"),
    ("alle 2 di stanotte ho il volo", AFTERNOON, "2026-12-25T02:00"),
    ("stanotte alle 11 ho il volo", AFTERNOON, "2026-12-24T23:00"),
    ("stanotte all'una ho il volo", AFTERNOON, "2026-12-25T01:00"),
    ("sabato notte alle 2 ho il volo", AFTERNOON, "2026-12-27T02:00"),
    ("domani alle 3 di notte partiamo", AFTERNOON, "2026-12-25T03:00"),
    ("domani a mezzanotte ho il volo", AFTERNOON, "2026-12-26T00:00"),
    ("stasera alle 12 brindisi", AFTERNOON, "2026-12-25T00:00"),
    ("domani alle 0:30 ho il volo", AFTERNOON, "2026-12-25T00:30"),
    # already past: said as it is, and do_agenda_add answers that it is over (never moved to the evening)
    ("stamattina alle 7 ho il treno", AFTERNOON, "2026-12-24T07:00"),
    ("stamattina alle 9 ho il treno", AFTERNOON, "2026-12-24T09:00"),
])
def test_the_part_of_the_day_wherever_it_is_said(text, now, start):
    assert agenda.stored(agenda.parse_event(text, now))["start"] == start


@pytest.mark.parametrize("text", ["metti in agenda il dentista", "segnati che il dottore riceve il martedì",
                                  "ogni lunedì alle 9 ho la riunione"])
def test_no_one_day_no_appointment(text):
    assert agenda.parse_event(text, NOW) is None


@pytest.mark.parametrize("text,start,end,label", [
    ("che impegni ho domani?", "2026-12-25T00:00", "2026-12-26T00:00", "domani"),
    ("cosa ho in agenda questa settimana?", "2026-12-24T15:00", "2026-12-28T00:00", "questa settimana"),
    ("sono libero sabato sera?", "2026-12-26T17:00", "2026-12-27T00:00", "sabato sera"),
    ("che appuntamenti ho la prossima settimana", "2026-12-28T00:00", "2027-01-04T00:00", "la prossima settimana"),
    ("cosa ho stasera", "2026-12-24T17:00", "2026-12-25T00:00", "stasera"),
    ("che impegni ho domattina?", "2026-12-25T00:00", "2026-12-25T12:00", "domani mattina"),
    ("che impegni ho stanotte?", "2026-12-24T21:00", "2026-12-25T06:00", "stanotte"),
    ("che impegni ho?", "2026-12-24T15:00", "2027-01-01T00:00", "nei prossimi giorni"),
    ("che cosa ho a febbraio?", "2027-02-01T00:00", "2027-03-01T00:00", "a febbraio"),
    ("cosa ho a dicembre?", "2026-12-24T15:00", "2027-01-01T00:00", "a dicembre"),
])
def test_the_time_a_question_asks_of(text, start, end, label):
    a, b, said = agenda.parse_range(text, NOW)
    assert (a.strftime("%Y-%m-%dT%H:%M"), b.strftime("%Y-%m-%dT%H:%M"), said) == (start, end, label)


@pytest.mark.parametrize("text,name", [
    ("segna dal dentista martedì alle 10", "agenda_add"),
    ("ho il dottore giovedì alle 15", "agenda_add"),
    ("ricordami che giovedì alle 15 ho il dentista", "agenda_add"),
    ("domani devo andare dal medico alle 10", "agenda_add"),
    ("metti in agenda il dentista", "agenda_add"),  # Mingo asks when
    ("che impegni ho domani?", "agenda_list"),
    ("cosa ho in programma questa settimana?", "agenda_list"),
    ("sono libero sabato sera?", "agenda_list"),
    ("quando ho il dentista?", "agenda_list"),
    ("ho il dentista domani?", "agenda_list"),
    ("cosa devo fare oggi?", "agenda_list"),
    ("cosa mi tocca fare domani", "agenda_list"),
    ("il weekend ho qualcosa?", "agenda_list"),
    ("com'è messa la mia settimana?", "agenda_list"),
    ("che programmi ho per il weekend?", "agenda_list"),
    ("a che ora è la riunione con il capo?", "agenda_list"),
    ("ci sono riunioni questa settimana?", "agenda_list"),
    ("elencami gli impegni", "agenda_list"),
    ("domani alle 21 calcetto, segnalo", "agenda_add"),
    ("sposta il dentista a giovedì", "agenda_move"),
    ("rimanda la riunione col capo a lunedì alle 9", "agenda_move"),
    ("cancella la cena di sabato", "agenda_cancel"),
    ("togli il dentista dall'agenda", "agenda_cancel"),
    ("collega il calendario di google", "calendar_connect"),
    ("mi colleghi outlook?", "calendar_connect"),
    ("voglio usare il calendario di google", "calendar_connect"),
    ("sincronizza gli impegni con il calendario del telefono", "calendar_connect"),
    ("collega il mio account google per vedere gli appuntamenti", "calendar_connect"),
    # not the agenda
    ("ricordami domani alle 9 di chiamare Luca", "reminder"),
    ("ricordami che devo chiamare Luca domani alle 9", "reminder"),
    ("metti la sveglia alle 7", "reminder"),
    ("annulla il timer", "reminders_cancel"),
    ("che tempo fa domani?", "weather"),
    ("segna che il codice del cancello è 1234", "remember_fact"),
    ("segnati che la caldaia va revisionata a ottobre", "remember_fact"),
    ("apri il calendario", "pc_do"),
    ("che ore sono?", "time"),
    ("che ora è?", "time"),
    ("c'è il sole nel weekend?", "weather"),
    ("domani sarà nuvoloso a Milano?", "weather"),
])
def test_what_the_rules_read(text, name):
    got = route(text)
    assert got is not None and got.name == name, (text, got)


@pytest.mark.parametrize("text", ["cancella i file di ieri", "sposta i file sul desktop", "ho un problema col pc da martedì",
                                  "cancella la cronologia di oggi", "cosa devo fare per sistemare il pc oggi?",
                                  "cosa ho fatto oggi?", "quando è la festa della mamma?", "cosa c'è stasera in tv?",
                                  "chiudi il programma che ho aperto oggi", "cosa c'è da mangiare stasera?",
                                  "che cose posso fare domani a Roma?"])
def test_not_the_agenda(text):
    got = route(text)
    assert got is None or not got.name.startswith(("agenda", "calendar")), (text, got)


# ---- on this PC ---------------------------------------------------------------------------------------------

def test_the_agenda_keeps_moves_and_cancels(tmp_path):
    ag = agenda.Agenda(tmp_path / "agenda.json")
    start = datetime.now().replace(second=0, microsecond=0) + timedelta(days=2)
    event, where = ag.add("Dentista", start, start + timedelta(hours=1))
    assert where == "pc" and event["id"].startswith("pc-")
    again = agenda.Agenda(tmp_path / "agenda.json")  # survives a restart
    found, ok = again.between(start - timedelta(hours=1), start + timedelta(hours=3))
    assert ok and [e["title"] for e in found] == ["Dentista"]
    moved = again.change(found[0], start=(start + timedelta(days=1)).isoformat(timespec="minutes"))
    assert agenda.start_of(moved) == start + timedelta(days=1)
    assert again.delete(event["id"]) and again.between(start, start + timedelta(days=3))[0] == []


def test_a_notice_comes_once_before_it_starts(tmp_path):
    ag = agenda.Agenda(tmp_path / "agenda.json")
    start = datetime(2027, 1, 7, 10, 0)
    ag.events = [agenda.stored({"id": "pc-1", "title": "Dentista", "start": start, "end": start + timedelta(hours=1),
                                "all_day": False, "remind": None, "created": datetime(2027, 1, 1).timestamp()})]
    assert ag.notices(start - timedelta(minutes=61)) == []
    assert [e["title"] for e in ag.notices(start - timedelta(minutes=59))] == ["Dentista"]
    assert ag.notices(start - timedelta(minutes=58)) == []  # once
    assert agenda.Agenda(tmp_path / "agenda.json").notices(start - timedelta(minutes=50)) == []  # also after a restart
    ag.events[0] |= {"id": "pc-2", "created": (start - timedelta(minutes=30)).timestamp()}
    assert ag.notices(start - timedelta(minutes=20)) == []  # said half an hour before: no «in an hour»


def test_said_asked_moved_and_cancelled_in_the_chat():
    a = Assistant()
    r = a.handle("segna dal dentista martedì alle 10")
    assert r["text"].startswith("Segnato in agenda: **Dentista**") and "alle 10:00" in r["text"]
    assert "Te lo ricordo" in r["text"] and "(un'ora prima)" in r["text"]
    r = a.handle("quando ho il dentista?")
    assert "«Dentista» è" in r["text"] and "alle 10:00" in r["text"]
    r = a.handle("sposta il dentista a giovedì alle 11")
    assert "ho spostato" in r["text"] and "alle 11:00" in r["text"]
    event = everyday_package.state(a)["agenda"].events[0]
    assert datetime.fromisoformat(event["start"]).weekday() == 3
    r = a.handle("cancella il dentista")
    assert r["text"].startswith("Ho tolto **Dentista**") and everyday_package.state(a)["agenda"].events == []
    put_back = r["blocks"][0]["buttons"][0]
    r = a.act(put_back["action"], put_back["args"])
    assert r["text"].startswith("Rimesso in agenda: **Dentista**") and len(everyday_package.state(a)["agenda"].events) == 1


def test_a_day_is_asked_when_missing():
    a = Assistant()
    r = a.handle("metti in agenda il dentista")
    assert r["text"].startswith("Per quando lo segno?")
    r = a.handle("venerdì alle 9")
    assert "**Dentista**" in r["text"] and "alle 9:00" in r["text"]
    assert a.handle("segna la cena da Paolo")["text"].startswith("Per quando lo segno?")  # not a note
    assert "**Cena da Paolo**" in a.handle("sabato alle 20")["text"]
    for note in ("segna la ricetta della cena", "segna la cena è costata 40 euro"):
        assert route(note).name == "remember_fact"


def test_the_day_lists_appointments_and_reminders():
    a = Assistant()
    tomorrow = datetime.now().date() + timedelta(days=1)
    st = everyday_package.state(a)
    st["agenda"].add("Riunione", datetime.combine(tomorrow, datetime.min.time()).replace(hour=9),
                     datetime.combine(tomorrow, datetime.min.time()).replace(hour=10))
    st["reminders"].add(datetime.combine(tomorrow, datetime.min.time()).replace(hour=18), "chiamare Luca")
    r = a.handle("che impegni ho domani?")
    titles = [i["title"] for i in r["blocks"][0]["items"]]
    assert r["text"] == "Domani hai 2 impegni:" and titles == ["Riunione", "Promemoria: chiamare Luca"]
    r = a.handle("sono libero dopodomani?")
    assert r["text"] == "Dopodomani sei libero: non hai impegni in agenda."
    assert a.handle("che impegni ho dopodomani?")["text"] == ("Dopodomani non hai impegni in agenda. "
                                                              "Il prossimo è «Riunione», domani alle 9:00.")


def test_a_past_day_is_not_written():
    a = Assistant()
    r = everyday_package.do_agenda_add(a, "segna il dentista il 2 gennaio 2020 alle 10")
    assert "già passato" in r["text"] and everyday_package.state(a)["agenda"].events == []


def test_the_job_gives_the_notices():
    a = Assistant()
    told = []
    a.notify = lambda title, text: told.append((title, text))
    soon = datetime.now().replace(second=0, microsecond=0) + timedelta(minutes=30)
    st = everyday_package.state(a)
    st["agenda"].events.append(agenda.stored({"id": "pc-x", "title": "Dentista", "start": soon,
                                              "end": soon + timedelta(hours=1), "all_day": False, "remind": None,
                                              "created": (datetime.now() - timedelta(days=1)).timestamp()}))
    everyday_package.job_agenda(a)
    everyday_package.job_agenda(a)
    assert len(told) == 1 and told[0][0] == "Agenda" and told[0][1].startswith("Dentista: ")


def test_calendars_not_configured_say_so():
    a = Assistant()
    r = a.handle("collega il calendario di google")
    assert "non è ancora attivo" in r["text"]
    assert a.settings_view()["calendar"] == {"google": False, "outlook": False, "connected": None, "connecting": False,
                                             "error": None, "waiting": 0}


# ---- Google -------------------------------------------------------------------------------------------------

class FakeGoogleCalendar:
    """Google's token endpoint and the main calendar's events, in memory."""

    def __init__(self):
        self.events: dict[str, dict] = {}
        self.calls = []
        self.offline = False

    def __call__(self, method, url, data=None, headers=None, timeout=60):
        parts = urllib.parse.urlsplit(url)
        self.calls.append((method, parts.path))
        if self.offline:
            raise OSError("no internet")
        if url.startswith(google.TOKEN_URL):
            return 200, {}, b'{"access_token": "A", "expires_in": 3600}'
        if url.startswith(google.REVOKE_URL):
            return 200, {}, b""
        assert headers["Authorization"] == "Bearer A"
        base = "/calendar/v3/calendars/primary/events"
        if parts.path == base and method == "POST":
            eid = f"g{len(self.events)}"
            self.events[eid] = json.loads(data) | {"id": eid}
            return 200, {}, json.dumps(self.events[eid]).encode()
        if parts.path == base and method == "GET":
            q = urllib.parse.parse_qs(parts.query)
            lo, hi = google.local(q["timeMin"][0]), google.local(q["timeMax"][0])
            items = [e for e in self.events.values() if lo <= agenda.start_of(google.GoogleCalendar.event(e)) < hi]
            return 200, {}, json.dumps({"items": items}).encode()
        eid = urllib.parse.unquote(parts.path.rsplit("/", 1)[1])
        if eid not in self.events:
            return 404, {}, b'{"error": {"message": "Not Found"}}'
        if method == "PATCH":
            self.events[eid].update(json.loads(data))
            return 200, {}, json.dumps(self.events[eid]).encode()
        if method == "DELETE":
            self.events.pop(eid)
            return 204, {}, b""
        return 200, {}, json.dumps(self.events[eid]).encode()


def _assistant_with(account) -> Assistant:
    a = Assistant()
    st = everyday_package.state(a)
    st["google" if isinstance(account, google.GoogleAccount) and not isinstance(account, microsoft.MicrosoftAccount)
       else "outlook"] = account
    secret_store.save(account.token_path, "R1")  # as after the sign-in
    return a


def test_with_google_the_appointments_go_to_the_phone_calendar():
    fake = FakeGoogleCalendar()
    account = google.GoogleAccount(request=fake, client=CLIENT, scopes=google.CALENDAR_SCOPES,
                                   token_name="google_calendar_token.bin", service="Google Calendar")
    a = _assistant_with(account)
    r = a.handle("segna dal dentista il 15 marzo 2031 alle 10, me lo ricordi mezz'ora prima?")
    assert r["text"].startswith("Segnato nel calendario Google: **Dentista**")
    sent = list(fake.events.values())[0]
    assert sent["summary"] == "Dentista" and sent["start"]["dateTime"].startswith("2031-03-15T10:00:00")
    assert google.local(sent["start"]["dateTime"]) == datetime(2031, 3, 15, 10)  # with the PC's offset from UTC
    assert sent["reminders"] == {"useDefault": False, "overrides": [{"method": "popup", "minutes": 30}]}
    assert everyday_package.state(a)["agenda"].events == []  # not kept twice
    tomorrow = date.today() + timedelta(days=1)  # one put on the phone
    fake.events["p1"] = {"id": "p1", "summary": "Calcetto", "start": {"dateTime": google.rfc3339(
        datetime.combine(tomorrow, datetime.min.time()).replace(hour=20))}, "end": {"dateTime": google.rfc3339(
            datetime.combine(tomorrow, datetime.min.time()).replace(hour=21))}, "reminders": {"useDefault": True}}
    r = a.handle("che impegni ho domani?")
    assert [i["title"] for i in r["blocks"][0]["items"]] == ["Calcetto"]
    assert r["blocks"][0]["items"][0]["subtitle"].endswith("· Google")
    r = a.handle("cancella il calcetto")
    assert r["text"].startswith("Ho tolto **Calcetto**") and "p1" not in fake.events


def test_said_without_internet_it_goes_to_google_later():
    fake = FakeGoogleCalendar()
    account = google.GoogleAccount(request=fake, client=CLIENT, scopes=google.CALENDAR_SCOPES,
                                   token_name="google_calendar_token.bin", service="Google Calendar")
    a = _assistant_with(account)
    fake.offline = True
    r = a.handle("ho il dottore venerdì alle 15")
    assert "appena torna internet" in r["text"] and len(everyday_package.state(a)["agenda"].events) == 1
    fake.offline = False
    everyday_package.job_agenda(a)
    assert [e["summary"] for e in fake.events.values()] == ["Dottore"]
    assert everyday_package.state(a)["agenda"].events == []


def test_disconnecting_brings_the_appointments_back_on_the_pc():
    fake = FakeGoogleCalendar()
    account = google.GoogleAccount(request=fake, client=CLIENT, scopes=google.CALENDAR_SCOPES,
                                   token_name="google_calendar_token.bin", service="Google Calendar")
    a = _assistant_with(account)
    a.handle("segna dal dentista martedì alle 10")
    r = a.act("calendar_disconnect", {})
    assert "ci ho riportato il prossimo appuntamento" in r["text"] and not account.connected
    ag = everyday_package.state(a)["agenda"]
    assert [e["title"] for e in ag.events] == ["Dentista"]
    # connected again: it is there still, not twice. What was changed meanwhile goes there
    ag.change(ag.events[0], title="Dentista di Pietro")
    secret_store.save(account.token_path, "R1")
    ag.sync()
    assert [e["summary"] for e in fake.events.values()] == ["Dentista di Pietro"] and ag.events == []
    # another account, or deleted from the phone meanwhile (Google gives a deleted one all the same): it goes there anew
    for gone in (lambda: fake.events.clear(), lambda: [e.update(status="cancelled") for e in fake.events.values()]):
        a.act("calendar_disconnect", {})
        gone()
        secret_store.save(account.token_path, "R1")
        ag.sync()
        assert [e["summary"] for e in fake.events.values() if e.get("status") != "cancelled"] == ["Dentista di Pietro"]


# ---- Outlook ------------------------------------------------------------------------------------------------

class FakeGraph:
    """Microsoft's token endpoint and Graph's calendar, in memory."""

    def __init__(self):
        self.events: dict[str, dict] = {}
        self.tokens = []
        self.prefer = []

    def __call__(self, method, url, data=None, headers=None, timeout=60):
        parts = urllib.parse.urlsplit(url)
        if url.startswith(microsoft.TOKEN_URL):
            form = urllib.parse.parse_qs(data.decode())
            self.tokens.append(form)
            assert "client_secret" not in form and form["scope"] == ["offline_access Calendars.ReadWrite"]
            return 200, {}, json.dumps({"access_token": "M", "refresh_token": f"R{len(self.tokens) + 1}",
                                        "expires_in": 3600}).encode()
        assert headers["Authorization"] == "Bearer M"
        self.prefer.append(headers.get("Prefer"))
        if parts.path == "/v1.0/me/events" and method == "POST":
            eid = f"o{len(self.events)}"
            self.events[eid] = json.loads(data) | {"id": eid}
            return 201, {}, json.dumps(self.events[eid]).encode()
        if parts.path == "/v1.0/me/calendarView":
            return 200, {}, json.dumps({"value": list(self.events.values())}).encode()
        eid = urllib.parse.unquote(parts.path.rsplit("/", 1)[1])
        if eid not in self.events:
            return 404, {}, b'{"error": {"message": "Not Found"}}'
        if method == "PATCH":
            self.events[eid].update(json.loads(data))
            return 200, {}, json.dumps(self.events[eid]).encode()
        if method == "DELETE":
            self.events.pop(eid)
            return 204, {}, b""
        return 200, {}, json.dumps(self.events[eid]).encode()


def test_with_outlook_the_appointments_go_to_its_calendar(monkeypatch):
    monkeypatch.setattr(microsoft, "windows_zone", lambda: "W. Europe Standard Time")
    fake = FakeGraph()
    account = microsoft.MicrosoftAccount(request=fake, client={"client_id": "ms-app"})
    a = _assistant_with(account)
    r = a.handle("domani alle 10 ho il dottore, me lo ricordi un'ora prima?")
    assert r["text"].startswith("Segnato nel calendario Outlook: **Dottore**")
    sent = list(fake.events.values())[0]
    assert sent["subject"] == "Dottore" and sent["start"]["timeZone"] == "W. Europe Standard Time"
    assert sent["start"]["dateTime"].endswith("T10:00:00") and sent["reminderMinutesBeforeStart"] == 60
    assert fake.prefer[0] == 'outlook.timezone="W. Europe Standard Time"'
    assert secret_store.load(account.token_path) == "R2"  # Microsoft's new refresh token is kept
    r = a.handle("sposta il dottore alle 11")
    assert "alle 11:00" in r["text"] and list(fake.events.values())[0]["start"]["dateTime"].endswith("T11:00:00")


def test_outlook_sign_in_comes_back_to_localhost():
    fake = FakeGraph()
    account = microsoft.MicrosoftAccount(request=fake, client={"client_id": "ms-app"})

    def browser(url):
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        assert url.startswith(microsoft.AUTH_URL) and q["redirect_uri"][0].startswith("http://localhost:")
        assert q["scope"] == ["offline_access Calendars.ReadWrite"] and "access_type" not in q
        back = q["redirect_uri"][0].replace("localhost", "127.0.0.1") + "/?" + urllib.parse.urlencode(
            {"code": "the-code", "state": q["state"][0]})
        threading.Thread(target=lambda: (time.sleep(0.2), urllib.request.urlopen(back, timeout=5).read()), daemon=True).start()

    account.start_connect(open_browser=browser, timeout=10)
    for _ in range(100):
        if account.connected and not account.flow["active"]:
            break
        time.sleep(0.05)
    assert account.connected and fake.tokens[0]["grant_type"] == ["authorization_code"]


def test_a_thing_to_do_is_told_at_its_time_an_appointment_before():
    assert agenda.parse_event("segna domani alle 9 di chiamare Luca", NOW)["remind"] == 0
    assert agenda.parse_event("domani alle 10 devo pagare la bolletta, segnalo", NOW)["remind"] == 0
    assert agenda.parse_event("lunedì devo portare il cane dal veterinario alle 9", NOW)["remind"] is None  # going there
    assert agenda.parse_event("domani alle 21 calcetto, segnalo", NOW)["title"] == "Calcetto"
    assert agenda.parse_event("segnati che la riunione è giovedì", NOW)["title"] == "Riunione"


def test_asking_answers_the_time_asked_not_a_search_of_its_words():
    a = Assistant()
    day = date.today() + timedelta(days=10)  # within the year searched
    before = day - timedelta(days=1)
    said = lambda d: f"il {d.day} {MONTHS[d.month - 1]}"  # noqa: E731
    a.handle(f"segna dal dentista {said(day)} alle 10")
    a.handle(f"segna la riunione con il capo {said(before)} alle 9")
    r = a.handle(f"ho il dentista {said(before)}?")
    assert r["text"].endswith(f" no: «Dentista» è {say_date(day, date.today())} alle 10:00."), r["text"]
    r = a.handle("quando ho il pediatra?")
    assert r["text"] == "Non trovo «pediatra» in agenda."
    r = a.handle("a che ora è la riunione con il capo?")
    assert r["text"].startswith("«Riunione con il capo» è") and "alle 9:00" in r["text"]


def test_told_late_no_notice_even_after_reading_the_calendar_again():
    fake = FakeGoogleCalendar()
    a = _assistant_with(google.GoogleAccount(request=fake, client={"client_id": "c", "client_secret": "s"},
                                             scopes=google.CALENDAR_SCOPES, token_name="google_calendar_token.bin"))
    soon = datetime.now() + timedelta(minutes=30)  # its notice («an hour before») has passed already
    ag = everyday_package.state(a)["agenda"]
    ag.add("Dentista", soon, soon + timedelta(hours=1))
    ag.sync(force=True)  # the calendar read again: its events come without what the PC knew
    assert ag.notices() == []


def test_lo_is_the_appointment_just_said():
    a = Assistant()
    day = date.today() + timedelta(days=12)
    a.handle(f"segna la cena con Luca il {day.day} {MONTHS[day.month - 1]} alle 20")
    a.handle(f"segna dal dentista il {day.day} {MONTHS[day.month - 1]} alle 10")
    r = a.handle("spostalo alle 11")
    assert r["text"].startswith("Fatto: ho spostato **Dentista** a ") and "alle 11:00" in r["text"], r["text"]
    r = a.handle("cancellalo dall'agenda")
    assert r["text"].startswith("Ho tolto **Dentista**"), r["text"]


def test_moved_with_no_sposta():
    a = Assistant()
    day = date.today() + timedelta(days=20)
    new = day + timedelta(days=2)
    a.handle(f"segna il notaio il {day.day} {MONTHS[day.month - 1]} alle 11")
    r = a.handle(f"il notaio non è più il {day.day} ma il {new.day} {MONTHS[new.month - 1]}")
    assert r["text"] == f"Fatto: ho spostato **Notaio** a {say_date(new, date.today())} alle 11:00.", r["text"]
    r = a.handle(f"il notaio lo facciamo il {day.day} {MONTHS[day.month - 1]} invece del {new.day}")
    assert r["text"] == f"Fatto: ho spostato **Notaio** a {say_date(day, date.today())} alle 11:00.", r["text"]


def test_the_same_appointment_said_again_right_after_is_put_right():
    a = Assistant()
    day = date.today() + timedelta(days=9)
    said = f"il {day.day} {MONTHS[day.month - 1]}"
    a.handle(f"metti in agenda la riunione {said} alle 15")
    r = a.handle(f"no, metti in agenda la riunione {said} alle 16")
    assert r["text"] == f"Ho corretto: **Riunione**, {say_date(day, date.today())} alle 16:00.", r["text"]
    # said again with no «no»: another one, the first is not lost and goes with one press
    r = a.handle(f"metti in agenda la riunione {said} alle 18")
    events = everyday_events(a)
    assert [e["start"][11:] for e in events] == ["16:00", "18:00"] and "Resta anche" in r["text"], r["text"]
    drop = r["blocks"][-1]["buttons"][-1]
    a.act(drop["action"], drop["args"])
    assert [e["start"][11:] for e in everyday_events(a)] == ["18:00"]


@pytest.mark.parametrize("own, hours", [
    ("no, alle 16", ["16:00"]), ("meglio alle 16", ["16:00"]), ("facciamo alle 16", ["16:00"]), ("ho sbagliato, la riunione è alle 16", ["16:00"]),
    ("e anche alle 16", ["15:00", "16:00"]), ("facciamo anche alle 16", ["15:00", "16:00"]), ("un'altra alle 16", ["15:00", "16:00"]), ("segna la riunione alle 16", ["15:00", "16:00"])])
def test_put_right_or_another_one_from_the_persons_own_words(own, hours):
    a = Assistant()  # the AI writes the request whole, with the conversation: only who spoke says which of the two it is
    said = (date.today() + timedelta(days=9)).strftime("%d/%m")
    a.handle(f"segna riunione il {said} alle 15")
    a.request = own
    everyday_package.do_agenda_add(a, f"segna riunione il {said} alle 16")
    assert [e["start"][11:] for e in everyday_events(a)] == hours


@pytest.mark.parametrize("text, title, start", [
    ("segna il dentista venerdì alle 9 perché lunedì era chiuso", "Dentista", "2026-12-25T09:00"),
    ("segna piscina martedì alle 18 invece che lunedì", "Piscina", "2026-12-29T18:00"),
    ("invece di lunedì segna piscina martedì alle 18", "Piscina", "2026-12-29T18:00"),
    ("segna il meccanico mercoledì alle 8, la macchina è pronta sabato", "Meccanico", "2026-12-30T08:00"),
    ("segna cena da Marta sabato alle 20, domenica torno a casa", "Cena da Marta", "2026-12-26T20:00")])
def test_another_day_in_the_sentence_is_not_the_day(text, title, start):
    event = agenda.parse_event(text, NOW)
    assert (event["title"], event["start"].isoformat(timespec="minutes")) == (title, start)


@pytest.mark.parametrize("said", ["annulla", "no, rimettila", "ho sbagliato, rimettila in agenda", "rimettilo"])
def test_what_was_cancelled_comes_back_when_told(said):
    a = Assistant()
    a.handle(f"segna riunione il {date.today() + timedelta(days=9):%d/%m} alle 10")
    a.handle("cancella la riunione")
    assert not everyday_events(a)
    assert a.handle(said)["text"].startswith("Rimesso") and [e["title"] for e in everyday_events(a)] == ["Riunione"]


@pytest.mark.parametrize("said, left", [
    ("invece di {old} facciamo il {new}", ["18:00"]), ("mettiamo pure il {new} alle 9", ["18:00", "09:00"]), ("sposta la cena al {new}", ["18:00"])])
def test_a_move_that_names_nothing_is_of_the_one_just_written(said, left):
    a, day = Assistant(), date.today() + timedelta(days=9)
    a.handle(f"segna piscina il {day:%d/%m} alle 18")
    a.request = said.format(old=f"{day:%d/%m}", new=f"{day + timedelta(days=2):%d/%m}")
    text = everyday_package.do_agenda_move(a, a.request)["text"]
    assert [e["start"][11:] for e in everyday_events(a)] == left
    assert ("Non trovo" in text) is ("cena" in said)


@pytest.mark.parametrize("said, title", [
    ("lo stesso giorno alle 20 cena con Anna", "Cena con Anna"), ("quella sera cinema alle 9", "Cinema"), ("quel giorno lì ho anche il dentista alle 21", "Dentista")])
def test_the_same_day_is_the_one_of_the_appointment_just_written(said, title):
    a = Assistant()
    a.handle(f"segna piscina il {DAYS['old']} alle 18")
    a.handle(said)
    first, second = everyday_events(a)
    assert first["start"][:10] == second["start"][:10] and second["title"] == title and second["start"][11:] in ("20:00", "21:00")


DAYS = {"old": f"{date.today() + timedelta(days=9):%d/%m}", "new": f"{date.today() + timedelta(days=10):%d/%m}"}


@pytest.mark.parametrize("said, left", [
    ("cancella la piscina", []), ("mi cancelli la piscina?", []), ("sposta la piscina alle 19", ["+0 19:00"]), ("anticipa la piscina di mezz'ora", ["+0 17:30"]),
    ("facciamo un'ora dopo", ["+0 19:00"]), ("facciamo alle 19", ["+0 19:00"]), ("anche il {new}", ["+0 18:00", "+1 18:00"]),
    ("invece di il {old} facciamo il {new}", ["+1 18:00"]), ("mettiamo pure il {new} alle 9", ["+0 18:00", "+1 09:00"]),
    # with a reason in front, or told as news
    ("quel giorno non posso, spostala al {new}", ["+1 18:00"]), ("no guarda, sono via, facciamo il {new}", ["+1 18:00"]), ("ho sbagliato giorno, era il {new}", ["+1 18:00"]),
    ("hanno cambiato, è alle 19", ["+0 19:00"]), ("mi hanno chiamato, è spostata al {new}", ["+1 18:00"]), ("non è più il {old} ma il {new}", ["+1 18:00"]),
    ("me l'hanno anticipata di mezz'ora", ["+0 17:30"]), ("non ci vado più, cancellala", []), ("l'hanno annullata", []), ("la piscina è saltata", []),
    # not about it
    ("cancella la foto della piscina", ["+0 18:00"]), ("il {old} è festa?", ["+0 18:00"]), ("non mi serve più, cancella la cartella Vacanze", ["+0 18:00"]), ("che ore sono?", ["+0 18:00"]), ("quanto dura?", ["+0 18:00"])])
def test_what_follows_an_appointment_needs_no_ai(said, left):
    # the AI took them for talk and said «Ho cancellato l'appuntamento» of one still there
    a = Assistant()
    a.handle(f"segna piscina il {DAYS['old']} alle 18")
    a.handle(said.format(**DAYS))
    first = date.today() + timedelta(days=9)
    assert [f"+{(date.fromisoformat(e['start'][:10]) - first).days} {e['start'][11:]}" for e in everyday_events(a)] == left


@pytest.mark.parametrize("said, before", [("me lo ricordi il giorno prima?", 24 * 60), ("avvisami due ore prima", 120), ("ricordamelo la sera prima", 22 * 60)])
def test_the_notice_said_after_the_appointment(said, before):
    a = Assistant()
    a.handle(f"segna piscina il {DAYS['old']} alle 18")
    assert a.handle(said)["text"].startswith("Va bene, te lo ricordo") and everyday_events(a)[0]["remind"] == before


def test_one_more_notice_leaves_the_first():
    a = Assistant()
    a.handle(f"segna piscina il {DAYS['old']} alle 18")
    a.handle("ricordamelo anche il giorno prima")
    first = datetime.combine(date.today() + timedelta(days=8), datetime.min.time()) + timedelta(hours=18)
    assert everyday_events(a)[0]["remind"] is None and [i["due"] for i in a.state["everyday"]["reminders"].pending()] == [first.timestamp()]


def everyday_events(core):
    return sorted(core.state["everyday"]["agenda"].events, key=lambda e: e["start"])


def test_only_the_appointment_said_is_touched_without_asking():
    a = Assistant()
    day = date.today() + timedelta(days=30)
    said = f"il {day.day} {MONTHS[day.month - 1]}"
    a.handle(f"segna cena da Marta {said} alle 20")
    other = (date.today() + timedelta(days=33)).strftime("%d/%m")
    for words in ("cancella la cena con Franco", f"cancella la cena del {other}", "sposta la cena con Franco a domani", "cancella la cena delle 9"):
        r = a.handle(words)  # it took away, or moved, the only one with the word «cena»
        assert r["text"].startswith("Proprio così non lo trovo. In agenda c'è **Cena da Marta**") and r["text"].endswith("?"), (words, r["text"])
        assert a.waiting["action"].startswith("agenda_") and len(everyday_events(a)) == 1
    a.handle("cancella la cena con Franco")
    a.handle("sì")
    assert not everyday_events(a)
    a.handle(f"segna cena da Marta {said} alle 20")
    for words in ("cancella la cena da Marta", f"cancella la cena del {day:%d/%m}", "annulla la cena perché sto male", "cancella la cena delle 8 di sera"):
        a.handle(words)
        assert not everyday_events(a), words
        a.act("agenda_restore", {"event": {"title": "Cena da Marta", "start": f"{day}T20:00", "end": f"{day}T21:00"}})


@pytest.mark.parametrize("words, start", [
    ("posticipa di un'ora la riunione delle 10", "11:00"), ("la riunione delle 10 è rimandata di un'ora", "11:00"), ("anticipa di mezz'ora la riunione", "09:30"),
    ("sposta la riunione un'ora dopo", "11:00"), ("sposta la riunione di due ore", "12:00"), ("posticipa la riunione delle dieci di un'ora e mezza", "11:30"),
    ("sposta la riunione un quarto d'ora prima", "09:45"), ("sposta la riunione alle 15", "15:00")])
def test_moved_by_a_length_of_time(words, start):
    a = Assistant()  # «Fatto: spostato a lunedì alle 10:00»: the hour it had already, taken for the new one
    day = date.today() + timedelta(days=5)
    a.handle(f"segna riunione il {day.day} {MONTHS[day.month - 1]} alle 10")
    r = a.handle(words)
    assert everyday_events(a)[0]["start"] == f"{day}T{start}" and r["text"].startswith("Fatto: "), r["text"]


def test_what_lasts_the_whole_day_is_not_moved_by_an_hour():
    a = Assistant()
    day = date.today() + timedelta(days=5)
    a.handle(f"segna gita il {day:%d/%m}")
    later = lambda: everyday_package.do_agenda_move(a, "posticipa di un'ora la gita")  # noqa: E731
    assert "A quando lo sposto?" in later()["text"]
    a.handle(f"segna gita il {day + timedelta(days=1):%d/%m} alle 10")
    later()
    assert [e["start"][11:] for e in everyday_events(a)] == ["00:00", "11:00"]


def test_when_to_move_it_is_asked_and_the_answer_is_enough():
    a = Assistant()
    day = date.today() + timedelta(days=5)
    a.handle(f"segna riunione il {day.day} {MONTHS[day.month - 1]} alle 10")
    assert "A quando lo sposto?" in a.handle("sposta la riunione")["text"]
    a.handle("alle undici")
    assert everyday_events(a)[0]["start"] == f"{day}T11:00"
    a.handle("sposta la riunione di un giorno")
    assert everyday_events(a)[0]["start"] == f"{day + timedelta(days=1)}T11:00"
    assert "è già" in a.handle("sposta la riunione alle 11")["text"]
    assert [e["title"] for e in everyday_package.state(a)["agenda"].events] == ["Riunione"]  # not twice


def test_a_broken_agenda_file_is_kept_aside_not_written_over(tmp_path):
    (tmp_path / "agenda.json").write_text('{"events": [{"id": "pc-1", "title": "Dent', encoding="utf-8")
    ag = agenda.Agenda(tmp_path / "agenda.json")
    assert ag.events == [] and (tmp_path / "agenda.broken.json").read_text(encoding="utf-8").startswith('{"events"')
    ag.add("Dentista", datetime(2031, 3, 15, 10), datetime(2031, 3, 15, 11))
    assert json.loads((tmp_path / "agenda.json").read_text(encoding="utf-8"))["events"][0]["title"] == "Dentista"


def test_an_agenda_held_by_another_program_is_not_an_empty_one(tmp_path, monkeypatch):
    """An antivirus, a backup: it was taken for empty, and the first new appointment was written over all the others."""
    path = tmp_path / "agenda.json"
    old = agenda.Agenda(path)
    old.add("Visita", datetime(2031, 3, 15, 10), datetime(2031, 3, 15, 11))
    held, real = [True], type(path).read_text
    monkeypatch.setattr(config, "time", SimpleNamespace(sleep=lambda s: None, time=time.time))

    def read(self, *a, **k):
        if held[0] and self == path:
            raise PermissionError(13, "held")
        return real(self, *a, **k)
    monkeypatch.setattr(type(path), "read_text", read)
    ag = agenda.Agenda(path)
    ag.add("Spesa", datetime(2031, 3, 16, 10), datetime(2031, 3, 16, 11))
    assert ag.file.unsaved and [e["title"] for e in json.loads(real(path, encoding="utf-8"))["events"]] == ["Visita"]
    held[0], ag.file._tried = False, 0
    ag.notices(datetime(2031, 3, 1))  # the minute's look at the agenda
    assert not ag.file.unsaved and [e["title"] for e in ag.events] == ["Visita", "Spesa"] == [
        e["title"] for e in json.loads(real(path, encoding="utf-8"))["events"]]


def test_said_when_the_disk_does_not_take_it(monkeypatch):
    a = Assistant()
    with monkeypatch.context() as full:  # not monkeypatch.undo(): it would also give back the person's real folders
        full.setattr(config, "time", SimpleNamespace(sleep=lambda s: None, time=time.time))
        full.setattr(config.os, "replace", lambda *a: (_ for _ in ()).throw(PermissionError(13, "held")))
        assert "non riesco a scriverlo sul disco" in a.handle("segna dal dentista martedì alle 10")["text"]
        assert "non riesco a scriverlo sul disco" in a.handle("ricordami tra 10 minuti di togliere la pasta")["text"]
    assert "disco" not in a.handle("segna dal barbiere martedì alle 11")["text"]


def test_the_phone_rings_when_the_pc_does():
    timed = agenda.stored({"title": "Dentista", "start": datetime(2031, 3, 15, 10), "end": datetime(2031, 3, 15, 11),
                           "all_day": False, "remind": None})
    whole = timed | {"all_day": True}
    assert agenda.outgoing(timed)["remind"] == 60 and agenda.outgoing(whole)["remind"] is None
    outlook = microsoft.OutlookCalendar(None, zone="W. Europe Standard Time")
    assert outlook.body(agenda.outgoing(timed))["reminderMinutesBeforeStart"] == 60
    assert outlook.body(agenda.outgoing(whole))["isReminderOn"] is False
    assert google.GoogleCalendar.body(agenda.outgoing(timed))["reminders"]["overrides"][0]["minutes"] == 60


def test_moved_to_a_part_of_the_day():
    from mingo.packages.everyday import _moved

    train = {"id": "x", "title": "Treno", "start": "2026-12-01T10:00", "end": "2026-12-01T11:00"}
    tomorrow = datetime.combine(date.today() + timedelta(days=1), datetime.min.time())
    for where, start in (("a domani mattina alle 7", tomorrow.replace(hour=7)), ("a domani alle 7 di sera", tomorrow.replace(hour=19)),
                         ("a domani a mezzanotte", tomorrow + timedelta(days=1)), ("a domani", tomorrow.replace(hour=10))):
        assert _moved(train, where) == (start, start + timedelta(hours=1)), where
    assert _moved(train, "a stanotte alle 2")[0] > datetime.now()  # never in the past


@pytest.mark.parametrize("said", ["domani sera cena con Luca", "martedì alle 9 viene il tecnico della caldaia", "sabato pranzo dai miei",
                                  "domenica prossima alle 12 battesimo di Matteo", "sì domani alle 5 ci vediamo"])
def test_an_appointment_said_with_no_verb_that_asks(said):
    assert route(said).name == "agenda_add"


@pytest.mark.parametrize("said", ["scrivi a Luca che ci vediamo domani alle 5", "traduci in inglese ci vediamo domani alle 5",
                                  "manda un messaggio a mia figlia che domani alle 5 ho il dentista", "stasera cosa danno al cinema",
                                  "come si dice in inglese domani alle 5 ho una riunione", "domani alle 3 gioca l'Italia"])
def test_words_for_someone_else_are_no_appointment(said):
    found = route(said)
    assert found is None or found.name != "agenda_add"


def test_this_evening_is_tonight():
    now = datetime(2026, 12, 25, 12, 0)
    for text, start, title in (("questa sera cena con Luca", 20, "Cena con Luca"), ("questo pomeriggio alle 5 dentista", 17, "Dentista"),
                               ("questa sera alle 8 cena con Luca", 20, "Cena con Luca"), ("oggi alle 15 o il dentista", 15, "Dentista"),
                               ("sì oggi alle 5 ci vediamo al bar", 17, "Incontro al bar")):
        event = agenda.parse_event(text, now)
        assert (event["start"], event["title"]) == (now.replace(hour=start), title), text


def _pool(own: str, days: int = 9) -> tuple[list[str], str]:
    """«segna piscina il … alle 18», then `own` in the words of the person: [the hours and days left], what Mingo says."""
    a = Assistant()
    a.handle(f"segna piscina il {date.today() + timedelta(days=days):%d/%m} alle 18")
    a.request = own
    said = everyday_package.do_agenda_add(a, own)["text"]
    first = date.today() + timedelta(days=days)
    return [f"{(agenda.start_of(e).date() - first).days:+d} {e['start'][11:]} {e['title']}" for e in everyday_events(a)], said


@pytest.mark.parametrize("own, left", [
    ("facciamo alle 19", ["+0 19:00 Piscina"]), ("meglio il {next}", ["+1 18:00 Piscina"]), ("no scusa, il {next} alle 9", ["+1 09:00 Piscina"]),
    ("facciamo un'ora dopo", ["+0 19:00 Piscina"]), ("meglio mezz'ora prima", ["+0 17:30 Piscina"]), ("non il {same}, il {next}", ["+1 18:00 Piscina"]),
    ("lo stesso giorno alle 20", ["+0 18:00 Piscina", "+0 20:00 Piscina"]), ("il {same} alle 19 però", ["+0 19:00 Piscina"]),
    ("alle 19 invece che alle 18", ["+0 19:00 Piscina"]), ("facciamo anche il {next}", ["+0 18:00 Piscina", "+1 18:00 Piscina"]),
    ("stessa cosa il {next}", ["+0 18:00 Piscina", "+1 18:00 Piscina"]), ("fai lo stesso per il {next}", ["+0 18:00 Piscina", "+1 18:00 Piscina"]),
    ("ripetilo il {next} alle 20", ["+0 18:00 Piscina", "+1 20:00 Piscina"]), ("segnala il {next} alla stessa ora", ["+0 18:00 Piscina", "+1 18:00 Piscina"]),
    ("segna un impegno il {next} alle 9", ["+0 18:00 Piscina", "+1 09:00 Impegno"]),
    # another day said whole is a second one; the same twice is one
    ("segna piscina il {next} alle 18", ["+0 18:00 Piscina", "+1 18:00 Piscina"]), ("segna piscina il {same} alle 18", ["+0 18:00 Piscina"]),
])
def test_what_is_said_after_an_appointment_is_about_that_one(own, left):
    days = {"same": f"{date.today() + timedelta(days=9):%d/%m}", "next": f"{date.today() + timedelta(days=10):%d/%m}"}
    assert _pool(own.format(**days))[0] == left


def test_the_hour_of_an_appointment_that_had_none():
    a, day = Assistant(), f"{date.today() + timedelta(days=9):%d/%m}"
    a.handle(f"segna compleanno di Anna il {day}")
    a.handle(f"segna compleanno di Anna il {day} alle 18")
    assert [e["start"][11:] for e in everyday_events(a)] == ["18:00"]


@pytest.mark.parametrize("mine, said, same", [
    ("Visita cardiologica", "cancella la visita oculistica", False), ("Cena da Marta", "sposta la cena aziendale", False),
    ("Partita di Luca", "cancella la partita Milan Inter", False), ("Visita cardiologica", "cancella la visita", True),
    ("Dentista", "cancella il dentista perché non posso", True), ("Riunione", "annulla la riunione fissata", True)])
def test_one_with_another_name_is_not_the_one_said(mine, said, same):
    event = {"id": "pc-1", "title": mine, "start": "2031-03-15T10:00", "end": "2031-03-15T11:00"}
    assert agenda.matching([event], said, date(2031, 3, 1)) == [event] and agenda.exactly(event, said, date(2031, 3, 1)) is same


@pytest.mark.parametrize("words, start", [
    ("anticipa la riunione di un'ora e 10 minuti", "08:50"), ("posticipa la riunione di un'ora e un quarto", "11:15"),
    ("sposta la riunione avanti di un'ora", "11:00"), ("sposta la riunione indietro di un'ora", "09:00"),
    ("sposta avanti di un'ora la riunione", "11:00"), ("anticipa la riunione di mezz'oretta", "09:30"), ("sposta indietro la riunione di un'ora", "09:00")])
def test_moved_by_hours_and_minutes(words, start):
    a, day = Assistant(), date.today() + timedelta(days=5)
    a.handle(f"segna riunione il {day:%d/%m} alle 10")
    a.handle(words)
    assert everyday_events(a)[0]["start"] == f"{day}T{start}"


def test_moved_by_a_time_said_as_the_answer_and_never_into_the_past():
    a, day = Assistant(), date.today() + timedelta(days=2)
    a.handle(f"segna riunione il {day:%d/%m} alle 10")
    a.handle("sposta la riunione")
    a.handle("di un'ora")
    assert everyday_events(a)[0]["start"] == f"{day}T11:00"
    assert "già passato" in a.handle("anticipa la riunione di 9 giorni")["text"] and everyday_events(a)[0]["start"] == f"{day}T11:00"
    a.handle(f"segna gita il {day:%d/%m}")
    a.handle("posticipa la gita di un giorno")
    assert [e["start"] for e in everyday_events(a) if e["title"] == "Gita"] == [f"{day + timedelta(days=1)}T00:00"]


def test_an_agenda_that_cannot_be_read_is_not_an_empty_one():
    a = Assistant()
    everyday_package.state(a)["agenda"].file.unread = True
    for said in ("che impegni ho domani?", "cancella il dentista", "sposta il dentista a domani"):
        assert a.handle(said)["text"] == everyday_package.NOT_READ


def test_a_thing_to_remember_is_no_appointment():
    assert route("segna che la cena era buona").name == "remember_fact" and route("segna la cena da Paolo").name == "agenda_add"
