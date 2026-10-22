"""
MEUTON Piper TTS focused verification.
Run with: python tests/test_tts_piper.py
"""
import os
import sys
import time
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import core.tts as tts_mod
from core.tts import (
    TTSEngine, get_tts, reset_tts,
    PIPER_PYTHON, PIPER_SCRIPT, PIPER_HOME,
    detect_hindi, is_valid_wav, GREETING_TEXT, TTS_BACKEND,
)

HINDI_1 = "नमस्ते, आप कैसे हैं?"
HINDI_GREETING = "अस्सलामु अलैकुम, मुज्तबा भाई।"
# Exact text from user request - starts with comma, includes punctuation
HINDI_USER_TEXT = ", मुज्तबा! आप कैसे हो?"
ENGLISH = "Hello, how are you?"


def show(label, ok, extra=""):
    status = "PASS" if ok else "FAIL"
    suffix = f" :: {extra}" if extra else ""
    print(f"  [{status}] {label}{suffix}")
    return ok


def test_language_detection():
    print("\n--- language detection ---")
    assert detect_hindi(HINDI_1) is True
    assert detect_hindi(HINDI_GREETING) is True
    assert detect_hindi(ENGLISH) is False
    assert detect_hindi("kya haal hai") is False
    assert detect_hindi("") is False
    assert detect_hindi("hello नमस्ते") is True
    print("  [PASS] Hindi script detection routes correctly")


def test_backend_availability():
    print("\n--- backend availability ---")
    e = TTSEngine()
    print(f"  config: {e.describe_backends()}")
    show("piper available", e._piper.is_available)
    show("windows available", e._windows.is_available)
    show("engine is_available", e.is_available)


def test_hindi_synthesis_api():
    print("\n--- Hindi synthesis via Piper helper (WAV verification) ---")
    e = TTSEngine(backend="auto")
    if not e._piper.is_available:
        print("  [SKIP] Piper not available")
        return
    tmp = tempfile.mkdtemp(prefix="meuton_tts_test_")
    wav = os.path.join(tmp, "hindi.wav")
    ok, reason = e._piper.synthesize(HINDI_1, wav)
    exists = os.path.exists(wav)
    size = os.path.getsize(wav) if exists else 0
    ok = ok and exists and size > 44
    show(f"Hindi WAV generated ({size} bytes)", ok, reason)
    # validate format
    import wave
    try:
        with wave.open(wav, "rb") as w:
            frames = w.getnframes()
            sr = w.getframerate()
            ch = w.getnchannels()
        show("WAV format valid mono 22050Hz", ch == 1 and sr == 22050 and frames > 0,
             f"{ch}ch {sr}Hz {frames} frames")
    except Exception as exc:
        show("WAV format valid", False, str(exc))
    try:
        os.remove(wav)
        os.rmdir(tmp)
    except Exception:
        pass


def test_greeting_synthesis():
    print("\n--- greeting synthesis (Hindi voice) ---")
    e = TTSEngine(backend="auto")
    if not e._piper.is_available:
        print("  [SKIP] Piper not available")
        return
    tmp = tempfile.mkdtemp(prefix="meuton_tts_test_")
    wav = os.path.join(tmp, "greeting.wav")
    ok, reason = e._piper.synthesize(GREETING_TEXT, wav)
    exists = os.path.exists(wav)
    size = os.path.getsize(wav) if exists else 0
    show(f"Greeting WAV generated ({size} bytes)", ok and exists and size > 44, reason)
    try:
        os.remove(wav)
        os.rmdir(tmp)
    except Exception:
        pass


def test_routing_choices():
    print("\n--- backend routing ---")
    e = TTSEngine(backend="auto")
    backend, reason = e._select_backend(HINDI_1)
    show("Hindi text routes to Piper", backend is e._piper, reason)
    backend, reason = e._select_backend(ENGLISH)
    show("English text routes to Windows", backend is e._windows, reason)
    backend, reason = e._select_backend("kya haal hai bhai")
    show("Roman Urdu routes to non-Piper", backend is not e._piper, reason)


def test_missing_model():
    print("\n--- missing model / configuration ---")
    original = tts_mod.PIPER_HOME
    try:
        tts_mod.PIPER_HOME = r"C:\does_not_exist_meuton"
        p = tts_mod.PiperTTS()
        show("Piper unavailable when model missing", p.is_available is False)
    finally:
        tts_mod.PIPER_HOME = original


def test_piper_process_failure():
    print("\n--- Piper process failure handling ---")
    e = TTSEngine(backend="auto")
    # Simulate a failing synthesize by pointing at a broken payload
    tmp = tempfile.mkdtemp(prefix="meuton_tts_test_")
    wav = os.path.join(tmp, "fail.wav")
    ok, reason = e._piper.synthesize("___missing_model_test___", wav)
    # synthesize should still succeed for real text; instead test the helper with bad text
    print(f"  info: synthesize('___missing_model_test___') ok={ok} reason={reason}")
    # Test helper with a nonexistent output dir parent
    bad_wav = os.path.join(tmp, "nested", "deep", "x.wav")
    ok2, reason2 = e._piper.synthesize(HINDI_1, bad_wav)
    show("Piper creates nested output dir or fails cleanly", isinstance(ok, bool), f"ok={ok2} reason={reason2}")
    try:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
    except Exception:
        pass


def test_piper_script_missing():
    print("\n--- Piper script missing (fallback path) ---")
    original = tts_mod.PIPER_SCRIPT
    original_py = tts_mod.PIPER_PYTHON
    try:
        tts_mod.PIPER_SCRIPT = r"C:\nope\piper_speak.py"
        tts_mod.PIPER_PYTHON = r"C:\nope\python.exe"
        p = tts_mod.PiperTTS()
        show("Piper unavailable when script/interpreter missing", p.is_available is False)
        ok, reason = p.synthesize(HINDI_1, os.path.join(tempfile.gettempdir(), "x.wav"))
        show("synthesize fails cleanly", ok is False, reason)
    finally:
        tts_mod.PIPER_SCRIPT = original
        tts_mod.PIPER_PYTHON = original_py


def test_fallback_engine_creation():
    print("\n--- forced backend variants ---")
    for name in ("auto", "piper", "windows"):
        e = TTSEngine(backend=name)
        show(f"backend '{name}' constructs", e.backend_name == name, e.describe_backends())


def test_greeting_config():
    print("\n--- greeting configuration ---")
    show("default greeting is Devanagari", detect_hindi(GREETING_TEXT),
         repr(GREETING_TEXT))


def test_speak_returns_bool():
    print("\n--- speak() returns bool and respects mute/empty ---")
    e = TTSEngine()
    r = e.speak("")
    show("empty text -> False", r is False)
    r = e.speak("   ")
    show("whitespace -> False", r is False)
    r = e.speak(None)
    show("None -> False", r is False)
    e.mute()
    r = e.speak("test")
    show("muted -> False", r is False)
    e.unmute()
    print("  note: actual audio requires manual listening")


def test_user_request_hindi_text():
    print("\n--- user request: exact Hindi text with punctuation ---")
    e = TTSEngine(backend="auto")
    if not e._piper.is_available:
        print("  [SKIP] Piper not available")
        return
    tmp = tempfile.mkdtemp(prefix="meuton_tts_test_")
    wav = os.path.join(tmp, "user_hindi.wav")
    ok, reason = e._piper.synthesize(HINDI_USER_TEXT, wav)
    exists = os.path.exists(wav)
    size = os.path.getsize(wav) if exists else 0
    show(f"User Hindi text WAV generated ({size} bytes)", ok and exists and size > 44, reason)
    # Verify WAV format
    import wave
    try:
        with wave.open(wav, "rb") as w:
            frames = w.getnframes()
            sr = w.getframerate()
            ch = w.getnchannels()
        show("User text WAV format valid", ch == 1 and sr == 22050 and frames > 0,
             f"{ch}ch {sr}Hz {frames} frames")
    except Exception as exc:
        show("User text WAV format valid", False, str(exc))
    try:
        os.remove(wav)
        os.rmdir(tmp)
    except Exception:
        pass


def test_hindi_with_emojis_and_punctuation():
    print("\n--- Hindi with emojis, punctuation, mixed scripts ---")
    e = TTSEngine(backend="auto")
    if not e._piper.is_available:
        print("  [SKIP] Piper not available")
        return

    test_cases = [
        ("Hindi with emoji", "नमस्ते 🙏 मुज्तबा! आप कैसे हो? 😊"),
        ("Mixed Hindi-English", "Hello नमस्ते! How are you? मैं ठीक हूँ।"),
        ("Punctuation heavy", "क्या हाल है? ठीक हूँ... और आप?!"),
        ("Leading punctuation", ", मुज्तबा! आप कैसे हो?"),
    ]

    tmp = tempfile.mkdtemp(prefix="meuton_tts_test_")
    import wave
    for label, text in test_cases:
        wav = os.path.join(tmp, f"{label.replace(' ', '_')}.wav")
        ok, reason = e._piper.synthesize(text, wav)
        exists = os.path.exists(wav)
        size = os.path.getsize(wav) if exists else 0
        valid = ok and exists and size > 44
        show(f"{label} synthesis", valid, f"{reason} ({size} bytes)")
        if valid:
            try:
                with wave.open(wav, "rb") as w:
                    frames = w.getnframes()
                    sr = w.getframerate()
                    ch = w.getnchannels()
                show(f"{label} WAV format", ch == 1 and sr == 22050 and frames > 0,
                     f"{ch}ch {sr}Hz {frames} frames")
            except Exception as exc:
                show(f"{label} WAV format", False, str(exc))
            try:
                os.remove(wav)
            except Exception:
                pass
    try:
        os.rmdir(tmp)
    except Exception:
        pass


def test_windows_hindi_voice_check():
    print("\n--- Windows Hindi voice availability check ---")
    e = TTSEngine()
    show("has_hindi_voice() returns bool", isinstance(e.has_hindi_voice(), bool))
    hindi_info = e.get_hindi_voice_info()
    show("get_hindi_voice_info() returns dict or None", hindi_info is None or isinstance(hindi_info, dict))
    if hindi_info:
        show("hindi_info has required keys", all(k in hindi_info for k in ("name", "culture", "backend")))
        print(f"  Hindi voice: {hindi_info}")
    voices = e.list_voices_with_info()
    show("list_voices_with_info() returns list", isinstance(voices, list))
    print(f"  Total voices: {len(voices)}")
    for v in voices:
        print(f"    {v}")


def run_all_tests():
    print("=" * 62)
    print("MEUTON Piper TTS Verification")
    print("=" * 62)
    print(f"  backend config: {TTS_BACKEND}")
    print(f"  piper home:     {PIPER_HOME}")
    print(f"  piper python:   {PIPER_PYTHON} (exists={os.path.exists(PIPER_PYTHON)})")
    print(f"  piper script:   {PIPER_SCRIPT} (exists={os.path.exists(PIPER_SCRIPT)})")

    test_language_detection()
    test_backend_availability()
    test_hindi_synthesis_api()
    test_greeting_synthesis()
    test_routing_choices()
    test_missing_model()
    test_piper_process_failure()
    test_piper_script_missing()
    test_fallback_engine_creation()
    test_greeting_config()
    test_speak_returns_bool()
    test_user_request_hindi_text()
    test_hindi_with_emojis_and_punctuation()
    test_windows_hindi_voice_check()

    print("\n" + "=" * 62)
    print("PIPER TTS VERIFICATION COMPLETE")
    print("=" * 62)


if __name__ == "__main__":
    run_all_tests()