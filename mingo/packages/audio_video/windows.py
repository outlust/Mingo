"""Sound, microphone and camera on Windows. Each fix_<id>(core) looks at the PC, fixes what is safe and answers;
volume(core, ...) and act_fix_balance do «alza il volume», «muto» and the «Rimetti l'audio al centro» button. Below,
the Windows calls they use: Core Audio through COM (no extra library) and the privacy switches."""
import ctypes
import re

from mingo.core.answer import checks, reply, settings_btn
from mingo.tools import fixit


# ---- looking and fixing, one problem each (they were the Assistant's _fix_<id>) ---------------------------

def fix_audio(core) -> dict:
    audio = Audio()
    try:
        outs = audio.devices(RENDER)
        current = audio.default(RENDER)
        done, rows = [], []
        if not outs:
            return reply("Windows non vede nessuna uscita audio. Se le cuffie sono Bluetooth, accendile e accoppiale; "
                         "se hanno il filo, staccale e riattaccale bene (prova anche l'altra presa).",
                         {"type": "buttons", "buttons": [settings_btn("Bluetooth", "bluetooth"),
                                                         settings_btn("Impostazioni audio", "sound")]}, kind="warn")
        phones = [d for d in outs if HEADPHONE_WORDS.search(d["name"])]
        if phones and current and not any(p["id"] == current["id"] for p in phones):
            if audio.set_default(phones[0]["id"]):
                done.append(f"il suono andava su «{current['name']}»: l'ho spostato su «{phones[0]['name']}»")
                current = audio.default(RENDER)
        level = audio.level(RENDER)
        if level:
            muted, vol = level
            if muted:
                audio.set_level(RENDER, muted=False)
                done.append("l'audio era muto: l'ho riattivato")
            if vol < 0.15:
                audio.set_level(RENDER, volume=0.5)
                done.append(f"il volume era al {round(vol * 100)}%: l'ho portato al 50%")
        rows.append((True, f"Il suono esce da: {current['name'] if current else '?'}"))
        rows += [(None, f"Disponibile: {d['name']}") for d in outs if not current or d["id"] != current["id"]]
    finally:
        audio.close()
    buttons = {"type": "buttons", "buttons": [settings_btn("Scegli l'uscita audio", "sound")]}
    if done:
        return reply("Fatto: " + "; ".join(done) + ". Prova adesso.", checks(rows), buttons, kind="ok")
    if not phones:
        return reply("Le cuffie non risultano collegate: Windows vede solo " +
                     ", ".join(f"«{d['name']}»" for d in outs) + ". Se sono Bluetooth accoppiale; se hanno il filo, "
                     "staccale e riattaccale fino in fondo.", checks(rows),
                     {"type": "buttons", "buttons": [settings_btn("Bluetooth", "bluetooth"),
                                                     settings_btn("Impostazioni audio", "sound")]}, kind="warn")
    return reply("L'audio è acceso, non è muto e va sull'uscita giusta. Se ancora non senti, controlla il volume "
                 "del programma (YouTube, Spotify…) e prova a riavviarlo.", checks(rows), buttons)


def fix_mic(core) -> dict:
    rows, done = [], []
    if privacy_blocked("microphone"):
        return reply("Windows ha bloccato il microfono per le app (privacy). Attiva «Accesso al microfono» nella "
                     "pagina che ti apro.", {"type": "buttons", "buttons": [settings_btn("Permessi microfono", "mic_privacy")]},
                     kind="warn")
    audio = Audio()
    try:
        mics = audio.devices(CAPTURE)
        current = audio.default(CAPTURE)
        if not mics:
            return reply("Windows non vede nessun microfono: ricollega le cuffie (o il microfono) e riprova.",
                         {"type": "buttons", "buttons": [settings_btn("Impostazioni audio", "sound")]}, kind="warn")
        level = audio.level(CAPTURE)
        if level:
            muted, vol = level
            if muted:
                audio.set_level(CAPTURE, muted=False)
                done.append("il microfono era disattivato: l'ho riattivato")
            if vol < 0.3:
                audio.set_level(CAPTURE, volume=0.8)
                done.append(f"era al {round(vol * 100)}%: l'ho alzato all'80%")
        rows.append((True, f"Microfono in uso: {current['name'] if current else '?'}"))
    finally:
        audio.close()
    tip = " Nel programma della chiamata (Teams, Zoom, Meet…) controlla anche di non essere in muto e di aver scelto questo microfono."
    if done:
        return reply("Fatto: " + "; ".join(done) + "." + tip, checks(rows), kind="ok")
    return reply("Il microfono è acceso e permesso." + tip, checks(rows),
                 {"type": "buttons", "buttons": [settings_btn("Impostazioni audio", "sound")]})


def fix_webcam(core) -> dict:
    if privacy_blocked("webcam"):
        return reply("Windows ha bloccato la fotocamera per le app (privacy). Attiva «Accesso alla fotocamera» nella "
                     "pagina che ti apro.", {"type": "buttons", "buttons": [settings_btn("Permessi fotocamera", "cam_privacy")]},
                     kind="warn")
    return reply("La fotocamera è permessa. Controlla: 1) che nessun altro programma la stia usando (chiudilo); "
                 "2) se il portatile ha una tendina o un tasto con la fotocamera barrata; 3) nel programma della chiamata, "
                 "di aver scelto la fotocamera giusta.",
                 {"type": "buttons", "buttons": [settings_btn("Permessi fotocamera", "cam_privacy")]})


# ---- the «Rimetti l'audio al centro» button of the audio_balance guide (it was the Assistant's) -------

def act_fix_balance(core) -> dict:
    done = center_balance()
    if done:
        return reply("Fatto: destra e sinistra sono di nuovo allo stesso volume.", kind="ok")
    if done is None:
        return reply("Non trovo l'uscita audio. Se sono cuffie con il filo, staccale e riattaccale bene.", kind="warn")
    return reply("Non sono riuscito a cambiarlo: Impostazioni › Audio › il tuo dispositivo › Bilanciamento.",
                 {"type": "buttons", "buttons": [settings_btn("Impostazioni audio", "sound")]}, kind="warn")


# ---- «alza il volume», «muto» (it was the Assistant's _volume) ----------------------------------------

def volume(core, change=None, level=None, muted=None) -> dict:
    audio = Audio()
    try:
        now = audio.level(RENDER)
        if now is None:
            return reply("Non trovo nessuna uscita audio.", kind="warn")
        if muted is not None:
            audio.set_level(RENDER, muted=muted)
        else:
            vol = max(0, min(100, level)) / 100 if level is not None else max(0.0, min(1.0, now[1] + change))
            audio.set_level(RENDER, muted=False if vol > 0 else None, volume=vol)  # a volume asked is a volume heard
        final = audio.level(RENDER)
    finally:
        audio.close()
    said = "Audio in muto." if final and final[0] else f"Volume al {round((final or now)[1] * 100)}%."
    back = {"action": "mute", "args": {}} if now[0] else {"action": "volume_set", "args": {"level": round(now[1] * 100)}}
    return reply(said, kind="ok") | {"back": back}  # «rimettilo com'era»


# ---- sound: Windows' Core Audio through COM (no extra library) --------------------------------------------

class _GUID(ctypes.Structure):
    _fields_ = [("d1", ctypes.c_uint32), ("d2", ctypes.c_uint16), ("d3", ctypes.c_uint16), ("d4", ctypes.c_ubyte * 8)]

    def __init__(self, text: str):
        super().__init__()
        import uuid

        b = uuid.UUID(text).bytes_le
        ctypes.memmove(ctypes.byref(self), b, 16)


CLSID_MMDeviceEnumerator = "BCDE0395-E52F-467C-8E3D-C4579291692E"
IID_IMMDeviceEnumerator = "A95664D2-9614-4F35-A746-DE8DB63617E6"
IID_IAudioEndpointVolume = "5CDF2C82-841E-4546-9722-0CF74078229A"
CLSID_PolicyConfig = "870AF99C-171D-4F9E-AF0D-E63DF40C2BC9"
IID_IPolicyConfig = "F8679F50-850A-41CF-9C72-430F290290C8"
RENDER, CAPTURE = 0, 1
HEADPHONE_WORDS = re.compile(r"cuffi|headphone|headset|auricolar|airpods|buds|earbud|bluetooth|bt\b|hands-free|"
                             r"vivavoce|jabra|sony|bose|jbl|sennheiser|beats|logitech|hyperx|steelseries|razer|corsair",
                             re.I)


def _com(obj, index: int, *args, argtypes=(), restype=ctypes.c_long):
    vtbl = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    fn = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(vtbl[index])
    return fn(obj, *args)


def _release(obj) -> None:
    if obj:
        _com(obj, 2, restype=ctypes.c_ulong)


class Audio:
    """The PC's sound outputs and microphones: which is used, muted or not, how loud; and changing them."""

    def __init__(self):
        if not fixit.IS_WINDOWS:
            raise OSError("not Windows")
        ole32 = ctypes.WinDLL("ole32")
        ole32.CoInitializeEx(None, 2)  # this thread may already be in COM: fine
        self._ole32 = ole32
        self.enum = ctypes.c_void_p()
        hr = ole32.CoCreateInstance(ctypes.byref(_GUID(CLSID_MMDeviceEnumerator)), None, 23,
                                    ctypes.byref(_GUID(IID_IMMDeviceEnumerator)), ctypes.byref(self.enum))
        if hr != 0:
            raise OSError(f"audio devices not available ({hr & 0xFFFFFFFF:#x})")

    def _name(self, device) -> str:
        store = ctypes.c_void_p()
        if _com(device, 4, 0, ctypes.byref(store), argtypes=(ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p))) != 0:
            return ""
        key = (ctypes.c_ubyte * 20)()
        ctypes.memmove(key, ctypes.byref(_GUID("A45C254E-DF1C-4EFD-8020-67D146A850E0")), 16)
        ctypes.cast(ctypes.byref(key, 16), ctypes.POINTER(ctypes.c_uint32))[0] = 14  # PKEY_Device_FriendlyName
        var = (ctypes.c_ubyte * 24)()
        name = ""
        if _com(store, 5, ctypes.byref(key), ctypes.byref(var), argtypes=(ctypes.c_void_p, ctypes.c_void_p)) == 0:
            if ctypes.cast(var, ctypes.POINTER(ctypes.c_ushort))[0] == 31:  # VT_LPWSTR
                ptr = ctypes.cast(ctypes.byref(var, 8), ctypes.POINTER(ctypes.c_wchar_p))[0]
                name = ptr or ""
            self._ole32.PropVariantClear(ctypes.byref(var))
        _release(store)
        return name

    def _id(self, device) -> str:
        p = ctypes.c_wchar_p()
        if _com(device, 5, ctypes.byref(p), argtypes=(ctypes.POINTER(ctypes.c_wchar_p),)) != 0:
            return ""
        value = p.value or ""
        self._ole32.CoTaskMemFree(p)
        return value

    def devices(self, flow: int = RENDER) -> list[dict]:
        """The active ones: [{"id", "name", "default"}]."""
        coll = ctypes.c_void_p()
        if _com(self.enum, 3, flow, 1, ctypes.byref(coll), argtypes=(ctypes.c_int, ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p))):
            return []
        default = self.default(flow)
        count = ctypes.c_uint()
        _com(coll, 3, ctypes.byref(count), argtypes=(ctypes.POINTER(ctypes.c_uint),))
        out = []
        for i in range(count.value):
            dev = ctypes.c_void_p()
            if _com(coll, 4, i, ctypes.byref(dev), argtypes=(ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p))) == 0:
                did = self._id(dev)
                out.append({"id": did, "name": self._name(dev), "default": bool(default and did == default["id"])})
                _release(dev)
        _release(coll)
        return out

    def _default_device(self, flow: int):
        dev = ctypes.c_void_p()
        if _com(self.enum, 4, flow, 0, ctypes.byref(dev), argtypes=(ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))):
            return None
        return dev

    def default(self, flow: int = RENDER) -> dict | None:
        dev = self._default_device(flow)
        if not dev:
            return None
        out = {"id": self._id(dev), "name": self._name(dev)}
        _release(dev)
        return out

    def _volume(self, flow: int):
        dev = self._default_device(flow)
        if not dev:
            return None
        vol = ctypes.c_void_p()
        hr = _com(dev, 3, ctypes.byref(_GUID(IID_IAudioEndpointVolume)), 23, None, ctypes.byref(vol),
                  argtypes=(ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)))
        _release(dev)
        return vol if hr == 0 else None

    def level(self, flow: int = RENDER) -> tuple[bool, float] | None:
        """(muted, volume 0..1) of the device in use."""
        vol = self._volume(flow)
        if not vol:
            return None
        muted, level = ctypes.c_int(), ctypes.c_float()
        _com(vol, 15, ctypes.byref(muted), argtypes=(ctypes.POINTER(ctypes.c_int),))
        _com(vol, 9, ctypes.byref(level), argtypes=(ctypes.POINTER(ctypes.c_float),))
        _release(vol)
        return bool(muted.value), float(level.value)

    def set_level(self, flow: int = RENDER, muted: bool | None = None, volume: float | None = None) -> None:
        vol = self._volume(flow)
        if not vol:
            return
        if muted is not None:
            _com(vol, 14, int(muted), None, argtypes=(ctypes.c_int, ctypes.c_void_p))
        if volume is not None:
            _com(vol, 7, ctypes.c_float(volume), None, argtypes=(ctypes.c_float, ctypes.c_void_p))
        _release(vol)

    def set_default(self, device_id: str) -> bool:
        """Sound goes there from now on, for everything (as choosing it in the Windows sound menu)."""
        policy = ctypes.c_void_p()
        hr = self._ole32.CoCreateInstance(ctypes.byref(_GUID(CLSID_PolicyConfig)), None, 23,
                                          ctypes.byref(_GUID(IID_IPolicyConfig)), ctypes.byref(policy))
        if hr != 0:
            return False
        ok = True
        for role in (0, 1, 2):  # console, multimedia, communications
            ok &= _com(policy, 13, device_id, role, argtypes=(ctypes.c_wchar_p, ctypes.c_int)) == 0
        _release(policy)
        return ok

    def close(self) -> None:
        _release(self.enum)
        self.enum = None


def privacy_blocked(what: str) -> bool:
    """Has Windows' privacy switched off the microphone ("microphone") or the camera ("webcam") for apps?"""
    if not fixit.IS_WINDOWS:
        return False
    import winreg

    path = rf"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\{what}"
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, path) as key:
                if str(winreg.QueryValueEx(key, "Value")[0]).lower() == "deny":
                    return True
        except OSError:
            continue
    return False



def center_balance() -> bool | None:
    """The sound back in the middle: every channel of the output in use at the same level. None: no sound device."""
    if not fixit.IS_WINDOWS:
        return None
    try:
        audio = Audio()
    except OSError:
        return None
    try:
        vol = audio._volume(RENDER)
        if not vol:
            return None
        count, level = ctypes.c_uint(), ctypes.c_float()
        _com(vol, 5, ctypes.byref(count), argtypes=(ctypes.POINTER(ctypes.c_uint),))  # GetChannelCount
        _com(vol, 9, ctypes.byref(level), argtypes=(ctypes.POINTER(ctypes.c_float),))  # GetMasterVolumeLevelScalar
        ok = True
        for ch in range(count.value):
            ok &= _com(vol, 11, ch, ctypes.c_float(level.value), None,  # SetChannelVolumeLevelScalar
                       argtypes=(ctypes.c_uint, ctypes.c_float, ctypes.c_void_p)) == 0
        _release(vol)
        return ok and count.value > 0
    finally:
        audio.close()
