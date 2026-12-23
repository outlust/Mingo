"""What Mingo asks, it remembers (2026-12-20, the user's chat): «in quale cartella sono questi file?» › «sono sul
desktop» was read as a new request (the desktop icons), «per il meteo mi serve la città» › «Abito Apadova» as a chat.
And «no, fallo tu» after an answer in words does the request instead of explaining it again."""
import json

from mingo.core.assistant import Assistant
from mingo.core.config import user_folders
from mingo.packages.everyday import everyday
from mingo.understanding import catalog, learned


def _files(folder, *names):
    folder.mkdir(parents=True, exist_ok=True)
    for name in names:
        (folder / name).write_text("x", encoding="utf-8")


def test_no_folder_said_the_files_are_looked_for_where_they_are():
    a = Assistant()
    desktop = user_folders()["Desktop"]
    _files(desktop, "idee.md", "frasi.md", "lettera.txt")
    answer = a.handle("No, mi devi mettere le file md dentro una cartella")
    assert sorted(p.name for p in (desktop / "File MD").iterdir()) == ["frasi.md", "idee.md"], answer["text"]
    assert (desktop / "lettera.txt").exists()


def test_in_two_folders_mingo_asks_and_the_answer_said_is_used():
    a = Assistant()
    desktop, docs = user_folders()["Desktop"], user_folders()["Documenti"]
    _files(desktop, "a.md", "b.md")
    _files(docs, "c.md")
    answer = a.handle("mettimi i file punto md in una cartella")
    assert {b["args"].get("path") for blk in answer["blocks"] for b in blk.get("buttons", [])} == {str(desktop), str(docs)}
    answer = a.handle("Sono sul desktop")
    assert sorted(p.name for p in (desktop / "File MD").iterdir()) == ["a.md", "b.md"], answer["text"]
    assert (docs / "c.md").exists() and a.asked is None


def test_a_new_request_is_not_taken_for_the_answer():
    a = Assistant()
    _files(user_folders()["Desktop"], "a.md")
    _files(user_folders()["Documenti"], "c.md")
    a.handle("mettimi i file punto md in una cartella")
    assert a.asked and a.asked["action"] == "group_files_in"
    a.handle("che ore sono")
    assert a._did == "time" and not (user_folders()["Desktop"] / "File MD").exists()


def test_the_city_asked_for_the_weather_is_the_next_answer(monkeypatch):
    a = Assistant()
    a.settings.city = ""
    answer = a.handle("che tempo fa domani?")
    assert "città" in answer["text"] and a.asked["action"] == "weather_in"
    seen = []

    def forecast(self, city):
        seen.append(city)
        if city != "Apadova":
            raise everyday.WeatherError(f"Non trovo la località «{city}».")
        return {"place": "Padova"}
    monkeypatch.setattr(everyday.Weather, "forecast", forecast)
    monkeypatch.setattr(everyday, "describe_weather", lambda data, text, today: f"Domani a {data['place']} c'è il sole.")
    answer = a.handle("Abito Apadova")
    assert seen == ["Apadova"] and "Padova" in answer["text"] and a.settings.city == "Padova"


def test_a_place_heard_glued_to_its_a_is_found(monkeypatch):
    found = {"padova": [{"name": "Padova", "country_code": "IT", "latitude": 45.4, "longitude": 11.9}]}
    monkeypatch.setattr(everyday.Weather, "_search", staticmethod(lambda name: found.get(name.lower(), [])))
    assert everyday.Weather()._place("Apadova")["name"] == "Padova"


def test_fallo_tu_after_words_does_the_request(monkeypatch):
    a = Assistant()
    desktop = user_folders()["Desktop"]
    _files(desktop, "a.md", "b.md", "nota.txt")
    asked = "le cose md sul desktop le vorrei tutte insieme in una cartella"
    a.conversation.add(asked, {"text": "Fai così: clic con il tasto destro…"}, "chat")
    seen = {}

    def chat(system, user, **k):
        seen.update(system=system, enum=k["schema"]["properties"]["intent"]["enum"], user=user)
        return json.dumps({"intent": "group_files", "arg": asked})
    monkeypatch.setattr(a.llm, "status", lambda: {"state": "running", "chooses": True})
    monkeypatch.setattr(a.llm, "chat", chat)
    answer = a.handle("No, fallo tu")
    assert seen["system"].endswith(catalog.ACT) and seen["system"].startswith(catalog.system(catalog.available(a))[:-200]) and "chat" not in seen["enum"] and "nessuna" in seen["enum"]
    assert sorted(p.name for p in (desktop / "File MD").iterdir()) == ["a.md", "b.md"], answer["text"]
    monkeypatch.setattr(a.llm, "chat", lambda *x, **k: json.dumps({"intent": "nessuna", "arg": ""}))
    a.conversation.add("fammi un caffè", {"text": "Non posso…"}, "chat")
    assert "non lo so ancora fare" in a.handle("fallo tu")["text"]


def test_no_right_after_an_ai_reading_forgets_it():
    a = Assistant()
    learned.remember_intent("i file punto md sono sul desktop", "fix_pc", {"problem": "desktop_icons"})
    a._learnt_now = "i file punto md sono sul desktop"
    a.handle("No, mi devi mettere i file md in una cartella")
    assert learned.recall_intent("i file punto md sono sul desktop") is None
