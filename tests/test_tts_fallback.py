"""Verify Windows fallback when Piper synthesis fails."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.tts import TTSEngine

print("=== Fallback test: Piper synthesize fails -> Windows speaks ===")

e = TTSEngine(backend="auto")
print(f"config: {e.describe_backends()}")

calls = {"windows": 0, "piper": 0}


def broken_piper_synth(text, wav_path, timeout=90):
    calls["piper"] += 1
    return False, "simulated piper failure for test"


def counting_windows_speak(text, timeout=60):
    calls["windows"] += 1
    return True


e._piper.synthesize = broken_piper_synth
e._windows.speak = counting_windows_speak

result = e.speak("नमस्ते, आप कैसे हैं?")
print(f"speak() with broken piper returned: {result}")
print(f"piper attempts: {calls['piper']}, windows calls: {calls['windows']}")

ok = result is True and calls["piper"] == 1 and calls["windows"] == 1
print("RESULT:", "PASS" if ok else "FAIL")

# Case 2: whole piper backend unavailable -> Windows directly
print("\n=== Piper backend unavailable -> Windows used directly ===")
e2 = TTSEngine(backend="auto")
calls2 = {"windows": 0}
e2._piper._available = False


def counting_windows_speak2(text, timeout=60):
    calls2["windows"] += 1
    return True


e2._windows.speak = counting_windows_speak2
r2 = e2.speak("Hello, how are you?")
print(f"english speak returned: {r2}")
ok2 = r2 is True and calls2["windows"] == 1
print("RESULT:", "PASS" if ok2 else "FAIL")

# Case 3: muted engine never calls any backend
print("\n=== Muted engine makes no backend calls ===")
e3 = TTSEngine(backend="auto")
calls3 = {"windows": 0, "piper": 0}
e3.mute()
e3._windows.speak = lambda text, timeout=60: calls3.__setitem__("windows", calls3["windows"] + 1) or True
e3._piper.synthesize = lambda text, wav_path, timeout=90: calls3.__setitem__("piper", calls3["piper"] + 1) or (True, "ok")
r3 = e3.speak("नमस्ते")
ok3 = r3 is False and calls3["windows"] == 0 and calls3["piper"] == 0
print(f"muted speak returned: {r3}, windows={calls3['windows']}, piper={calls3['piper']}")
print("RESULT:", "PASS" if ok3 else "FAIL")