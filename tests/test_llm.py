"""The AI's instructions, read once on each PC and kept on the disk (mingo/engines/llm.py)."""
import io
import json
import urllib.error

from mingo.core import config
from mingo.engines import llm as llm_module


class Server:
    """llama-server as its answers: what is asked, in order."""

    def __init__(self, broken=()):
        self.asked, self.broken = [], broken

    def urlopen(self, req, timeout=0):
        body = json.loads(req.data)
        if "/slots/0" in req.full_url:
            action = req.full_url.split("action=")[1]
            self.asked.append((action, body["filename"]))
            if action in self.broken:
                raise urllib.error.HTTPError(req.full_url, 400, "", {}, io.BytesIO(b""))
            if action == "save":
                (config.data_dir() / "models" / "istruzioni" / body["filename"]).write_bytes(b"read")
        else:
            self.asked.append(("ask", body["messages"][0]["content"], body["messages"][1]["content"]))
        return io.BytesIO(b'{"choices": [{"message": {"content": "ok"}, "logprobs": {"content": []}}]}')


def _brain(monkeypatch, tmp_path, server: Server, always=("SCEGLI", "PARLA")):
    brain = llm_module.LocalLLM(config.Settings())
    brain.loaded_model = tmp_path / "qwen3-prova.gguf"
    brain.proc, brain.always = object(), lambda: list(always)
    brain.command(tmp_path / "llama-server.exe")  # makes the folder
    monkeypatch.setattr(brain, "ensure_running", lambda: None)
    monkeypatch.setattr(llm_module.urllib.request, "urlopen", server.urlopen)
    return brain


def test_the_instructions_are_read_once_and_come_back_from_the_disk(monkeypatch, tmp_path):
    server = Server()
    brain = _brain(monkeypatch, tmp_path, server)
    old = config.data_dir() / "models" / "istruzioni" / "di-prima.bin"
    old.write_bytes(b"x")
    brain.chat("SCEGLI", "manda una mail a Carla")
    assert server.asked == [("ask", "SCEGLI", "manda una mail a Carla")]  # nothing kept yet
    brain.keep_read()
    first, second = (brain._kept(s).name for s in ("SCEGLI", "PARLA"))
    # what goes on the disk never has a word of the person in it
    assert server.asked[1:] == [("ask", "SCEGLI", "ciao"), ("save", first), ("ask", "PARLA", "ciao"), ("save", second)]
    assert not old.exists()
    del server.asked[:]
    monkeypatch.setattr(brain, "ensure_running", lambda: 1 / 0)
    brain.keep_read()  # nothing new: the AI is not even started
    monkeypatch.setattr(brain, "ensure_running", lambda: None)
    assert server.asked == []
    brain.proc = object()  # started again after a rest
    brain.chat("SCEGLI", "uno")
    brain.next_token("SCEGLI", "due", "")
    brain.chat("PARLA", "tre")
    brain.chat("PARLA e a voce", "quattro")  # what is added at the end keeps the beginning
    brain.chat("altro", "cinque")
    assert server.asked == [("restore", first), ("ask", "SCEGLI", "uno"), ("ask", "SCEGLI", "due"),
                            ("restore", second), ("ask", "PARLA", "tre"),
                            ("restore", second), ("ask", "PARLA e a voce", "quattro"), ("ask", "altro", "cinque")]


def test_long_instructions_are_read_a_piece_at_a_time(monkeypatch, tmp_path):
    """A request that comes meanwhile waits a few seconds, not the 22 s of the whole list of actions."""
    server, long = Server(), "a" * (llm_module.PIECE * 2 + 5)
    _brain(monkeypatch, tmp_path, server, (long,)).keep_read()
    assert [len(x[1]) for x in server.asked if x[0] == "ask"] == [llm_module.PIECE, llm_module.PIECE * 2, len(long)]
    assert [x[0] for x in server.asked].count("save") == 1 and server.asked[-1][0] == "save"


def test_a_file_the_server_does_not_want_is_read_again(monkeypatch, tmp_path):
    server = Server()
    brain = _brain(monkeypatch, tmp_path, server)
    brain.keep_read()
    server.broken, brain.proc = ("restore",), object()
    assert brain.chat("SCEGLI", "uno") == "ok"
    assert not brain._kept("SCEGLI").exists() and brain._kept("PARLA").exists()


def test_the_big_ai_reads_ahead_while_nobody_asks():
    from types import SimpleNamespace

    from mingo.packages.conversation import job_read_ahead

    for big in (True, False):
        read = []
        job_read_ahead(SimpleNamespace(llm=SimpleNamespace(status=lambda: {"chooses": big}, keep_read=lambda: read.append(1))))
        assert bool(read) == big


def test_the_instructions_mingo_keeps_never_change():
    from mingo.core.assistant import Assistant

    a = Assistant()
    always = a._always()
    assert always == a._always() and a.llm.always() == always and len(set(always)) == len(always)
