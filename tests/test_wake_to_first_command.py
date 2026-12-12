"""Tests for MEUTON wake-up to first command and continuous conversation flow.

Verifies the complete 10-step lifecycle:
1. Wake up Meuton ("Wake up, Meuton").
2. Greeting delivers and finishes.
3. Automatically starts listening for user command.
4. User command captured and transcribed.
5. Ollama / Brain generates response.
6. Response spoken via TTS.
7. Automatically listens for second command without wake phrase.
8. Second command processed and response spoken.
9. "Sleep Meuton" command puts Meuton to sleep.
10. Meuton can be woken up again.
"""

import os
import sys
import time
import threading
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Set headless mode before importing Qt
os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QCoreApplication

# Ensure single QApplication instance
app = QApplication.instance() or QApplication(sys.argv)

from core.voice import VoiceEngine, VoiceResult, WakeResult, WAKE_PHRASE
from core.assistant_fsm import AssistantFSM, AssistantState, WAKE_GREETING, SLEEP_PHRASES
from core.tts import TTSEngine
from phase5_gui import HolographicOrb, AnimationState


class DummyTTS:
    """Mock TTS that records spoken strings and tracks speaking state."""
    def __init__(self):
        self.spoken = []
        self.is_available = True
        self._is_speaking = False

    @property
    def is_speaking(self):
        return self._is_speaking

    def speak(self, text):
        self.spoken.append(text)
        self._is_speaking = False
        return True

    def wait_for_playback(self, timeout=30.0):
        self._is_speaking = False


class ScriptedVoiceEngine:
    """Mock VoiceEngine returning scripted sequence of wake and listen results."""
    def __init__(self, wake_results=None, listen_results=None):
        self.wake_results = list(wake_results or [])
        self.listen_results = list(listen_results or [])
        self.model = "loaded"
        self._wake_idx = 0
        self._listen_idx = 0
        self._stopped = False

    def check_microphone(self):
        return True

    def load_model(self):
        return True

    def stop(self):
        self._stopped = True

    def listen_with_wake(self, wake_phrase=WAKE_PHRASE, seconds=None):
        if self._wake_idx < len(self.wake_results):
            res = self.wake_results[self._wake_idx]
            self._wake_idx += 1
            return res
        return WakeResult(woken=False, command=None)

    def listen_result(self, seconds=None, language="en"):
        if self._listen_idx < len(self.listen_results):
            res = self.listen_results[self._listen_idx]
            self._listen_idx += 1
            return res
        return VoiceResult(text="", language=language)


class DummyBrain:
    """Mock Brain / Ollama model."""
    def __init__(self):
        self.queries = []

    def chat(self, text):
        self.queries.append(text)
        return f"Response to: {text}"


class DummyWorkspace:
    """Mock parent workspace for HolographicOrb."""
    def __init__(self):
        self._actions = None
        self._brain = DummyBrain()
        self.recent_chat = MagicMock()
        self._voice_mode = True


def _process_qt_events(duration_sec=0.1):
    """Process pending Qt events for a given duration."""
    start = time.monotonic()
    while time.monotonic() - start < duration_sec:
        QCoreApplication.processEvents()
        time.sleep(0.01)


def test_wake_to_first_command_full_lifecycle():
    """Verify the complete 10-step flow from wake-up to first command, second command, and sleep."""
    voice_mock = ScriptedVoiceEngine(
        wake_results=[
            WakeResult(woken=True, command=None),  # Step 1: Wake up Meuton
            WakeResult(woken=True, command=None),  # Step 10: Wake up Meuton again
        ],
        listen_results=[
            VoiceResult(text="What is the capital of France?", language="en"),  # Step 3: First command
            VoiceResult(text="What is 2 plus 2?", language="en"),                # Step 7: Second command
            VoiceResult(text="Sleep Meuton", language="en"),                     # Step 9: Sleep command
        ]
    )

    tts_mock = DummyTTS()
    orb = HolographicOrb(parent=None, voice_engine=voice_mock, tts_engine=tts_mock)
    workspace = DummyWorkspace()
    orb._parent = workspace
    # Step 1: Meuton starts sleeping and listening for wake word
    orb._start_voice_detection()
    visited_states = set()
    orb._fsm.on_transition(lambda o, n, p: visited_states.add(n))
    assert orb._fsm.state in (AssistantState.SLEEPING, AssistantState.AWAKE_IDLE)
    assert orb._wake_thread is not None

    # Allow wake listener thread to detect "Wake up, Meuton" and wake sequence timer (500ms) to fire
    time.sleep(0.1)
    _process_qt_events(0.8)

    # Verify Step 2 & 3: Wake detected, greeting delivered, wake thread stopped
    assert WAKE_GREETING in tts_mock.spoken
    assert orb._wake_greeted is True

    # Wake thread must have exited cleanly (safe microphone ownership transfer)
    if orb._wake_thread:
        orb._wake_thread.join(timeout=1.0)
    assert orb._wake_thread is None or not orb._wake_thread.is_alive()

    def _wait_for(condition, timeout=3.0):
        start = time.monotonic()
        while time.monotonic() - start < timeout:
            _process_qt_events(0.05)
            if condition():
                return True
            time.sleep(0.05)
        return condition()

    # Step 4 & 5: Wait for greeting to finish and conversation listener to process first command
    assert _wait_for(lambda: len(workspace._brain.queries) >= 1, timeout=4.0), f"Queries was: {workspace._brain.queries}"
    assert "What is the capital of France?" in workspace._brain.queries

    # Step 6: Verify Ollama response was spoken
    expected_resp1 = "Response to: What is the capital of France?"
    assert _wait_for(lambda: any(expected_resp1 in text for text in tts_mock.spoken), timeout=4.0)

    # Step 7 & 8: Second command ("What is 2 plus 2?") without saying wake phrase again
    assert _wait_for(lambda: len(workspace._brain.queries) >= 2, timeout=4.0), f"Queries was: {workspace._brain.queries}"
    assert "What is 2 plus 2?" in workspace._brain.queries
    expected_resp2 = "Response to: What is 2 plus 2?"
    assert _wait_for(lambda: any(expected_resp2 in text for text in tts_mock.spoken), timeout=4.0)

    # Step 9: Say "Sleep Meuton"
    assert _wait_for(lambda: any("Good night, Boss" in text for text in tts_mock.spoken), timeout=4.0)
    assert _wait_for(lambda: AssistantState.SLEEPING in visited_states, timeout=4.0)

    # Step 10: Wake Meuton again
    _process_qt_events(0.5)
    time.sleep(0.3)
    _process_qt_events(0.3)

    # Verify wake listener restarted, detected second wake word, and delivered greeting again
    assert _wait_for(lambda: tts_mock.spoken.count(WAKE_GREETING) == 2, timeout=3.0)
    assert orb._fsm.state in (AssistantState.SLEEPING, AssistantState.AWAKE_IDLE, AssistantState.SPEAKING, AssistantState.LISTENING)

    # Clean up
    orb._stop_voice_detection()
    orb._stop_conversation_loop()


def test_empty_audio_does_not_terminate_conversation():
    """Empty speech audio (user paused or background silence) does NOT kill conversation loop."""
    voice_mock = ScriptedVoiceEngine(
        listen_results=[
            VoiceResult(text="", language="en"),                              # Turn 1: Empty silence
            VoiceResult(text="Open calculator", language="en"),               # Turn 2: Follow-up command
        ]
    )
    tts_mock = DummyTTS()
    orb = HolographicOrb(parent=None, voice_engine=voice_mock, tts_engine=tts_mock)
    workspace = DummyWorkspace()
    orb._parent = workspace
    orb._fsm = AssistantFSM()
    orb._fsm.wake()

    # Start conversation
    orb._start_conversation()
    assert orb._state == AnimationState.LISTENING

    # Allow empty result to process
    time.sleep(0.2)
    _process_qt_events(0.5)

    # Conversation loop should still be active or scheduled to retry
    time.sleep(0.5)
    _process_qt_events(0.5)

    # Second command should have been accepted and processed
    assert "Open calculator" in workspace._brain.queries

    # Clean up
    orb._stop_voice_detection()
    orb._stop_conversation_loop()


def test_microphone_lock_exclusivity():
    """Ensure only one recording thread accesses the microphone at any time."""
    voice_mock = ScriptedVoiceEngine()
    tts_mock = DummyTTS()
    orb = HolographicOrb(parent=None, voice_engine=voice_mock, tts_engine=tts_mock)

    # Lock must be acquired and released cleanly
    assert not orb._recording_in_progress
    assert not orb._mic_lock.locked()

    acquired = orb._mic_lock.acquire(blocking=False)
    assert acquired is True
    assert orb._mic_lock.locked()
    orb._mic_lock.release()
    assert not orb._mic_lock.locked()


def test_tts_completion_triggers_conversation():
    """Verify _on_wake_greeting_finished starts conversation mode and transitions state."""
    voice_mock = ScriptedVoiceEngine()
    tts_mock = DummyTTS()
    orb = HolographicOrb(parent=None, voice_engine=voice_mock, tts_engine=tts_mock)
    orb._fsm = AssistantFSM()
    orb._fsm.wake()

    orb._on_wake_greeting_finished()
    assert orb._state == AnimationState.LISTENING
    assert orb._fsm.state in (AssistantState.AWAKE_IDLE, AssistantState.LISTENING)

    # Clean up
    orb._stop_conversation_loop()
