import json

import pytest

from mingo.core import config
from mingo.engines import llm as llm_module, machine
from mingo.core.assistant import Assistant
from mingo.engines.machine import Machine, engine_threads, plan


def pc(monkeypatch, cores, ram, battery=False):
    monkeypatch.setattr(Machine, "now", classmethod(lambda cls: Machine(cores=cores, ram_gb=ram, on_battery=battery)))


@pytest.mark.parametrize("cores,ram,tier,brain,voice", [
    (2, 8, "leggero", "small", "small"),     # old dual core
    (4, 3.8, "leggero", "small", "small"),   # 4 GB of RAM
    (4, 7.8, "medio", "small", "medium"),    # the average work PC
    (4, 11.8, "medio", "large", "medium"),   # 12 GB: room for the smarter AI
    (6, 15.7, "forte", "large", "turbo"),    # 16 GB, 6 cores: the most precise voice
    (8, 31.8, "forte", "large", "turbo"),
])
def test_the_pc_decides_the_models(cores, ram, tier, brain, voice):
    p = plan(Machine(cores, ram))
    assert (p.tier, p.brain, p.voice) == (tier, brain, voice)


def test_old_big_ai_is_deleted_when_the_new_one_runs(monkeypatch):
    pc(monkeypatch, 8, 16)
    models("small", "large")
    old = config.data_dir() / "models" / "Qwen3-4B-Q4_K_M.gguf"
    old.write_bytes(b"x")
    brain = llm_module.LocalLLM(config.Settings())
    brain._drop_legacy()
    assert not old.exists() and (old.parent / config.LLM_MODELS["small"]["file"]).exists()


def test_a_chosen_profile_wins_over_the_pc():
    assert plan(Machine(8, 32), "leggero").brain == "small"
    assert plan(Machine(2, 4), "forte").brain == "large"


def test_one_core_stays_free_and_half_on_battery():
    assert engine_threads(Machine(4, 8)) == 3
    assert engine_threads(Machine(8, 16, on_battery=True)) == 3
    assert engine_threads(Machine(2, 4)) == 2
    assert engine_threads(Machine(16, 64)) == 8
    assert engine_threads(Machine(1, 2, on_battery=True)) == 1


def test_engines_run_at_low_priority(monkeypatch):
    from mingo.engines import engine

    assert engine.LOW_PRIORITY == getattr(__import__("subprocess"), "BELOW_NORMAL_PRIORITY_CLASS", 0)


def test_the_smarter_ai_where_there_is_memory_also_after_an_update(monkeypatch):
    pc(monkeypatch, 8, 16)
    (config.data_dir() / "settings.json").write_text(json.dumps({"model": config.LLM_MODELS["small"], "llm_context": 4096}))
    s = config.Settings.load()
    assert s.model == config.LLM_MODELS["large"] and s.context() == 8192
    s.profile = "medio"  # chosen by you: light
    s.save()
    assert config.Settings.load().model == config.LLM_MODELS["small"]
    s.profile = "auto"
    s.brain_choice = "small"  # measured too slow
    s.save()
    assert config.Settings.load().model == config.LLM_MODELS["small"]


def models(*names):
    folder = config.data_dir() / "models"
    folder.mkdir(parents=True, exist_ok=True)
    for key in names:
        (folder / config.LLM_MODELS[key]["file"]).write_bytes(b"x")


def test_short_of_memory_the_small_ai_answers(monkeypatch):
    pc(monkeypatch, 8, 16)
    models("small", "large")
    brain = llm_module.LocalLLM(config.Settings(profile="forte", model=dict(config.LLM_MODELS["large"])))
    monkeypatch.setattr(llm_module, "free_ram_gb", lambda: 9.0)
    assert brain.usable_model().name == config.LLM_MODELS["large"]["file"]
    monkeypatch.setattr(llm_module, "free_ram_gb", lambda: 2.5)
    assert brain.usable_model().name == config.LLM_MODELS["small"]["file"]
    brain.loaded_model = brain.model_path  # already loaded: it stays, no reloading
    assert brain.usable_model() == brain.model_path
    brain._drop_legacy()
    assert (brain.model_path.parent / config.LLM_MODELS["small"]["file"]).exists()  # kept for low memory


def test_the_big_ai_measured_too_slow_moves_to_the_small_one(monkeypatch):
    pc(monkeypatch, 8, 16)
    models("small", "large")
    (config.data_dir() / "settings.json").write_text(json.dumps({"profile": "forte"}))
    a = Assistant()
    assert a.llm.model["file"] == config.LLM_MODELS["large"]["file"]
    a.llm.loaded_model = a.llm.model_path
    a.llm.speeds.extend([3.1, 6.5, 2.9])  # one answer was fast enough: not yet
    assert not a.llm.too_slow()
    a.llm.speeds.extend([3.1, 2.5, 2.9])
    assert a.llm.too_slow()
    a._brain_too_slow()
    assert a.llm.model["file"] == config.LLM_MODELS["small"]["file"]
    assert a.settings.brain_choice == "small" and "leggera" in a.news.recent()[0]["text"]


def test_choosing_a_profile_in_the_settings(monkeypatch):
    pc(monkeypatch, 4, 7.8)
    models("small")
    started = []
    monkeypatch.setattr("mingo.engines.engine.Download.start", lambda self: started.append(self.dest.name))
    monkeypatch.setattr("mingo.core.assistant.shutil.disk_usage", lambda p: type("D", (), {"free": 50 * 1024**3})())
    a = Assistant()
    view = a.settings_view()["performance"]
    assert view["profile"] == "auto" and view["tier"] == "medio" and view["machine"] == "4 core, 8 GB di RAM"
    assert view["hint"].startswith("Scelto per il tuo PC: Bilanciato.")
    view = a.set_profile("forte")["performance"]
    assert view["profile"] == "forte" and "Qwen3-4B" in view["brain"]
    assert started == [config.LLM_MODELS["large"]["file"]]  # downloads in the background...
    assert a.llm.usable_model().name == config.LLM_MODELS["small"]["file"]  # ...the small one answers meanwhile
    assert "più intelligente" in a.news.recent()[0]["text"]
    with pytest.raises(ValueError):
        a.set_profile("turbo")
    assert machine.PROFILES[a.set_profile("leggero")["performance"]["profile"]] == "Leggero"
    assert a.whisper.model["file"] == config.VOICE_MODELS["small"]["file"] and a.llm.idle_shutdown == 120
