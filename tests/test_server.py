import json
import urllib.error
import urllib.request

import pytest

from mingo.core.assistant import Assistant
from mingo.desktop.server import MingoServer


@pytest.fixture
def server():
    srv = MingoServer(Assistant())
    srv.start()
    yield srv
    srv.stop()


def _call(srv, path, body=None, token=True, host=None):
    req = urllib.request.Request(f"http://127.0.0.1:{srv.port}{path}")
    if token:
        req.add_header("X-Mingo-Token", srv.token)
    if host:
        req.add_header("Host", host)
    if body is not None:
        req.data = json.dumps(body).encode()
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())


def test_requires_token(server):
    with pytest.raises(urllib.error.HTTPError) as exc:
        _call(server, "/api/status", token=False)
    assert exc.value.code == 401


def test_rejects_foreign_host(server):
    with pytest.raises(urllib.error.HTTPError) as exc:
        _call(server, "/api/status", host="evil.example.com")
    assert exc.value.code in (401, 403)


def test_index_requires_token_in_url(server):
    with pytest.raises(urllib.error.HTTPError):
        urllib.request.urlopen(f"http://127.0.0.1:{server.port}/", timeout=5)
    with urllib.request.urlopen(server.url, timeout=5) as r:
        assert b"Mingo" in r.read()


def test_chat_roundtrip(server):
    data = _call(server, "/api/chat", {"text": "è sicuro paypa1.com?"})
    verdict = next(b for b in data["blocks"] if b["type"] == "verdict")
    assert verdict["level"] == "pericolo"


def test_writing_gets_the_ai_ready(server):
    assert _call(server, "/api/warm", {}) == {"ok": True}  # no AI here: nothing starts, nothing breaks


def test_unknown_without_model_offers_download(server):
    data = _call(server, "/api/chat", {"text": "qual è il senso della vita"})
    labels = [b["label"] for blk in data["blocks"] if blk["type"] == "buttons" for b in blk["buttons"]]
    assert any("Scarica" in l for l in labels)


def test_static_path_traversal_blocked(server):
    with pytest.raises(urllib.error.HTTPError) as exc:
        urllib.request.urlopen(f"http://127.0.0.1:{server.port}/ui/../server.py", timeout=5)
    assert exc.value.code == 404


def test_appearance_roundtrip_and_island_sync(server):
    prefs = _call(server, "/api/appearance", {"user_name": "Pietro", "color": "blue", "animations": False})
    assert prefs["user_name"] == "Pietro"
    assert _call(server, "/api/appearance") == prefs
    assert _call(server, "/api/island")["appearance"] == prefs
    with pytest.raises(urllib.error.HTTPError) as exc:
        _call(server, "/api/appearance", {"theme": "invalid"})
    assert exc.value.code == 400
    assert _call(server, "/api/appearance") == prefs


def test_appearance_requires_token_for_reads_and_writes(server):
    for body in (None, {"user_name": "Other"}):
        with pytest.raises(urllib.error.HTTPError) as exc:
            _call(server, "/api/appearance", body, token=False)
        assert exc.value.code == 401
