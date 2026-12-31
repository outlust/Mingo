"""Checks Mingo's Windows integrations on a real Windows (run in CI): typing into another window,
backspace, copying the selection, correcting the whole text of another program (Notepad), the Word
connection (pywin32), global hotkeys.

Usage: python packaging/windows_check.py
"""
import os
import sys
import threading
import time
import tkinter as tk

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from mingo.desktop import winsys  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")  # the CI console is cp1252: "✓" could not be printed
EXPECTED = "Ciao, è già pronto: «perché» ✓\nSeconda riga"
results: dict[str, bool] = {}

root = tk.Tk()
root.title("Mingo check")
text = tk.Text(root, width=60, height=6)
text.pack()
root.attributes("-topmost", True)
root.update()
root.focus_force()
text.focus_set()
root.update()


def on_ui(fn):
    done = threading.Event()
    out = {}

    def call():
        out["value"] = fn()
        done.set()

    root.after(0, call)
    done.wait(5)
    return out.get("value")


def check_notepad():
    """"Correggi il file aperto" in a program that is not Word: all the text out with Ctrl+A/C, back with Ctrl+V."""
    import ctypes
    import subprocess

    from mingo.packages.documents import office

    subprocess.Popen(["notepad.exe"])
    user32 = ctypes.WinDLL("user32")
    user32.FindWindowW.restype = ctypes.c_void_p
    hwnd = None
    for _ in range(50):
        hwnd = user32.FindWindowW("Notepad", None)
        if hwnd:
            break
        time.sleep(0.2)
    if not hwnd:
        print("Notepad did not open on this machine: skipped")
        return
    time.sleep(1.5)
    try:
        info = winsys.window_info(hwnd)
        program = winsys.window_program(hwnd)
        print("notepad window:", info, program)
        results["which program a window belongs to"] = program == "notepad.exe"
        target = office.targets([hwnd])[0]
        winsys.focus(hwnd)
        winsys.type_text("la terra è quadrata\nseconda riga")
        time.sleep(0.8)
        program = office.OtherProgram(target)
        original = program.read()
        print("read from Notepad:", repr(original))
        results["read the text of another program"] = original == "la terra è quadrata\nseconda riga"
        ok = program.write(original, "La Terra è rotonda.\nSeconda riga.")
        time.sleep(0.5)
        after = program.read()
        print("after writing:", repr(after))
        results["write it back in place"] = ok and after == "La Terra è rotonda.\nSeconda riga."
        results["refuse when the text changed meanwhile"] = not program.write("un altro testo", "niente")
    finally:
        subprocess.run(["taskkill", "/IM", "notepad.exe", "/F"], capture_output=True)
        on_ui(lambda: (root.focus_force(), text.focus_set()))


def check_natural_voice():
    """Mingo's voice speaks Italian: a sentence becomes a WAV file (the runner has no speakers to play it)."""
    import tempfile
    import traceback
    from pathlib import Path

    from mingo.audio.speech import NaturalVoice
    from mingo.audio.voice import wav_seconds

    voice = NaturalVoice()
    if not voice.ready():
        print("natural voice not prepared on this machine:", voice.binary(), [d.dest.exists() for d in voice.downloads])
        results["natural Italian voice ready"] = False
        return
    t0 = time.time()
    try:
        data = voice.wav("Ciao, sono Mingo. Ho corretto il tuo documento: tre parole cambiate.", "Leo")
    except Exception:
        traceback.print_exc()
        results["natural Italian voice speaks"] = False
        return
    print(f"natural voice: {wav_seconds(data):.1f} s of speech made in {time.time() - t0:.1f} s")
    results["natural Italian voice speaks"] = wav_seconds(data) > 2
    wav = Path(tempfile.gettempdir()) / "mingo-check.wav"
    wav.write_bytes(data)
    check_voice_detector(wav)


def check_voice_detector(wav_path):
    """Silero VAD loads on Windows and hears Mingo's voice, not the silence after it."""
    import wave

    from mingo.audio.live import to_16k_mono
    from mingo.audio.voice import BLOCK, Speech

    speech = Speech()
    results["Silero voice detector loads"] = speech.available
    if not speech.available:
        return
    with wave.open(str(wav_path)) as w:
        pcm = to_16k_mono(w.readframes(w.getnframes()), w.getnchannels(), w.getframerate())
    pcm += bytes(BLOCK * 2 * 10)  # one second of silence
    scores = [speech.score(pcm[i:i + BLOCK * 2]) for i in range(0, len(pcm) - BLOCK * 2 + 1, BLOCK * 2)]
    voiced = sum(sc >= Speech.THRESHOLD for sc in scores[:-10])
    print(f"Silero: voice in {voiced}/{len(scores) - 10} blocks of speech, last silence {max(scores[-6:]):.2f}")
    results["Silero hears the voice and not the silence"] = voiced >= (len(scores) - 10) // 2 and max(scores[-6:]) < 0.3


def check_island_window():
    """The island's pill shape and the full-screen check work on a real window."""
    import ctypes

    box = {}

    def make():
        top = tk.Toplevel(root)
        top.geometry("300x36+400+6")
        top.update()
        box["top"], box["hwnd"] = top, ctypes.windll.user32.GetParent(top.winfo_id()) or top.winfo_id()
    on_ui(make)
    time.sleep(0.5)
    hwnd = box.get("hwnd")
    winsys.pill_shape(hwnd)
    region = ctypes.windll.gdi32.CreateRectRgn(0, 0, 0, 0)
    kind = ctypes.windll.user32.GetWindowRgn(hwnd, region)
    print("island region type:", kind, "full screen in front:", winsys.fullscreen_in_front())
    results["island pill shape"] = kind in (2, 3)  # SIMPLEREGION / COMPLEXREGION
    results["full-screen check answers"] = winsys.fullscreen_in_front() in (True, False)
    on_ui(lambda: box["top"].destroy())


def check_ocr_and_search():
    """Windows' own OCR reads a picture with words; Windows Search answers (or says nothing) without hanging."""
    import tempfile
    from pathlib import Path

    from PIL import Image, ImageDraw, ImageFont

    from mingo.packages.files import winsearch
    from mingo.tools import ocr

    img = Image.new("RGB", (900, 220), "white")
    font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 48)
    ImageDraw.Draw(img).text((30, 60), "Bolletta luce marzo 2024", fill="black", font=font)
    pic = Path(tempfile.gettempdir()) / "mingo-ocr.png"
    img.save(pic)
    t0 = time.time()
    got = ocr.read_image(pic)
    print(f"OCR in {time.time() - t0:.1f}s: {got!r}")
    results["Windows OCR reads a picture"] = "bolletta" in got.lower() and "2024" in got
    t0 = time.time()
    found = winsearch.search("bolletta", [Path.home()])
    print(f"Windows Search: {len(found)} files in {time.time() - t0:.1f}s")
    results["Windows Search answers in time"] = time.time() - t0 < 10


def check_pc_security():
    """Windows' Security Center answers: antivirus, firewall, UAC in plain words."""
    from mingo.tools import security

    t0 = time.time()
    data = security.pc_status()
    print(f"security status in {time.time() - t0:.1f}s: {data}")
    checks = security.judge_status(data or {})
    for c in checks:
        print("   ", c["level"], c["text"])
    results["PC security status read"] = bool(checks)


def check_dictionary():
    from mingo.tools import italian

    got = italian.tidy("Il mio gatto è gande e dovemmo partire.")
    print("dictionary:", repr(got))
    results["LibreOffice Italian dictionary"] = got == "Il mio gatto è grande e dovemmo partire."


def check_word_connection():
    """pywin32 is there; without Word installed Mingo says so instead of failing."""
    from mingo.packages.documents import office

    try:
        office.in_word(office.Target(0, "Prova.docx - Word", True), lambda doc: doc.name)
        results["Word connection (Word installed)"] = True
    except office.DocumentGone as exc:
        print("Word:", exc)
        results["pywin32 works, no Word -> 'no_word'"] = str(exc) == "no_word"
    except ImportError as exc:
        print("pywin32 missing:", exc)
        results["pywin32 installed"] = False


def check_live_into_word():
    """The live transcription written into a document open in Word, and into a closed .docx opened by Word
    afterwards (it must not be damaged). Only where Word is installed: the CI runner has none."""
    import tempfile
    from pathlib import Path

    import pythoncom
    import win32com.client

    from mingo.packages.documents import office, writers

    pythoncom.CoInitialize()
    try:
        app = win32com.client.DispatchEx("Word.Application")
    except Exception as exc:
        print("no Word here, live transcription into Word not checked:", exc)
        return
    try:
        folder = Path(tempfile.mkdtemp())
        from PIL import Image

        slide = folder / "slide 00.16.png"
        Image.new("RGB", (1600, 900), "navy").save(slide)
        doc = app.Documents.Add()
        doc.Content.Text = "Appunti miei.\rRiga in grassetto"
        doc.Paragraphs.Last.Range.Font.Bold = True
        doc.SaveAs2(str(folder / "aperto.docx"))
        target = office.Target(int(doc.ActiveWindow.Hwnd), str(doc.ActiveWindow.Caption) + " - Word", True)
        errors = []

        def write():  # in its own thread, as the transcription does
            w = writers.WordWriter(target)
            try:
                w.begin("Lezione · mercoledì 2 dicembre 2026, ore 21:05", "Trascrizione dal vivo di Mingo.")
                w.line("00:12", "Prima frase.", marks=["important"])
                w.line("00:15", "Seconda frase.")
                w.mark("00:15", "unclear")
                w.picture("00:16", slide)
                w.end("Fine della trascrizione.")
            except Exception as exc:
                errors.append(exc)
        t = threading.Thread(target=write)
        t.start()
        t.join(30)
        paras = [(str(p.Range.Text).replace("/", "").strip(), p.Range.Font.Bold) for p in doc.Paragraphs]
        lights = [int(p.Range.HighlightColorIndex) for p in doc.Paragraphs]
        shapes = doc.InlineShapes.Count
        width = float(doc.InlineShapes(1).Width) if shapes else 0
        usable = float(doc.PageSetup.PageWidth - doc.PageSetup.LeftMargin - doc.PageSetup.RightMargin)
        print("Word paragraphs:", ascii(paras), lights, "pictures", shapes, width, usable, errors)
        results["live transcription into Word"] = (not errors and paras[1] == ("Riga in grassetto", -1)
                                                   and paras[3:5] == [("Trascrizione dal vivo di Mingo.", 0),
                                                                      ("⭐ [00:12] Prima frase.", 0)]
                                                   and paras[5][0] == "❓ [00:15] Seconda frase."
                                                   and paras[6][0].startswith("[00:16]")
                                                   and paras[-1] == ("Fine della trascrizione.", 0)
                                                   and lights[4:] == [7, 3, 0, 0]
                                                   and shapes == 1 and abs(width - usable) < 2)
        doc.Close(SaveChanges=0)
        closed = folder / "chiuso.docx"
        d = app.Documents.Add()
        d.Content.Text = "Testo di prima."
        d.SaveAs2(str(closed))
        d.Close()
        w = writers.DocxFileWriter(closed)
        w.begin("Lezione", "Nota.")
        w.line("00:05", "Una frase con & e <simboli>.", marks=["important"])
        w.line("00:09", "Seconda.")
        w.mark("00:09", "unclear")
        w.picture("00:16", slide)
        reopened = app.Documents.Open(str(closed))
        texts = [str(p.Range.Text).replace("/", "").strip() for p in reopened.Paragraphs]
        print("closed .docx reopened:", ascii(texts), "pictures", reopened.InlineShapes.Count)
        results["live transcription into a closed .docx"] = (
            texts == ["Testo di prima.", "Lezione", "Nota.", "⭐ [00:05] Una frase con & e <simboli>.",
                      "❓ [00:09] Seconda.", "[00:16]"] and reopened.InlineShapes.Count == 1)
        reopened.Close(SaveChanges=0)
    finally:
        app.Quit(SaveChanges=0)


def scenario():
    time.sleep(1.0)
    winsys.type_text(EXPECTED + "XY")
    time.sleep(0.8)
    winsys.backspace(2)
    time.sleep(0.8)
    got = on_ui(lambda: text.get("1.0", "end-1c"))
    print("typed:", repr(got))
    results["type_text + backspace"] = got == EXPECTED

    on_ui(lambda: (text.tag_add("sel", "1.0", "1.4"), text.focus_set()))
    user32, kernel32 = winsys._dlls()
    seq = user32.GetClipboardSequenceNumber()
    winsys.press_ctrl("c")
    for _ in range(40):
        if user32.GetClipboardSequenceNumber() != seq:
            break
        time.sleep(0.05)
    copied = winsys.read_clipboard(user32, kernel32)
    print("copied:", repr(copied))
    results["press_ctrl(c) copies the selection"] = copied == "Ciao"

    check_notepad()
    check_word_connection()
    check_live_into_word()
    check_natural_voice()
    check_dictionary()
    check_pc_security()
    check_ocr_and_search()
    check_island_window()

    try:  # PC audio for live transcription (WASAPI loopback): a CI runner may have no sound card at all
        import importlib.metadata
        import pyaudiowpatch as pyaudio

        print("PyAudioWPatch", importlib.metadata.version("PyAudioWPatch"))
        pa = pyaudio.PyAudio()
        try:
            device = pa.get_default_wasapi_loopback()
            print("loopback device:", device["name"], int(device["defaultSampleRate"]), "Hz", device["maxInputChannels"], "ch")
            from mingo.audio.live import pc_blocks

            stop = threading.Event()
            got = []
            for block in pc_blocks(stop):
                got.append(block)
                if len(got) >= 10:
                    stop.set()
            print("captured", len(got), "blocks of 100 ms from the PC audio")
            results["PC audio capture"] = len(got) >= 10
        except (OSError, LookupError) as exc:
            print("no loopback device on this machine:", exc)
        finally:
            pa.terminate()
        results["PyAudioWPatch installed"] = True
    except ImportError as exc:
        print("PyAudioWPatch missing:", exc)
        results["PyAudioWPatch installed"] = False

    taken = winsys.start_hotkeys({"M": lambda: None, "D": lambda: None, "C": lambda: None})
    print("hotkeys:", taken)
    results["hotkeys Ctrl+Alt+M/D/C"] = all(taken.values())
    root.after(0, root.destroy)


threading.Thread(target=scenario, daemon=True).start()
root.after(40000, root.destroy)  # never hang the job (starting Word takes a few seconds)
root.mainloop()
for name, ok in results.items():
    print(("OK   " if ok else "FAIL ") + name)
sys.exit(0 if results and all(results.values()) else 1)
