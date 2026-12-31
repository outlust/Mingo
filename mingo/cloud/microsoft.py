"""Microsoft sign-in (the same desktop flow as Google's: PKCE and a redirect back to Mingo on this PC) and the
person's Outlook calendar (Outlook.com, Hotmail, Microsoft 365), through Microsoft Graph.

The app is registered in Microsoft Entra as a public client: no secret, only its id (microsoft_client.json,
written at build time from the MICROSOFT_CLIENT_ID secret), the redirect http://localhost and the delegated
permission Calendars.ReadWrite.
"""
import urllib.parse
from datetime import datetime, timedelta

from mingo.cloud.google import GoogleAccount, authorized, http, rfc3339

AUTH_URL = "https://login.microsoftonline.com/common/oauth2/v2.0/authorize"
TOKEN_URL = "https://login.microsoftonline.com/common/oauth2/v2.0/token"
GRAPH = "https://graph.microsoft.com/v1.0"
SCOPES = ["offline_access", "Calendars.ReadWrite"]


class MicrosoftAccount(GoogleAccount):
    AUTH, TOKEN, REVOKE = AUTH_URL, TOKEN_URL, ""  # Microsoft has no address to revoke a token: it is deleted here
    PARAMS = {"prompt": "select_account"}
    HOST = "localhost"  # Microsoft Entra matches http://localhost with any port, not 127.0.0.1
    CLIENT_FILE = "microsoft_client.json"

    def __init__(self, request=http, client: dict | None = None):
        super().__init__(request, client, SCOPES, "microsoft_token.bin", "Outlook")

    def _token_request(self, fields: dict) -> dict:
        return super()._token_request({**fields, "scope": " ".join(self.scopes)})


def windows_zone() -> str:
    """The PC's time zone as Windows names it («W. Europe Standard Time»): Outlook takes and gives times in it."""
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\TimeZoneInformation") as key:
            return winreg.QueryValueEx(key, "TimeZoneKeyName")[0] or "UTC"
    except (ImportError, OSError):
        return "UTC"


class OutlookCalendar:
    """The person's Outlook calendar: the agenda's appointments as mingo/packages/everyday/agenda.py keeps them.
    Times go and come in the PC's time zone, so they need no conversion."""
    name = "Outlook"

    def __init__(self, account: MicrosoftAccount, zone: str | None = None):
        self.account = account
        self.zone = zone or windows_zone()

    def call(self, method: str, path: str, params: dict | None = None, body=None):
        url = path if path.startswith("https://") else GRAPH + path
        return authorized(self.account, method, url, params, body, {"Prefer": f'outlook.timezone="{self.zone}"'},
                          what="Outlook", timeout=15)

    def list(self, start: datetime, end: datetime) -> list[dict]:
        page = self.call("GET", "/me/calendarView", {
            "startDateTime": rfc3339(start), "endDateTime": rfc3339(end), "$orderby": "start/dateTime", "$top": 200,
            "$select": "id,subject,start,end,isAllDay,isReminderOn,reminderMinutesBeforeStart,isCancelled"})
        found = page.get("value", [])
        for _ in range(4):  # more than 200 in the time asked: the next pages, up to 1000
            if not page.get("@odata.nextLink"):
                break
            page = self.call("GET", page["@odata.nextLink"])
            found += page.get("value", [])
        return [self.event(e) for e in found if not e.get("isCancelled")]

    def get(self, event_id: str) -> dict:
        return self.event(self.call("GET", f"/me/events/{urllib.parse.quote(event_id, safe='')}"))

    def add(self, event: dict) -> str:
        return self.call("POST", "/me/events", body=self.body(event))["id"]

    def update(self, event_id: str, event: dict) -> None:
        self.call("PATCH", f"/me/events/{urllib.parse.quote(event_id, safe='')}", body=self.body(event))

    def delete(self, event_id: str) -> None:
        self.call("DELETE", f"/me/events/{urllib.parse.quote(event_id, safe='')}")

    def body(self, event: dict) -> dict:
        start, end = datetime.fromisoformat(event["start"]), datetime.fromisoformat(event["end"])
        if event.get("all_day"):  # Outlook wants an all-day appointment from midnight to midnight
            start = datetime.combine(start.date(), datetime.min.time())
            end = max(datetime.combine(end.date(), datetime.min.time()), start + timedelta(days=1))
        out = {"subject": event["title"], "isAllDay": bool(event.get("all_day")),
               "start": {"dateTime": start.strftime("%Y-%m-%dT%H:%M:%S"), "timeZone": self.zone},
               "end": {"dateTime": end.strftime("%Y-%m-%dT%H:%M:%S"), "timeZone": self.zone}}
        if event.get("remind") is not None:
            out |= {"isReminderOn": True, "reminderMinutesBeforeStart": max(0, int(event["remind"]))}
        else:  # a whole day with no notice asked: the PC gives it at 9, not Outlook the day before
            out["isReminderOn"] = False
        return out

    @staticmethod
    def event(item: dict) -> dict:
        begin = datetime.fromisoformat(item["start"]["dateTime"][:19])
        finish = datetime.fromisoformat(item["end"]["dateTime"][:19]) if item.get("end") else begin + timedelta(hours=1)
        return {"id": item["id"], "title": item.get("subject") or "(senza titolo)", "start": begin.strftime("%Y-%m-%dT%H:%M"),
                "end": finish.strftime("%Y-%m-%dT%H:%M"), "all_day": bool(item.get("isAllDay")),
                "remind": item.get("reminderMinutesBeforeStart") if item.get("isReminderOn") else None, "source": "Outlook"}
