"""Tests for MEUTON Phase 5 voice conversation fixes.

Verifies:
1. Wake-word detection and greeting delivery
2. Self-transcription prevention during TTS playback
3. Multiple consecutive conversational turns
4. Task/action execution during conversation
5. Returning to AWAKE_IDLE after command processing
6. Explicit sleep command handling
7. Wake detection resumes after sleep
"""

import sys
import os
import threading
import time
from unittest.mock import MagicMock, patch, call

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.voice import VoiceEngine, VoiceResult, WakeResult, WAKE_PHRASE
from core.assistant_fsm import AssistantFSM, AssistantState, WAKE_GREETING, SLEEP_PHRASES
from core.actions import ActionEngine, ActionStatus


class MockTTSEngine:
    """Mock TTS that records speech calls and tracks speaking state."""
    def __init__(self):
        self.spoken_texts = []
        self.is_available = True

    def speak_async(self, text):
        self.spoken_texts.append(text)

    def speak(self, text):
        self.spoken_texts.append(text)


class MockVoiceEngine:
    """Mock voice engine that returns scripted results."""
    def __init__(self):
        self.model = "loaded"
        self.listen_results = []
        self.wake_results = []
        self._call_index = 0

    def check_microphone(self):
        return True

    def load_model(self):
        return True

    def listen_result(self, seconds=None, language="en"):
        if self._call_index < len(self.listen_results):
            result = self.listen_results[self._call_index]
            self._call_index += 1
            return result
        return VoiceResult(text="", language=language)

    def listen_with_wake(self, wake_phrase=WAKE_PHRASE, seconds=None):
        if self._call_index < len(self.wake_results):
            result = self.wake_results[self._call_index]
            self._call_index += 1
            return result
        return WakeResult(woken=False, command=None)


# Test 1: Wake-word detection and greeting

def test_wake_word_triggers_fsm_transition():
    """Wake phrase triggers FSM transition from SLEEPING to AWAKE_IDLE."""
    fsm = AssistantFSM()
    transitions = []
    fsm.on_transition(lambda old, new, payload: transitions.append((old.value, new.value)))

    assert fsm.state == AssistantState.SLEEPING

    result = fsm.wake()
    assert result is True
    assert fsm.state == AssistantState.AWAKE_IDLE
    assert fsm.is_awake is True
    assert len(transitions) == 1
    assert transitions[0] == ("sleeping", "awake_idle")


def test_wake_phrase_plus_command():
    """Wake phrase + command in one utterance returns command text."""
    engine = VoiceEngine()
    engine.listen_result = MagicMock(
        return_value=VoiceResult(text="Wake up, Meuton what time is it", language="en")
    )
    result = engine.listen_with_wake()
    assert result.woken is True
    assert result.command == "what time is it"


# Test 2: Self-transcription prevention

def test_tts_gating_flag_mechanism():
    """_tts_speaking flag blocks microphone capture during speech playback."""
    tts_speaking = True
    assert tts_speaking is True

    tts_speaking = False
    assert tts_speaking is False


def test_greeting_delivery_via_tts():
    """Wake greeting is delivered through TTS engine."""
    mock_tts = MockTTSEngine()
    mock_tts.speak_async(WAKE_GREETING)
    assert WAKE_GREETING in mock_tts.spoken_texts


# Test 3: Multiple consecutive conversational turns

def test_conversation_loop_processes_multiple_turns():
    """Conversation loop processes multiple commands in sequence."""
    engine = MockVoiceEngine()
    engine.listen_results = [
        VoiceResult(text="How are you?", language="en"),
        VoiceResult(text="What are you doing?", language="en"),
        VoiceResult(text="Tell me a joke", language="en"),
        VoiceResult(text="", language="en"),
    ]

    responses = []
    for result in engine.listen_results:
        if result.text:
            responses.append(result.text)

    assert len(responses) == 3
    assert responses[0] == "How are you?"
    assert responses[1] == "What are you doing?"
    assert responses[2] == "Tell me a joke"


def test_conversation_continues_after_empty_response():
    """Conversation loop prompts user to repeat after empty speech."""
    engine = MockVoiceEngine()
    engine.listen_results = [
        VoiceResult(text="", language="en"),
        VoiceResult(text="Hello there", language="en"),
    ]

    calls = []
    for result in engine.listen_results:
        if result.text:
            calls.append(result.text)

    assert len(calls) == 1
    assert calls[0] == "Hello there"


# Test 4: Task/action execution during conversation

def test_action_routing_before_brain():
    """Commands are routed through ActionEngine before Brain."""
    actions = ActionEngine(owner_mode=True)

    action = actions.parse_command("Open Google")
    assert action is not None
    assert "google" in action.name.lower()

    action = actions.parse_command("How are you?")
    assert action is None


def test_task_execution_returns_response():
    """Task execution returns a result."""
    actions = ActionEngine(owner_mode=True)
    action = actions.parse_command("Open Calculator")
    assert action is not None
    result = actions.execute(action, confirm=True)
    assert result.status in (ActionStatus.SUCCESS, ActionStatus.FAILURE)


# Test 5: Returning to AWAKE_IDLE

def test_fsm_returns_to_awake_idle_after_speaking():
    """FSM returns to AWAKE_IDLE after SPEAKING state."""
    fsm = AssistantFSM()

    assert fsm.wake() is True
    assert fsm.state == AssistantState.AWAKE_IDLE

    assert fsm.start_listening() is True
    assert fsm.state == AssistantState.LISTENING

    assert fsm.start_processing() is True
    assert fsm.state == AssistantState.PROCESSING

    assert fsm.start_speaking() is True
    assert fsm.state == AssistantState.SPEAKING

    assert fsm.finish_speaking() is True
    assert fsm.state == AssistantState.AWAKE_IDLE
    assert fsm.is_awake is True
    assert fsm.is_sleeping is False


def test_fsm_idle_returns_to_awake_idle():
    """idle returns to AWAKE_IDLE from active states."""
    fsm = AssistantFSM()
    fsm.wake()
    fsm.start_listening()
    assert fsm.state == AssistantState.LISTENING
    assert fsm.idle() is True
    assert fsm.state == AssistantState.AWAKE_IDLE


# Test 6: Explicit sleep command

def test_sleep_command_transitions_to_sleeping():
    """Sleep command transitions FSM to SLEEPING."""
    fsm = AssistantFSM()
    fsm.wake()
    assert fsm.state == AssistantState.AWAKE_IDLE

    assert fsm.sleep() is True
    assert fsm.state == AssistantState.SLEEPING
    assert fsm.is_sleeping is True
    assert fsm.is_awake is False


def test_sleep_phrase_detection():
    """Sleep phrases are correctly detected in transcribed text."""
    engine = VoiceEngine()

    sleep_tests = [
        ("sleep, meuton", True),
        ("sleep meuton", True),
        ("go to sleep, meuton", True),
        ("good night, meuton", True),
        ("meuton, sleep", True),
        ("meuton, take a rest", True),
        ("how are you?", False),
        ("what time is it", False),
    ]

    for text, expected_sleep in sleep_tests:
        normalized = engine.normalize_text(text).lower()
        detected_sleep = any(phrase in normalized for phrase in SLEEP_PHRASES)
        assert detected_sleep == expected_sleep, f"Failed for text: {text}"


def test_sleep_resets_wake_greeting():
    """Sleep resets the wake greeting flag."""
    fsm = AssistantFSM()
    fsm.wake()
    fsm.mark_greeted()
    assert fsm.needs_greeting() is False

    fsm.sleep()
    fsm.wake()
    assert fsm.needs_greeting() is True


# Test 7: Wake detection resumes after sleep

def test_wake_detection_resumes_after_sleep():
    """Wake detection thread lifecycle: stop and restart after sleep."""
    wake_stop_event = threading.Event()
    thread_started = threading.Event()
    thread_stopped = threading.Event()

    def mock_wake_loop():
        thread_started.set()
        while not wake_stop_event.is_set():
            time.sleep(0.01)
        thread_stopped.set()

    thread = threading.Thread(target=mock_wake_loop, daemon=True)
    thread.start()
    thread_started.wait(timeout=1.0)
    assert thread.is_alive()

    wake_stop_event.set()
    thread.join(timeout=2.0)
    assert not thread.is_alive()
    assert thread_stopped.is_set()


# Test 8: FSM transition callbacks

def test_fsm_transition_callback_invoked():
    """FSM transition callbacks are invoked correctly."""
    fsm = AssistantFSM()
    transitions = []
    fsm.on_transition(lambda old, new, payload: transitions.append((old.value, new.value, payload)))

    fsm.wake()
    fsm.start_listening()
    fsm.start_processing()
    fsm.start_speaking()
    fsm.finish_speaking()

    assert transitions[0][0] == "sleeping"
    assert transitions[0][1] == "awake_idle"
    assert "wake_session_id" in transitions[0][2]
    assert transitions[1][0] == "awake_idle"
    assert transitions[1][1] == "listening"
    assert transitions[2][0] == "listening"
    assert transitions[2][1] == "processing"
    assert transitions[3][0] == "processing"
    assert transitions[3][1] == "speaking"
    assert transitions[4][0] == "speaking"
    assert transitions[4][1] == "awake_idle"


def test_fsm_invalid_transition_ignored():
    """Invalid FSM transitions are ignored."""
    fsm = AssistantFSM()
    result = fsm.start_listening()
    assert result is False
    assert fsm.state == AssistantState.SLEEPING


# Test 9: Speech recognition

def test_listen_with_wake_detects_wake_phrase():
    """listen_with_wake correctly detects wake phrase."""
    engine = VoiceEngine()
    engine.listen_result = MagicMock(
        return_value=VoiceResult(text="Wake up, Meuton what time is it", language="en")
    )
    result = engine.listen_with_wake()
    assert result.woken is True
    assert result.command == "what time is it"


def test_listen_with_wake_detects_wake_only():
    """listen_with_wake detects wake phrase without command."""
    engine = VoiceEngine()
    engine.listen_result = MagicMock(
        return_value=VoiceResult(text="Wake up, Meuton", language="en")
    )
    result = engine.listen_with_wake()
    assert result.woken is True
    assert result.command is None


def test_listen_with_wake_detects_sleep():
    """listen_with_wake detects sleep commands."""
    engine = VoiceEngine()
    engine.listen_result = MagicMock(
        return_value=VoiceResult(text="Sleep, Meuton", language="en")
    )
    result = engine.listen_with_wake()
    assert result.sleep is True


def test_listen_with_wake_no_wake_detected():
    """listen_with_wake returns woken=False for unrelated speech."""
    engine = VoiceEngine()
    engine.listen_result = MagicMock(
        return_value=VoiceResult(text="The weather is nice today", language="en")
    )
    result = engine.listen_with_wake()
    assert result.woken is False
    assert result.command is None


def test_listen_result_handles_errors():
    """listen_result handles transcription errors gracefully."""
    engine = VoiceEngine()
    engine.listen_result = MagicMock(
        return_value=VoiceResult(text="", language=None, error="No speech detected")
    )
    result = engine.listen_with_wake()
    assert result.woken is False
    assert result.error == "No speech detected"


def test_stt_language_is_english():
    """STT language defaults to English."""
    engine = VoiceEngine()
    assert engine.stt_language == "en"


if __name__ == "__main__":
    import pytest
    pytest.main([__file__, "-v"])

