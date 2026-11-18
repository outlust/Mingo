"""The first start downloads the AI by itself only on PCs that can run it well."""
from mingo import app
from mingo.core.assistant import Assistant


def test_a_light_pc_does_not_download_the_ai_by_itself(monkeypatch):
    a = Assistant()
    for name in ("start_voice_upgrade", "start_brain_upgrade", "start_natural_voice"):
        monkeypatch.setattr(a, name, lambda: None)
    started = []
    monkeypatch.setattr(a.llm.download, "start", lambda: started.append(True))
    monkeypatch.setattr(app.shutil, "disk_usage", lambda p: type("U", (), {"free": 50 * 1024**3})())
    a.settings.profile = "leggero"
    app._maybe_download_models(a)
    assert started == []
    a.settings.profile = "forte"
    app._maybe_download_models(a)
    assert started == [True]
