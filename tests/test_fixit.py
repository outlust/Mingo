"""Mingo as an IT helper: the problem recognised however it is said, the checks, and what it fixes by itself."""
import pytest

from mingo import router
from mingo.assistant import Assistant
from mingo.tools import fixit

HELD_OUT = [  # said differently from packaging/fixit_corpus.py
    ("mi si è staccato internet e non torna più", "internet"), ("il pc dice connesso ma senza internet", "internet"),
    ("perché non riesco ad aprire nessuna pagina?", "internet"), ("netflix non carica, il wifi è collegato", "internet"),
    ("ho collegato le cuffie ma il suono esce ancora dalle casse del portatile", "audio"),
    ("non si sente niente quando guardo un video", "audio"), ("ho messo le cuffie e non sento la musica", "audio"),
    ("le cuffie bluetooth non si sentono", "audio"), ("in videochiamata gli altri non mi sentono", "mic"),
    ("la webcam fa schermo nero su meet", "webcam"), ("ho premuto dei tasti e lo schermo si è girato", "display_rotated"),
    ("è tutto zoomato non vedo niente", "display_resolution"), ("collego la tv col cavo hdmi e resta nera", "second_monitor"),
    ("lo schermo è diventato giallino la sera", "brightness"), ("le cuffie bluetooth non si accoppiano", "bluetooth"),
    ("la stampante è collegata ma non stampa niente", "printer"), ("non riesco a fare la chiocciola", "keyboard"),
    ("la freccia del mouse è sparita", "mouse"), ("il pc non vede l'hard disk esterno", "usb"),
    ("windows si è bloccato durante l'aggiornamento", "updates"), ("la batteria del portatile dura un'ora", "battery"),
    ("l'orologio in basso segna l'ora sbagliata", "time"), ("word si è congelato con il documento aperto", "frozen_app"),
    ("lo schremo è girato", "display_rotated"), ("il bluetotoh non funziona", "bluetooth"),
    ("cerca su internet come pulire lo schermo", None), ("dai, cerca su google come si fa il pane", None),
    ("trovami il file della stampante", None), ("chiudi spotify", None), ("il pc è lento", None),
    ("crea un file chiamato wifi e scrivi la password", None), ("che tempo fa a Milano", None),
]


@pytest.mark.parametrize("said,problem", HELD_OUT)
def test_the_problem_is_recognised(said, problem):
    intent = router.route(said)
    got = intent.args["problem"] if intent and intent.name == "fix_pc" else None
    assert got == problem, (said, intent)


@pytest.fixture
def windows(monkeypatch):
    monkeypatch.setattr(fixit, "IS_WINDOWS", True)
    opened = []
    monkeypatch.setattr(fixit, "open_settings", lambda page: opened.append(page) or True)
    return opened


def test_internet_names_fixed_by_itself(windows, monkeypatch):
    monkeypatch.setattr(fixit, "network_state", lambda: {"up": ["Wi-Fi"], "apipa": [], "wifi": {"ssid": "Casa", "signal": 80}})
    online = iter([False, True])  # down, then up after the DNS memory is emptied
    monkeypatch.setattr(fixit, "internet_works", lambda: next(online))
    monkeypatch.setattr(fixit, "can_reach", lambda: True)
    monkeypatch.setattr(fixit, "names_work", lambda: False)
    flushed = []
    monkeypatch.setattr(fixit, "flush_dns", lambda: flushed.append(1) or True)
    out = Assistant().do_fix_pc("internet")
    assert flushed and out["kind"] == "ok" and out["text"].startswith("Risolto")


def test_internet_off_says_to_turn_on_the_wifi(windows, monkeypatch):
    monkeypatch.setattr(fixit, "network_state", lambda: {"up": [], "apipa": [], "wifi": {}})
    out = Assistant().do_fix_pc("internet")
    assert "non è collegato" in out["text"]
    assert {"label": "Apri il Wi-Fi", "action": "fix_settings", "args": {"page": "wifi"}, "style": "ghost",
            "confirm": None} in out["blocks"][0]["buttons"]


class FakeAudio:
    def __init__(self):
        self.default_id, self.muted, self.vol, self.calls = "spk", True, 0.05, []
        self.outs = [{"id": "spk", "name": "Altoparlanti (Realtek)"}, {"id": "hp", "name": "Cuffie (Jabra Evolve)"}]

    def devices(self, flow):
        return [dict(d, default=d["id"] == self.default_id) for d in self.outs]

    def default(self, flow):
        return next(d for d in self.outs if d["id"] == self.default_id)

    def set_default(self, did):
        self.default_id = did
        return True

    def level(self, flow):
        return self.muted, self.vol

    def set_level(self, flow, muted=None, volume=None):
        self.calls.append((muted, volume))

    def close(self):
        pass


def test_headphones_get_the_sound_unmuted_and_audible(windows, monkeypatch):
    fake = FakeAudio()
    monkeypatch.setattr(fixit, "Audio", lambda: fake)
    out = Assistant().do_fix_pc("audio")
    assert fake.default_id == "hp" and (False, None) in fake.calls and (None, 0.5) in fake.calls
    assert out["kind"] == "ok" and "Jabra" in out["text"]


def test_a_turned_screen_is_straightened(windows, monkeypatch):
    monkeypatch.setattr(fixit, "screens", lambda: [{"device": "\\\\.\\DISPLAY1", "name": "Monitor", "width": 1080,
                                                    "height": 1920, "hz": 60, "angle": 90, "best": (1920, 1080)}])
    done = []
    monkeypatch.setattr(fixit, "straighten", lambda dev: done.append(dev) or True)
    out = Assistant().do_fix_pc("display_rotated")
    assert done == ["\\\\.\\DISPLAY1"] and out["kind"] == "ok"


def test_frozen_programs_offered_to_close(windows, monkeypatch):
    monkeypatch.setattr(fixit, "frozen_programs", lambda: ["chrome.exe"])
    out = Assistant().do_fix_pc("frozen_app")
    assert out["blocks"][0]["buttons"][0]["args"] == {"name": "chrome.exe"} and "Google Chrome" in out["text"]


def test_every_problem_has_an_answer(windows, monkeypatch):
    """Whatever the PC says, each problem ends in words and, where useful, a button (never an error)."""
    for name in ("network_state", "internet_works", "can_reach", "names_work", "screens", "printers",
                 "removable_drives", "frozen_programs", "service_running", "privacy_blocked", "monitor_count"):
        monkeypatch.setattr(fixit, name, lambda *a, **k: None)
    monkeypatch.setattr(fixit, "Audio", FakeAudio)
    monkeypatch.setattr(fixit, "network_state", lambda: {"up": ["Wi-Fi"], "apipa": [], "wifi": {}})
    monkeypatch.setattr(fixit, "screens", lambda: [])
    monkeypatch.setattr(fixit, "printers", lambda: [])
    monkeypatch.setattr(fixit, "removable_drives", lambda: [])
    monkeypatch.setattr(fixit, "frozen_programs", lambda: [])
    monkeypatch.setattr(fixit, "monitor_count", lambda: 1)
    monkeypatch.setattr("time.sleep", lambda s: None)
    a = Assistant()
    for problem in fixit.PROBLEMS:
        out = a.do_fix_pc(problem)
        assert out["text"] and "Non sono riuscito a controllare" not in out["text"], problem
