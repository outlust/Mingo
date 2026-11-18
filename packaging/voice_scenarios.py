"""Real requests said to the island, end to end: a voice reads them (Piper), with the pauses of someone thinking
what to say next; Mingo's microphone logic (PhraseDetector, adaptive) decides when you have finished; whisper
transcribes what was kept, as Mingo does; Mingo runs the request; the result is checked.

So it shows, without installing anything on a PC:
- if a long request is cut while you think ("…sono a Verona. [pausa] E la temperatura…");
- if Mingo understands what is dictated and what is said to it ("non lo so Mingo, scrivicela tu");
- if the file it creates has your words and nothing else.

Usage:
  python packaging/voice_scenarios.py synth <out dir> <voice.onnx> [...]
  python packaging/voice_scenarios.py run <whisper-cli> <ggml-model.bin> <out dir> [noise level]
"""
import array
import datetime
import os
import random
import subprocess
import sys
import tempfile
import time
import wave

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

# each scenario: the pieces said, each followed by a pause (seconds); what must come out
SCENARIOS = [
    {
        "id": "file_verona",  # the user's own test, as they said it
        "parts": [("Crea un file sul desktop chiamato test in formato txt", 1.0),
                  ("e all'interno scrivi:", 1.4),
                  ("oggi è il 31 del 10 2026, sono le 14:21.", 1.5),
                  ("Questo è il mio primo test con Mingo.", 1.3),
                  ("Sono a Verona.", 1.7),
                  ("E la temperatura è, non lo so Mingo, scrivicela tu.", 0)],
        "file": ("Desktop", "test.txt"),
        "has": ["2026", "primo test", "Verona", "14 °C"],
        "not": ["scrivicela", "non lo so", "crea un file", "all'interno"],
    },
    {
        "id": "file_long_pause",  # a long think in the middle of the sentence
        "parts": [("Crea un file sul desktop chiamato spesa", 0.9),
                  ("e dentro scrivi: latte, uova,", 2.3),
                  ("pane e due mele.", 0)],
        "file": ("Desktop", "spesa.txt"),
        "has": ["latte", "pane", "mele"],
        "not": ["crea", "dentro scrivi"],
    },
    {
        "id": "file_date_by_mingo",
        "parts": [("Crea un file sul desktop chiamato promemoria", 0.8),
                  ("e dentro scrivi: alle 15 devo chiamare Luca.", 1.4),
                  ("Mingo, aggiungi tu la data di oggi.", 0)],
        "file": ("Desktop", "promemoria.txt"),
        "has": ["chiamare Luca", "{today_year}"],
        "not": ["aggiungi tu"],
    },
    {
        "id": "file_documents",
        "parts": [("Creami un documento nei documenti chiamato idee", 1.0),
                  ("e dentro scrivi: comprare un regalo per la mamma.", 0)],
        "file": ("Documenti", "idee.txt"),
        "has": ["regalo", "mamma"],
        "not": ["creami"],
    },
    {"id": "type_short", "parts": [("Scrivimi Chanel", 0)], "intent": "type_here", "args": {"text": "chanel"}},
    {"id": "find_short", "parts": [("Trovami la bolletta della luce", 0)], "intent": "find_file", "args": {"query": "bolletta"}},
    {"id": "weather", "parts": [("Che tempo fa domani a Verona?", 0)], "intent": "weather"},
    {"id": "spell", "parts": [("Come si scrive Schwarzenegger?", 0)], "intent": "spell"},
]


# ---- the sound ------------------------------------------------------------------------------------------------

def synth(out_dir: str, voices: list[str]) -> None:
    """Each piece of each scenario in each voice: <out>/<voice>/<id>_<n>.wav at 16 kHz."""
    for voice in voices:
        name = os.path.basename(voice).split(".")[0]
        os.makedirs(os.path.join(out_dir, name), exist_ok=True)
        for sc in SCENARIOS:
            for n, (text, _) in enumerate(sc["parts"]):
                raw = os.path.join(out_dir, name, f"raw_{sc['id']}_{n}.wav")
                subprocess.run([sys.executable, "-m", "piper", "-m", voice, "-f", raw], input=text, text=True, check=True)
                subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", raw, "-ar", "16000", "-ac", "1",
                                os.path.join(out_dir, name, f"{sc['id']}_{n}.wav")], check=True)
                os.remove(raw)
    print("voices ready:", ", ".join(sorted(os.listdir(out_dir))))


def read(path: str) -> array.array:
    with wave.open(path) as w:
        return array.array("h", w.readframes(w.getnframes()))


def trim(pcm: array.array) -> array.array:
    """Piper leaves some air around the words: the pauses of the scenario are the pauses between words."""
    loud = [i for i, s in enumerate(pcm) if abs(s) > 400]
    return pcm[max(0, loud[0] - 800):loud[-1] + 800] if loud else pcm


def said_aloud(folder: str, sc: dict, noise: float, rng: random.Random, stretch: float = 1.0) -> tuple[array.array, int]:
    """The whole request with its pauses and the room noise; returns (sound, sample where the voice ends)."""
    from mingo.audio.voice import RATE

    out = array.array("h", [0] * int(RATE * 0.6))  # you press the button, then start talking
    end = 0
    for n, (_, pause) in enumerate(sc["parts"]):
        out += trim(read(os.path.join(folder, f"{sc['id']}_{n}.wav")))
        end = len(out)
        out += array.array("h", [0] * int(RATE * pause * stretch))
    out += array.array("h", [0] * int(RATE * 4))  # silence after the end: the microphone must close by itself
    noisy = array.array("h", (max(-32768, min(32767, s + int(rng.gauss(0, noise)))) for s in out))
    return noisy, end


PRESS_AFTER = 0.8  # seconds: you finish talking, then press the microphone again


def listen(pcm: array.array, voice_end: int) -> tuple[bytes, int]:
    """Mingo's island microphone on this sound, as Recorder.record(**ISLAND_LISTEN): it listens until you press
    the button again, PRESS_AFTER seconds after your last word. (the phrase it keeps, sample where it stopped)."""
    from mingo.core.assistant import ISLAND_LISTEN
    from mingo.audio.voice import BLOCK, RATE, PhraseDetector

    d = PhraseDetector(ISLAND_LISTEN["silence_after_speech"], ISLAND_LISTEN["max_seconds"])
    raw = pcm.tobytes()
    press = (voice_end + int(PRESS_AFTER * RATE)) * 2
    for i in range(0, min(len(raw), press) - BLOCK * 2 + 1, BLOCK * 2):
        if d.feed(raw[i:i + BLOCK * 2]):
            return d.wav(), (i // 2) + BLOCK
    return (d.wav() if d.spoke else b""), min(len(pcm), press // 2)


def transcribe(cli: str, model: str, wav: bytes) -> str:
    """As Whisper.transcribe(fast=True): beam 2, Mingo's prompt, audio context sized on the clip."""
    from mingo.audio import voice

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        f.write(wav)
    try:
        cmd = [cli, "-m", model, "-f", f.name, "-l", "it", "-nt", "-np", "-bs", "2", "--prompt", voice.PROMPT,
               "-ac", str(voice.audio_ctx(wav)), "-t", str(min(8, os.cpu_count() or 4))]
        run = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=300)
    finally:
        os.unlink(f.name)
    return voice.clean_transcript(run.stdout)


def plain(s: str) -> str:
    import unicodedata

    return unicodedata.normalize("NFKD", s.lower()).encode("ascii", "ignore").decode()


# ---- what Mingo does with it ----------------------------------------------------------------------------------

def check(sc: dict, text: str, home: str) -> list[str]:
    """What is wrong with Mingo's answer to `text` (empty: all good)."""
    from mingo.understanding import router
    from mingo.core.assistant import Assistant
    from mingo.core.config import user_folders
    from mingo.pacchetti import quotidiano

    problems = []
    if "intent" in sc:
        intent = router.route(text)
        if not intent or intent.name != sc["intent"]:
            return [f"capito come {intent.name if intent else 'niente'} invece di {sc['intent']}"]
        for key, want in sc.get("args", {}).items():
            if plain(want) not in plain(str(intent.args.get(key, ""))):
                problems.append(f"{key}={intent.args.get(key)!r}, atteso {want!r}")
        return problems
    a = Assistant()
    quotidiano.state(a)["weather"].forecast = lambda city: {"current": {"temperature_2m": 14.4}, "place": city}  # no network in the test
    a.voice_mode = True
    answer = a.handle(text)
    folder, name = sc["file"]
    path = next((p for p in user_folders()[folder].glob("*") if p.name.lower() == name.lower()), None)
    if path is None:  # Windows does not mind the case: «Spesa.txt» is spesa.txt
        made = [str(p.relative_to(home)) for p in sorted(user_folders()[folder].glob("*")) if p.is_file()]
        return [f"nessun {folder}/{name} (file: {made or 'nessuno'}; risposta: {answer.get('text', '')[:120]!r})"]
    body = path.read_text(encoding="utf-8")
    year = str(datetime.date.today().year)
    for want in sc["has"]:
        want = want.replace("{today_year}", year)
        if want.lower() not in body.lower():
            problems.append(f"manca «{want}»")
    for bad in sc["not"]:
        if bad.lower() in body.lower():
            problems.append(f"c'è «{bad}» (detto a Mingo, non da scrivere)")
    if problems:
        problems.append(f"file: {body.strip()!r}")
    return problems


def run(cli: str, model: str, wav_dir: str, noise: float) -> int:
    rng = random.Random(7)
    failed = total = 0
    for voice_name in sorted(os.listdir(wav_dir)):
        folder = os.path.join(wav_dir, voice_name)
        for stretch in (1.0, 2.5):  # as written, and someone who stops to think for seconds
            print(f"\n== voce {voice_name}, pause x{stretch}, rumore {noise:.0f}")
            for sc in SCENARIOS:
                total += 1
                with tempfile.TemporaryDirectory() as tmp:
                    home = os.path.join(tmp, "home")
                    for sub in ("Desktop", "Documents", "Downloads", "Pictures", "Music", "Videos"):
                        os.makedirs(os.path.join(home, sub))
                    os.environ["MINGO_HOME_OVERRIDE"] = home
                    os.environ["MINGO_DATA_DIR"] = os.path.join(tmp, "data")
                    pcm, voice_end = said_aloud(folder, sc, noise, rng, stretch)
                    wav, stopped = listen(pcm, voice_end)
                    cut = stopped < voice_end
                    started = time.time()
                    text = transcribe(cli, model, wav) if wav else ""
                    took = time.time() - started
                    problems = (["TAGLIATA: il microfono si è chiuso a "
                                 f"{stopped / 16000:.1f}s, la voce finiva a {voice_end / 16000:.1f}s"] if cut else [])
                    problems += check(sc, text, home) if text else ["non ha sentito niente"]
                waited = (stopped - voice_end) / 16000
                mark = "ok " if not problems else "NO "
                failed += bool(problems)
                print(f"{mark} {sc['id']:<18} chiuso {waited:+.1f}s dopo la fine, whisper {took:.1f}s  «{text}»")
                for p in problems:
                    print(f"      - {p}")
    print(f"\n{total - failed}/{total} richieste riuscite")
    return failed


def main() -> None:
    if sys.argv[1] == "synth":
        return synth(sys.argv[2], sys.argv[3:])
    if sys.argv[1] == "run":
        cli, model, wav_dir = sys.argv[2:5]
        noise = float(sys.argv[5]) if len(sys.argv) > 5 else 80
        failed = run(cli, model, wav_dir, noise)
        sys.exit(1 if failed else 0)
    sys.exit(__doc__)


if __name__ == "__main__":
    main()
