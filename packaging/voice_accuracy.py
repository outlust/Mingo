"""How well each whisper model understands Italian, on sentences like the ones people say to Mingo.

Usage: python voice_accuracy.py synth <outdir> <piper-voice.onnx> [...]   (makes s1.wav, s2.wav, ... with Piper)
       python voice_accuracy.py <whisper-cli> <dir with s1.wav, ...> <ggml-model.bin> [...]
Prints transcripts, word error rate and time for each model.
"""
import os
import re
import subprocess
import sys
import time
import wave

# (what is said, what Mingo should understand: None = only the transcription is measured)
SENTENCES = [
    ("Mingo, trovami la bolletta della luce di marzo.", "find_file"),
    ("Metti in ordine la cartella download e il desktop.", "organize"),
    ("Prendi un appunto: domani alle dieci devo chiamare il commercialista per la dichiarazione dei redditi.", None),
    ("Il computer è lentissimo, quali programmi posso chiudere?", "performance"),
    ("Ricordati che le fatture del condominio sono nella cartella documenti.", "remember_place"),
    ("Cerca su internet gli orari della farmacia di turno a Bologna.", "web_search"),
    ("Appunto per la riunione di lunedì: portare il preventivo aggiornato, controllare le ferie di agosto e prenotare la sala grande.", None),
    ("Che tempo farà domani a Milano?", "weather"),
    ("Che ore sono?", "time"),
    ("Ricordami tra mezz'ora di togliere la torta dal forno.", "reminder"),
    ("Quanti giorni mancano a Natale?", "countdown"),
    ("Quanto fa il venti per cento di trecentocinquanta?", "calc"),
    ("In che giorno della settimana cade il quindici agosto?", "date"),
    # the IT helper and the PC actions: English words said in Italian
    ("Mingo, il Wi-Fi è spento e non riesco a connettermi.", "fix_pc"),
    ("Le cuffie Bluetooth sono collegate ma non sento niente.", "fix_pc"),
    ("Il mouse non si muove più.", "fix_pc"),
    ("La chiavetta USB non si vede.", "fix_pc"),
    ("Su Teams non mi sentono, il microfono non va.", "fix_pc"),
    ("Lo schermo si è girato al contrario.", "fix_pc"),
    ("Chrome si è bloccato e non risponde.", "fix_pc"),
    ("Fammi uno screenshot.", "pc_do"),
    ("Apri Spotify.", "pc_do"),
    ("Alza il volume al massimo.", "pc_do"),
]
# a candidate context with the IT helper's words, measured against Mingo's own before it replaces it
PROMPT_TECH = ("Ciao Mingo, il Wi-Fi e il Bluetooth non vanno e le cuffie non si sentono. Trova la bolletta della luce in "
               "PDF. Metti in ordine Download, Desktop e Documenti sul computer.")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from mingo.understanding.router import route  # noqa: E402
from mingo.audio.voice import AUDIO_CTX_MIN, PROMPT, clean_transcript  # noqa: E402  the exact settings Mingo uses


def words(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def wer(ref: str, hyp: str) -> float:
    r, h = words(ref), words(hyp)
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            cur = min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1]))
            prev, d[j] = d[j], cur
    return d[len(h)] / max(1, len(r))


def seconds(path: str) -> float:
    with wave.open(path) as w:
        return w.getnframes() / w.getframerate()


def synth(out_dir: str, voices: list[str]) -> None:
    os.makedirs(out_dir, exist_ok=True)
    for i, (text, _) in enumerate(SENTENCES):
        raw = os.path.join(out_dir, f"raw{i + 1}.wav")
        subprocess.run([sys.executable, "-m", "piper", "-m", voices[i % len(voices)], "-f", raw],
                       input=text, text=True, check=True)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", raw, "-ar", "16000", "-ac", "1",
                        os.path.join(out_dir, f"s{i + 1}.wav")], check=True)
        print(f"s{i + 1}.wav {seconds(os.path.join(out_dir, f's{i + 1}.wav')):.1f}s  {text}")


def main() -> None:
    if sys.argv[1] == "synth":
        return synth(sys.argv[2], sys.argv[3:])
    cli, wav_dir, *models = sys.argv[1:]
    wavs = [os.path.join(wav_dir, f"s{i + 1}.wav") for i in range(len(SENTENCES))]
    threads = str(min(8, os.cpu_count() or 4))
    for model in models:
        print(f"\n== {os.path.basename(model)}")
        for label in ("beam5+prompt+ac", "beam5+prompt_tech+ac"):
            total_err, total_time, understood, asked, lines = 0.0, 0.0, 0, 0, []
            for (ref, intent), wav in zip(SENTENCES, wavs):
                cmd = [cli, "-m", model, "-f", wav, "-l", "it", "-t", threads, "-bs", "5", "-nt", "-np"]
                if "prompt" in label:
                    cmd += ["--prompt", PROMPT_TECH if "tech" in label else PROMPT]
                if "+ac" in label:  # the audio context Mingo uses: sized on the clip, never below the minimum
                    cmd += ["-ac", str(min(1500, max(AUDIO_CTX_MIN, int(50 * seconds(wav)) + 128)))]
                start = time.time()
                out = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8").stdout
                total_time += time.time() - start
                hyp = clean_transcript(out)
                if hyp.rstrip(".").lower() == PROMPT_TECH.rstrip(".").lower():
                    hyp = ""
                err = wer(ref, hyp)
                total_err += err
                verdict = ""
                if intent:
                    asked += 1
                    got = route(hyp)
                    ok = got is not None and got.name == intent
                    understood += ok
                    verdict = f"  [{'capito' if ok else 'NON capito'}: {got.name if got else '-'}]"
                lines.append(f"     {err:4.0%}  {hyp}{verdict}")
            print(f"  {label:<16} WER {total_err / len(SENTENCES):5.1%}   {total_time / len(SENTENCES):5.1f}s per sentence"
                  f"   Mingo capisce {understood}/{asked}")
            print("\n".join(lines))


if __name__ == "__main__":
    main()
