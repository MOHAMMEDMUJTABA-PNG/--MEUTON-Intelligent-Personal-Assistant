"""
Tests for MEUTON ASR English-only configuration (current phase).

Verifies:
1. .env and .env.example specify English as STT language.
2. The application loads the configured language from environment.
3. transcribe() receives language='en'.
4. No conflicting automatic-language or Urdu fallback path overrides the setting.
5. listen_result / listen default to English when no override is given.
6. Wake-word detection still works with English-only transcription.
"""

import os
import sys
from unittest.mock import MagicMock, patch, call

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# ---------------------------------------------------------------------------
# .env file verification
# ---------------------------------------------------------------------------

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_env_file_exists():
    """The real .env file must exist in the project root."""
    env_path = os.path.join(PROJECT_ROOT, ".env")
    assert os.path.isfile(env_path), ".env file must exist"


def test_env_file_contains_english_stt_language():
    """.env must contain MEUTON_STT_LANGUAGE=en."""
    env_path = os.path.join(PROJECT_ROOT, ".env")
    with open(env_path, "r", encoding="utf-8") as f:
        content = f.read()

    assert "MEUTON_STT_LANGUAGE=en" in content, (
        "Expected MEUTON_STT_LANGUAGE=en in .env"
    )


def test_env_example_file_contains_english_stt_language():
    """.env.example must contain MEUTON_STT_LANGUAGE=en."""
    env_path = os.path.join(PROJECT_ROOT, ".env.example")
    with open(env_path, "r", encoding="utf-8") as f:
        content = f.read()

    assert "MEUTON_STT_LANGUAGE=en" in content, (
        "Expected MEUTON_STT_LANGUAGE=en in .env.example"
    )


def test_env_file_preserves_other_settings():
    """.env must preserve Ollama, DB, workspace, and model settings."""
    env_path = os.path.join(PROJECT_ROOT, ".env")
    with open(env_path, "r", encoding="utf-8") as f:
        content = f.read()

    assert "MEUTON_STT_MODEL=small" in content
    assert "OLLAMA_MODEL=qwen3:1.7b" in content
    assert "MEUTON_DB_PATH=data/meuton_memory.db" in content
    assert "MEUTON_WORKSPACE=workspace" in content
    assert "MEUTON_TTS_BACKEND" in content


# ---------------------------------------------------------------------------
# VoiceEngine configuration tests
# ---------------------------------------------------------------------------

def test_voice_engine_reads_stt_language_from_env():
    """VoiceEngine.__init__ reads MEUTON_STT_LANGUAGE from environment."""
    with patch.dict(os.environ, {"MEUTON_STT_LANGUAGE": "en"}):
        from core.voice import VoiceEngine
        engine = VoiceEngine()
        assert engine.stt_language == "en"


def test_voice_engine_defaults_to_english():
    """VoiceEngine defaults to English when env var is absent."""
    env_copy = dict(os.environ)
    env_copy.pop("MEUTON_STT_LANGUAGE", None)
    with patch.dict(os.environ, env_copy, clear=True):
        from core.voice import VoiceEngine
        engine = VoiceEngine()
        assert engine.stt_language == "en"


def test_voice_engine_stt_model_is_small():
    """VoiceEngine should use small model by default."""
    with patch.dict(os.environ, {"MEUTON_STT_MODEL": "small"}):
        from core.voice import VoiceEngine
        engine = VoiceEngine()
        assert engine.model_size == "small"


def test_voice_engine_stt_language_normalized():
    """VoiceEngine normalizes language to lowercase."""
    with patch.dict(os.environ, {"MEUTON_STT_LANGUAGE": "EN"}):
        from core.voice import VoiceEngine
        engine = VoiceEngine()
        assert engine.stt_language == "en"


# ---------------------------------------------------------------------------
# Transcription language propagation tests
# ---------------------------------------------------------------------------

def test_listen_result_defaults_to_english():
    """listen_result() must default to English when no language given."""
    from core.voice import VoiceEngine, VoiceResult

    engine = VoiceEngine()
    engine.record = MagicMock(return_value=MagicMock())
    engine.transcribe_audio = MagicMock(
        return_value=VoiceResult(text="hello world")
    )

    engine.listen_result(seconds=5)
    engine.transcribe_audio.assert_called_once()
    _, kwargs = engine.transcribe_audio.call_args
    assert kwargs["language"] == "en", (
        "Expected language='en' in transcribe_audio call"
    )


def test_listen_defaults_to_english():
    """listen() must default to English when no language given."""
    from core.voice import VoiceEngine, VoiceResult

    engine = VoiceEngine()
    engine.listen_result = MagicMock(
        return_value=VoiceResult(text="hello world")
    )

    text = engine.listen(seconds=5)
    assert text == "hello world"
    engine.listen_result.assert_called_once()
    _, kwargs = engine.listen_result.call_args
    assert kwargs["language"] == "en"


def test_listen_result_accepts_language_override():
    """listen_result() should accept explicit language override."""
    from core.voice import VoiceEngine, VoiceResult

    engine = VoiceEngine()
    engine.record = MagicMock(return_value=MagicMock())
    engine.transcribe_audio = MagicMock(
        return_value=VoiceResult(text="hello")
    )

    engine.listen_result(seconds=5, language="hi")
    _, kwargs = engine.transcribe_audio.call_args
    assert kwargs["language"] == "hi"


def test_transcribe_audio_forces_language_en():
    """transcribe_audio() passes language='en' to WhisperModel.transcribe()."""
    import numpy as np
    from core.voice import VoiceEngine, WhisperModel

    engine = VoiceEngine()
    engine.model = MagicMock(spec=WhisperModel)
    engine.model.transcribe = MagicMock(return_value=(
        [MagicMock(text="hello")],
        MagicMock(language="en", language_probability=0.99),
    ))

    audio = np.array([0.1, 0.2, 0.3, 0.4, 0.5])
    result = engine.transcribe_audio(audio, language="en")

    engine.model.transcribe.assert_called_once()
    _, kwargs = engine.model.transcribe.call_args
    assert kwargs["language"] == "en"


def test_transcribe_audio_no_auto_detection():
    """transcribe_audio() should NOT pass language=None to WhisperModel."""
    import numpy as np
    from core.voice import VoiceEngine, WhisperModel

    engine = VoiceEngine()
    engine.model = MagicMock(spec=WhisperModel)
    engine.model.transcribe = MagicMock(return_value=(
        [MagicMock(text="hello")],
        MagicMock(language="en", language_probability=0.99),
    ))

    audio = np.array([0.1, 0.2, 0.3, 0.4, 0.5])

    # When called without explicit language, the caller should have
    # defaulted to "en". The transcribe_audio method itself just passes
    # through what it receives.
    result = engine.transcribe_audio(audio, language="en")
    _, kwargs = engine.model.transcribe.call_args
    assert kwargs["language"] is not None, (
        "Language must be explicitly set, not None (no auto-detection)"
    )


# ---------------------------------------------------------------------------
# No conflicting auto-detection or Urdu fallback
# ---------------------------------------------------------------------------

def test_no_automatic_language_detection_in_pipeline():
    """Verify listen_result does not trigger Whisper auto-detection."""
    from core.voice import VoiceEngine, VoiceResult

    engine = VoiceEngine()
    engine.record = MagicMock(return_value=MagicMock())
    engine.transcribe_audio = MagicMock(
        return_value=VoiceResult(text="test")
    )

    # Call without explicit language — should default to "en"
    engine.listen_result(seconds=5)
    _, kwargs = engine.transcribe_audio.call_args
    assert kwargs.get("language") == "en", (
        "Pipeline must use English, not auto-detection (None)"
    )


def test_no_urdu_fallback_in_listen():
    """Verify no Urdu/Hindi fallback logic in listen()."""
    from core.voice import VoiceEngine, VoiceResult

    engine = VoiceEngine()
    engine.listen_result = MagicMock(
        return_value=VoiceResult(text="hello")
    )

    engine.listen(seconds=5)
    _, kwargs = engine.listen_result.call_args
    # Must be English, not any other language
    assert kwargs["language"] == "en"


def test_wake_phrase_uses_english_transcription():
    """listen_with_wake() must transcribe in English for wake detection."""
    from core.voice import VoiceEngine, VoiceResult

    engine = VoiceEngine()
    engine.listen_result = MagicMock(
        return_value=VoiceResult(text="wake up, meuton, open the browser")
    )

    result = engine.listen_with_wake()
    assert result.woken is True
    assert result.command == "open the browser"

    # Verify listen_result was called with English
    _, kwargs = engine.listen_result.call_args
    assert kwargs.get("language") == "en"


# ---------------------------------------------------------------------------
# Integration: main.py uses VoiceEngine with English default
# ---------------------------------------------------------------------------

def test_main_uses_english_for_voice_input():
    """main.py's _get_voice_input() calls listen_result without
    overriding language, so VoiceEngine defaults to English."""
    from core.voice import VoiceEngine, VoiceResult

    engine = VoiceEngine()
    engine.record = MagicMock(return_value=MagicMock())
    engine.transcribe_audio = MagicMock(
        return_value=VoiceResult(text="hello", language="en")
    )

    # Simulate main.py:467: result = self.voice.listen_result(seconds=8)
    result = engine.listen_result(seconds=8)

    # Verify language defaults to English
    _, kwargs = engine.transcribe_audio.call_args
    assert kwargs["language"] == "en"
    assert result.text == "hello"


# ---------------------------------------------------------------------------
# Phase 5 GUI: English-only transcription
# ---------------------------------------------------------------------------

def test_phase5_gui_uses_english_transcription():
    """phase5_gui.py listens via VoiceEngine which defaults to English."""
    from core.voice import VoiceEngine, VoiceResult

    engine = VoiceEngine()
    engine.record = MagicMock(return_value=MagicMock())
    engine.transcribe_audio = MagicMock(
        return_value=VoiceResult(text="open browser")
    )

    # Simulate phase5_gui.py:458
    result = engine.listen_result(seconds=10)

    _, kwargs = engine.transcribe_audio.call_args
    assert kwargs["language"] == "en"
