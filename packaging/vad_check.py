"""Live transcription of a noisy lesson: the loudness rules against Silero VAD (mingo/voice.py Speech).

A 2-minute "lesson" is made of the Piper sentences of voice_accuracy.py with pauses, a fan noise all along, one
sentence said quietly (a teacher far from the microphone) and a loud hum with nobody talking. Each way of cutting
(live.Chunker) gives pieces; whisper transcribes them as Mingo does; prints how many words are lost or invented.

Usage: python packaging/vad_check.py <whisper-cli> <ggml-model.bin> <dir with s1.wav, ...>
"""
import array
import math
import os
import random
import subprocess
import sys
import tempfile
import wave

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from mingo import voice  # noqa: E402
from mingo.live import Chunker  # noqa: E402
from mingo.voice import BLOCK, RATE, clean_transcript  # noqa: E402
from voice_accuracy import SENTENCES, words, wer  # noqa: E402


def read(path: str) -> array.array:
    with wave.open(path) as w:
        return array.array("h", w.readframes(w.getnframes()))


def lesson(wav_dir: str) -> tuple[array.array, str]:
    rng = random.Random(3)
    out, said = array.array("h"), []
    hum_at = len(SENTENCES) // 2
    for i, (text, _) in enumerate(SENTENCES):
        speech = read(os.path.join(wav_dir, f"s{i + 1}.wav"))
        if i == 3:  # far from the microphone
            speech = array.array("h", (s // 8 for s in speech))
        out += array.array("h", [0] * int(RATE * rng.uniform(0.8, 2.5)))
        out += speech
        said.append(text)
        if i == hum_at:  # a projector fan close to the microphone, nobody talking
            out += array.array("h", (int(2500 * math.sin(2 * math.pi * 120 * t / RATE)) for t in range(RATE * 4)))
    out += array.array("h", [0] * RATE)
    noisy = array.array("h", (max(-32768, min(32767, s + int(rng.gauss(0, 120)))) for s in out))  # the room
    return noisy, " ".join(said)


def transcribe(cli: str, model: str, wav: bytes) -> str:
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        f.write(wav)
    try:
        run = subprocess.run([cli, "-m", model, "-f", f.name, "-l", "it", "-nt", "-np", "--prompt", voice.PROMPT],
                             capture_output=True, text=True, timeout=300)
        return clean_transcript(run.stdout.strip())
    finally:
        os.unlink(f.name)


def main() -> None:
    cli, model, wav_dir = sys.argv[1:4]
    audio, said = lesson(wav_dir)
    pcm = audio.tobytes()
    print(f"lesson: {len(audio) / RATE:.0f} s, {len(words(said))} words said")
    for label, silero in (("volume (prima)", False), ("Silero VAD (ora)", True)):
        speech = voice.Speech()
        if not silero:
            speech.vad = None
        elif not speech.available:
            print(f"== {label}: not available")
            continue
        chunker = Chunker(speech)
        pieces = []
        for i in range(0, len(pcm) - BLOCK * 2 + 1, BLOCK * 2):
            pieces += chunker.feed(pcm[i:i + BLOCK * 2])
        pieces += chunker.flush()
        text = " ".join(t for t in (transcribe(cli, model, wav) for _, wav in pieces) if t)
        heard = words(text)
        print(f"== {label}: {len(pieces)} pieces, {len(heard)} words written, word error {wer(said, text):.1%}")
        print("   " + text[:600])


if __name__ == "__main__":
    main()
