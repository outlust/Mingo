"""«Come faccio uno screenshot?», «come zippo una cartella?», «come metto il numero di pagina su Word?»: the
everyday how-to questions about Windows, Office and the browser, answered with the right steps (written here,
checked, not made up by the AI). match() finds the question; each answer may offer to do it or open the page.
"""
import functools
import re
import unicodedata


def _plain(text: str) -> str:
    text = text.replace("@", " chiocciola ").replace("€", " euro ").replace("#", " cancelletto ")
    text = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    text = re.sub(r"[’'`´]", " ", text)
    return re.sub(r"[^a-z0-9+%]+", " ", text).strip()


# The order the guides are tried in: the first that fits wins (the specific ones first). The guides themselves are
# the packages' HOWTO: (id, what the question is about, the answer, extra: {"settings": page} or {"do": request}).
ORDER = [
    "whatsapp_photo", "whatsapp", "wifi_on", "screenshot", "record_screen", "unzip", "zip", "phone_photos", "usb_copy", "copy_paste", "select_all", "undo",
    "wallpaper", "install", "uninstall", "page_numbers", "toc", "save_pdf", "excel_sum", "excel_average", "excel_percent",
    "excel_freeze", "print", "rename", "reopen_tab", "downloads_folder", "bin_explain", "empty_bin", "recover_deleted", "switch_windows",
    "split_screen", "task_manager", "close_frozen", "lock", "emoji", "clipboard", "dictation", "keyboard_language",
    "special_chars", "change_password", "new_user", "update", "backup", "eject", "connect_wifi", "wifi_password",
    "bluetooth_off", "pair_bluetooth", "add_printer", "scan", "night_light", "text_size", "default_browser", "open_with",
    "extensions", "hidden_files", "startup_apps", "sleep_settings", "dark_mode", "do_not_disturb", "browser_history",
    "incognito", "bookmark", "zoom_page", "clear_cache", "second_screen", "safe_mode", "reset_pc", "windows_version",
    "schedule_shutdown", "shutdown", "share_screen", "video_call", "attachment", "scam", "scam_link", "phishing", "fake_virus_popup", "scam_call",
    "scam_remote_access", "scam_clicked", "change_email_password", "dangerous_file", "pirate_program", "found_usb",
    "virus_shutdown", "card_cloned",
]


# every guide, in ORDER
@functools.cache
def guides() -> list[tuple]:
    from mingo import packages

    every = {g[0]: g for p in packages.ALL for g in getattr(p, "HOWTO", [])}
    return [every[gid] for gid in ORDER]


@functools.cache
def _compiled() -> list[tuple]:
    return [(gid, re.compile(rf"\b(?:{rx})")) for gid, rx, _, _ in guides()]


_QUESTION = re.compile(r"\b(?:come|dove|quale|quali|qual|cosa\s+devo|si\s+puo|posso|spiegami|insegnami|mi\s+insegni|"
                       r"in\s+che\s+modo|in\s+quale\s+modo|"
                       r"mi\s+spieghi|tutorial|scorciatoi\w*|"
                       r"combinazion\w*|tasti\s+per|tasto\s+per|non\s+so|vorrei|voglio\s+sapere|mi\s+dici|"
                       r"c\s+e\s+un\s+modo|esiste\s+un\s+modo|modo\s+per|procedura|aiutami\s+a|mi\s+aiuti\s+a|"
                       r"istruzioni|passaggi|guida|(?:lo\s+|la\s+)?voglio\s+(?:cambiar\w*|toglier\w*)|o\s+no|dove\s+va(?:nno)?\s+a\s+finire)\b")


# a question for sure (not «blocca il PC», not «le cuffie non vanno»): the guide answers before anything else
_TEACH = re.compile(r"\b(?:come\s+(?:faccio|si\s+fa|posso|si\s+puo|devo|dovrei|fare|si)|mi\s+insegni|insegnami|mi\s+spieghi|"
                    r"in\s+(?:che|quale)\s+modo|"
                    r"spiegami|c\s+e\s+un\s+modo|esiste\s+un\s+modo|non\s+so\s+come|vorrei\s+sapere|voglio\s+sapere|"
                    r"come\s+(?:(?:lo|la|li|le|ne|ci|mi)\s+)?(?!sono\b|mio\b|questo\b|quello\b|nuovo\b|solito\b|tanto\b|"
                    r"dico\b|ho\b|fatto\b|mai\b)[a-z]{3,}o\b|dove\s+finisc\w*|"
                    r"qual\s+e\s+la\s+scorciatoia|scorciatoia\s+per|aiutami\s+a|mi\s+aiuti\s+a|tutorial|"
                    r"voglio\s+(?:cambiar\w*|toglier\w*)|^si\s+puo\s+(?:spegnere|disattivare|togliere)|dove\s+va(?:nno)?\s+a\s+finire|"  # Mingo cannot do it: «voglio togliere quel programma» is a lesson
                    r"come\s+\w+(?:are|ere|ire)(?:lo|la|li|le|ne|mi|ci)?|dove\s+(?:trovo|si\s+trova|vedo|leggo)|"
                    r"come\s+(?:metto|attivo|disattivo|tolgo|cambio|collego|accoppio|aggiorno|blocco|svuoto|apro|chiudo|"
                    r"installo|disinstallo|faccio|scrivo|vedo|recupero|copio|salvo|stampo|registro|condivido|allego|"
                    r"zippo|estraggo|comprimo|rinomino|uso|imposto|ingrandisco|espello|tolgo))\b")
_BROKEN = re.compile(r"\bnon\s+(?!so\b|sapevo\b|ricordo\b|l[oaie]\s+uso\b)\w+|\b(?:bloccat\w*|rott\w*|impallat\w*|sparit\w*|problem\w*)\b")


def is_lesson(text: str) -> bool:
    """«Come faccio a…», «mi insegni a…» — and not «… non va»: wants to know how, nothing is broken."""
    n = _plain(text)
    return bool(_TEACH.search(n)) and not _BROKEN.search(n)


def match(text: str) -> str | None:
    """The guide entry for a how-to question, None if it is not one (or not one the guide knows)."""
    n = _plain(text)
    if not (_QUESTION.search(n) or text.strip().endswith("?")):
        return None
    if re.match(r"(?:cerca|cercami|googla|cercare)\s+(?:su\s+internet|online|sul\s+web|su\s+google|in\s+rete)\b", n):
        return None  # «cerca su internet come pulire la cache»: a search on the web, asked as such
    if re.search(r"\bcome\s+(?:si\s+)?scrive\s+(?!.*\b(?:tastiera|simbolo|chiocciola)\b)|\bcome\s+stai\b|"
                 r"\bcome\s+si\s+dice\b|\bcome\s+si\s+chiama\b|\bdove\s+(?:ho\s+messo|ho\s+salvato|sono\s+(?:i|le)\s+mie|"
                 r"si\s+trova\s+(?:il|la|l|lo|i|gli|le|un|una)\s+(?!tasto))", n):
        return None  # spelling, small talk, translation: other answers
    inf = _infinitive(n)
    for gid, rx in _compiled():  # each guide on both forms, in the guide's order (the specific ones first)
        if rx.search(n) or rx.search(inf):
            return gid
    return None


# «come collego», «come tolgo», «in che modo allego»: the guide is written with the infinitive
_IRREGULAR = {"tolgo": "togliere", "faccio": "fare", "spengo": "spegnere", "scelgo": "scegliere", "metto": "mettere",
              "tengo": "tenere", "vengo": "venire", "pongo": "porre", "do": "dare", "vado": "andare", "esco": "uscire"}


def _infinitive(n: str) -> str:
    from mingo.tools import italian

    def verb(m: re.Match) -> str:
        w = m.group(2)
        if w in _IRREGULAR:
            return m.group(1) + _IRREGULAR[w]
        stem = w[:-1]
        for end in ("are", "ere", "ire"):
            if italian.known(stem + end):
                return m.group(1) + stem + end
        if w.endswith("isco") and italian.known(w[:-4] + "ire"):  # «pulisco» → «pulire»
            return m.group(1) + w[:-4] + "ire"
        return m.group(0)
    n = re.sub(r"\b((?:come|modo)\s+(?:(?:lo|la|li|le|ne|ci|mi|si)\s+)?)([a-z]{3,}o)\b", verb, n)

    def third(m: re.Match) -> str:  # «come si copia(no)» → «come si copiare», «come si toglie» → «come si togliere»
        w = m.group(2)
        stem = w[:-3] if w.endswith(("ano", "ono")) else w[:-1]
        for end in ("are", "ere", "ire"):
            if italian.known(stem + end):
                return m.group(1) + stem + end
        return m.group(0)
    return re.sub(r"\b((?:come|modo)\s+si\s+)([a-z]{3,}(?:[ae]|ano|ono))\b", third, n)


def answer(gid: str) -> tuple[str, dict | None]:
    for g, _, text, extra in guides():
        if g == gid:
            return text, extra
    raise KeyError(gid)
