import sys

import pytest


@pytest.fixture(autouse=True, scope="session")
def never_the_real_folders(tmp_path_factory):
    """Under isolated_home: a test that undoes its patches (monkeypatch.undo) finds another empty home, not the person's Desktop."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("MINGO_HOME_OVERRIDE", str(tmp_path_factory.mktemp("no_home")))
        mp.setenv("MINGO_DATA_DIR", str(tmp_path_factory.mktemp("no_data")))
        yield


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    for name in ("Desktop", "Documents", "Downloads", "Pictures", "Music", "Videos"):
        (home / name).mkdir(parents=True)
    monkeypatch.setenv("MINGO_HOME_OVERRIDE", str(home))
    monkeypatch.setenv("MINGO_DATA_DIR", str(tmp_path / "data"))
    return home


@pytest.fixture(autouse=True)
def no_internet_search(monkeypatch):
    """No test asks DuckDuckGo: a search finds nothing. Tests of the answers give their own pages (tests/test_web.py)."""
    from mingo.tools import browser

    monkeypatch.setattr(browser, "SEARCH_PAGES", ())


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


@pytest.fixture(autouse=True, scope="session")
def no_real_microphone():
    """No test listens to the room it runs in: Mingo's own microphone never opens (those that need one give their own)."""
    from mingo.audio import voice

    def none(self):
        raise voice.EngineUnavailable("no_mic")
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(voice.Recorder, "_stream", none)
        yield


@pytest.fixture(autouse=True)
def answers_in_time(monkeypatch):
    """On a busy PC a test may take more than a second: without this, now and then Mingo would also say «Un momento.»."""
    from mingo.core import assistant

    monkeypatch.setattr(assistant, "VOICE_PATIENCE", 60)


def pytest_configure(config):
    config.addinivalue_line("markers", "silero: uses the real voice detector (Silero VAD)")


@pytest.fixture(autouse=True, scope="session")
def no_real_windows():
    """On Windows the tests would press real buttons (start dictation, download a model, run the PC checks):
    every mingo module behaves as on Linux and processes, files to open and DLL calls are faked."""
    if sys.platform != "win32":
        yield
        return
    import ctypes
    import importlib
    import os
    import pkgutil
    import subprocess

    import psutil

    import mingo

    for info in pkgutil.walk_packages(mingo.__path__, "mingo."):
        if not info.name.startswith(("mingo.app", "mingo.__main__")):
            try:
                importlib.import_module(info.name)
            except Exception:
                pass  # needs something missing: what uses it fails on its own
    with pytest.MonkeyPatch.context() as mp:
        for name, mod in list(sys.modules.items()):
            if name.startswith("mingo") and mod is not None and hasattr(mod, "IS_WINDOWS"):
                mp.setattr(mod, "IS_WINDOWS", False)
        real_popen = subprocess.Popen
        # the engine tests start their own small Python servers: those are real, nothing else is
        mp.setattr(subprocess, "Popen", lambda args, *a, **k: real_popen(args, *a, **k) if args[0] == sys.executable else _FakeProc())
        mp.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a[0] if a else k.get("args"), 0, "", ""))
        for attr in ("call", "check_call"):
            mp.setattr(subprocess, attr, lambda *a, **k: 0)
        mp.setattr(subprocess, "check_output", lambda *a, **k: "" if k.get("text") or k.get("encoding") else b"")
        mp.setattr(os, "startfile", lambda *a, **k: None)
        for attr in ("windll", "oledll", "WinDLL", "OleDLL"):
            mp.setattr(ctypes, attr, _FakeDll(), raising=False)
        for attr in ("kill", "terminate", "suspend", "resume"):
            mp.setattr(psutil.Process, attr, lambda self, *a: None)
        yield


class _FakeProc:
    returncode = 0
    pid = 0
    stdin = stdout = stderr = None

    def poll(self): return 0
    def wait(self, *a, **k): return 0
    def communicate(self, *a, **k): return ("", "")
    def kill(self): pass
    def terminate(self): pass
    def __enter__(self): return self
    def __exit__(self, *a): return False


class _FakeDll:
    """Any function at any depth (ctypes.windll.user32.X): returns 0."""
    def __getattr__(self, attr): return _FakeDll()
    def __getitem__(self, attr): return _FakeDll()
    def __call__(self, *a, **k): return 0
