import json
import logging
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from mingo import __version__
from mingo.core.assistant import Assistant
from mingo.desktop.appearance import normalize

log = logging.getLogger(__name__)
UI_DIR = Path(__file__).resolve().parents[1] / "ui"
# the few kinds of file in mingo/ui: the mimetypes module would read the whole Windows registry at start
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".png": "image/png", ".webp": "image/webp"}
MAX_BODY = 2 * 1024 * 1024


class MingoServer:
    def __init__(self, assistant: Assistant, port: int = 0):
        self.assistant = assistant
        self.shell = None
        self.menu = None
        self.island = None
        self.on_quit = None
        self.token = secrets.token_urlsafe(24)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", port), self._handler_class())
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        assistant.sign_shown = lambda: bool(self.island and self.island.visible)
        assistant.island_free = lambda: assistant.sign_shown() and not (self.shell and self.shell.visible)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/?t={self.token}"

    @property
    def menu_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/menu?t={self.token}"

    @property
    def island_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/island?t={self.token}"

    def start(self) -> None:
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def island_op(self, op: str, data: dict | None = None) -> None:
        """A button of the island: from its page, or from the native island (mingo/desktop/island_native.py)."""
        a, island, data = self.assistant, self.island, data or {}
        if op == "talk":  # the microphone: Mingo listens and answers in the island, the chat stays closed
            if a.by_ear or a.recorder.active and not a.dictation.active:
                a.recorder.stop()  # pressed again: I finished talking, go on now
            elif not (a.voice_state or a.recorder.active):
                threading.Thread(target=a.voice_turn, name="voice-turn", daemon=True).start()
        elif op == "cancel":  # ■ while talking to the island: throw it away, nothing is sent. While it reads: quiet
            a.quiet()
        elif op in ("expand", "chat") and island:
            island.expand()
        elif op == "more" and self.shell:  # «Leggi tutto»: the whole answer, in the chat
            a.quiet()
            self.shell.show(run={"action": "last_answer", "args": {}})
        elif op == "menu" and self.menu:
            self.menu.show()
        elif op == "size" and island:
            island.set_wide(bool(data.get("wide")))
        elif op == "press":  # «Sì», «No» of a question
            a.island_press(str(data.get("id")), int(data.get("n", -1)))
        elif op == "hush":  # the ear: one click and Mingo stops listening to the room
            a.set_setting("always_listen", False)

    def stop(self) -> None:
        self.httpd.shutdown()

    def _handler_class(self):
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _host_ok(self) -> bool:
                return self.headers.get("Host", "") in (f"127.0.0.1:{server.port}", f"localhost:{server.port}")

            def _send(self, status: int, body: bytes, ctype: str = "application/json; charset=utf-8") -> None:
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Referrer-Policy", "no-referrer")
                if ctype.startswith("text/html"):
                    self.send_header(
                        "Content-Security-Policy",
                        "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'",
                    )
                self.end_headers()
                self.wfile.write(body)

            def _json(self, data, status: int = 200) -> None:
                self._send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"))

            def _authorized(self) -> bool:
                return secrets.compare_digest(self.headers.get("X-Mingo-Token", ""), server.token)

            def _safely(self, method, handler):
                started = time.time()
                try:
                    handler()
                except (BrokenPipeError, ConnectionResetError):
                    pass
                except Exception:
                    log.exception("%s %s failed", method, self.path.split("?")[0])
                    try:
                        self._json({"text": "Qualcosa è andato storto. Riprova.", "blocks": [], "kind": "error"}, 500)
                    except OSError:
                        pass
                took = time.time() - started
                if took > 3:
                    log.warning("%s %s took %.1fs", method, self.path.split("?")[0], took)

            def do_GET(self):
                self._safely("GET", self._get)

            def do_POST(self):
                self._safely("POST", self._post)

            def _get(self):
                if not self._host_ok():
                    return self._send(403, b"forbidden", "text/plain")
                parts = urlsplit(self.path)
                if parts.path in ("/", "/menu", "/island"):
                    if parse_qs(parts.query).get("t", [""])[0] != server.token:
                        return self._send(403, "Apri Mingo dalla sua icona.".encode(), "text/plain; charset=utf-8")
                    return self._static({"/": "index.html", "/menu": "menu.html", "/island": "island.html"}[parts.path])
                if parts.path.startswith("/ui/"):
                    return self._static(parts.path[4:])
                if not parts.path.startswith("/api/"):
                    return self._send(404, b"not found", "text/plain")
                if not self._authorized():
                    return self._json({"error": "unauthorized"}, 401)
                a = server.assistant
                if parts.path == "/api/status":
                    return self._json({"version": __version__, "llm": a.llm.status(), "voice": a.whisper.status(),
                                       "ears": a.ears.status(),
                                       "indexing": a.index.building, "listening": a.recorder.active,
                                       "dictation": a.dictation.active, "live": a.live_status(),
                                       "live_fix": a.live_fix_status()})
                if parts.path == "/api/island":
                    return self._json(a.visual_view())
                if parts.path == "/api/gaze":  # where the mouse is: Mingo's eyes follow it
                    dx, dy = server.island.gaze() if server.island else (0.0, 0.0)
                    return self._json({"x": round(dx, 2), "y": round(dy, 2)})
                if parts.path == "/api/home":
                    return self._json(a.home())
                if parts.path == "/api/settings":
                    return self._json(a.settings_view())
                if parts.path == "/api/appearance":
                    return self._json(normalize(a.settings.appearance))
                if parts.path == "/api/timeline":
                    return self._json(a.log.recent())
                if parts.path == "/api/events":
                    after = int(parse_qs(parts.query).get("after", ["0"])[0] or 0)
                    return self._json(a.events.since(after))
                return self._json({"error": "not found"}, 404)

            def _post(self):
                length = int(self.headers.get("Content-Length", 0))
                if length > MAX_BODY:
                    return self._json({"error": "too large"}, 413)
                body = self.rfile.read(length)  # read even when refused: Windows resets a socket closed with unread data
                if not self._host_ok() or not self._authorized():
                    return self._json({"error": "unauthorized"}, 401)
                try:
                    data = json.loads(body or b"{}")
                except ValueError:
                    return self._json({"error": "bad json"}, 400)
                a = server.assistant
                path = urlsplit(self.path).path
                if path == "/api/chat":
                    return self._json(a.handle(str(data.get("text", ""))[:20000], voice=data.get("voice") is True))
                if path == "/api/action":
                    args = data.get("args") or {}
                    if not isinstance(args, dict):
                        return self._json({"error": "bad args"}, 400)
                    return self._json(a.act(str(data.get("action", "")), args))
                if path == "/api/settings":
                    try:
                        key = str(data.get("key", ""))
                        if key == "profile":
                            return self._json(a.set_profile(str(data.get("value", ""))))
                        return self._json(a.set_setting(key, bool(data.get("value"))))
                    except ValueError as exc:
                        return self._json({"error": str(exc)}, 400)
                if path == "/api/appearance":
                    try:
                        return self._json(a.set_appearance(data))
                    except ValueError as exc:
                        return self._json({"error": str(exc)}, 400)
                if path == "/api/speak":
                    spoken = a.settings.speak_replies and a.speaker.say(a.sir(str(data.get("text", ""))[:2000]))
                    return self._json({"ok": bool(spoken)})
                if path == "/api/quit":
                    if server.on_quit:
                        threading.Thread(target=server.on_quit, daemon=True).start()
                    return self._json({"ok": bool(server.on_quit)})
                if path == "/api/warm":  # the person started writing: the AI gets ready meanwhile
                    a.warm_ai()
                    return self._json({"ok": True})
                if path == "/api/voice":
                    if data.get("op") == "stop":
                        a.recorder.stop()
                        return self._json({"ok": True})
                    if data.get("op") == "state":  # the words understood so far: the chat writes them in its box
                        return self._json({"state": a.recorder.state, "words": a.voice_words})
                    return self._json(a.listen())
                if path == "/api/bar":
                    shell, op = server.shell, data.get("op")
                    if shell:
                        if op == "hide":
                            shell.hide()
                        elif op == "blur":
                            shell.blur_hide()
                        elif op == "resize":
                            shell.resize(int(data.get("height", 0)))
                        elif op == "show":
                            run = data.get("run")
                            if not (isinstance(run, dict) and isinstance(run.get("action"), str)):
                                run = None
                            shell.show(command=data.get("command"), listen=bool(data.get("listen")), run=run,
                                       tutorial=bool(data.get("tutorial")))
                    return self._json({"ok": True, "shell": bool(shell)})
                if path == "/api/stop":  # «Ferma» in the chat, while Mingo thinks
                    a.quiet()
                    return self._json({"ok": True})
                if path == "/api/tutorial":  # seen: it does not open by itself again (the menu still has it)
                    a.settings.tutorial_done = True
                    a.settings.save()
                    return self._json({"ok": True})
                if path == "/api/island":
                    server.island_op(data.get("op"), data)
                    return self._json({"ok": True})
                if path == "/api/menu":
                    menu, op = server.menu, data.get("op")
                    if menu:
                        if op == "hide":
                            menu.hide()
                        elif op == "resize":
                            menu.resize(int(data.get("height", 0)))
                    return self._json({"ok": True})
                return self._json({"error": "not found"}, 404)

            def _static(self, rel: str) -> None:
                target = (UI_DIR / rel).resolve()
                if UI_DIR not in target.parents or not target.is_file():
                    return self._send(404, b"not found", "text/plain")
                ctype = TYPES.get(target.suffix.lower(), "application/octet-stream")
                self._send(200, target.read_bytes(), ctype)

        return Handler
