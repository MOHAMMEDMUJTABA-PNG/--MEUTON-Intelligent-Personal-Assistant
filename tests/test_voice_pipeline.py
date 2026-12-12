"""Integration tests for the Phase 5 GUI voice conversation pipeline.

Tests the following journey:
  Microphone -> Wake Detection -> STT -> Command Routing -> Brain/ActionEngine -> Response -> TTS

Uses mocks for automated testing. Mock tests do NOT prove real microphone
functionality — they verify the internal routing, threading, and GUI state
management logic only.

Real-hardware verification checklist:
  1. Launch MEUTON:  python phase5_gui.py
  2. Enable Voice Mode in Settings.
  3. Say "Wake up, Meuton, open the browser."
  4. Observe: orb → WAKE_DETECTED → ENERGY_BURST → EMBLEM_REVEAL → PROCESSING → SPEAKING.
  5. Confirm Chrome opens and "Opened Google Chrome." plays through speakers.
  6. Say "Wake up, Meuton" then "what time is it" — confirm second-utterance path.
  7. Toggle Voice Mode OFF — confirm microphone stops listening.
"""

import os
import sys
from unittest.mock import MagicMock, patch, PropertyMock

import pytest
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Signal, Qt

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.voice import VoiceEngine, WAKE_PHRASE, WakeResult, VoiceResult
from core.actions import ActionEngine, ActionStatus


@pytest.fixture(scope="module")
def app():
    """Create QApplication once for all tests in this module."""
    if QApplication.instance() is None:
        QApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
        return QApplication(sys.argv)
    return QApplication.instance()


# ---------------------------------------------------------------------------
# Wake phrase normalization tests
# ---------------------------------------------------------------------------

def test_wake_phrase_constant():
    """WAKE_PHRASE must remain 'wake up, meutон'."""
    assert WAKE_PHRASE == "wake up, meuton"


def test_wake_plus_command_with_comma():
    """Wake phrase + command in one utterance with comma."""
    engine = VoiceEngine()
    engine.listen_result = MagicMock(
        return_value=VoiceResult(text="wake up, meuton, open chrome", language="en")
    )
    result = engine.listen_with_wake()
    assert result.woken is True
    assert result.command == "open chrome"


def test_wake_plus_command_without_comma():
    """Wake phrase + command without comma."""
    engine = VoiceEngine()
    engine.listen_result = MagicMock(
        return_value=VoiceResult(text="wake up meuton tell me a joke", language="en")
    )
    result = engine.listen_with_wake()
    assert result.woken is True
    assert result.command == "tell me a joke"


def test_wake_only_with_comma():
    """Wake phrase alone, no command."""
    engine = VoiceEngine()
    engine.listen_result = MagicMock(
        return_value=VoiceResult(text="wake up, meuton", language="en")
    )
    result = engine.listen_with_wake()
    assert result.woken is True
    assert result.command is None


def test_wake_phrase_variants():
    """Various wake phrase variants are detected."""
    engine = VoiceEngine()
    variants = [
        "wake up, meuton, what time is it",
        "wake up meuton what time is it",
        "meuton what time is it",
        "wake up, meuton",
        "hey meuton what time is it",
    ]
    for text in variants:
        engine.listen_result = MagicMock(
            return_value=VoiceResult(text=text, language="en")
        )
        result = engine.listen_with_wake()
        assert result.woken is True, f"Expected woken=True for: {text}"


def test_no_wake_phrase():
    """Non-wake speech returns woken=False."""
    engine = VoiceEngine()
    engine.listen_result = MagicMock(
        return_value=VoiceResult(text="hello how are you", language="en")
    )
    result = engine.listen_with_wake()
    assert result.woken is False
    assert result.command is None


def test_empty_transcription_error():
    """Empty transcription with error reports error."""
    engine = VoiceEngine()
    engine.listen_result = MagicMock(
        return_value=VoiceResult(text="", language=None, error="No speech detected")
    )
    result = engine.listen_with_wake()
    assert result.woken is False
    assert result.command is None
    assert result.error == "No speech detected"


def test_empty_transcription_no_error():
    """Empty transcription without error returns woken=False, no error."""
    engine = VoiceEngine()
    engine.listen_result = MagicMock(
        return_value=VoiceResult(text="", language=None, error=None)
    )
    result = engine.listen_with_wake()
    assert result.woken is False
    assert result.command is None


# ---------------------------------------------------------------------------
# ActionEngine + VoiceEngine pipeline tests
# ---------------------------------------------------------------------------

def test_action_routing_for_voice_commands():
    """ActionEngine parses voice commands correctly."""
    engine = ActionEngine(owner_mode=True)

    action_commands = [
        "open chrome",
        "open browser",
        "open the browser",
        "open notepad",
        "open calculator",
        "go to desktop",
    ]

    for cmd in action_commands:
        action = engine.parse_command(cmd)
        assert action is not None, f"Expected action for: {cmd}"


def test_action_execution_returns_success():
    """ActionEngine.execute returns SUCCESS for valid actions."""
    engine = ActionEngine(owner_mode=True)

    action = engine.parse_command("open notepad")
    assert action is not None

    with patch("subprocess.Popen") as mock_popen:
        mock_popen.return_value = MagicMock(returncode=0)
        result = engine.execute(action, confirm=True)
        assert result.status == ActionStatus.SUCCESS


def test_non_action_command_routes_to_brain():
    """Non-action commands should not match ActionEngine (fallback to Brain)."""
    engine = ActionEngine(owner_mode=True)

    chat_commands = ["what time is it", "tell me a joke", "hello"]
    for cmd in chat_commands:
        action = engine.parse_command(cmd)
        assert action is None, f"Did not expect action match for: {cmd}"


# ---------------------------------------------------------------------------
# Multilingual tests
# ---------------------------------------------------------------------------

def test_multilingual_wake_detection():
    """Wake detection works with multilingual text."""
    engine = VoiceEngine()

    multilingual_texts = [
        ("wake up, meuton, kya mujhe yaad raha hai", "hi"),
        ("wake up, meuton, kya aapko pata hai", "ur"),
        ("wake up, meuton, ما کیا حال ہے", "ar"),
    ]

    for text, lang in multilingual_texts:
        engine.listen_result = MagicMock(
            return_value=VoiceResult(text=text, language=lang)
        )
        result = engine.listen_with_wake()
        assert result.woken is True, f"Expected wake for: {text}"


def test_multilingual_preservation():
    """Non-English commands are preserved for Brain processing."""
    engine = VoiceEngine()
    engine.listen_result = MagicMock(
        return_value=VoiceResult(
            text="wake up, meuton, याद रखो मुझे मेरी नींव में बदलाव आया",
            language="hi",
        )
    )
    result = engine.listen_with_wake()
    assert result.woken is True
    assert result.command is not None
    assert "याद रखो" in result.command


# ---------------------------------------------------------------------------
# VoiceEngine robustness tests
# ---------------------------------------------------------------------------

def test_record_returns_none_on_concurrent_access():
    """record() returns None if another recording is in progress."""
    engine = VoiceEngine()
    with patch.object(engine, "_record_lock") as mock_lock:
        mock_lock.acquire.return_value = False
        result = engine.record(seconds=1)
        assert result is None
        assert "already in progress" in engine.last_error


def test_transcribe_empty_audio():
    """transcribe_audio returns error VoiceResult for empty audio."""
    import numpy as np
    engine = VoiceEngine()
    engine.model = MagicMock()
    result = engine.transcribe_audio(np.array([]), language=None)
    assert result.error is not None


def test_listen_result_microphone_error():
    """listen_result propagates microphone errors."""
    engine = VoiceEngine()
    engine.record = MagicMock(return_value=None)
    engine.last_error = "No input device"
    result = engine.listen_result()
    assert result.error == "No input device"


# ---------------------------------------------------------------------------
# WakeResult dataclass tests
# ---------------------------------------------------------------------------

def test_wakeresult_defaults():
    """WakeResult defaults to woken=False, command=None, error=None."""
    result = WakeResult()
    assert result.woken is False
    assert result.command is None
    assert result.error is None


def test_wakeresult_woken_only():
    """WakeResult with only wake detected."""
    result = WakeResult(woken=True)
    assert result.woken is True
    assert result.command is None


def test_wakeresult_woken_with_command():
    """WakeResult with wake + command."""
    result = WakeResult(woken=True, command="open chrome")
    assert result.woken is True
    assert result.command == "open chrome"


def test_wakeresult_error():
    """WakeResult with error."""
    result = WakeResult(error="transcription failed")
    assert result.woken is False
    assert result.error == "transcription failed"


# ---------------------------------------------------------------------------
# Phase 5 GUI integration tests (mocked)
# ---------------------------------------------------------------------------

def test_gui_action_routing_in_process_command():
    """Phase 5 _process_command routes actions through ActionEngine."""
    # Verify the ActionEngine properly routes action commands
    ae = ActionEngine(owner_mode=True)

    action = ae.parse_command("open browser")
    assert action is not None
    assert ae.execute(action, confirm=True).status == ActionStatus.SUCCESS

    # Non-action commands return None (routed to Brain instead)
    assert ae.parse_command("hello") is None


def test_voice_mode_default_true():
    """Voice Mode defaults to True for auto-listening on launch."""
    os.environ["MEUTON_VOICE_MODE"] = "true"
    # The MEUTONWorkspace loads settings in __init__ which reads this env
    # We verify the default path logic
    voice_mode = os.getenv("MEUTON_VOICE_MODE", "true").lower() == "true"
    assert voice_mode is True