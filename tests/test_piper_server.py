"""Verify the persistent Piper helper: startup, repeated utterances, shutdown."""
import os
import sys
import time

sys.path.insert(0, r"C:\Users\Dell\MEUTON")

from core.tts import PiperTTS, is_valid_wav
from tempfile import mkdtemp

tmp = mkdtemp(prefix="meuton_server_test_")
wavs = [
    os.path.join(tmp, "a.wav"),
    os.path.join(tmp, "b.wav"),
    os.path.join(tmp, "c.wav"),
]

texts = ["नमस्ते, आप कैसे हैं?", "मैं ठीक हूँ, धन्यवाद।", "अस्सलामु अलैकुम, मुज्तबा भाई।"]

p = PiperTTS()
print("available:", p.is_available)

# First call starts the server (slow: model load)
t0 = time.time()
ok, reason = p.synthesize(texts[0], wavs[0])
t1 = time.time()
print(f"call 1 (server startup): {t1-t0:.2f}s ok={ok} {reason}")
print(f"  wav exists: {os.path.exists(wavs[0])} size={os.path.getsize(wavs[0]) if os.path.exists(wavs[0]) else 0}")

# Subsequent calls should be fast
for i, (txt, wav) in enumerate(zip(texts[1:], wavs[1:]), start=2):
    t0 = time.time()
    ok, reason = p.synthesize(txt, wav)
    t1 = time.time()
    print(f"call {i} (warm): {t1-t0:.2f}s ok={ok} {reason}")
    print(f"  wav exists: {os.path.exists(wav)} size={os.path.getsize(wav) if os.path.exists(wav) else 0}")

# Validate all WAVs
import wave
for wav in wavs:
    if os.path.exists(wav):
        with wave.open(wav, "rb") as w:
            print(f"  {os.path.basename(wav)}: {w.getnframes()} frames @ {w.getframerate()}Hz")

# Shutdown: process must not linger
p.shutdown()
time.sleep(0.5)
print("process still alive after shutdown:", p._proc is not None and p._proc.poll() is None)

for wav in wavs:
    if os.path.exists(wav):
        os.remove(wav)
os.rmdir(tmp)

print("DONE")