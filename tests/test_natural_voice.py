from types import SimpleNamespace

import pytest

from mingo.audio import speech


@pytest.fixture
def voice_pc(tmp_path, monkeypatch):
    monkeypatch.setattr(speech, "IS_WINDOWS", True)
    monkeypatch.setattr(speech, "data_dir", lambda: tmp_path)
    monkeypatch.setattr(speech.NaturalVoice, "binary", lambda self: tmp_path / "piper.exe")
    return tmp_path


def test_cached_newer_voice_is_replaced_as_a_pair_without_deleting_it(voice_pc, monkeypatch):
    legacy = voice_pc / "models" / "piper"
    legacy.mkdir(parents=True)
    old_model = legacy / "it_IT-paola-medium.onnx"
    old_config = legacy / "it_IT-paola-medium.onnx.json"
    old_model.write_bytes(b"newer model")
    old_config.write_text('{"piper_version":"1.5.0","phoneme_id_map":{"aɪ":[161]}}', encoding="utf-8")
    (legacy / "it_IT-paola-medium.onnx.part").write_bytes(b"old partial download")
    voice = speech.NaturalVoice()
    assert not voice.ready(), "Piper 2023 must not consume the cached 1.5 voice"
    started = []
    monkeypatch.setattr(speech.Download, "start", lambda download: started.append(download))
    assert voice.start_download()
    assert {d.dest for d in started} == {voice.model, voice.config}
    assert voice.model.parent == voice.config.parent != legacy
    assert voice.config_download.url == voice.download.url + ".json"
    assert "/resolve/6099e03d8b3e57a6ab0ba10c7e38c4d79c6e3549/" in voice.download.url
    assert voice.download.sha256 and voice.config_download.sha256
    assert old_model.read_bytes() == b"newer model" and old_config.exists()


def test_voice_waits_for_both_pinned_downloads(voice_pc):
    voice = speech.NaturalVoice()
    voice.model.parent.mkdir(parents=True, exist_ok=True)
    voice.model.write_bytes(b"downloaded model")
    assert not voice.ready()
    voice.config.write_text("{}")
    assert voice.ready()
    voice.model.unlink()
    assert not voice.ready()


def test_piper_failure_keeps_unicode_diagnostics(voice_pc, monkeypatch, caplog):
    proc = SimpleNamespace(returncode=3221226505,
                           communicate=lambda *a, **k: (None, '"aɪ" is not a single codepoint'.encode()))
    options = {}
    def popen(*args, **kwargs):
        options.update(kwargs)
        return proc
    monkeypatch.setattr(speech.subprocess, "Popen", popen)
    voice = speech.NaturalVoice()
    assert not voice.synthesize(voice.binary(), "Ciao.", voice_pc / "speech.wav")
    assert options["stderr"] == speech.subprocess.PIPE
    assert "0xC0000409" in caplog.text and "aɪ" in caplog.text
    assert voice._proc is None


def test_piper_success_requires_audio_output(voice_pc, monkeypatch):
    proc = SimpleNamespace(returncode=0, communicate=lambda *a, **k: (None, b""))
    monkeypatch.setattr(speech.subprocess, "Popen", lambda *a, **k: proc)
    voice = speech.NaturalVoice()
    wav = voice_pc / "speech.wav"
    assert not voice.synthesize(voice.binary(), "Ciao.", wav)
    wav.write_bytes(bytes(2048))
    assert voice.synthesize(voice.binary(), "Ciao.", wav)


def test_natural_voice_does_not_download_on_mac(voice_pc, monkeypatch):
    monkeypatch.setattr(speech, "IS_WINDOWS", False)
    def no_download(self):
        pytest.fail("Piper Windows model must not download on macOS")
    monkeypatch.setattr(speech.Download, "start", no_download)
    assert not speech.NaturalVoice().start_download()
