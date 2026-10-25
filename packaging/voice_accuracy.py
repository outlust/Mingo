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

SENTENCES = [
    "Mingo, trovami la bolletta della luce di marzo.",
    "Metti in ordine la cartella download e il desktop.",
    "Prendi un appunto: domani alle dieci devo chiamare il commercialista per la dichiarazione dei redditi.",
    "Il computer è lentissimo, quali programmi posso chiudere?",
    "Ricordati che le fatture del condominio sono nella cartella documenti.",
    "Cerca su internet gli orari della farmacia di turno a Bologna.",
    "Appunto per la riunione di lunedì: portare il preventivo aggiornato, controllare le ferie di agosto e prenotare la sala grande.",
]
PROMPT = "Ciao Mingo. Trovami la bolletta della luce in PDF, metti in ordine Download, Desktop e Documenti, prendi un appunto."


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
    for i, text in enumerate(SENTENCES):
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
        for label in ("beam5", "beam5+prompt", "beam5+prompt+ac", "beam5+prompt+ac750"):
            total_err, total_time, lines = 0.0, 0.0, []
            for ref, wav in zip(SENTENCES, wavs):
                cmd = [cli, "-m", model, "-f", wav, "-l", "it", "-t", threads, "-bs", "5", "-nt", "-np"]
                if "prompt" in label:
                    cmd += ["--prompt", PROMPT]
                if "+ac" in label:  # a shorter audio context: faster, but how much worse?
                    ctx = int(50 * seconds(wav)) + 128
                    cmd += ["-ac", str(min(1500, max(750, ctx) if label.endswith("750") else ctx))]
                start = time.time()
                out = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8").stdout
                total_time += time.time() - start
                hyp = " ".join(out.split())
                err = wer(ref, hyp)
                total_err += err
                lines.append(f"     {err:4.0%}  {hyp}")
            print(f"  {label:<16} WER {total_err / len(SENTENCES):5.1%}   {total_time / len(SENTENCES):5.1f}s per sentence")
            print("\n".join(lines))


if __name__ == "__main__":
    main()
