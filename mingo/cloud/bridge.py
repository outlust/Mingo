"""The bridge between two AIs (Mingo on the PC and its "little brother" on the phone, or two PCs).

Each message is one JSON file in Drive's hidden app folder, never edited after creation
(append-only, so two devices never conflict): msg_<timestamp>_<device>_<uuid>.json
{"id", "from", "to", "type": "task|note|memory|reply", "created_at", "payload": {"text": ...}}
"""
import hashlib
import json
import logging
import platform
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from mingo import packages
from mingo.understanding import router
from mingo.core.config import data_dir
from mingo.core.memory import normalize
from mingo.tools import finder

log = logging.getLogger(__name__)

TYPES = {"task", "note", "memory", "reply"}
NAME_RE = re.compile(r"^msg_(\d+)_([a-z0-9-]{2,40})_([0-9a-f]{32})\.json$")
# Requests from another device can only read and search: nothing that moves files or opens programs.
REMOTE_INTENTS = {"recall", "where_is", "find_file", "remember_fact", "check_url", "help", "greeting",
                  "performance", "space", "duplicates", "check_downloads", "drive_upload"}
KEEP_DAYS = 7


def device_id() -> str:
    host = platform.node() or "pc"
    return "pc-" + hashlib.sha1(host.encode()).hexdigest()[:8]


def plain_text(reply: dict, limit: int = 6) -> str:
    """A chat reply (text + blocks) as plain text for the other device."""
    lines = [reply.get("text", "")]
    for block in reply.get("blocks", []):
        if block.get("type") == "list":
            lines += [f"- {i.get('title', '')}" + (f" ({i['subtitle'].splitlines()[0]})" if i.get("subtitle") else "")
                      for i in block.get("items", [])[:limit]]
        elif block.get("type") == "verdict":
            lines.append(f"{block.get('title', '')}: " + "; ".join(block.get("reasons", [])[:2]))
        elif block.get("type") in ("tips", "stats"):
            lines += [f"- {i.get('text') or (i.get('label', '') + ': ' + i.get('value', ''))}" for i in block.get("items", [])[:limit]]
    return "\n".join(line for line in lines if line).strip()


class Bridge:
    def __init__(self, assistant, drive):
        self.assistant = assistant
        self.drive = drive
        self.device = device_id()
        self.state_path = data_dir() / "bridge.json"
        try:
            self.state = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.state = {}
        self.state.setdefault("seen", [])

    def _save(self) -> None:
        self.state["seen"] = self.state["seen"][-500:]
        self.state_path.write_text(json.dumps(self.state), encoding="utf-8")

    def send(self, to: str, kind: str, text: str, reply_to: str | None = None) -> str:
        if kind not in TYPES:
            raise ValueError(kind)
        msg_id = uuid.uuid4().hex
        message = {
            "id": msg_id, "from": self.device, "to": to, "type": kind,
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "payload": {"text": text[:20000], **({"reply_to": reply_to} if reply_to else {})},
        }
        name = f"msg_{int(time.time() * 1000)}_{self.device}_{msg_id}.json"
        self.drive.put_app_json(name, message)
        return msg_id

    def poll(self) -> int:
        """Reads new messages for this PC, handles them, answers tasks, cleans up old messages."""
        since = self.state.get("since")
        files = self.drive.list_app_files(since)
        handled = 0
        for f in files:
            m = NAME_RE.match(f.get("name", ""))
            if not m:
                continue
            sender = m.group(2)
            if sender == self.device or f["id"] in self.state["seen"]:
                self.state["since"] = f.get("createdTime", since)
                continue
            try:
                message = self.drive.read_app_json(f["id"])
                if message.get("to") in (self.device, "pc", "all"):
                    self.handle(message)
                    handled += 1
            except Exception:
                log.exception("bridge message %s could not be handled", f.get("name"))
            self.state["seen"].append(f["id"])
            self.state["since"] = f.get("createdTime", since)
        if time.time() - self.state.get("cleaned", 0) > 86400:  # once a day all files: `files` are only the new ones
            self._cleanup(self.drive.list_app_files())
            self.state["cleaned"] = time.time()
        self._save()
        return handled

    def _cleanup(self, files: list[dict]) -> None:
        limit = int((time.time() - KEEP_DAYS * 86400) * 1000)
        for f in files:
            m = NAME_RE.match(f.get("name", ""))
            if m and m.group(2) == self.device and int(m.group(1)) < limit:
                try:
                    self.drive.delete(f["id"])
                except Exception:
                    log.debug("cannot delete old bridge message", exc_info=True)

    def handle(self, message: dict) -> None:
        kind = message.get("type")
        text = str((message.get("payload") or {}).get("text", ""))[:20000]
        sender = str(message.get("from", "?"))[:40]
        if kind not in TYPES or not text:
            return
        a = self.assistant
        if kind == "note":
            path = a.memory.save_note("Dal telefono", text)
            a.news.add("phone", f"Nota arrivata dall'altro dispositivo: «{text[:80]}»",
                       [{"label": "Apri", "action": "open_location", "args": {"path": str(path)}, "style": "ghost"}])
            a.notify("Nota dal telefono", text[:120])
        elif kind == "memory":
            a.memory.remember_fact(text)
            a.news.add("memory", f"Ho imparato dall'altro dispositivo: «{text[:80]}»")
        elif kind == "reply":
            a.news.add("phone", f"Risposta dall'altro dispositivo: {text[:300]}")
            a.notify("Risposta dal telefono", text[:120])
        elif kind == "task":
            answer = self.remote_task(text)
            self.send(sender, "reply", answer, reply_to=message.get("id"))
            a.news.add("phone", f"Ho fatto un compito arrivato dall'altro dispositivo: «{text[:80]}»")

    def remote_task(self, text: str) -> str:
        intent = router.route(text)
        wants_file = bool(re.match(r"\s*(mandami|inviami|passami|caricami)\b", text, re.I))
        if wants_file and (intent is None or intent.name in ("find_file", "where_is")):
            query = re.sub(r"^\s*(mandami|inviami|passami|caricami)\s+", "", text, flags=re.I)
            intent = router.Intent("drive_upload", {"query": query})
        if intent is None or intent.name not in REMOTE_INTENTS:
            return "Questo lo posso fare solo dal PC. Da qui posso cercare file, mandarteli su Drive, ricordare cose e controllare il PC."
        if intent.name == "drive_upload":
            return self._send_file(intent.args.get("query", ""))
        handler = self.assistant.handler(intent.name)
        if not handler:
            return packages.switched_off(self.assistant, f"do_{intent.name}") or "Questo da qui non lo so fare."
        shown = self.assistant.last_files
        done = handler(**intent.args)
        if done.get("ask"):  # Mingo would ask something: from the phone nobody can answer it
            done["text"] = re.split(r"(?<=[.!?»])\s", done["text"])[0]
        answer = plain_text(done)
        self.assistant.last_files = shown  # «aprilo» on the PC is about what the PC showed, not the phone
        return answer

    def _send_file(self, query: str) -> str:
        results = self.assistant.index.search(query)
        if not results:
            return f"Non ho trovato file per «{query}»."
        upload = self.assistant.tool("upload_to_drive")  # in the phone package
        if not upload:
            return packages.switched_off(self.assistant, "do_drive_upload")
        words = set(finder.tokens(query)) - finder.STOP
        sure = [r for r in results if words and all(w in normalize(Path(r["path"]).name) for w in words)]
        if len(results) > 1 and len(sure) != 1:
            # the search forgives typos and «la carta» fits many: never upload a file the person may not have meant
            names = "\n".join(f"- {Path(r['path']).name}" for r in results[:5])
            return f"Ho trovato più file per «{query}»:\n{names}\nMandami il nome preciso di quello che vuoi."
        best = Path((sure or results)[0]["path"])
        info = upload(self.assistant, best)
        return f"Ecco «{best.name}» su Drive: {info.get('webViewLink', '(link non disponibile)')}"
