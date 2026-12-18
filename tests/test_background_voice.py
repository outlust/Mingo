import array
import io
import json
import os
import time
import wave
from pathlib import Path

from mingo.core.assistant import Assistant
from mingo.engines.background import Background, News
from mingo.core.config import user_folders
from mingo.audio.voice import clean_transcript, level, to_wav


def _aged(path: Path, days: float) -> Path:
    path.write_bytes(b"x" * 2048)
    past = time.time() - days * 86400
    os.utime(path, (past, past))
    return path


def test_tidy_downloads_moves_only_old_files_and_can_be_undone():
    downloads = user_folders()["Download"]
    _aged(downloads / "vecchia_bolletta.pdf", 20)
    _aged(downloads / "vecchia_foto.jpg", 20)
    _aged(downloads / "appena_scaricato.pdf", 1)
    notes = []
    assistant = Assistant()
    assistant.notify = lambda title, text: notes.append((title, text))  # the files package's job tells through core.notify
    bg = Background(assistant, start_delay=0)

    bg.run("tidy_downloads")

    assert (user_folders()["Documenti"] / "Bollette" / "vecchia_bolletta.pdf").exists()
    assert (user_folders()["Immagini"] / "Foto" / "vecchia_foto.jpg").exists()
    assert (downloads / "appena_scaricato.pdf").exists()
    assert notes and "2 file" in notes[0][1]
    news = assistant.news.recent()
    assert news[0]["icon"] == "tidy"
    undo = next(b for b in news[0]["buttons"] if b["action"] == "undo")
    assistant.act("undo", undo["args"])
    assert (downloads / "vecchia_bolletta.pdf").exists()
    assert assistant.news.recent() == []


def test_due_jobs_respect_settings_and_schedule():
    assistant = Assistant()
    bg = Background(assistant, start_delay=0)
    assert "tidy_downloads" in bg.due()
    assistant.settings.jobs["tidy_downloads"] = False
    assert "tidy_downloads" not in bg.due()
    bg.last_run["health_watch"] = time.time()
    assert "health_watch" not in bg.due()
    assert "index_refresh" in bg.due()
    assistant.settings.packages["files"] = False  # its jobs stop with the files package
    assert "index_refresh" not in bg.due()


def test_news_keeps_one_item_per_key(tmp_path):
    news = News(tmp_path / "news.json")
    news.add("disk", "Disco quasi pieno", key="disk")
    news.add("disk", "Disco quasi pieno (ancora)", key="disk")
    news.add("copy", "Doppioni")
    items = news.recent(10)
    assert [i["text"] for i in items] == ["Doppioni", "Disco quasi pieno (ancora)"]
    assert News(tmp_path / "news.json").recent(10) == items


def test_home_lists_tasks_news_and_actions():
    assistant = Assistant()
    assistant.news.add("shield", "Prova")
    data = assistant.home()
    assert len(data["tasks"]) >= 5
    assert data["news"][0]["text"] == "Prova"
    assert data["voice"]["state"] == "missing"


def test_listen_without_voice_model_starts_download(monkeypatch):
    """Nothing on the PC understands the voice yet: the microphone's recogniser downloads (not Whisper too)."""
    assistant = Assistant()
    started = []
    monkeypatch.setattr(assistant.ears, "start_download", lambda: started.append("ears"))
    monkeypatch.setattr(assistant.whisper.download, "start", lambda: started.append("whisper"))
    result = assistant.listen()
    assert started == ["ears"] and result["downloading"] and assistant.ears.model["size"] in result["error"]
    assert result["progress"] == "ears"  # the chat shows a live progress bar


def test_download_actions_show_live_progress(monkeypatch):
    assistant = Assistant()
    monkeypatch.setattr(assistant.whisper.download, "start", lambda: None)
    monkeypatch.setattr(assistant.llm.download, "start", lambda: None)
    monkeypatch.setattr(assistant.ears, "start_download", lambda: None)
    assert assistant.act("download_voice", {})["blocks"] == [{"type": "progress", "engine": "voice"}]
    assert assistant.act("download_ears", {})["blocks"] == [{"type": "progress", "engine": "ears"}]
    assert assistant.act("download_model", {})["blocks"] == [{"type": "progress", "engine": "llm"}]
    assistant.llm.download.state["active"] = True
    assert assistant.llm_missing("missing")["blocks"] == [{"type": "progress", "engine": "llm"}]


def test_wav_and_level_helpers():
    pcm = (b"\x00\x10" * 1600)
    data = to_wav(pcm)
    with wave.open(io.BytesIO(data)) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (16000, 1, 2)
    assert level(pcm) == 4096
    assert level(b"") == 0


def test_clean_transcript_drops_whisper_noise():
    assert clean_transcript(" [BLANK_AUDIO] ") == ""
    assert clean_transcript("\n Trovami la fattura della luce.\n") == "Trovami la fattura della luce"


def test_quiet_voice_is_raised_and_noise_words_are_dropped():
    from mingo.audio.voice import PROMPT, normalize

    quiet = array.array("h", [0, 1000, -2000, 500]).tobytes()
    louder = array.array("h", normalize(quiet))
    assert max(map(abs, louder)) > 14000
    assert normalize(array.array("h", [0, 30000]).tobytes()) == array.array("h", [0, 30000]).tobytes()
    assert clean_transcript(" Apri i download. [Musica] Sottotitoli creati dalla comunità Amara.org ") == "Apri i download"
    assert clean_transcript(PROMPT) == ""


def test_voice_model_follows_the_pc(monkeypatch):
    from mingo.core import config

    from mingo.engines import machine

    monkeypatch.setattr(machine.Machine, "now", classmethod(lambda cls: machine.Machine(cores=8, ram_gb=16)))
    assert config.default_voice_model()["file"] == "ggml-large-v3-turbo-q5_0.bin"
    # a saved setting from an older version is upgraded on a capable PC...
    (config.data_dir() / "settings.json").write_text(json.dumps({"voice_model": {"file": "ggml-small-q5_1.bin", "name": "x", "url": "y"}}))
    assert config.Settings.load().voice_model == config.VOICE_MODELS["turbo"]
    # ...and stays light on a weak one
    monkeypatch.setattr(machine.Machine, "now", classmethod(lambda cls: machine.Machine(cores=2, ram_gb=8)))
    assert config.Settings.load().voice_model == config.VOICE_MODELS["small"]


def test_the_model_in_use_is_never_deleted_as_old():
    from mingo.core.config import VOICE_MODELS, data_dir
    from mingo.audio.voice import Whisper

    small = data_dir() / "models" / "ggml-small-q5_1.bin"
    small.parent.mkdir(parents=True, exist_ok=True)
    small.write_bytes(b"x")
    Whisper(dict(VOICE_MODELS["small"]))._drop_legacy()
    assert small.exists()


def test_audio_context_follows_the_length_of_the_clip():
    from mingo.audio.voice import AUDIO_CTX_MIN, audio_ctx

    def clip(seconds):
        return to_wav(b"\x00\x00" * int(16000 * seconds))

    assert audio_ctx(clip(2)) == AUDIO_CTX_MIN
    assert audio_ctx(clip(20)) == 50 * 20 + 128
    assert audio_ctx(clip(40)) == 1500


def test_precise_voice_measured_too_slow_moves_to_the_light_one(monkeypatch):
    from mingo.core import config
    from mingo.audio.voice import Whisper

    monkeypatch.setattr(Whisper, "upgrade_pending", lambda self: True)
    started = []
    monkeypatch.setattr("mingo.engines.engine.Download.start", lambda self: started.append(self.dest.name))
    assistant = Assistant()
    assert assistant.whisper.model["file"] == "ggml-medium-q5_0.bin"

    assistant.whisper.recent.extend([9.5, 3.0, 11.0])  # one phrase was quick: not enough to decide
    assistant._check_voice_speed()
    assert assistant.whisper.model["file"] == "ggml-medium-q5_0.bin"

    assistant.whisper.recent.extend([9.5, 12.0, 10.1])
    assistant._check_voice_speed()
    assert assistant.whisper.model["file"] == "ggml-small-q5_1.bin"
    assert "ggml-medium-q5_0.bin" in assistant.whisper.legacy_files  # keeps working while the light one downloads
    assert started == ["ggml-small-q5_1.bin"]
    assert "veloce" in assistant.news.recent()[0]["text"]
    # the choice survives a restart, even on a PC with many cores
    assert config.Settings.load().voice_model["file"] == "ggml-small-q5_1.bin"


def test_tidy_downloads_never_starts_the_ai(monkeypatch):
    from mingo.packages.files import job_tidy_downloads
    from mingo.packages.files import organize
    _aged(user_folders()["Download"] / "scan0001.pdf", 20)
    assistant = Assistant()
    asked = []
    monkeypatch.setattr(organize, "plan_by_topic", lambda folder, **k: asked.append(k["llm"]) or {"items": []})
    for state, llm in (("ready", None), ("running", assistant.llm)):  # ready = only on the disk
        monkeypatch.setattr(assistant.llm, "status", lambda state=state: {"state": state})
        job_tidy_downloads(assistant)
        assert asked[-1] is llm, state


def test_heavy_jobs_wait_for_windows_to_finish_starting(monkeypatch):
    from mingo.engines import background
    monkeypatch.setattr(background.psutil, "cpu_percent", lambda interval: 5)
    monkeypatch.setattr(background.psutil, "sensors_battery", lambda: None)
    monkeypatch.setattr(background.psutil, "boot_time", lambda: time.time() - 60)
    assert background._pc_is_busy()
    monkeypatch.setattr(background.psutil, "boot_time", lambda: time.time() - 3600)
    assert not background._pc_is_busy()


def test_a_slow_voice_steps_down_one_model_at_a_time(monkeypatch):
    """turbo too slow on this PC › medium (not straight to small); medium too slow › small."""
    from mingo.core import config
    from mingo.core.assistant import Assistant

    a = Assistant()
    for start, then in (("turbo", "medium"), ("medium", "small")):
        a.settings.voice_model = dict(config.VOICE_MODELS[start])
        a.whisper = a._new_whisper()
        monkeypatch.setattr(a.whisper, "too_slow", lambda: True)
        monkeypatch.setattr(a, "start_voice_upgrade", lambda: None)
        a._check_voice_speed()
        assert a.settings.voice_model["file"] == config.VOICE_MODELS[then]["file"] and a.settings.voice_choice == then
        assert config.Settings.load().voice_model["file"] == config.VOICE_MODELS[then]["file"]  # it stays so
    a.whisper = a._new_whisper()
    monkeypatch.setattr(a.whisper, "too_slow", lambda: True)
    a._check_voice_speed()
    assert a.settings.voice_choice == "small"  # nothing lighter than small
