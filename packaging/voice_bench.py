"""Compares whisper.cpp voice models on this machine, through whisper-server exactly as Mingo calls it.

Usage: python voice_bench.py <whisper-server.exe> <speech.wav> <ggml-model.bin> [<ggml-model.bin> ...]
Prints, for each model: load time, then seconds per request for a short (4 s) and a long clip.
"""
import io
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
import uuid
import wave


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def trim(wav: bytes, seconds: float) -> bytes:
    with wave.open(io.BytesIO(wav)) as r:
        params, frames = r.getparams(), r.readframes(int(r.getframerate() * seconds))
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setparams(params)
        w.writeframes(frames)
    return out.getvalue()


def post(port: int, wav: bytes, fields: dict) -> str:
    boundary = uuid.uuid4().hex
    parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items()]
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="a.wav"\r\n'
                 f"Content-Type: audio/wav\r\n\r\n".encode() + wav + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    req = urllib.request.Request(f"http://127.0.0.1:{port}/inference", data=b"".join(parts),
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=600) as resp:
        return " ".join(json.loads(resp.read()).get("text", "").split())


def main() -> None:
    server, wav_path, *models = sys.argv[1:]
    full = open(wav_path, "rb").read()
    with wave.open(io.BytesIO(full)) as r:
        full_seconds = r.getnframes() / r.getframerate()
    clips = [("4s", trim(full, 4.0), 4.0), (f"{full_seconds:.0f}s", full, full_seconds)]
    base = {"language": "en", "response_format": "json", "temperature": "0.0"}
    threads = str(os.cpu_count() or 4)
    print(f"CPU threads: {threads}")
    for model in models:
        port = free_port()
        start = time.time()
        proc = subprocess.Popen([server, "-m", model, "--host", "127.0.0.1", "--port", str(port), "-t", threads, "-nt"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            while True:
                try:
                    urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2)
                    break
                except OSError:
                    if proc.poll() is not None or time.time() - start > 300:
                        raise SystemExit(f"{model}: server did not start")
                    time.sleep(0.3)
            print(f"\n== {os.path.basename(model)} ({os.path.getsize(model) / 2**20:.0f} MiB) loaded in {time.time() - start:.1f}s")
            post(port, clips[0][1], base)  # warm-up
            for name, wav, seconds in clips:
                ctx = str(min(1500, int(50 * seconds) + 128))
                for label, extra in (("greedy", {}), ("beam5", {"beam_size": "5"}),
                                     ("beam5+ac", {"beam_size": "5", "audio_ctx": ctx})):
                    t = time.time()
                    text = post(port, wav, base | extra)
                    print(f"  {name:>4} {label:<9} {time.time() - t:6.2f}s  {text}")
        finally:
            proc.kill()


if __name__ == "__main__":
    main()
