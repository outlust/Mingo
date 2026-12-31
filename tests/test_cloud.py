import json
import re
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

from mingo.core.assistant import Assistant
from mingo.cloud import google
from mingo.cloud.bridge import Bridge, plain_text
from mingo.core.config import user_folders
from mingo.understanding.router import route

CLIENT = {"client_id": "test-client.apps.googleusercontent.com", "client_secret": "s3cr3t"}


class FakeGoogle:
    """Answers like Google's token and Drive endpoints, in memory."""

    def __init__(self):
        self.calls = []
        self.app_files: dict[str, dict] = {}
        self.uploads: dict[str, bytearray] = {}
        self.refreshes = 0

    def __call__(self, method, url, data=None, headers=None, timeout=60):
        headers = headers or {}
        self.calls.append((method, url.split("?")[0]))
        parts = urllib.parse.urlsplit(url)
        q = urllib.parse.parse_qs(parts.query)
        if url.startswith(google.REVOKE_URL):
            return 200, {}, b""
        if url.startswith(google.TOKEN_URL):
            form = urllib.parse.parse_qs(data.decode())
            assert form["client_id"] == [CLIENT["client_id"]]
            if form["grant_type"] == ["authorization_code"]:
                assert form["code"] == ["the-code"] and form["code_verifier"][0]
                return 200, {}, json.dumps({"access_token": "A1", "refresh_token": "R1", "expires_in": 3600}).encode()
            self.refreshes += 1
            return 200, {}, json.dumps({"access_token": f"A{self.refreshes + 1}", "expires_in": 3600}).encode()
        assert headers.get("Authorization", "").startswith("Bearer ")
        if parts.path.endswith("/about"):
            return 200, {}, b'{"user": {"emailAddress": "mario@example.com"}}'
        if parts.path == "/upload/drive/v3/files" and q.get("uploadType") == ["resumable"]:
            sid = f"s{len(self.uploads)}"
            self.uploads[sid] = bytearray()
            return 200, {"Location": f"https://upload.example/session/{sid}"}, b""
        if url.startswith("https://upload.example/session/"):
            sid = url.rsplit("/", 1)[1]
            self.uploads[sid] += data
            total = int(headers["Content-Range"].split("/")[1])
            if len(self.uploads[sid]) < total:
                return 308, {}, b""
            return 200, {}, json.dumps({"id": "F" + sid, "name": "x", "webViewLink": f"https://drive.google.com/file/d/F{sid}"}).encode()
        if parts.path == "/upload/drive/v3/files" and q.get("uploadType") == ["multipart"]:
            body = data.decode()
            meta = json.loads(body.split("\r\n\r\n")[1].split("\r\n--")[0])
            content = json.loads(body.split("\r\n\r\n")[2].split("\r\n--")[0])
            fid = f"M{len(self.app_files)}"
            self.app_files[fid] = {"id": fid, "name": meta["name"], "createdTime": f"2026-10-25T00:00:{len(self.app_files):02d}Z", "content": content}
            return 200, {}, json.dumps({"id": fid}).encode()
        if parts.path == "/drive/v3/files" and method == "POST":
            return 200, {}, b'{"id": "FOLDER"}'
        if parts.path == "/drive/v3/files" and method == "GET":
            since = q.get("q", [""])[0].split("createdTime > '")[-1].rstrip("'") if "createdTime" in q.get("q", [""])[0] else ""
            files = [{k: f[k] for k in ("id", "name", "createdTime")} for f in self.app_files.values() if f["createdTime"] > since]
            return 200, {}, json.dumps({"files": files}).encode()
        if parts.path.startswith("/drive/v3/files/") and q.get("alt") == ["media"]:
            return 200, {}, json.dumps(self.app_files[parts.path.rsplit("/", 1)[1]]["content"]).encode()
        if parts.path.startswith("/drive/v3/files/") and method == "DELETE":
            self.app_files.pop(parts.path.rsplit("/", 1)[1], None)
            return 204, {}, b""
        if parts.path.startswith("/drive/v3/files/"):
            return 200, {}, b'{"id": "FOLDER", "trashed": false}'
        raise AssertionError(f"unexpected call {method} {url}")


def _browser_that_signs_in(url):
    """Plays the user's browser: Google redirects back to Mingo's loopback with a code."""
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    assert q["code_challenge_method"] == ["S256"] and "drive.appdata" in q["scope"][0]
    back = q["redirect_uri"][0] + "/?" + urllib.parse.urlencode({"code": "the-code", "state": q["state"][0]})

    def go():
        time.sleep(0.2)
        urllib.request.urlopen(back, timeout=5).read()

    threading.Thread(target=go, daemon=True).start()


def _connected_account(fake) -> google.GoogleAccount:
    account = google.GoogleAccount(request=fake, client=CLIENT)
    account.start_connect(open_browser=_browser_that_signs_in, timeout=10)
    for _ in range(100):
        if account.connected and not account.flow["active"]:
            break
        time.sleep(0.05)
    assert account.connected, account.flow
    return account


def test_sign_in_stores_token_and_refreshes():
    fake = FakeGoogle()
    account = _connected_account(fake)
    assert account.access_token() == "A1"
    account._expires = 0
    assert account.access_token() == "A2"
    account.disconnect()
    assert not account.connected
    assert ("POST", google.REVOKE_URL) in fake.calls


def test_not_configured_without_client():
    account = google.GoogleAccount(request=FakeGoogle(), client={})
    assert not account.configured


def test_resumable_upload_in_chunks(tmp_path, monkeypatch):
    monkeypatch.setattr(google, "CHUNK", 1024)
    fake = FakeGoogle()
    drive = google.Drive(_connected_account(fake))
    f = tmp_path / "contratto.pdf"
    f.write_bytes(b"%PDF" + b"x" * 5000)
    info = drive.upload(f)
    assert info["webViewLink"].startswith("https://drive.google.com/")
    assert bytes(fake.uploads["s0"]) == f.read_bytes()
    assert drive.cached_email() == "mario@example.com"


def _assistant_with_drive(fake) -> Assistant:
    a = Assistant()
    a.google = _connected_account(fake)
    a.drive = google.Drive(a.google)
    a.bridge = Bridge(a, a.drive)
    return a


def test_bridge_phone_task_gets_an_answer():
    fake = FakeGoogle()
    pc = _assistant_with_drive(fake)
    pc.memory.remember_fact("il commercialista si chiama Rossi")
    phone = Bridge(pc, pc.drive)
    phone.device = "phone"
    phone.send(pc.bridge.device, "task", "cosa sai del commercialista?")
    phone.send("pc", "note", "comprare il toner")
    phone.send("pc", "task", "chiudi chrome")

    assert pc.bridge.poll() == 3
    replies = [f["content"] for f in fake.app_files.values() if f["content"]["type"] == "reply"]
    texts = " | ".join(r["payload"]["text"] for r in replies)
    assert "Rossi" in texts
    assert "solo dal PC" in texts
    assert all(r["to"] == "phone" for r in replies)
    assert any("Nota arrivata" in n["text"] for n in pc.news.recent(10))
    assert pc.bridge.poll() == 0  # nothing handled twice


def test_bridge_sends_files_on_request():
    fake = FakeGoogle()
    pc = _assistant_with_drive(fake)
    doc = user_folders()["Documenti"] / "contratto affitto.pdf"
    doc.write_bytes(b"%PDF contratto")
    pc.index.build()
    answer = pc.bridge.remote_task("mandami il contratto affitto")
    assert "drive.google.com" in answer
    pc.settings.packages["phone"] = False
    assert "spento" in pc.bridge.remote_task("mandami il contratto affitto")


def test_router_understands_drive_and_phone_commands():
    i = route("carica su drive il contratto d'affitto")
    assert i.name == "drive_upload" and i.args["query"] == "il contratto d'affitto"
    i = route("salva la tesi su google drive")
    assert i.name == "drive_upload" and i.args["query"] == "la tesi"
    i = route("manda al telefono: comprare il latte")
    assert i.name == "send_to_phone" and i.args["text"] == "comprare il latte"


def test_drive_commands_ask_to_connect_first():
    a = Assistant()
    a.google = google.GoogleAccount(request=FakeGoogle(), client=CLIENT)
    r = a.handle("carica su drive il contratto")
    assert any(b["action"] == "google_connect" for blk in r["blocks"] for b in blk.get("buttons", []))


def test_plain_text_of_a_reply():
    text = plain_text({"text": "Ho trovato 2 file:", "blocks": [{"type": "list", "items": [
        {"title": "a.pdf", "subtitle": "C:/Doc · 1 KB"}, {"title": "b.pdf"}]}]})
    assert text == "Ho trovato 2 file:\n- a.pdf (C:/Doc · 1 KB)\n- b.pdf"


def test_client_file_with_bom(tmp_path, monkeypatch):
    p = Path(google.data_dir()) / "google_client.json"
    p.write_text("\ufeff" + json.dumps(CLIENT), encoding="utf-8")
    assert google.load_client()["client_id"] == CLIENT["client_id"]


def test_bridge_runs_package_commands_too(monkeypatch):
    from mingo.cloud import bridge
    monkeypatch.setattr(bridge, "REMOTE_INTENTS", bridge.REMOTE_INTENTS | {"time"})  # do_time lives in the everyday package
    pc = _assistant_with_drive(FakeGoogle())
    assert re.match(r"Sono le|È l'una", pc.bridge.remote_task("che ore sono"))  # from 1 to 2: «È l'una e 42»
    pc.settings.packages["everyday"] = False
    assert "spento" in pc.bridge.remote_task("che ore sono")


def test_the_phone_is_not_asked_what_it_cannot_answer():
    pc = _assistant_with_drive(FakeGoogle())
    assert pc.bridge.remote_task("ricordami di chiamare Luca") == "Me lo segno: «chiamare Luca»."  # on the PC: «Quando te lo ricordo?»


def test_bridge_deletes_its_old_messages_once_a_day():
    class Drive:
        def __init__(self):
            self.files, self.deleted = [], []

        def list_app_files(self, since=None):
            return [f for f in self.files if since is None or f["createdTime"] > since]

        def delete(self, file_id):
            self.deleted.append(file_id)

    def message(days_ago, n):
        ms = int((time.time() - days_ago * 86400) * 1000)
        return {"id": f"f{n}", "name": f"msg_{ms}_{bridge.device}_{'a' * 32}.json", "createdTime": f"2026-01-{n:02d}"}

    drive = Drive()
    bridge = Bridge(Assistant(), drive)
    drive.files = [message(30, 1), message(1, 2)]
    bridge.state["since"] = "2026-01-05"  # both already read: only the daily cleanup sees them
    bridge.poll()
    assert drive.deleted == ["f1"]
    drive.files.append(message(30, 3))
    bridge.poll()
    assert drive.deleted == ["f1"]  # not again the same day


def test_bridge_sends_a_file_only_when_it_is_surely_the_one():
    pc = _assistant_with_drive(FakeGoogle())
    docs = user_folders()["Documenti"]
    for name in ("carta identita.pdf", "carta di credito.pdf"):
        (docs / name).write_bytes(b"%PDF")
    pc.index.build()
    answer = pc.bridge.remote_task("mandami la carta")
    assert "drive.google.com" not in answer and "carta identita.pdf" in answer and "carta di credito.pdf" in answer
    assert "drive.google.com" in pc.bridge.remote_task("mandami la carta di credito")
    pc.last_files = ["shown on the PC"]
    pc.bridge.remote_task("trova la carta")
    assert pc.last_files == ["shown on the PC"]
