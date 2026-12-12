"""
MEUTON Assistant Finite State Machine.

Centralised state management for the always-on wake-word listener,
sleep/wake transitions, and command execution lifecycle.

States:
    SLEEPING       - Only the lightweight wake-word listener is active.
    AWAKE_IDLE     - Wake greeting has been delivered; waiting for command.
    LISTENING      - Microphone is capturing the user's command.
    PROCESSING     - STT/Wake-word transcription is in progress.
    EXECUTING      - An ActionEngine or Brain task is running.
    SPEAKING       - TTS is delivering a response.
    ERROR          - A recoverable error has occurred.

The FSM is designed to be thread-safe: all state transitions are guarded
by an internal lock, and transition callbacks may emit Qt signals via
QMetaObject.invokeMethod from any thread.
"""

import logging
import threading
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Dict, Optional, Set

logger = logging.getLogger(__name__)


class AssistantState(Enum):
    SLEEPING = "sleeping"
    AWAKE_IDLE = "awake_idle"
    LISTENING = "listening"
    PROCESSING = "processing"
    EXECUTING = "executing"
    SPEAKING = "speaking"
    ERROR = "error"


@dataclass
class StateEntry:
    """Metadata stored for each state entry for debugging/logging."""
    entered_at: float = 0.0
    wake_session_id: str = ""
    command: Optional[str] = None


class AssistantFSM:
    """Thread-safe finite state machine for MEUTON's voice assistant lifecycle.

    Usage:
        fsm = AssistantFSM()
        fsm.on_transition(lambda old, new, payload: print(f"Transition: {old} -> {new}"))
        fsm.wake()           # SLEEPING -> AWAKE_IDLE
        fsm.start_listening()  # AWAKE_IDLE -> LISTENING
        fsm.speak()        # LISTENING -> SPEAKING
        fsm.finish_speaking()  # SPEAKING -> AWAKE_IDLE
        fsm.sleep()        # any -> SLEEPING
    """

    _VALID_TRANSITIONS: Dict[AssistantState, Set[AssistantState]] = {
        AssistantState.SLEEPING:     {AssistantState.AWAKE_IDLE, AssistantState.SPEAKING, AssistantState.ERROR},
        AssistantState.AWAKE_IDLE:   {AssistantState.LISTENING, AssistantState.SPEAKING, AssistantState.SLEEPING, AssistantState.ERROR},
        AssistantState.LISTENING:    {AssistantState.PROCESSING, AssistantState.EXECUTING, AssistantState.SPEAKING, AssistantState.AWAKE_IDLE, AssistantState.SLEEPING, AssistantState.ERROR},
        AssistantState.PROCESSING:   {AssistantState.EXECUTING, AssistantState.SPEAKING, AssistantState.AWAKE_IDLE, AssistantState.SLEEPING, AssistantState.ERROR},
        AssistantState.EXECUTING:    {AssistantState.SPEAKING, AssistantState.AWAKE_IDLE, AssistantState.SLEEPING, AssistantState.ERROR},
        AssistantState.SPEAKING:     {AssistantState.AWAKE_IDLE, AssistantState.SLEEPING, AssistantState.ERROR},
        AssistantState.ERROR:        {AssistantState.SLEEPING, AssistantState.AWAKE_IDLE, AssistantState.SPEAKING},
    }

    def __init__(self, initial_state: AssistantState = AssistantState.SLEEPING):
        self._state: AssistantState = initial_state
        self._lock = threading.RLock()
        self._callbacks: list[Callable] = []
        self._entry_info: StateEntry = StateEntry()
        self._wake_count: int = 0
        self._wake_greeted: bool = False

    @property
    def state(self) -> AssistantState:
        with self._lock:
            return self._state

    @property
    def is_sleeping(self) -> bool:
        return self.state == AssistantState.SLEEPING

    @property
    def is_awake(self) -> bool:
        with self._lock:
            return self._state != AssistantState.SLEEPING

    @property
    def state_name(self) -> str:
        return self.state.value

    def on_transition(self, callback: Callable[[AssistantState, AssistantState, dict], None]) -> None:
        """Register a callback invoked on every successful state transition.

        Args:
            callback: Callable receiving (old_state, new_state, payload)
                      where payload is a dict that may carry command text,
                      error messages, etc.
        """
        self._callbacks.append(callback)

    def _can_transition(self, new_state: AssistantState) -> bool:
        with self._lock:
            return new_state in self._VALID_TRANSITIONS.get(self._state, set())

    def _transition(self, new_state: AssistantState, payload: Optional[dict] = None) -> bool:
        """Internal transition with validation and callback invocation.

        Returns True if the transition succeeded, False if it was invalid.
        """
        import time

        payload = payload or {}

        with self._lock:
            old_state = self._state

            if old_state == new_state:
                logger.debug("FSM: ignored self-transition %s -> %s", old_state, new_state)
                return False

            if not self._can_transition(new_state):
                logger.warning(
                    "FSM: invalid transition %s -> %s (not in allowed set)",
                    old_state.value, new_state.value,
                )
                return False

            self._state = new_state
            self._entry_info = StateEntry(
                entered_at=time.monotonic(),
                wake_session_id=payload.get("wake_session_id", self._entry_info.wake_session_id),
                command=payload.get("command"),
            )

            if new_state == AssistantState.AWAKE_IDLE:
                self._wake_greeted = False

            if old_state == AssistantState.SLEEPING and new_state == AssistantState.AWAKE_IDLE:
                self._wake_count += 1
                if "wake_session_id" not in payload:
                    payload["wake_session_id"] = f"wake-{self._wake_count}"

            logger.info("FSM: %s -> %s", old_state.value, new_state.value)

            callbacks = list(self._callbacks)

        for cb in callbacks:
            try:
                cb(old_state, new_state, payload)
            except Exception as exc:
                logger.error("FSM callback error: %s", exc)

        return True

    def wake(self, payload: Optional[dict] = None) -> bool:
        """Transition from SLEEPING to AWAKE_IDLE."""
        return self._transition(AssistantState.AWAKE_IDLE, payload)

    def start_listening(self) -> bool:
        """Transition to LISTENING."""
        return self._transition(AssistantState.LISTENING)

    def start_processing(self) -> bool:
        """Transition to PROCESSING."""
        return self._transition(AssistantState.PROCESSING)

    def start_executing(self) -> bool:
        """Transition to EXECUTING."""
        return self._transition(AssistantState.EXECUTING)

    def start_speaking(self) -> bool:
        """Transition to SPEAKING."""
        return self._transition(AssistantState.SPEAKING)

    def finish_speaking(self) -> bool:
        """After SPEAKING, return to AWAKE_IDLE."""
        return self._transition(AssistantState.AWAKE_IDLE)

    def idle(self) -> bool:
        """Return to AWAKE_IDLE from any active processing state."""
        return self._transition(AssistantState.AWAKE_IDLE)

    def sleep(self, payload: Optional[dict] = None) -> bool:
        """Transition to SLEEPING from any state."""
        return self._transition(AssistantState.SLEEPING, payload)

    def error(self, message: str = "") -> bool:
        """Transition to ERROR state with an error message."""
        return self._transition(AssistantState.ERROR, {"error": message})

    def recover(self) -> bool:
        """Recovery from ERROR back to SLEEPING."""
        return self._transition(AssistantState.SLEEPING)

    def needs_greeting(self) -> bool:
        """True if a wake greeting has not yet been delivered in the current session."""
        with self._lock:
            return self._state == AssistantState.AWAKE_IDLE and not self._wake_greeted

    def mark_greeted(self) -> None:
        """Mark that the wake greeting has been delivered."""
        with self._lock:
            self._wake_greeted = True

    def reset(self) -> None:
        """Reset the FSM to SLEEPING, clearing session state."""
        with self._lock:
            self._state = AssistantState.SLEEPING
            self._entry_info = StateEntry()
            self._wake_greeted = False
        logger.info("FSM: reset to SLEEPING")


WAKE_GREETING = "Welcome, Boss! I am here. You are my whole world. How can I assist you today?"

SLEEP_PHRASES = [
    "sleep, meuton",
    "sleep meuton",
    "go to sleep, meuton",
    "go to sleep meuton",
    "good night, meuton",
    "good night meuton",
    "meuton take a rest",
    "meuton take a rest",
    "meuton, sleep",
    "meuton sleep",
    "goodnight, meuton",
    "goodnight meuton",
]

WAKE_PHRASE_VARIANTS = [
    "wake up, meuton",
    "wake up meuton",
    "wake up meuton, open the browser",
    "hey meuton",
    "meuton",
    "daddy is here"
]
