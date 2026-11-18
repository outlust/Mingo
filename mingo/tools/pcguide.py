"""More everyday PC problems, from the list the team wrote of the problems they had and how they solved them
(«Problemi del PC e soluzioni»): what each one is said like, and the answer in a few plain steps. Where Mingo can
do the fix itself, the answer has a button for it (act_fix_offscreen, act_restart_explorer, …).

The rules read the request as fixit._plain writes it: lower case, no accents, apostrophes as spaces.
"""
import re

# (id, what it is about, how it is broken (None: the first part says it all), answer, extra, before)
# extra: {"settings": page} for a Windows page, {"do": (label, action, confirm)} for something Mingo does.
# before=True: checked before the older rules, which would take it for something else («la finestra è fuori dallo
# schermo» is not the resolution, «la barra delle applicazioni è bloccata» is not a program that froze).
GUIDES = [
    # wireless_input, usb_eject, overwrite_mode: in the devices package (mingo/packages/devices)
    # browser_zoom, browser_cache, browser_only, cert_error, dns_error, browser_popups, browser_passwords: in the
    # internet package (mingo/packages/internet)
    # audio_balance: in the audio_video package (mingo/packages/audio_video)
    # offscreen_window, blank_window, graphics_glitch, black_screen: in the screen package (mingo/packages/screen)
    # taskbar, start_menu, desktop_icons, uninstall_blocked, boot_slow, app_language, login_password: in the pc package
    # (mingo/packages/pc)
    ("long_path", r"\b(?:file|cartella|cartelle|percorso|nome)\b",
     r"percorso\s+(?:e\s+)?troppo\s+lung\w*|nome\s+(?:del\s+file\s+|della\s+cartella\s+)?(?:e\s+)?troppo\s+lung\w*|"
     r"troppo\s+lung\w*\s+per",
     "Windows ha un limite alla lunghezza dei percorsi. Sposta la cartella più esterna direttamente in C:\\ (così il "
     "percorso si accorcia), poi cancellala o rinominala da lì.", None, True),
    ("wrong_app", r"\b(?:si\s+apr\w*|apr\w*|parte|partono)\b",
     r"programma\s+sbagliat\w*|app\s+sbagliat\w*|con\s+(?:il\s+)?browser|nel\s+browser|con\s+(?:un\s+)?altro\s+programma|"
     r"con\s+(?:edge|chrome|firefox|paint|il\s+blocco\s+note)\b",
     "Tasto destro sul file › Apri con › Scegli un'altra app › scegli il programma e spunta «Usa sempre questa "
     "app». Per tutti i tipi di file insieme: Impostazioni › App › App predefinite.", {"settings": "default_apps"}, False),
    ("file_in_use", r"\b(?:file|cartella|documento|pdf)\b",
     r"in\s+uso|aperto\s+in\s+un\s+altro|azione\s+non\s+(?:completata|puo)|"
     r"non\s+(?:riesco\s+a|si\s+(?:puo|lascia|riesce\s+a))\s+(?:rinomin|spost|cancell|elimin)\w*",
     "Windows lo tiene «aperto»: chiudi l'anteprima in Esplora file (il riquadro a destra), chiudi il programma o "
     "la scheda del browser in cui l'avevi aperto, poi riprova. Se non basta, riavvio io Esplora risorse.",
     {"do": ("Riavvia Esplora risorse", "restart_explorer", "Riavvio Esplora risorse: le cartelle aperte si chiudono.", {})},
     False),
    ("archive", r"\b(?:zip|rar|7z|archivio|archivi|file\s+compress\w*)\b",
     r"non\s+(?:riesco\s+ad?\s+)?apr\w*|non\s+si\s+apr\w*|danneggiat\w*|formato\s+sconosciuto|errore|non\s+va|"
     r"non\s+si\s+estra\w*",
     "Windows 11 aggiornato apre zip, rar e 7z da solo (tasto destro › Estrai tutto). Su Windows 10 serve un "
     "programma gratuito come 7-Zip. Se dà «archivio danneggiato», riscaricalo: il download si era interrotto.",
     None, False),
    ("recycle_bin", r"\bcestino\b",
     r"non\s+(?:si\s+)?(?:riesco\s+a\s+)?svuot\w*|non\s+si\s+svuota|errore|file\s+fantasma|non\s+trov\w*|"
     r"non\s+(?:si\s+)?cancell\w*|non\s+va",
     "Prova a dirmi «svuota il cestino». Se Windows dà ancora errore, il cestino è rovinato: apri il Prompt dei "
     "comandi come amministratore e scrivi  rd /s /q C:\\$Recycle.Bin  poi Invio (Windows lo ricrea pulito).",
     None, False),
]
_COMPILED = [(gid, re.compile(subject), re.compile(symptom) if symptom else None, before)
             for gid, subject, symptom, _, _, before in GUIDES]
# problems that the older checks answer better: the certificate is the PC's date, the DNS error is internet (both are
# in the internet package now, with same_as: kept here so fixit.PROBLEMS leaves them out)
SAME_AS = {"cert_error": "time", "dns_error": "internet"}
IDS = [gid for gid, *_ in GUIDES if gid not in SAME_AS]


def match(n: str, before: bool) -> str | None:
    """The problem for a request written as fixit._plain writes it; before: the ones checked before the old rules."""
    for gid, subject, symptom, first in _COMPILED:
        if first == before and subject.search(n) and (symptom is None or symptom.search(n)):
            return SAME_AS.get(gid, gid)
    return None


def guide(gid: str) -> tuple[str, dict | None]:
    for g, _, _, answer, extra, _ in GUIDES:
        if g == gid:
            return answer, extra
    raise KeyError(gid)
