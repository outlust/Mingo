"""Google sign-in (OAuth for desktop apps, PKCE + loopback), the few Drive calls Mingo needs and the person's
Google calendar (the agenda of the everyday package).

Drive's scopes are the two "non-sensitive" ones: drive.file (only files Mingo creates) and drive.appdata (a hidden
folder only this app can read, used as the bridge between two AIs). The calendar has its own sign-in and token
(CALENDAR_SCOPES): connecting one does not ask for the other.
"""
import base64
import hashlib
import json
import logging
import mimetypes
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import webbrowser
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from mingo.cloud import secret_store
from mingo.core.config import bundled_dir, data_dir

log = logging.getLogger(__name__)

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
API = "https://www.googleapis.com/drive/v3"
UPLOAD_API = "https://www.googleapis.com/upload/drive/v3/files"
SCOPES = ["https://www.googleapis.com/auth/drive.file", "https://www.googleapis.com/auth/drive.appdata"]
# the narrowest that reads and writes the main calendar: events of the calendars the person owns
CALENDAR_SCOPES = ["https://www.googleapis.com/auth/calendar.events.owned"]
CALENDAR_API = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
FOLDER_MIME = "application/vnd.google-apps.folder"
CHUNK = 8 * 1024 * 1024
DONE_PAGE = (
    "<!doctype html><meta charset='utf-8'><title>Mingo</title>"
    "<body style='font-family:Segoe UI,sans-serif;background:#16171B;color:#EDEDF2;display:grid;place-items:center;height:100vh;margin:0'>"
    "<div style='text-align:center'><h1>{title}</h1><p>{text}</p></div>"
)


class GoogleError(Exception):
    pass


class NotConnected(GoogleError):
    pass


def http(method: str, url: str, data: bytes | None = None, headers: dict | None = None, timeout: float = 60):
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers or {}), exc.read()


def load_client(name: str = "google_client.json") -> dict | None:
    """OAuth client of the Mingo Google Cloud project (or, `name`, of another service): bundled at build time, or
    placed by a developer."""
    for path in (bundled_dir() / "mingo" / name, Path(__file__).resolve().parent.parent / name, data_dir() / name):
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            if data.get("client_id"):
                return data
        except (OSError, ValueError):
            continue
    return None


class GoogleAccount:
    AUTH, TOKEN, REVOKE = AUTH_URL, TOKEN_URL, REVOKE_URL
    PARAMS = {"access_type": "offline", "prompt": "consent"}  # so Google gives a lasting token every time
    HOST = "127.0.0.1"  # of the redirect back to Mingo
    CLIENT_FILE = "google_client.json"

    def __init__(self, request=http, client: dict | None = None, scopes: list[str] | None = None,
                 token_name: str = "google_token.bin", service: str = "Google Drive"):
        self.request = request
        self.client = client if client is not None else load_client(self.CLIENT_FILE)
        self.scopes = scopes or SCOPES
        self.service = service  # what the browser's last page says Mingo is connected to
        self.token_path = data_dir() / token_name
        self._access_token: str | None = None
        self._expires = 0.0
        self._lock = threading.Lock()
        self.flow = {"active": False, "error": None}

    @property
    def configured(self) -> bool:
        return bool(self.client)

    @property
    def connected(self) -> bool:
        return self.token_path.exists()

    # ---- sign-in -------------------------------------------------------------------

    def start_connect(self, open_browser=webbrowser.open, timeout: float = 300) -> str:
        if not self.configured:
            raise GoogleError("not_configured")
        verifier = secrets.token_urlsafe(64)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        state = secrets.token_urlsafe(24)
        result: dict = {}
        done = threading.Event()
        account = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                if q.get("state", [""])[0] != state:
                    self.send_response(400)
                    self.end_headers()
                    return
                result.update({k: v[0] for k, v in q.items()})
                ok = "code" in result
                page = DONE_PAGE.format(
                    title="Fatto!" if ok else "Collegamento annullato",
                    text=f"Mingo è collegato a {account.service}. Puoi chiudere questa pagina." if ok else "Puoi chiudere questa pagina e riprovare da Mingo.")
                body = page.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                done.set()

        server = HTTPServer(("127.0.0.1", 0), Handler)
        redirect = f"http://{self.HOST}:{server.server_address[1]}"
        url = self.AUTH + "?" + urllib.parse.urlencode({
            "client_id": self.client["client_id"], "redirect_uri": redirect, "response_type": "code",
            "scope": " ".join(self.scopes), "code_challenge": challenge, "code_challenge_method": "S256",
            "state": state, **self.PARAMS,
        })

        def wait():
            self.flow = {"active": True, "error": None}
            server.timeout = 1
            deadline = time.time() + timeout
            try:
                while not done.is_set() and time.time() < deadline:
                    server.handle_request()
                if "code" not in result:
                    raise GoogleError(result.get("error", "timeout"))
                self._exchange(result["code"], verifier, redirect)
                log.info("%s connected", self.service)
            except Exception as exc:
                log.warning("%s sign-in failed: %s", self.service, exc)
                self.flow["error"] = str(exc)
            finally:
                self.flow["active"] = False
                server.server_close()

        threading.Thread(target=wait, name="google-signin", daemon=True).start()
        open_browser(url)
        return url

    def _token_request(self, fields: dict) -> dict:
        secret = {"client_secret": self.client["client_secret"]} if self.client.get("client_secret") else {}
        body = urllib.parse.urlencode({"client_id": self.client["client_id"], **secret, **fields}).encode()
        status, _, data = self.request("POST", self.TOKEN, body, {"Content-Type": "application/x-www-form-urlencoded"})
        payload = json.loads(data or b"{}")
        if status != 200:
            raise GoogleError(payload.get("error_description") or payload.get("error") or f"HTTP {status}")
        return payload

    def _exchange(self, code: str, verifier: str, redirect: str) -> None:
        tokens = self._token_request({"code": code, "code_verifier": verifier, "redirect_uri": redirect,
                                      "grant_type": "authorization_code"})
        if "refresh_token" not in tokens:
            raise GoogleError(f"{self.service} non ha restituito un token di accesso duraturo.")
        secret_store.save(self.token_path, tokens["refresh_token"])
        with self._lock:
            self._access_token = tokens["access_token"]
            self._expires = time.time() + int(tokens.get("expires_in", 3600)) - 60

    def access_token(self, force_refresh: bool = False) -> str:
        with self._lock:
            if self._access_token and time.time() < self._expires and not force_refresh:
                return self._access_token
        refresh = secret_store.load(self.token_path)
        if not refresh:
            raise NotConnected("not_connected")
        try:
            tokens = self._token_request({"refresh_token": refresh, "grant_type": "refresh_token"})
        except GoogleError as exc:
            if "invalid_grant" in str(exc) or "expired" in str(exc).lower() or "revoked" in str(exc).lower():
                self.token_path.unlink(missing_ok=True)
                raise NotConnected("expired") from exc
            raise
        if tokens.get("refresh_token"):  # Microsoft gives a new one at every refresh
            secret_store.save(self.token_path, tokens["refresh_token"])
        with self._lock:
            self._access_token = tokens["access_token"]
            self._expires = time.time() + int(tokens.get("expires_in", 3600)) - 60
            return self._access_token

    def disconnect(self) -> None:
        refresh = None
        try:
            refresh = secret_store.load(self.token_path)
        except OSError:
            pass
        if refresh and self.REVOKE:
            try:
                self.request("POST", self.REVOKE + "?" + urllib.parse.urlencode({"token": refresh}), b"",
                             {"Content-Type": "application/x-www-form-urlencoded"})
            except OSError:
                pass
        self.token_path.unlink(missing_ok=True)
        with self._lock:
            self._access_token, self._expires = None, 0.0


def authorized(account: GoogleAccount, method: str, url: str, params: dict | None = None, body=None,
               headers: dict | None = None, raw: bool = False, what: str = "Drive", timeout: float = 60):
    """A call to the service with the account's token (refreshed once if refused); GoogleError if it fails."""
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    data = json.dumps(body).encode() if isinstance(body, (dict, list)) else body
    hdrs = dict(headers or {})
    if isinstance(body, (dict, list)):
        hdrs["Content-Type"] = "application/json; charset=utf-8"
    for attempt in range(2):
        hdrs["Authorization"] = "Bearer " + account.access_token(force_refresh=attempt > 0)
        status, resp_headers, payload = account.request(method, url, data, hdrs, timeout)
        if status != 401:
            break
    if status >= 400:
        try:
            message = json.loads(payload).get("error", {}).get("message", "")
        except (ValueError, AttributeError):
            message = ""
        raise GoogleError(f"{what} {status}: {message or 'errore'}")
    if raw:
        return status, resp_headers, payload
    return json.loads(payload) if payload else {}


class Drive:
    def __init__(self, account: GoogleAccount):
        self.account = account
        self.state_path = data_dir() / "google_drive.json"

    def _state(self) -> dict:
        try:
            return json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _save_state(self, **values) -> None:
        state = self._state() | values
        self.state_path.write_text(json.dumps(state), encoding="utf-8")

    def call(self, method: str, url: str, params: dict | None = None, body=None, headers: dict | None = None,
             raw: bool = False):
        return authorized(self.account, method, url, params, body, headers, raw)

    def email(self) -> str:
        return self.call("GET", f"{API}/about", {"fields": "user(emailAddress)"}).get("user", {}).get("emailAddress", "")

    def cached_email(self) -> str:
        email = self._state().get("email")
        if not email:
            try:
                email = self.email()
                self._save_state(email=email)
            except (GoogleError, OSError):
                email = ""
        return email

    def forget(self) -> None:
        self.state_path.unlink(missing_ok=True)

    def folder(self, name: str = "Mingo") -> str:
        folder_id = self._state().get("folder_id")
        if folder_id:
            try:
                info = self.call("GET", f"{API}/files/{folder_id}", {"fields": "id,trashed"})
                if not info.get("trashed"):
                    return folder_id
            except GoogleError:
                pass
        created = self.call("POST", f"{API}/files", {"fields": "id"}, {"name": name, "mimeType": FOLDER_MIME})
        self._save_state(folder_id=created["id"])
        return created["id"]

    def upload(self, path: Path, parent: str | None = None, progress=None) -> dict:
        """Resumable upload in 8 MB pieces: works for big files and survives slow connections."""
        size = path.stat().st_size
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        meta = {"name": path.name, "parents": [parent or self.folder()]}
        _, headers, _ = self.call("POST", UPLOAD_API, {"uploadType": "resumable", "fields": "id,name,webViewLink"}, meta,
                                  {"X-Upload-Content-Type": mime, "X-Upload-Content-Length": str(size)}, raw=True)
        session = headers.get("Location") or headers.get("location")
        if not session:
            raise GoogleError("Drive non ha aperto il caricamento.")
        sent = 0
        with open(path, "rb") as f:
            while True:
                chunk = f.read(CHUNK)
                end = sent + len(chunk) - 1
                rng = f"bytes {sent}-{end}/{size}" if chunk else f"bytes */{size}"
                status, _, payload = self.call("PUT", session, body=chunk, headers={"Content-Range": rng}, raw=True)
                sent += len(chunk)
                if progress:
                    progress(sent, size)
                if status in (200, 201):
                    return json.loads(payload)
                if not chunk:
                    raise GoogleError("Caricamento interrotto.")

    # ---- hidden app folder: the bridge between two AIs ------------------------------------

    def put_app_json(self, name: str, data: dict) -> str:
        boundary = uuid.uuid4().hex
        meta = json.dumps({"name": name, "parents": ["appDataFolder"], "mimeType": "application/json"})
        body = (f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{meta}\r\n"
                f"--{boundary}\r\nContent-Type: application/json\r\n\r\n{json.dumps(data, ensure_ascii=False)}\r\n"
                f"--{boundary}--\r\n").encode("utf-8")
        result = self.call("POST", UPLOAD_API, {"uploadType": "multipart", "fields": "id"}, body,
                           {"Content-Type": f"multipart/related; boundary={boundary}"})
        return result["id"]

    def list_app_files(self, since_iso: str | None = None) -> list[dict]:
        q = "trashed = false"
        if since_iso:
            q += f" and createdTime > '{since_iso}'"
        files, token = [], None
        while True:
            params = {"spaces": "appDataFolder", "q": q, "fields": "nextPageToken,files(id,name,createdTime)",
                      "orderBy": "createdTime", "pageSize": 100}
            if token:
                params["pageToken"] = token
            page = self.call("GET", f"{API}/files", params)
            files += page.get("files", [])
            token = page.get("nextPageToken")
            if not token:
                return files

    def read_app_json(self, file_id: str) -> dict:
        _, _, payload = self.call("GET", f"{API}/files/{file_id}", {"alt": "media"}, raw=True)
        return json.loads(payload)

    def delete(self, file_id: str) -> None:
        self.call("DELETE", f"{API}/files/{file_id}", raw=True)


# ---- the calendar ------------------------------------------------------------------------------------

def rfc3339(moment: datetime) -> str:
    """A time of this PC with its offset from UTC: «2026-12-29T10:00:00+01:00»."""
    return moment.astimezone().isoformat(timespec="seconds")


def local(text: str) -> datetime:
    """A time with an offset («…Z», «…+01:00») as this PC's clock shows it."""
    return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone().replace(tzinfo=None)


class GoogleCalendar:
    """The person's main Google calendar, the one of their phone: the agenda's appointments as
    mingo/packages/everyday/agenda.py keeps them ({"id", "title", "start", "end", "all_day", "remind"})."""
    name = "Google"

    def __init__(self, account: GoogleAccount):
        self.account = account

    def call(self, method: str, url: str, params: dict | None = None, body=None):
        return authorized(self.account, method, url, params, body, what="Calendar", timeout=15)

    def list(self, start: datetime, end: datetime) -> list[dict]:
        found, token = [], None
        while len(found) < 1000:
            params = {"timeMin": rfc3339(start), "timeMax": rfc3339(end), "singleEvents": "true", "orderBy": "startTime",
                      "maxResults": 250} | ({"pageToken": token} if token else {})
            page = self.call("GET", CALENDAR_API, params)
            found += [self.event(e) for e in page.get("items", []) if e.get("status") != "cancelled"]
            token = page.get("nextPageToken")
            if not token:
                break
        return found

    def get(self, event_id: str) -> dict:
        item = self.call("GET", f"{CALENDAR_API}/{urllib.parse.quote(event_id, safe='')}")
        if item.get("status") == "cancelled":  # deleted: Google gives it all the same, for some time
            raise GoogleError("Calendar 410: cancellato")
        return self.event(item)

    def add(self, event: dict) -> str:
        return self.call("POST", CALENDAR_API, body=self.body(event))["id"]

    def update(self, event_id: str, event: dict) -> None:
        self.call("PATCH", f"{CALENDAR_API}/{urllib.parse.quote(event_id, safe='')}", body=self.body(event))

    def delete(self, event_id: str) -> None:
        self.call("DELETE", f"{CALENDAR_API}/{urllib.parse.quote(event_id, safe='')}")

    @staticmethod
    def body(event: dict) -> dict:
        start, end = datetime.fromisoformat(event["start"]), datetime.fromisoformat(event["end"])
        if event.get("all_day"):
            when = {"start": {"date": start.date().isoformat()},
                    "end": {"date": max(end.date(), start.date() + timedelta(days=1)).isoformat()}}
        else:
            when = {"start": {"dateTime": rfc3339(start)}, "end": {"dateTime": rfc3339(end)}}
        remind = event.get("remind")
        reminders = {"useDefault": True} if remind is None else \
            {"useDefault": False, "overrides": [{"method": "popup", "minutes": max(0, min(40320, int(remind)))}]}
        return {"summary": event["title"], **when, "reminders": reminders}

    @staticmethod
    def event(item: dict) -> dict:
        start, end = item.get("start", {}), item.get("end", {})
        all_day = "date" in start
        begin = datetime.fromisoformat(start["date"]) if all_day else local(start["dateTime"])
        finish = datetime.fromisoformat(end["date"]) if all_day and end.get("date") else \
            local(end["dateTime"]) if end.get("dateTime") else begin + timedelta(hours=1)
        reminders = item.get("reminders", {})
        popups = [o["minutes"] for o in reminders.get("overrides", []) if o.get("method") == "popup"]
        return {"id": item["id"], "title": item.get("summary") or "(senza titolo)", "start": begin.strftime("%Y-%m-%dT%H:%M"),
                "end": finish.strftime("%Y-%m-%dT%H:%M"), "all_day": all_day,
                "remind": popups[0] if popups and not reminders.get("useDefault") else None, "source": "Google"}
