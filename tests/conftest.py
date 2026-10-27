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
    from mingo import machine

    monkeypatch.setattr(machine.Machine, "now", classmethod(lambda cls: machine.Machine(cores=4, ram_gb=7.8)))
