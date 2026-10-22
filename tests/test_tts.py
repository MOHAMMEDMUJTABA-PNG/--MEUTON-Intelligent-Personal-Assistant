"""
MEUTON TTS Engine Tests
Run with: python tests/test_tts.py
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from core.tts import TTSEngine, get_tts, reset_tts


def test_tts_availability():
    """Test if TTS engine is available."""
    engine = TTSEngine()
    print(f"  TTS available: {engine.is_available}")
    assert isinstance(engine.is_available, bool)
    print("  ✅ TTS availability check")


def test_tts_mute_unmute():
    """Test mute/unmute functionality."""
    engine = TTSEngine()

    engine.mute()
    assert engine.is_muted is True
    print("  ✅ TTS mute")

    engine.unmute()
    assert engine.is_muted is False
    print("  ✅ TTS unmute")


def test_tts_speak_empty():
    """Test speaking empty or whitespace strings."""
    engine = TTSEngine()

    if not engine.is_available:
        print("  ⏭️ TTS not available - skipping")
        return

    assert engine.speak("") is False
    assert engine.speak("   ") is False
    assert engine.speak(None) is False
    print("  ✅ Empty/whitespace speak returns False")


def test_tts_speak_muted():
    """Test that muted engine doesn't speak."""
    engine = TTSEngine()

    if not engine.is_available:
        print("  ⏭️ TTS not available - skipping")
        return

    engine.mute()
    assert engine.speak("test") is False
    print("  ✅ Muted TTS doesn't speak")


def test_tts_speak_available():
    """Test speaking when available."""
    engine = TTSEngine()

    if not engine.is_available:
        print("  ⏭️ TTS not available - skipping")
        return

    engine.unmute()
    result = engine.speak("Test message")
    assert isinstance(result, bool)
    print("  ✅ Speak returns boolean")


def test_tts_list_voices():
    """Test listing available voices."""
    engine = TTSEngine()

    if not engine.is_available:
        print("  ⏭️ TTS not available - skipping")
        return

    voices = engine.list_voices()
    assert isinstance(voices, list)
    print(f"  Found {len(voices)} voices")
    print("  ✅ List voices")


def test_tts_set_rate():
    """Test setting speech rate."""
    engine = TTSEngine()

    if not engine.is_available:
        print("  ⏭️ TTS not available - skipping")
        return

    engine.set_rate(150)
    print("  ✅ Set rate")


def test_tts_set_volume():
    """Test setting volume."""
    engine = TTSEngine()

    if not engine.is_available:
        print("  ⏭️ TTS not available - skipping")
        return

    engine.set_volume(0.8)
    print("  ✅ Set volume")


def test_get_tts_singleton():
    """Test singleton TTS getter."""
    reset_tts()
    tts1 = get_tts()
    tts2 = get_tts()
    assert tts1 is tts2
    print("  ✅ TTS singleton")


def test_tts_stop():
    """Test stopping speech."""
    engine = TTSEngine()

    if not engine.is_available:
        print("  ⏭️ TTS not available - skipping")
        return

    engine.stop()
    print("  ✅ Stop speech")


def run_all_tests():
    print("=" * 60)
    print("MEUTON TTS Engine Tests")
    print("=" * 60)

    test_tts_availability()
    test_tts_mute_unmute()
    test_tts_speak_empty()
    test_tts_speak_muted()
    test_tts_speak_available()
    test_tts_list_voices()
    test_tts_set_rate()
    test_tts_set_volume()
    test_get_tts_singleton()
    test_tts_stop()

    print("\n" + "=" * 60)
    print("TTS TESTS COMPLETE!")
    print("=" * 60)


if __name__ == "__main__":
    run_all_tests()
