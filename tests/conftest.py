import pytest


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    for name in ("Desktop", "Documents", "Downloads", "Pictures", "Music", "Videos"):
        (home / name).mkdir(parents=True)
    monkeypatch.setenv("MINGO_HOME_OVERRIDE", str(home))
    monkeypatch.setenv("MINGO_DATA_DIR", str(tmp_path / "data"))
    return home


@pytest.fixture(autouse=True)
def office_pc(monkeypatch):
    """Tests run as on an average work PC (4 cores, 8 GB, plugged in), whatever machine runs them."""
    from mingo.engines import machine

    monkeypatch.setattr(machine.Machine, "now", classmethod(lambda cls: machine.Machine(cores=4, ram_gb=7.8)))


@pytest.fixture(autouse=True)
def loudness_only(monkeypatch, request):
    """The test sounds are tones and noise, not voices: Silero rightly hears nobody. Tests that check the voice
    detector itself ask for it with @pytest.mark.silero."""
    if "silero" not in request.keywords:
        from mingo.audio import voice

        monkeypatch.setattr(voice.Speech, "available", property(lambda self: False))


def pytest_configure(config):
    config.addinivalue_line("markers", "silero: uses the real voice detector (Silero VAD)")
