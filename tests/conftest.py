import pytest


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    for name in ("Desktop", "Documents", "Downloads", "Pictures", "Music", "Videos"):
        (home / name).mkdir(parents=True)
    monkeypatch.setenv("MINGO_HOME_OVERRIDE", str(home))
    monkeypatch.setenv("MINGO_DATA_DIR", str(tmp_path / "data"))
    return home
