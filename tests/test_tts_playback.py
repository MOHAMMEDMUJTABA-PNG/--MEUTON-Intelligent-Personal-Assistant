"""Real playback verification for the three required TTS cases.

Each utterance is spoken and then the test waits for playback to complete
before moving to the next case. This ensures:
  - Timings reflect full synthesis + playback, not just synthesis start
  - No concurrent speech overlap
  - WAV files are cleaned up between cases
"""
import os
import sys
import glob
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.tts import TTSEngine, GREETING_TEXT
from tempfile import gettempdir

cases = [
    ("Hindi (Piper)", "नमस्ते, आप कैसे हैं?"),
    ("Hindi greeting (Piper)", GREETING_TEXT),
    ("English (Windows fallback backend)", "Hello, how are you?"),
]

e = TTSEngine(backend="auto")
e.unmute()
e.set_volume(0.9)
print(f"backend config: {e.describe_backends()}\n")

before = set(glob.glob(os.path.join(gettempdir(), "meuton_tts_*")))
for label, text in cases:
    print(f"--- {label} ---")
    print(f"text: {text}")
    started = time.time()
    ok = e.speak(text)
    # Wait for async WAV playback (Piper) to complete.
    # Windows TTS speak() is blocking, so wait_for_playback returns immediately.
    e.wait_for_playback(timeout=30)
    elapsed = time.time() - started
    print(f"result: {'SPOKEN' if ok else 'FAILED'} ({elapsed:.2f}s)\n")

# Give monitor threads a moment to finish cleaning up
time.sleep(1)

# temp file cleanup check
leftover = set(glob.glob(os.path.join(gettempdir(), "meuton_tts_*"))) - before
leftover_wavs = [f for f in leftover if f.endswith(".wav")]
leftover_dirs = [d for d in leftover if not d.endswith(".wav")]
print("leftover temp WAV files:", len(leftover_wavs))
for f in leftover_wavs:
    print("  ", f)
print("leftover temp dirs:", len(leftover_dirs))
for d in leftover_dirs:
    print("  ", d)

# cleanup
e.cleanup()
print("cleanup done")
print("\nALL PLAYBACK CASES COMPLETED")
