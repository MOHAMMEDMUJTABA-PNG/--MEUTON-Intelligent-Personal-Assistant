"""
Unit and integration tests for MEUTON voice integration in main.py.
Verifies:
1. _check_voice_availability with mock microphone and Whisper states.
2. _get_voice_input with mock VoiceResult (success, empty with error, empty without error, interrupts, exceptions).
3. Fallback to text mode when voice is unavailable or fails.
"""

import sys
import os
import io
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from main import MeutonApp
from core.voice import VoiceResult, WAKE_PHRASE, WakeResult, VoiceEngine


def test_wake_phrase_constant():
    """Verify WAKE_PHRASE is exposed by core.voice and is non-empty."""
    assert WAKE_PHRASE == "wake up, meuton"


def test_check_voice_availability_no_microphone(capsys):
    """When microphone check fails, return False and print error."""
    app = MeutonApp()
    app.voice.check_microphone = MagicMock(return_value=False)
    app.voice.load_model = MagicMock(return_value=True)

    result = app._check_voice_availability()
    assert result is False
    captured = capsys.readouterr().out
    assert "No microphone detected or microphone unavailable" in captured


def test_check_voice_availability_model_failure(capsys):
    """When Whisper model fails to load, return False and print error."""
    app = MeutonApp()
    app.voice.check_microphone = MagicMock(return_value=True)
    app.voice.load_model = MagicMock(return_value=False)

    result = app._check_voice_availability()
    assert result is False
    captured = capsys.readouterr().out
    assert "Failed to load the Whisper model" in captured


def test_check_voice_availability_exception(capsys):
    """When an exception occurs during voice check, return False."""
    app = MeutonApp()
    app.voice.check_microphone = MagicMock(side_effect=RuntimeError("Device busy"))

    result = app._check_voice_availability()
    assert result is False
    captured = capsys.readouterr().out
    assert "Voice initialization failed: Device busy" in captured


def test_check_voice_availability_success():
    """When microphone and model are available, return True."""
    app = MeutonApp()
    app.voice.check_microphone = MagicMock(return_value=True)
    app.voice.load_model = MagicMock(return_value=True)

    result = app._check_voice_availability()
    assert result is True


def test_get_voice_input_success(capsys):
    """When speech is recognized, return (text, language) and log correctly."""
    app = MeutonApp()
    app.voice_mode = True
    app.voice.listen_result = MagicMock(
        return_value=VoiceResult(
            text="Open Google",
            language="en",
            language_probability=0.98,
            duration=2.1,
            error=None,
        )
    )

    with patch("builtins.input", return_value=""):
        text, lang = app._get_voice_input()

    assert text == "Open Google"
    assert lang == "en"
    captured = capsys.readouterr().out
    assert "[YOU | en]: Open Google" in captured


def test_get_voice_input_empty_with_error(capsys):
    """When speech recognition returns empty text with an error, print error and return empty tuple."""
    app = MeutonApp()
    app.voice_mode = True
    app.voice.listen_result = MagicMock(
        return_value=VoiceResult(
            text="",
            language=None,
            error="Microphone input overflow detected",
        )
    )

    with patch("builtins.input", return_value=""):
        text, lang = app._get_voice_input()

    assert text == ""
    assert lang == "unknown"
    captured = capsys.readouterr().out
    assert "[VOICE] Microphone input overflow detected" in captured


def test_get_voice_input_empty_no_speech(capsys):
    """When no speech is recognized, print notice and return empty tuple."""
    app = MeutonApp()
    app.voice_mode = True
    app.voice.listen_result = MagicMock(
        return_value=VoiceResult(
            text="",
            language=None,
            error=None,
        )
    )

    with patch("builtins.input", return_value=""):
        text, lang = app._get_voice_input()

    assert text == ""
    assert lang == "unknown"
    captured = capsys.readouterr().out
    assert "[VOICE] No speech recognized. Please try again." in captured


def test_get_voice_input_keyboard_interrupt():
    """KeyboardInterrupt should gracefully turn off voice_mode and return empty tuple."""
    app = MeutonApp()
    app.voice_mode = True

    with patch("builtins.input", side_effect=KeyboardInterrupt):
        text, lang = app._get_voice_input()

    assert text == ""
    assert lang == "unknown"
    assert app.voice_mode is False


def test_get_voice_input_exception(capsys):
    """Unexpected exception should disable voice_mode and log error."""
    app = MeutonApp()
    app.voice_mode = True
    app.voice.listen_result = MagicMock(side_effect=RuntimeError("Audio stream crashed"))

    with patch("builtins.input", return_value=""):
        text, lang = app._get_voice_input()

    assert text == ""
    assert lang == "unknown"
    assert app.voice_mode is False
    captured = capsys.readouterr().out
    assert "[ERROR] Voice input failed: Audio stream crashed" in captured


def test_text_mode_fallback_when_voice_fails():
    """Verify text mode remains usable if voice initialization fails."""
    app = MeutonApp()
    app.voice_mode = True

    # Simulate voice failure at start of run()
    app._check_voice_availability = MagicMock(return_value=False)

    if not app._check_voice_availability():
        app.voice_mode = False

    assert app.voice_mode is False

    # Simulate text-mode input loop step
    simulated_user_input = "remember that my name is Mujtaba"
    assert not app.voice_mode
    handled = app._handle_memory_command(simulated_user_input)
    assert handled is True
    memories = app.memory.search_memories("Mujtaba")
    assert len(memories) > 0


def test_toggle_voice_mode_when_unavailable(capsys):
    """Toggling voice when microphone/model is unavailable keeps it in text mode."""
    app = MeutonApp()
    app.voice_mode = False
    app._check_voice_availability = MagicMock(return_value=False)

    app._toggle_voice_mode()
    assert app.voice_mode is False
    captured = capsys.readouterr().out
    assert "Voice mode unavailable" in captured


# ─── Phase 5 wake-word detection tests ──────────────────────────────────

def test_wake_phrase_plus_command():
    """Wake phrase + command in one utterance returns command."""
    engine = VoiceEngine()
    engine.listen_result = MagicMock(
        return_value=VoiceResult(
            text="Wake up, Meuton what time is it",
            language="en",
        )
    )
    result = engine.listen_with_wake()
    assert result.woken is True
    assert result.command == "what time is it"


def test_wake_phrase_only():
    """Wake phrase alone (no command) is detected with woken=True, command=None."""
    engine = VoiceEngine()
    engine.listen_result = MagicMock(
        return_value=VoiceResult(
            text="Wake up, Meuton",
            language="en",
        )
    )
    result = engine.listen_with_wake()
    assert result.woken is True
    assert result.command is None


def test_unrelated_speech_not_waking():
    """Unrelated speech does not activate MEUTON."""
    engine = VoiceEngine()
    engine.listen_result = MagicMock(
        return_value=VoiceResult(
            text="what time is it",
            language="en",
        )
    )
    result = engine.listen_with_wake()
    assert result.woken is False
    assert result.command is None


def test_empty_transcription_error():
    """Empty transcription with error reports error."""
    engine = VoiceEngine()
    engine.listen_result = MagicMock(
        return_value=VoiceResult(
            text="",
            language=None,
            error="No speech detected",
        )
    )
    result = engine.listen_with_wake()
    assert result.woken is False
    assert result.command is None
    assert result.error == "No speech detected"


def test_wake_phrase_without_comma():
    """Wake phrase without comma variant is handled."""
    engine = VoiceEngine()
    engine.listen_result = MagicMock(
        return_value=VoiceResult(
            text="wake up meuton tell me a joke",
            language="en",
        )
    )
    result = engine.listen_with_wake()
    assert result.woken is True
    assert result.command == "tell me a joke"


def test_wake_only_without_comma():
    """Wake phrase without comma, no command."""
    engine = VoiceEngine()
    engine.listen_result = MagicMock(
        return_value=VoiceResult(
            text="wake up meuton",
            language="en",
        )
    )
    result = engine.listen_with_wake()
    assert result.woken is True
    assert result.command is None
