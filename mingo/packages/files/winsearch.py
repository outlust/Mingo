"""Windows Search: the index Windows already keeps of what is written inside documents (Word, PDF, Excel, mail).
Mingo asks it when no file name matches: "il documento che parla del preventivo" finds the file by its words.

Ready-made and instant (Windows built it already), nothing to download. If the service is off (some company
PCs, Windows Server) it simply finds nothing.
"""
import logging
import re
import threading
from pathlib import Path

from mingo.core.config import IS_WINDOWS

log = logging.getLogger(__name__)

MAX_RESULTS = 20
STOP = {"il", "lo", "la", "i", "gli", "le", "un", "una", "uno", "di", "del", "della", "dei", "delle", "da", "in", "con",
        "per", "su", "tra", "fra", "e", "o", "a", "al", "alla", "nel", "nella", "che", "mi", "trova", "trovami",
        "cerca", "documento", "file", "parla", "dove", "quello", "quella", "mio", "mia"}


def terms(query: str) -> list[str]:
    """The words worth looking for inside documents: no little words, nothing that could break the query."""
    words = [w for w in re.findall(r"[0-9a-zà-ù]+", query.lower()) if len(w) > 2 and w not in STOP]
    return words[:6]


def build_sql(words: list[str], roots: list[Path], limit: int = MAX_RESULTS) -> str:
    match = " AND ".join(f'"{w}*"' for w in words)
    scopes = " OR ".join(f"SCOPE='file:{r.as_posix()}'" for r in roots)
    return (f"SELECT TOP {int(limit)} System.ItemPathDisplay FROM SystemIndex "
            f"WHERE CONTAINS(*, '{match}', 1040) AND ({scopes}) AND System.FileAttributes <> ALL BITWISE 0x10 "
            "ORDER BY System.Search.Rank DESC")


def search(query: str, roots: list[Path], limit: int = MAX_RESULTS) -> list[Path]:
    """Files whose content has all the words of the request, best first; [] when Windows Search cannot answer."""
    words = terms(query)
    if not IS_WINDOWS or not words or not roots:
        return []
    out: list[Path] = []

    def ask():
        try:
            import pythoncom
            import win32com.client

            pythoncom.CoInitialize()
            try:
                conn = win32com.client.Dispatch("ADODB.Connection")
                conn.CommandTimeout = 5
                conn.Open("Provider=Search.CollatorDSO;Extended Properties='Application=Windows';")
                rs = win32com.client.Dispatch("ADODB.Recordset")
                rs.Open(build_sql(words, roots, limit), conn)
                while not rs.EOF and len(out) < limit:
                    out.append(Path(str(rs.Fields.Item("System.ItemPathDisplay").Value)))
                    rs.MoveNext()
                rs.Close()
                conn.Close()
            finally:
                pythoncom.CoUninitialize()
        except Exception as exc:  # the service is off, or not installed
            log.info("Windows Search did not answer: %s", exc)

    t = threading.Thread(target=ask, name="windows-search", daemon=True)  # its own COM apartment, never stuck
    t.start()
    t.join(8)
    return [p for p in out if p.is_file()]
