import sys
import textwrap
import threading
import time
from pathlib import Path

from mingo.core.config import data_dir
from mingo.engines import engine as engine_module
from mingo.engines.engine import Download, ManagedServer

FAKE_SERVER = textwrap.dedent("""
    import sys, time
    from http.server import BaseHTTPRequestHandler, HTTPServer
    time.sleep(1.5)  # slow start, like a model being loaded
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200); self.end_headers(); self.wfile.write(b"ok")
        def log_message(self, *a):
            pass
    HTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
""")


class FakeEngine(ManagedServer):
    binary_name = "fake-engine"

    def __init__(self, script: Path):
        self.script = script
        super().__init__({"name": "fake", "file": "fake.bin", "url": "http://invalid/fake.bin"})

    def binary(self):
        return self.script

    def command(self, binary):
        return [sys.executable, str(binary), str(self.port)]


def _engine(tmp_path) -> FakeEngine:
    script = tmp_path / "fake_server.py"
    script.write_text(FAKE_SERVER)
    model = data_dir() / "models" / "fake.bin"
    model.parent.mkdir(parents=True, exist_ok=True)
    model.write_bytes(b"x")
    return FakeEngine(script)


def test_engine_is_never_considered_idle_while_starting(tmp_path):
    engine = _engine(tmp_path)
    engine.idle_shutdown = 0
    results = []

    def call():
        engine.ensure_running()
        results.append(engine.ready)

    threads = [threading.Thread(target=call) for _ in range(2)]
    for t in threads:
        t.start()
    time.sleep(0.5)
    assert not engine.idle_expired()  # still loading: must not be stopped
    for t in threads:
        t.join(10)
    try:
        assert results == [True, True]
        time.sleep(0.05)
        assert engine.idle_expired()  # ready and unused: may be stopped now
    finally:
        engine.stop()
    assert engine.proc is None and not engine.ready


def test_old_model_works_while_the_new_one_downloads_then_is_replaced(tmp_path):
    script = tmp_path / "fake_server.py"
    script.write_text(FAKE_SERVER)
    models = data_dir() / "models"
    models.mkdir(parents=True, exist_ok=True)
    old = models / "old.bin"
    old.write_bytes(b"old")

    class Upgraded(FakeEngine):
        legacy_files = ("old.bin",)

    engine = Upgraded(script)
    assert engine.upgrade_pending() and engine.status()["state"] == "ready"
    engine.ensure_running()
    assert engine.loaded_model == old and old.exists()

    (models / "fake.bin").write_bytes(b"new")  # the download finished
    engine.ensure_running()
    assert engine.loaded_model == models / "fake.bin"
    assert not old.exists() and not engine.upgrade_pending()
    engine.stop()


def test_download_that_stops_early_is_resumed(tmp_path, monkeypatch):
    from http.server import BaseHTTPRequestHandler, HTTPServer

    body = bytes(range(256)) * 400

    class Flaky(BaseHTTPRequestHandler):
        def do_GET(self):
            rng = self.headers.get("Range")
            if rng:  # second attempt: the rest of the file
                start = int(rng.split("=")[1].rstrip("-"))
                self.send_response(206)
                self.send_header("Content-Length", str(len(body) - start))
                self.end_headers()
                self.wfile.write(body[start:])
            else:  # first attempt: the connection drops halfway
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body[: len(body) // 2])
                self.close_connection = True

        def log_message(self, *a):
            pass

    server = HTTPServer(("127.0.0.1", 0), Flaky)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(engine_module.time, "sleep", lambda s: None)
    dest = tmp_path / "model.bin"
    d = Download(f"http://127.0.0.1:{server.server_port}/model.bin", dest)
    d._run()
    server.shutdown()
    assert d.state["error"] is None
    assert dest.read_bytes() == body


def test_engines_left_by_a_crash_are_stopped_but_not_the_users(monkeypatch):
    stopped = []

    class Proc:
        def __init__(self, name, exe):
            self.info = {"name": name, "exe": exe}

        def terminate(self):
            stopped.append(self.info["exe"])

    ours = str(data_dir() / "bin" / "llama-server.exe")
    whisper = str(data_dir() / "bin" / "whisper" / "whisper-server")
    procs = [Proc("llama-server.exe", ours), Proc("whisper-server", whisper),
             Proc("llama-server.exe", "C:/Users/Ada/llama/llama-server.exe"), Proc("notepad.exe", None)]
    monkeypatch.setattr(engine_module.psutil, "process_iter", lambda attrs: procs)
    engine_module.stop_leftovers()
    assert stopped == [ours, whisper]


def test_a_model_already_on_the_pc_is_reused_and_a_damaged_one_downloaded_again(tmp_path):
    import hashlib
    import os
    from mingo.core.config import home_dir

    body = b"model bytes" * 1000
    sha = hashlib.sha256(body).hexdigest()
    elsewhere = home_dir() / ".lmstudio" / "models" / "someone" / "some-model" / "m.gguf"
    elsewhere.parent.mkdir(parents=True)
    elsewhere.write_bytes(body)
    (home_dir() / "Downloads" / "m.gguf").write_bytes(b"not the same file")  # by name, but not it: skipped
    dest = data_dir() / "models" / "m.gguf"
    d = Download("http://invalid/m.gguf", dest, sha)
    d._run()  # the URL cannot be reached: only the copy on the PC can make it
    assert d.state["error"] is None and dest.read_bytes() == body and elsewhere.exists()
    assert engine_module._is_verified(dest)

    started = []
    d.start = lambda: started.append(True)
    d.check()
    assert not started  # checked once: not read again
    dest.write_bytes(b"damaged" + body[7:])
    os.utime(dest, (1, 1))
    d.check()
    assert started and not dest.exists()  # damaged: removed, downloaded again
