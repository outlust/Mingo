"""Mingo as an IT helper: the problem recognised however it is said, the checks, and what it fixes by itself."""
import pytest

from mingo.understanding import problems, router
from mingo.core.assistant import Assistant
from mingo.packages.audio_video import windows as audio_video
from mingo.packages.devices import windows as devices
from mingo.packages.internet import windows as internet
from mingo.packages.pc import windows as pc
from mingo.packages.screen import windows as screen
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
    ("il simbolo dell'euro non esce", "keyboard"), ("ho speso due euro sbagliati", None),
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


class FakeNet:
    """A PC's network, as the Wi-Fi switch, the cards and the router leave it."""

    def __init__(self, monkeypatch, **state):
        self.radio_on, self.hardware_off, self.airplane, self.ssid = True, False, False, "Casa"
        self.wifi, self.known, self.cards, self.internet, self.dns, self.router = True, ["Casa"], [], True, True, True
        self.connected, self.apipa, self.can_turn_on, self.did = True, False, True, []
        self.__dict__.update(state)
        for name in ("gateways", "wifi_details", "airplane_mode", "turn_wifi_on", "known_networks_in_range",
                     "connect_wifi", "wait_for_network", "adapters", "enable_adapter", "ping", "internet_works",
                     "can_reach", "names_work", "flush_dns", "renew_address", "network_state"):
            monkeypatch.setattr(internet, name, getattr(self, name))

    def gateways(self):
        return ["192.168.1.1"] if (self.connected and self.radio_on and self.wifi) or getattr(self, "cable", False) else []

    def wifi_details(self):
        if not self.wifi:
            return {"present": False}
        on = self.radio_on and not self.hardware_off
        return {"present": True, "radio_on": on, "hardware_off": self.hardware_off, "connected": on and self.connected,
                "ssid": self.ssid if on and self.connected else "", "signal": 80 if on and self.connected else None}

    def airplane_mode(self):
        return self.airplane

    def turn_wifi_on(self):
        self.did.append("wifi on")
        if self.can_turn_on:
            self.radio_on = True
        return self.radio_on

    def known_networks_in_range(self):
        return list(self.known)

    def connect_wifi(self, name):
        self.did.append(f"connect {name}")
        self.connected = True
        return True

    def wait_for_network(self, seconds=12):
        return bool(self.gateways())

    def adapters(self):
        return self.cards

    def enable_adapter(self, name):
        self.did.append(f"enable {name}")
        return False

    def ping(self, host):
        return self.router

    def internet_works(self):
        return self.internet and bool(self.gateways()) and self.dns

    def can_reach(self):
        return self.internet

    def names_work(self):
        return self.dns

    def flush_dns(self):
        self.did.append("flush")
        self.dns = True
        return True

    def renew_address(self):
        self.did.append("renew")

    def network_state(self):
        return {"up": [], "apipa": ["Wi-Fi"] if self.apipa else [], "wifi": {}}


def test_wifi_turned_off_is_turned_back_on_first(windows, monkeypatch):
    """«Il wifi non va» with the Wi-Fi switched off: Mingo switches it on before talking about routers."""
    net = FakeNet(monkeypatch, radio_on=False)
    out = Assistant().do_fix_pc("internet")
    assert net.did[0] == "wifi on" and out["kind"] == "ok"
    assert out["text"].startswith("Risolto: ho riacceso il Wi-Fi") and "router" not in out["text"]


def test_wifi_off_by_the_laptop_key_is_explained(windows, monkeypatch):
    FakeNet(monkeypatch, radio_on=False, hardware_off=True)
    out = Assistant().do_fix_pc("internet")
    assert "tasto" in out["text"] and "modem" not in out["text"]


def test_wifi_on_but_not_connected_joins_a_known_network(windows, monkeypatch):
    net = FakeNet(monkeypatch, connected=False)
    out = Assistant().do_fix_pc("internet")
    assert "connect Casa" in net.did and out["kind"] == "ok" and "«Casa»" in out["text"]


def test_no_known_network_asks_to_choose_one(windows, monkeypatch):
    FakeNet(monkeypatch, connected=False, known=[])
    out = Assistant().do_fix_pc("internet")
    assert "Scegli la tua rete" in out["text"]
    assert out["blocks"][-1]["buttons"][0]["args"] == {"page": "wifi"}


def test_unplugged_cable_on_a_desktop(windows, monkeypatch):
    FakeNet(monkeypatch, wifi=False, cards=[{"name": "Ethernet", "status": "Disconnected", "wifi": False, "wired": True}])
    out = Assistant().do_fix_pc("internet")
    assert "cavo" in out["text"] and "router non va" not in out["text"]


def test_disabled_wifi_card_is_reported(windows, monkeypatch):
    net = FakeNet(monkeypatch, wifi=False, cards=[{"name": "Wi-Fi", "status": "Disabled", "wifi": True, "wired": False}])
    out = Assistant().do_fix_pc("internet")
    assert "enable Wi-Fi" in net.did and "disattivata" in out["text"]


def test_airplane_mode_without_wifi_card(windows, monkeypatch):
    FakeNet(monkeypatch, wifi=False, airplane=True)
    assert "modalità aereo" in Assistant().do_fix_pc("internet")["text"]


def test_internet_names_fixed_by_itself(windows, monkeypatch):
    net = FakeNet(monkeypatch, dns=False)
    out = Assistant().do_fix_pc("internet")
    assert "flush" in net.did and out["kind"] == "ok" and out["text"].startswith("Risolto")


def test_router_without_internet_is_the_last_answer(windows, monkeypatch):
    FakeNet(monkeypatch, internet=False)
    out = Assistant().do_fix_pc("internet")
    assert "il router non va su internet" in out["text"]


def test_working_internet_says_so(windows, monkeypatch):
    out = (FakeNet(monkeypatch), Assistant().do_fix_pc("internet"))[1]
    assert out["kind"] == "ok" and out["text"].startswith("Internet funziona")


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
    monkeypatch.setattr(audio_video, "Audio", lambda: fake)
    out = Assistant().do_fix_pc("audio")
    assert fake.default_id == "hp" and (False, None) in fake.calls and (None, 0.5) in fake.calls
    assert out["kind"] == "ok" and "Jabra" in out["text"]


def test_a_turned_screen_is_straightened(windows, monkeypatch):
    monkeypatch.setattr(screen, "screens", lambda: [{"device": "\\\\.\\DISPLAY1", "name": "Monitor", "width": 1080,
                                                     "height": 1920, "hz": 60, "angle": 90, "best": (1920, 1080)}])
    done = []
    monkeypatch.setattr(screen, "straighten", lambda dev: done.append(dev) or True)
    out = Assistant().do_fix_pc("display_rotated")
    assert done == ["\\\\.\\DISPLAY1"] and out["kind"] == "ok"


def test_frozen_programs_offered_to_close(windows, monkeypatch):
    monkeypatch.setattr(pc, "frozen_programs", lambda: ["chrome.exe"])
    out = Assistant().do_fix_pc("frozen_app")
    assert out["blocks"][0]["buttons"][0]["args"] == {"name": "chrome.exe"} and "Google Chrome" in out["text"]


def test_every_problem_has_an_answer(windows, monkeypatch):
    """Whatever the PC says, each problem ends in words and, where useful, a button (never an error)."""
    FakeNet(monkeypatch, internet=False)
    monkeypatch.setattr(pc, "frozen_programs", lambda *a, **k: None)
    for name in ("screens", "monitor_count"):
        monkeypatch.setattr(screen, name, lambda *a, **k: None)
    monkeypatch.setattr(audio_video, "privacy_blocked", lambda what: None)
    monkeypatch.setattr(devices, "service_running", lambda name: None)
    monkeypatch.setattr(audio_video, "Audio", FakeAudio)
    monkeypatch.setattr(screen, "screens", lambda: [])
    monkeypatch.setattr(devices, "printers", lambda: [])
    monkeypatch.setattr(devices, "removable_drives", lambda: [])
    monkeypatch.setattr(pc, "frozen_programs", lambda: [])
    monkeypatch.setattr(screen, "monitor_count", lambda: 1)
    monkeypatch.setattr("time.sleep", lambda s: None)
    a = Assistant()
    for problem in problems.for_ai():
        out = a.do_fix_pc(problem)
        assert out["text"] and "Non sono riuscito a controllare" not in out["text"], problem


def test_wifi_switched_off_and_bluetooth_on_by_voice(windows, monkeypatch):
    from mingo.tools import pcdo

    monkeypatch.setattr(pcdo, "IS_WINDOWS", True)
    switched = []
    monkeypatch.setattr(fixit, "set_radio", lambda kind, on: switched.append((kind, on)) or True)
    a = Assistant()
    for said in ("spegni il wifi", "accendi il bluetooth"):
        intent = router.route(said)
        out = a.do_pc_do(**intent.args)
        button = out["blocks"][0]["buttons"][0]["action"] if out["blocks"] else None
        if button:  # switching off only asks: the button does it
            out = a.act(button, {})
        assert out["kind"] == "ok"
    assert switched == [("wifi", False), ("bluetooth", True)]


def test_turn_on_the_wifi_reconnects_too(windows, monkeypatch):
    net = FakeNet(monkeypatch, radio_on=False)
    from mingo.tools import pcdo

    monkeypatch.setattr(pcdo, "IS_WINDOWS", True)
    out = Assistant().do_pc_do("wifi_on")
    assert net.did[0] == "wifi on" and out["kind"] == "ok"


@pytest.mark.parametrize("said, problem", [  # the simplest way people say it
    ("non va internet", "internet"), ("wifi non va", "internet"), ("niente internet", "internet"), ("internet c'è?", "internet"),
    ("ho problemi con il wifi", "internet"), ("audio rotto", "audio"), ("niente audio", "audio"), ("le cuffie non vanno", "audio"),
    ("batteria non va", "battery"), ("chiavetta ko", "usb"), ("aiuto chrome non va", "frozen_app"), ("google chrome non va", "frozen_app"),
    ("problema stampante", "printer"), ("mouse morto", "mouse"), ("la data non va", "time"), ("microfono non va", "mic"),
    ("la webcam non funziona", "webcam"), ("tastiera rotta", "keyboard"), ("hdmi non va", "second_monitor"),
    ("aggiornamenti non vanno", "updates"), ("sono connesso?", "internet"),
])
def test_the_simplest_way_of_saying_it(said, problem):
    got = router.route(said)
    assert got is not None and got.name == "fix_pc" and got.args["problem"] == problem, (said, got)


@pytest.mark.parametrize("said, action", [
    ("batteria?", "battery_level"), ("volume su", "volume_up"), ("più piano", "volume_down"), ("muto", "mute"), ("zitto", "mute"),
    ("wifi on", "wifi_on"), ("wifi off", "wifi_off"), ("bluetooth on", "bluetooth_on"), ("niente, wifi on", "wifi_on"),
    ("luminosità su", "brightness_up"), ("blocca pc", "lock"), ("ip?", "ip_address"), ("cartella download", "open_folder"),
])
def test_short_commands(said, action):
    got = router.route(said)
    assert got is not None and got.name == "pc_do" and got.args["action"] == action, (said, got)


@pytest.mark.parametrize("said, problem", [  # the team's list «Problemi del PC e soluzioni»
    ("il pc si accende ma lo schermo resta nero", "black_screen"), ("il monitor dice nessun segnale", "black_screen"),
    ("la pagina web è diventata gigante", "browser_zoom"), ("la finestra del programma è fuori dallo schermo", "offscreen_window"),
    ("ho staccato il secondo monitor e adesso word non si vede più", "offscreen_window"),
    ("sono sparite le icone dal desktop", "desktop_icons"), ("il sito mostra la pagina vecchia", "browser_cache"),
    ("non riesco a disinstallare un programma", "uninstall_blocked"), ("la barra delle applicazioni è bloccata", "taskbar"),
    ("il menu start non si apre", "start_menu"), ("chrome non compila più le password salvate", "browser_passwords"),
    ("i pdf si aprono con il programma sbagliato", "wrong_app"), ("non riesco a rinominare il file perché è in uso", "file_in_use"),
    ("i siti danno errore connessione non privata", "cert_error"), ("quando scrivo le lettere si cancellano", "overwrite_mode"),
    ("il pc ci mette tanto ad avviarsi", "boot_slow"), ("non riesco ad aprire un file rar", "archive"),
    ("compaiono pop-up che dicono che ho un virus", "browser_popups"), ("lo schermo sfarfalla", "graphics_glitch"),
    ("non riesco a svuotare il cestino", "recycle_bin"), ("word è in inglese", "app_language"),
    ("internet va solo su firefox ma non su chrome", "browser_only"), ("sento solo da una cuffia", "audio_balance"),
    ("non riesco a espellere la chiavetta", "usb_eject"), ("windows non accetta la mia password", "login_password"),
    ("chrome dice err_name_not_resolved", "dns_error"), ("discord si apre ma è tutto bianco", "blank_window"),
    ("il percorso è troppo lungo e non cancella la cartella", "long_path"), ("la tastiera wireless non scrive", "wireless_input"),
])
def test_the_teams_list_of_problems(said, problem):
    got = router.route(said)
    assert got is not None and got.name == "fix_pc" and got.args["problem"] == problem, (said, got)


def test_guides_answer_with_their_button(windows, monkeypatch):
    out = Assistant().do_fix_pc("offscreen_window")
    assert "Alt+Spazio" in out["text"] and out["blocks"][0]["buttons"][0]["action"] == "fix_offscreen"
    out = Assistant().do_fix_pc("boot_slow")
    assert out["blocks"][0]["buttons"][0]["args"] == {"page": "startup"}


def test_off_screen_windows_brought_back(windows, monkeypatch):
    monkeypatch.setattr(screen, "windows_off_screen", lambda: 2)
    assert "2 finestre" in Assistant().act("fix_offscreen", {})["text"]
