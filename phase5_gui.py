"""
MEUTON Phase 5 - PySide6 Desktop Application
Holographic Personal AI Assistant with Heart + M Identity

This module provides the PySide6 desktop application framework for MEUTON,
connecting to the existing Python backend for conversation, voice, memory,
tasks, and scheduling functionality.
"""

import sys
import os
import math
import logging
import random
import threading
import time
import numpy as np

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QTextEdit, QLineEdit, QSystemTrayIcon,
    QMenu, QStyle, QFrame, QGraphicsDropShadowEffect
)
from PySide6.QtGui import (
    QAction, QFont, QPalette, QColor, QPainter, QPixmap, QPainterPath,
    QCursor, QIcon, QFontDatabase, QRadialGradient, QPen, QBrush, QRegion
)
from PySide6.QtCore import (
    Qt, QTimer, QPoint, QSize, QRect, QPropertyAnimation, QEasingCurve,
    QObject, Signal, Slot, QMargins, QAbstractAnimation, QPointF, QThread,
    QMetaObject, Q_ARG
)

# Import MEUTON backend components
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from dotenv import load_dotenv
load_dotenv()

from core.brain import Brain
from core.personality import PersonalityEngine
from core.schedule_store import ScheduleStore
from core.voice import VoiceEngine, WAKE_PHRASE, WakeResult
from core.assistant_fsm import AssistantFSM, AssistantState, WAKE_GREETING, SLEEP_PHRASES
from core.tts import TTSEngine, get_tts
from core.actions import ActionEngine, ActionResult, ActionStatus
from memory.memory import MemoryStore
from core.moneyman_integration import MoneyManIntegration

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("meuton_phase5")

# ─── Color Palette ────────────────────────────────────────────────────────
COLOR_BG = "#0a0a14"
COLOR_SIDEBAR = "#121225"
COLOR_CARD = "#1a1a30"
COLOR_ACCENT_CYAN = "#00ffff"
COLOR_ACCENT_BLUE = "#00aaff"
COLOR_ACCENT_VIOLET = "#ff00ff"
COLOR_TEXT = "#e0e0e0"
COLOR_TEXT_MUTED = "#666666"
COLOR_SUCCESS = "#00d4aa"
COLOR_WARNING = "#ff6b6b"

# ─── Animation State Machine ──────────────────────────────────────────────
class AnimationState:
    """Enum-like class for the wake-up animation states."""
    SLEEPING = "sleeping"
    WAKE_DETECTED = "wake_detected"
    ENERGY_BURST = "energy_burst"
    EMBLEM_REVEAL = "emblem_reveal"
    LISTENING = "listening"
    PROCESSING = "processing"
    SPEAKING = "speaking"
    ERROR = "error"


# ─── Energy Particle System ───────────────────────────────────────────────
class EnergyParticle:
    """A single floating energy particle for the holographic effect."""

    def __init__(self, center_x, center_y, orbit_radius):
        self.cx = center_x
        self.cy = center_y
        self.orbit_radius = orbit_radius
        self.angle = random.uniform(0, 2 * math.pi)
        self.speed = random.uniform(0.3, 1.2)
        self.radius = random.uniform(1.5, 4.0)
        self.color = random.choice([
            QColor(0, 255, 255, random.randint(100, 200)),
            QColor(0, 170, 255, random.randint(80, 180)),
            QColor(255, 0, 255, random.randint(80, 160)),
        ])

    def update(self, dt=0.016):
        self.angle += self.speed * dt
        self.color.setAlpha(int(100 + 50 * math.sin(self.angle * 2)))

    def get_position(self):
        r = self.orbit_radius + 10 * math.sin(self.angle * 3)
        return (
            self.cx + r * math.cos(self.angle),
            self.cy + r * math.sin(self.angle)
        )


# ─── Heart + M Emblem Widget ─────────────────────────────────────────────
class HeartMEmblem(QWidget):
    """The animated M emblem for MEUTON's visual identity."""

    def __init__(self, parent=None, size=100):
        super().__init__(parent)
        self._pulse = 0.0
        self._glow = 0
        self._direction = 1
        self._visible = False

        self.resize(size, size)
        self.setStyleSheet("background: transparent;")

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._animate)
        self._timer.start(30)

    def show_emblem(self):
        """Animate the emblem appearing."""
        self._visible = True
        self._glow = 0
        self.update()

    def hide_emblem(self):
        self._visible = False
        self.update()

    def _animate(self):
        self._pulse += 0.05
        self._glow = max(0, min(80, self._glow + self._direction * 2))
        if self._glow >= 80 or self._glow <= 0:
            self._direction *= -1
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        w = self.width()
        h = self.height()
        size = min(w, h)
        cx, cy = size / 2, size / 2

        if not self._visible:
            painter.fillRect(self.rect(), Qt.transparent)
            return

        glow_alpha = self._glow

        # Glow effect around the emblem
        glow_color = QColor(0, 255, 255, max(0, glow_alpha // 3))
        painter.setBrush(glow_color)
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(
            QRect(cx - size * 0.35, cy - size * 0.35, size * 0.7, size * 0.7)
        )

        # Draw heart shape
        heart_path = QPainterPath()
        heart_size = size * 0.32
        heart_path.moveTo(cx, cy - heart_size * 0.3)
        # Left lobe
        heart_path.cubicTo(
            cx - heart_size, cy - heart_size * 0.6,
            cx - heart_size * 1.2, cy + heart_size * 0.2,
            cx, cy + heart_size * 0.8
        )
        # Right lobe
        heart_path.cubicTo(
            cx + heart_size * 1.2, cy + heart_size * 0.2,
            cx + heart_size, cy - heart_size * 0.6,
            cx, cy - heart_size * 0.3
        )
        heart_path.closeSubpath()

        # Heart fill with cyan/violet gradient
        heart_brush = QRadialGradient(cx, cy, heart_size)
        heart_brush.setColorAt(0.0, QColor(0, 255, 255, max(0, glow_alpha)))
        heart_brush.setColorAt(1.0, QColor(255, 0, 255, max(0, glow_alpha // 2)))
        painter.setBrush(heart_brush)
        painter.setPen(QPen(QColor(0, 255, 255, max(0, glow_alpha)), 2))
        painter.drawPath(heart_path)

        # S ♥ M text removed per user request

        painter.end()


# ─── Holographic Orb Widget ───────────────────────────────────────────────
class HolographicOrb(QWidget):
    """Premium holographic orb with animated rings, particles, and emblem."""

    state_changed = Signal(str)
    update_level = Signal(int)
    _callback_signal = Signal(object)

    def __init__(self, parent=None, voice_engine=None, tts_engine=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self._callback_signal.connect(self._run_callback)

        self._state = AnimationState.SLEEPING
        self._audio_level = 0
        self._orb_radius = 80
        self._voice_engine = voice_engine
        self._tts = tts_engine
        self._animation_time = 0.0
        self._breathing = 0.0
        self._breathing_direction = 0.002
        self._pending_command = ""
        self._pending_response = ""
        self._wake_stop_event = None
        self._wake_thread = None
        self._fsm = None
        self._personality = None
        self._wake_greeted = False
        self._mic_lock = threading.Lock()
        self._session_over = threading.Event()
        self._in_command_flow = False
        self._tts_speaking = False
        self._recording_in_progress = False
        self._post_tts_delay_ms = 500
        self._empty_turns = 0
        self._last_processed_text = None
        self._last_processed_time = 0
        self._conversation_thread = None

        # Initialize particles
        self._particles = []
        for _ in range(50):
            r = 80 + random.uniform(0, 40)
            self._particles.append(EnergyParticle(0, 0, r))

        self.setFixedSize(260, 260)

        # Create emblem
        self.emblem = HeartMEmblem(self, size=100)
        self.emblem.hide()

        # Status label
        self.status_label = QLabel("", self)
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setStyleSheet(
            "font-size: 18px; color: #00ffff; background: transparent;"
        )
        self.status_label.move(0, 0)

        self.setMouseTracking(True)
        self._dragging = False
        self._drag_pos = QPoint()

        # Center on screen
        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.center() - self.rect().center())

        # Animation timer
        self._anim_timer = QTimer(self)
        self._anim_timer.timeout.connect(self._update_animation)
        self._anim_timer.start(16)  # ~60 FPS

    def _update_animation(self):
        """Update animation parameters."""
        self._animation_time += 0.016
        self._breathing = max(0, min(1, self._breathing + self._breathing_direction))
        if self._breathing >= 1.0 or self._breathing <= 0.0:
            self._breathing_direction *= -1

        # Update particles
        for p in self._particles:
            p.update()

        self.update()

    @Slot(str)
    def set_state(self, state):
        if self._state == state:
            return
        self._state = state
        self.state_changed.emit(state)

        if state == AnimationState.SLEEPING:
            self.status_label.setText("")
            self._breathing_direction = 0.002
            self.emblem.hide_emblem()
        elif state == AnimationState.WAKE_DETECTED:
            self.status_label.setText("👂 Listening...")
            self._burst_particles()
        elif state == AnimationState.ENERGY_BURST:
            self.status_label.setText("⚡")
            self._burst_particles()
        elif state == AnimationState.EMBLEM_REVEAL:
            self.status_label.setText("")
            self.emblem.show_emblem()
            self._burst_particles()
        elif state == AnimationState.LISTENING:
            self.status_label.setText("🎙 Listening...")
        elif state == AnimationState.PROCESSING:
            self.status_label.setText("🤖 Processing...")
        elif state == AnimationState.SPEAKING:
            self.status_label.setText("🔊 Speaking...")
        elif state == AnimationState.ERROR:
            self.status_label.setText("⚠ Error")
            self.status_label.setStyleSheet("font-size: 18px; color: #ff6b6b; background: transparent;")

        self.update()

    def _burst_particles(self):
        """Trigger particle burst effect."""
        cx, cy = self.width() / 2, self.height() / 2
        for p in self._particles[:20]:
            angle = random.uniform(0, 2 * math.pi)
            r = self._orb_radius + random.uniform(0, 30)
            p.cx = cx
            p.cy = cy
            p.orbit_radius = r
            p.angle = angle
            p.speed *= 2

    def _start_voice_detection(self):
        """Start continuous wake-word detection in a background thread.

        Prevents duplicate listener threads by checking the existing thread
        and stop event before spawning a new one. The listener continues
        running in SLEEPING state so the assistant can be awakened at any time.
        """
        if not self._voice_engine:
            self.set_state(AnimationState.SLEEPING)
            return

        # Prevent duplicate threads
        if self._wake_thread is not None and self._wake_thread.is_alive():
            logger.warning("Wake-word detection thread already running")
            return

        # Ensure FSM is initialized
        if self._fsm is None:
            self._fsm = AssistantFSM()
            self._fsm.on_transition(self._on_state_transition)

        # Mark as sleeping — the wake listener stays active in this state
        self._fsm.sleep()
        self.set_state(AnimationState.SLEEPING)

        # Create a fresh stop event for this run
        self._wake_stop_event = threading.Event()
        thread = threading.Thread(target=self._detect_wake_word, daemon=True)
        self._wake_thread = thread
        thread.start()
        logger.info("[DIAG] Wake-word detection thread started")

    def _stop_voice_detection(self):
        """Stop the current wake-word detection thread if running."""
        if self._wake_stop_event is not None:
            self._wake_stop_event.set()
        if self._voice_engine and hasattr(self._voice_engine, 'stop'):
            try:
                self._voice_engine.stop()
            except Exception:
                pass
        if self._wake_thread is not None and self._wake_thread.is_alive():
            if threading.current_thread() != self._wake_thread:
                self._wake_thread.join(timeout=2.0)
        self._wake_thread = None
        self._wake_stop_event = None

    def _stop_conversation_loop(self):
        """Stop the current conversation listener thread if running."""
        if hasattr(self, '_conversation_stop_event') and self._conversation_stop_event is not None:
            self._conversation_stop_event.set()
        if self._voice_engine and hasattr(self._voice_engine, 'stop'):
            try:
                self._voice_engine.stop()
            except Exception:
                pass
        if self._conversation_thread is not None and self._conversation_thread.is_alive():
            if threading.current_thread() != self._conversation_thread:
                self._conversation_thread.join(timeout=2.0)
        self._conversation_thread = None
        self._conversation_stop_event = None

    @Slot(object)
    def _run_callback(self, cb):
        if callable(cb):
            cb()

    def _dispatch_callback(self, callback):
        """Dispatch a callback safely to the Qt main thread via signals/slots."""
        if isinstance(callback, str):
            QMetaObject.invokeMethod(self, callback, Qt.QueuedConnection)
        elif callable(callback):
            self._callback_signal.emit(callback)

    def _on_state_transition(self, old_state, new_state, payload):
        """FSM transition callback: synchronize animation state with FSM."""
        if new_state == AssistantState.SLEEPING:
            self.set_state(AnimationState.SLEEPING)
            self._wake_greeted = False
            self._in_command_flow = False
        elif new_state == AssistantState.AWAKE_IDLE:
            self.set_state(AnimationState.LISTENING)
        elif new_state == AssistantState.PROCESSING:
            self.set_state(AnimationState.PROCESSING)
        elif new_state == AssistantState.SPEAKING:
            self.set_state(AnimationState.SPEAKING)

    def _detect_wake_word(self):
        """
        Continuous background wake-word detection loop.

        Keeps listening for the wake phrase and triggers the UI state machine
        when detected. Exits upon wake word detection so the conversation
        listener can take over microphone ownership without contention.
        """
        try:
            if not self._voice_engine.check_microphone():
                logger.error("[DIAG] Microphone check failed — wake listener cannot start")
                QMetaObject.invokeMethod(
                    self, "set_state", Qt.QueuedConnection,
                    Q_ARG(str, AnimationState.ERROR)
                )
                return

            if not self._voice_engine.load_model():
                logger.error("[DIAG] Whisper model failed to load — wake listener cannot start")
                QMetaObject.invokeMethod(
                    self, "set_state", Qt.QueuedConnection,
                    Q_ARG(str, AnimationState.ERROR)
                )
                return

            logger.info("[DIAG] Wake-word detection listener started (English-only ASR)")

            while not self._wake_stop_event.is_set():
                logger.info("[DIAG] Wake-word detection: listening for wake phrase")
                result = self._voice_engine.listen_with_wake(
                    wake_phrase=WAKE_PHRASE,
                    seconds=None
                )

                if self._wake_stop_event.is_set():
                    logger.info("[DIAG] Wake-word detection stopped")
                    break

                if result.error:
                    logger.warning(f"[DIAG] Listen error: {result.error}")
                    if self._wake_stop_event.is_set():
                        break
                    time.sleep(0.5)
                    continue

                # Sleep command takes priority when awake
                if result.sleep:
                    logger.info("[DIAG] Sleep command detected — entering sleep mode")
                    QMetaObject.invokeMethod(self, "_handle_sleep_command", Qt.QueuedConnection)
                    continue

                if result.woken:
                    if result.command:
                        # Wake + command in one utterance
                        logger.info(f"[DIAG] Wake-word detected with command: '{result.command}'")
                        QMetaObject.invokeMethod(
                            self, "_handle_wake_command", Qt.QueuedConnection,
                            Q_ARG(str, result.command)
                        )
                        break
                    else:
                        # Wake-only: announce wake, then enter conversation mode
                        logger.info("[DIAG] Wake-word detected (wake only)")
                        QMetaObject.invokeMethod(self, "_handle_wake_only", Qt.QueuedConnection)
                        break
                else:
                    logger.info("[DIAG] No wake-word detected, continuing to listen")
                    continue

        except Exception as e:
            logger.error(f"[DIAG] Wake-word detection failed: {e}")
            QMetaObject.invokeMethod(
                self, "set_state", Qt.QueuedConnection,
                Q_ARG(str, AnimationState.ERROR)
            )
            # Auto-recovery: resume listening after a brief pause
            QTimer.singleShot(2000, lambda: self._start_voice_detection())

    @Slot(str)
    def _handle_wake_command(self, command):
        """Handle wake phrase + command detected in one utterance.

        Delivers the wake greeting (if not already greeted this session),
        then processes the embedded command upon greeting completion.
        """
        if not command or not command.strip():
            logger.warning("[DIAG] Wake command received but command is empty")
            return
        logger.info(f"[DIAG] Wake command detected: '{command}'")
        self._stop_voice_detection()
        self._stop_conversation_loop()

        # Transition FSM: SLEEPING -> AWAKE_IDLE
        if self._fsm:
            self._fsm.wake({"command": command})

        self._pending_command = command
        self._wake_greeted = False
        self.set_state(AnimationState.WAKE_DETECTED)
        QTimer.singleShot(200, lambda: self.set_state(AnimationState.ENERGY_BURST))
        QTimer.singleShot(400, lambda: self.set_state(AnimationState.EMBLEM_REVEAL))
        QTimer.singleShot(500, lambda: self._deliver_wake_greeting(on_finished=self._process_command))

    @Slot()
    def _handle_wake_only(self):
        """Handle wake phrase detected without a command.

        Animates the wake sequence, delivers the greeting, then automatically
        enters conversation mode once the greeting finishes speaking.
        """
        logger.info("[DIAG] _handle_wake_only triggered: transitioning to wake sequence")
        self._stop_voice_detection()
        self._stop_conversation_loop()

        # Transition FSM: SLEEPING -> AWAKE_IDLE
        if self._fsm:
            self._fsm.wake()

        self._wake_greeted = False
        self.set_state(AnimationState.WAKE_DETECTED)
        QTimer.singleShot(200, lambda: self.set_state(AnimationState.ENERGY_BURST))
        QTimer.singleShot(400, lambda: self.set_state(AnimationState.EMBLEM_REVEAL))
        # Deliver greeting; on greeting completion, conversation listener starts automatically
        QTimer.singleShot(500, self._deliver_wake_greeting)

    def _deliver_wake_greeting(self, on_finished=None):
        """Speak the fixed wake greeting exactly once per wake session."""
        if self._wake_greeted:
            logger.info("[DIAG] Wake greeting already delivered this session, skipping")
            if on_finished:
                self._dispatch_callback(on_finished)
            return
        self._wake_greeted = True
        logger.info("[DIAG] Delivering wake greeting")
        callback = on_finished or self._on_wake_greeting_finished
        self._speak_response(WAKE_GREETING, on_finished=callback)

    @Slot()
    def _on_wake_greeting_finished(self):
        """Called automatically after TTS greeting finishes playback."""
        logger.info("[DIAG] Wake greeting finished, automatically entering conversation mode")
        self._start_conversation()

    @Slot()
    def _handle_sleep_command(self):
        """Handle a sleep command: speak confirmation, enter sleep mode,
        and restart the wake-word listener."""
        logger.info("[DIAG] Sleep command received — preparing to sleep")
        self._stop_conversation_loop()
        self._stop_voice_detection()
        self._wake_greeted = False
        self._in_command_flow = False

        def _on_sleep_finished():
            logger.info("[DIAG] Sleep confirmation finished, entering SLEEPING and restarting wake-word detection")
            self.set_state(AnimationState.SLEEPING)
            if self._fsm:
                self._fsm.sleep()
            self._start_voice_detection()

        self._speak_response("Good night, Boss! I'll keep listening.", on_finished=_on_sleep_finished)

    def _record_command_utterance(self):
        """Record a command utterance and process it.

        Runs the blocking microphone recording in a background thread to
        avoid freezing the Qt UI event loop. Checks for sleep commands.
        """
        def _record():
            command = None
            is_sleep = False
            try:
                if self._voice_engine:
                    # Gate: skip if already recording
                    if self._recording_in_progress:
                        return
                    self._recording_in_progress = True
                    self._mic_lock.acquire()
                try:
                    result = self._voice_engine.listen_result(seconds=10)
                finally:
                    self._mic_lock.release()
                    self._recording_in_progress = False
                    text = (result.text or "").strip()
                    if text:
                        # Check for sleep command in the command utterance
                        normalized = VoiceEngine.normalize_text(text).lower()
                        for phrase in SLEEP_PHRASES:
                            if phrase in normalized:
                                is_sleep = True
                                break
                    if not is_sleep:
                        command = text
            except Exception as e:
                logger.error(f"Command recording failed: {e}")
                self._recording_in_progress = False
                command = None

            self._pending_command = command
            self._pending_is_sleep = is_sleep
            QMetaObject.invokeMethod(self, "_on_command_recorded", Qt.QueuedConnection)

        threading.Thread(target=_record, daemon=True).start()

    @Slot()
    def _on_command_recorded(self):
        """Called on main thread after command recording completes."""
        is_sleep = getattr(self, '_pending_is_sleep', False)
        if is_sleep:
            self._handle_sleep_command()
            return

        command = getattr(self, '_pending_command', None)
        if command and command.strip():
            self._pending_command = command
            self._process_command()
        else:
            # Empty command - do NOT trigger TTS, just return to listening
            logger.info("Empty command detected, returning to listening state")
            if self._fsm and not self._fsm.is_sleeping:
                QTimer.singleShot(1000, self._start_conversation_loop)

    @Slot()
    def _process_command(self):
        """Process the pending command through ActionEngine then Brain, and speak the response."""
        command = self._pending_command
        logger.info(f"[DIAG] Processing command: '{command}'")
        self.set_state(AnimationState.PROCESSING)
        if self._fsm:
            self._fsm.start_processing()

        parent = getattr(self, '_parent', None)
        if parent and hasattr(parent, 'recent_chat'):
            parent.recent_chat.setPlainText(f"[You]: {command}\n[MEUTON]: ...")

        def _process():
            try:
                if parent and hasattr(parent, '_actions') and parent._actions:
                    action = parent._actions.parse_command(command)
                    if action is not None:
                        logger.info(f"Action matched: {action.name}")
                        result = parent._actions.execute(action, confirm=not action.requires_owner)
                        logger.info(f"Action result: {result.status} - {result.message}")
                        if result.status == ActionStatus.SUCCESS:
                            response = result.message
                        elif result.status == ActionStatus.UNAUTHORIZED:
                            response = "Unauthorized for that action."
                        elif result.status == ActionStatus.NOT_FOUND:
                            response = "I couldn't find that."
                        else:
                            response = f"Action failed: {result.message}"
                    elif parent and hasattr(parent, '_brain') and parent._brain:
                        response = parent._brain.chat(command)
                    else:
                        response = f"Heard: {command}"
                elif parent and hasattr(parent, '_brain') and parent._brain:
                    response = parent._brain.chat(command)
                else:
                    response = f"Heard: {command}"
            except Exception as e:
                logger.error(f"[DIAG] Command processing error: {e}")
                response = "Sorry, I couldn't process that."

            # Thread-safe callback to main thread
            self._pending_response = response
            logger.info(f"[DIAG] Command processed, response: '{response}'")
            QMetaObject.invokeMethod(self, "_on_command_processed", Qt.QueuedConnection)

        threading.Thread(target=_process, daemon=True).start()

    @Slot()
    def _on_command_processed(self):
        """Update UI with command response (called on main thread)."""
        response = getattr(self, '_pending_response', '')
        command = getattr(self, '_pending_command', '')
        parent = getattr(self, '_parent', None)
        try:
            if parent and hasattr(parent, 'recent_chat'):
                parent.recent_chat.setPlainText(
                    f"[You]: {command}\n[MEUTON]: {response}"
                )
            logger.info(f"[DIAG] Speaking AI response: '{response[:60]}...'")
            self._speak_response(response, on_finished=self._after_speaking)
        except Exception as e:
            logger.error(f"[DIAG] Error in _on_command_processed: {e}")
            self._tts_speaking = False
            self.set_state(AnimationState.LISTENING)
            self._start_conversation_loop()

    @Slot()
    def _after_speaking(self):
        """Called after TTS finishes speaking a response.

        Returns to AWAKE_IDLE state and resumes conversation if still awake.
        """
        logger.info("[DIAG] Speech completed, resuming conversation listening")
        if self._fsm and self._fsm.state == AssistantState.SPEAKING:
            self._fsm.finish_speaking()
        elif self._fsm:
            self._fsm.idle()
        self.set_state(AnimationState.LISTENING)
        # Continue conversation: listen for next command
        self._start_conversation_loop()

    def _start_listening_for_command(self):
        """Process a command detected alongside the wake phrase."""
        self._process_command()

    def _start_conversation(self):
        """Enter conversation mode: listen continuously for commands after wake."""
        logger.info("[DIAG] _start_conversation: transitioning to LISTENING")
        if self._fsm:
            self._fsm.idle()
        self.set_state(AnimationState.LISTENING)
        self._start_conversation_loop()

    def _start_conversation_loop(self):
        """Listen for the next command while awake. Checks for sleep commands."""
        # Don't listen while TTS is still playing
        if self._tts_speaking:
            logger.info("[DIAG] Conversation loop: TTS is currently speaking, retrying in 300ms")
            QTimer.singleShot(300, self._start_conversation_loop)
            return

        # Check if we're still awake
        if self._fsm and self._fsm.is_sleeping:
            logger.info("[DIAG] Conversation loop: FSM is sleeping, not starting")
            return

        # Prevent duplicate conversation threads
        if self._conversation_thread is not None and self._conversation_thread.is_alive():
            logger.info("[DIAG] Conversation thread already running, skipping")
            return

        # Ensure wake listener is definitely stopped before recording command
        if self._wake_thread is not None and self._wake_thread.is_alive():
            logger.warning("[DIAG] Conversation loop: wake thread still active, stopping it now")
            self._stop_voice_detection()

        self._conversation_stop_event = threading.Event()

        def _listen():
            try:
                if not self._voice_engine:
                    logger.error("[DIAG] Voice engine not available in conversation loop")
                    return
                # Gate: skip if already recording
                if self._recording_in_progress:
                    logger.info("[DIAG] Conversation loop: recording already in progress, will retry")
                    QTimer.singleShot(400, self._start_conversation_loop)
                    return
                self._recording_in_progress = True
                logger.info("[DIAG] Conversation loop: microphone recording started")
                self._mic_lock.acquire()
                try:
                    if self._fsm and self._fsm.state != AssistantState.LISTENING:
                        self._fsm.start_listening()
                    result = self._voice_engine.listen_result(seconds=10)
                finally:
                    self._mic_lock.release()
                self._recording_in_progress = False
                logger.info(f"[DIAG] Conversation loop: microphone recording stopped (text='{result.text}', error='{result.error}')")

                if getattr(self, '_conversation_stop_event', None) and self._conversation_stop_event.is_set():
                    logger.info("[DIAG] Conversation loop: thread stopped via stop event")
                    return

                text = (result.text or "").strip()

                # Check for sleep command
                normalized = VoiceEngine.normalize_text(text).lower()
                for phrase in SLEEP_PHRASES:
                    if phrase in normalized:
                        logger.info(f"[DIAG] Conversation loop: sleep command detected: '{phrase}'")
                        QMetaObject.invokeMethod(self, "_handle_sleep_command", Qt.QueuedConnection)
                        return

                if text:
                    # If user accidentally repeated wake phrase while awake, ignore wake phrase and listen again
                    normalized_wake = VoiceEngine.normalize_text(WAKE_PHRASE).lower()
                    if normalized == normalized_wake:
                        logger.info("[DIAG] Wake phrase repeated while awake, continuing to listen for command")
                        QMetaObject.invokeMethod(self, "_on_empty_command", Qt.QueuedConnection)
                        return

                    # Duplicate processing protection
                    current_time = time.time()
                    if (text == self._last_processed_text and 
                        current_time - self._last_processed_time < 2.0):
                        logger.info(f"[DIAG] Duplicate text detected, skipping: '{text}'")
                        QMetaObject.invokeMethod(self, "_on_empty_command", Qt.QueuedConnection)
                        return
                    self._last_processed_text = text
                    self._last_processed_time = current_time
                    
                    logger.info(f"[DIAG] Transcription accepted: '{text}'")
                    self._pending_command = text
                    QMetaObject.invokeMethod(self, "_process_command", Qt.QueuedConnection)
                else:
                    # No speech detected - do NOT trigger TTS, keep listening!
                    logger.info("[DIAG] Transcription empty/none, returning to listening")
                    QMetaObject.invokeMethod(self, "_on_empty_command", Qt.QueuedConnection)
            except Exception as e:
                logger.error(f"[DIAG] Conversation loop error: {e}")
                self._recording_in_progress = False
                QMetaObject.invokeMethod(self, "_on_listening_error", Qt.QueuedConnection,
                                         Q_ARG(str, str(e)))
            finally:
                self._conversation_thread = None

        # Set listening state and start recording
        self.set_state(AnimationState.LISTENING)
        self._conversation_thread = threading.Thread(target=_listen, daemon=True)
        self._conversation_thread.start()

    @Slot()
    def _on_empty_command(self):
        """Handle case when no speech was detected during conversation."""
        if self._fsm and self._fsm.is_sleeping:
            return
        logger.info("[DIAG] No speech detected, continuing conversation listener")
        self.set_state(AnimationState.LISTENING)
        QTimer.singleShot(400, self._start_conversation_loop)

    @Slot(str)
    def _on_listening_error(self, error: str):
        """Handle listening errors during conversation."""
        if self._fsm and self._fsm.is_sleeping:
            return
        logger.error(f"[DIAG] Listening error in conversation: {error}")
        self.set_state(AnimationState.LISTENING)
        QTimer.singleShot(1000, self._start_conversation_loop)

    def _speak_response(self, text, on_finished=None):
        """Speak a response via TTS asynchronously and invoke on_finished when done."""
        if not text or not str(text).strip():
            logger.info("[DIAG] _speak_response: empty text, skipping speech")
            if on_finished:
                self._dispatch_callback(on_finished)
            return

        if not self._tts or not getattr(self._tts, 'is_available', False):
            logger.warning("[DIAG] TTS not available, skipping speech")
            self._tts_speaking = False
            if on_finished:
                self._dispatch_callback(on_finished)
            return

        self._tts_speaking = True
        self.set_state(AnimationState.SPEAKING)
        if self._fsm and self._fsm.state != AssistantState.SPEAKING:
            self._fsm.start_speaking()

        def _worker():
            try:
                text_str = str(text)
                logger.info(f"[DIAG] TTS speaking started: '{text_str[:60]}...'")
                self._tts.speak(text_str)
                if hasattr(self._tts, 'wait_for_playback'):
                    self._tts.wait_for_playback(timeout=30.0)
                # Small settling delay to clear room reverb before microphone opens
                time.sleep(0.3)
                logger.info(f"[DIAG] TTS speaking finished: '{text_str[:60]}...'")
            except Exception as e:
                logger.error(f"[DIAG] TTS speaking error: {e}")
            finally:
                self._tts_speaking = False
                if on_finished:
                    self._dispatch_callback(on_finished)

        threading.Thread(target=_worker, daemon=True).start()

    def _reset_after_speaking(self):
        """Reset to sleeping state after speaking and resume wake detection."""
        def _reset():
            self.set_state(AnimationState.SLEEPING)
            # Restart the always-on wake listener after speaking completes
            if self._fsm:
                self._fsm.sleep()
            self._wake_greeted = False
            self._in_command_flow = False
            self._tts_speaking = False
            parent = getattr(self, '_parent', None)
            if parent and getattr(parent, '_voice_mode', False):
                self._start_voice_detection()
        QTimer.singleShot(1000, _reset)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            if self._state == AnimationState.SLEEPING:
                # Start wake sequence
                self.set_state(AnimationState.WAKE_DETECTED)
                QTimer.singleShot(500, lambda: self.set_state(AnimationState.ENERGY_BURST))
                QTimer.singleShot(1200, lambda: self.set_state(AnimationState.EMBLEM_REVEAL))
                QTimer.singleShot(1800, lambda: self.set_state(AnimationState.LISTENING))
            else:
                self.set_state(AnimationState.SLEEPING)
            self._dragging = True
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if self._dragging and event.buttons() & Qt.LeftButton:
            self.move(event.globalPos().x() - self._drag_pos.x(), self.y())
            event.accept()

    def mouseReleaseEvent(self, event):
        self._dragging = False

    def cleanup(self):
        """Stop all timers and threads for safe shutdown."""
        # Stop any active TTS playback
        self._tts_speaking = False
        # Stop wake-word detection thread
        self._stop_voice_detection()
        # Stop animation timer
        if hasattr(self, '_anim_timer') and self._anim_timer.isActive():
            self._anim_timer.stop()
        # Stop emblem timer
        if hasattr(self, 'emblem') and self.emblem._timer.isActive():
            self.emblem._timer.stop()

    def resizeEvent(self, event):
        # Reposition particles to new center
        cx, cy = self.width() / 2, self.height() / 2
        for p in self._particles:
            p.cx, p.cy = cx, cy
        super().resizeEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setCompositionMode(QPainter.CompositionMode_SourceOver)

        cx, cy = self.width() / 2, self.height() / 2

        # --- Animated Energy Rings (cyan, blue, violet) ---
        ring_count = 5
        base_radius = self._orb_radius
        ring_colors = [
            QColor(0, 255, 255, 80),    # Cyan
            QColor(0, 170, 255, 60),    # Blue
            QColor(255, 0, 255, 50),    # Violet
            QColor(0, 255, 255, 40),    # Cyan lighter
            QColor(0, 170, 255, 30),    # Blue lighter
        ]

        for i in range(ring_count):
            # Animated radius with pulsing
            radius = base_radius + i * 25 + int(15 * math.sin(self._animation_time * 1.5 + i * 1.3))
            ring_width = 3 + self._breathing * 3

            # Create glow gradient
            gradient = QRadialGradient(cx, cy, radius)
            color = ring_colors[i]
            alpha = int(color.alpha() * (0.5 + 0.5 * self._breathing))
            color.setAlpha(max(20, alpha))
            gradient.setColorAt(0.0, color)
            gradient.setColorAt(0.7, QColor(color.red(), color.green(), color.blue(), int(color.alpha() * 0.4)))
            gradient.setColorAt(1.0, QColor(color.red(), color.green(), color.blue(), 0))

            pen = QPen(color)
            pen.setWidth(int(ring_width))
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(
                QRect(cx - radius, cy - radius, radius * 2, radius * 2)
            )

        # --- Flowing Energy Ribbon ---
        ribbon_path = QPainterPath()
        ribbon_points = 24
        ribbon_outer = self._orb_radius + 30
        ribbon_inner = self._orb_radius + 15

        for i in range(ribbon_points):
            angle = (i / ribbon_points) * 2 * math.pi + self._animation_time * 0.5
            r = ribbon_outer if i % 2 == 0 else ribbon_inner
            x = cx + r * math.cos(angle)
            y = cy + r * math.sin(angle)
            if i == 0:
                ribbon_path.moveTo(x, y)
            else:
                ribbon_path.lineTo(x, y)

        ribbon_path.closeSubpath()
        ribbon_color = QColor(0, 255, 255, int(100 * (0.5 + 0.5 * self._breathing)))
        painter.setPen(QPen(ribbon_color, 2))
        painter.setBrush(QColor(255, 0, 255, int(30 * (0.5 + 0.5 * self._breathing))))
        painter.drawPath(ribbon_path)

        # --- Floating Particles ---
        for particle in self._particles:
            pos = particle.get_position()
            painter.setBrush(particle.color)
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(
                QRect(pos[0] - particle.radius / 2, pos[1] - particle.radius / 2,
                      particle.radius, particle.radius)
            )

        # --- Main Orb Core ---
        core_radius = self._orb_radius * 0.7
        core_alpha = int(180 + 50 * self._breathing * self._breathing)

        # Outer core glow
        core_gradient = QRadialGradient(cx, cy, core_radius)
        core_gradient.setColorAt(0.0, QColor(0, 255, 255, core_alpha))
        core_gradient.setColorAt(0.5, QColor(0, 170, 255, int(core_alpha * 0.6)))
        core_gradient.setColorAt(1.0, QColor(255, 0, 255, int(core_alpha * 0.3)))
        painter.setBrush(core_gradient)
        painter.setPen(Qt.NoPen)

        # Draw orb as a smooth circle
        painter.drawEllipse(
            QRect(cx - core_radius, cy - core_radius, core_radius * 2, core_radius * 2)
        )

        # --- Energy Burst Effect ---
        if self._state in (AnimationState.ENERGY_BURST, AnimationState.WAKE_DETECTED):
            burst_radius = self._orb_radius + 20 + int(20 * math.sin(self._animation_time * 8))
            burst_alpha = int(150 * max(0, 1 - self._animation_time % 0.5))
            for i in range(12):
                angle = (i / 12) * 2 * math.pi + self._animation_time
                x1 = cx + (core_radius) * math.cos(angle)
                y1 = cy + (core_radius) * math.sin(angle)
                x2 = cx + burst_radius * math.cos(angle)
                y2 = cy + burst_radius * math.sin(angle)
                beam_color = QColor(255, 0, 255, burst_alpha)
                painter.setPen(QPen(beam_color, 3))
                painter.drawLine(x1, y1, x2, y2)

        # --- Audio Level Visualization ---
        if self._state == AnimationState.LISTENING:
            bar_count = 16
            bar_spacing = 6
            bar_width = 4
            max_height = 40
            total_width = bar_count * (bar_width + bar_spacing) - bar_spacing

            for i in range(bar_count):
                bar_height = self._audio_level * max_height / 100
                # Add wave effect
                wave = 20 * math.sin(self._animation_time * 5 + i * 0.3)
                bar_height = max(2, bar_height + wave)

                bar_x = cx - total_width / 2 + i * (bar_width + bar_spacing)
                bar_y = cy + core_radius + 15

                # Color varies by position
                if i < 5:
                    bar_color = QColor(0, 255, 255, int(200 * bar_height / max_height))
                elif i < 11:
                    bar_color = QColor(0, 170, 255, int(200 * bar_height / max_height))
                else:
                    bar_color = QColor(255, 0, 255, int(200 * bar_height / max_height))

                painter.setBrush(bar_color)
                painter.setPen(Qt.NoPen)
                painter.drawRoundedRect(bar_x, bar_y - bar_height / 2, bar_width, bar_height, 2, 2)

        # --- Draw Emblem inside the orb ---
        if self._state in (AnimationState.EMBLEM_REVEAL, AnimationState.LISTENING,
                           AnimationState.PROCESSING, AnimationState.SPEAKING):
            emblem_alpha = 1.0
            if self._state == AnimationState.EMBLEM_REVEAL:
                emblem_alpha = min(1.0, self._animation_time % 1.0)

            painter.save()
            painter.setOpacity(emblem_alpha)
            # S ♥ M text removed per user request
            painter.restore()

        # --- Status Label ---
        self.status_label.move(int(cx - self.status_label.width() / 2), int(cy + self._orb_radius + 15))

        painter.end()


# ─── Main Workspace Window ───────────────────────────────────────────────
class MEUTONWorkspace(QMainWindow):
    """Full desktop application for MEUTON assistant with holographic theme."""

    chat_response_signal = Signal(str)
    backend_ready_signal = Signal()

    def __init__(self):
        super().__init__()

        # Connect signals
        self.chat_response_signal.connect(self._process_chat_result)
        self.backend_ready_signal.connect(self._backend_ready)

        # Backend integration - will be initialized in background
        self._brain = None
        self._personality = None
        self._schedule_store = None
        self._actions = None
        self._tts = None
        self._voice_engine = None
        self._memory_store = None
        self._moneyman = None

        self._state = AnimationState.SLEEPING
        self._voice_mode = False
        self._serious_mode = False
        self._pending_response = ""

        # Helper texts for empty states
        self._empty_task_text = "No tasks yet."
        self._empty_schedule_text = "No active reminders."
        self._empty_memory_text = "No memories yet."

        # Setup main window with dark futuristic theme
        self.setWindowTitle("MEUTON")
        self.resize(1200, 800)
        self.setMinimumSize(900, 600)

        # Apply dark theme
        self.setStyleSheet(self._dark_theme())

        # Central widget and layout
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Create navigation rail
        self._create_navigation_rail(layout)

        # Create stacked pages
        self._stack = QWidget()
        layout.addWidget(self._stack)
        self._stack_layout = QVBoxLayout(self._stack)
        self._stack_layout.setContentsMargins(0, 0, 0, 0)
        self._stack_layout.setSpacing(0)

        # Create pages
        self._pages = {}
        self._create_pages()

        # Set initial page
        self.set_page("home")

        # Create tray icon
        self._create_tray_icon()

        # Load settings
        self._load_settings()

        # Start backend initialization in background (non-blocking)
        self._init_backend_async()

    @Slot()
    def _backend_ready(self):
        """Called when backend initialization completes."""
        # Share the workspace's initialized backend engines with the orb
        if hasattr(self, '_orb') and self._orb:
            self._orb._voice_engine = self._voice_engine
            self._orb._tts = self._tts
            # Only start wake detection if Voice Mode is already enabled
            if self._voice_mode:
                logger.info("[DIAG] Backend ready, starting wake-word detection thread")
                self._orb._start_voice_detection()
            else:
                logger.info("[DIAG] Backend ready, voice mode disabled, wake detection NOT started")
        self._show_status("Backend initialized successfully")
        self._refresh_task_list()
        self._refresh_schedule_display()
        self._refresh_memory_display()

    def _init_backend_async(self):
        """Initialize backend components in a background thread to prevent UI freeze."""
        def init_backend():
            try:
                self._brain = Brain()
                self._personality = PersonalityEngine()
                self._schedule_store = ScheduleStore()
                self._actions = ActionEngine(owner_mode=True)
                self._tts = get_tts()
                self._voice_engine = VoiceEngine()
                self._voice_engine.load_model()
                self._memory_store = MemoryStore()
                self._moneyman = MoneyManIntegration()
                # Wire up MoneyMan callbacks for GUI updates
                self._moneyman.on_status_change = self._on_moneyman_status_change
                self._moneyman.on_analysis_progress = self._on_moneyman_progress
                self._moneyman.on_analysis_complete = self._on_moneyman_complete
                logger.info("Backend initialization complete")
            except Exception as e:
                logger.error(f"Backend init failed: {e}")
            finally:
                # Signal back to main thread via thread-safe Qt signal
                self.backend_ready_signal.emit()

        thread = threading.Thread(target=init_backend, daemon=True)
        thread.start()

    def _load_settings(self):
        """Load application settings from environment variables."""
        import os
        self._serious_mode = False
        # Voice mode ON by default — wake-word detection starts as soon as backend is ready
        self._voice_mode = os.getenv("MEUTON_VOICE_MODE", "true").lower() == "true"
        self._show_status("Settings loaded")

    def _dark_theme(self):
        return """
            QMainWindow, QWidget {
                background-color: #0a0a14;
                color: #e0e0e0;
                font-family: 'Segoe UI', Arial, sans-serif;
            }
            QWidget#nav_rail {
                background-color: #121225;
                border-right: 2px solid #00ffff;
            }
            QPushButton {
                padding: 10px 16px;
                background: rgba(0, 255, 255, 10);
                color: #a0a0a0;
                border: 1px solid #2a3d4d;
                border-radius: 6px;
                margin: 4px;
                font-size: 14px;
            }
            QPushButton:hover {
                background: rgba(0, 255, 255, 30);
                color: #00ffff;
                border: 1px solid #00ffff;
            }
            QPushButton:pressed {
                background: rgba(0, 170, 255, 40);
                color: #00ffff;
            }
            QLabel#title {
                font-size: 22px;
                font-weight: 600;
                padding: 12px;
                color: #00ffff;
            }
            QLineEdit {
                padding: 10px;
                background: #1a1a30;
                border: 1px solid #00ffff;
                border-radius: 6px;
                color: #e0e0e0;
                font-size: 14px;
            }
            QTextEdit {
                background: #1a1a30;
                border: 1px solid #00ffff;
                border-radius: 6px;
                color: #e0e0e0;
                font-size: 13px;
            }
        """

    def _create_tray_icon(self):
        self.tray = QSystemTrayIcon(self)
        self.tray.setToolTip("MEUTON Assistant")

        # Create a custom icon
        icon_pixmap = QPixmap(64, 64)
        icon_pixmap.fill(Qt.transparent)
        painter = QPainter(icon_pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(QColor(0, 255, 255))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(12, 12, 40, 40)
        painter.setPen(QColor(255, 0, 255))
        painter.setFont(QFont("Segoe UI", 14, QFont.Bold))
        painter.drawText(18, 42, "M")
        painter.end()
        self.tray.setIcon(QIcon(icon_pixmap))

        show_action = QAction("Show", self)
        show_action.triggered.connect(self.show)
        quit_action = QAction("Quit", self)
        quit_action.triggered.connect(QApplication.quit)

        tray_menu = QMenu()
        tray_menu.setStyleSheet("background-color: #121225; color: #e0e0e0;")
        tray_menu.addAction(show_action)
        tray_menu.addSeparator()
        tray_menu.addAction(quit_action)

        self.tray.setContextMenu(tray_menu)
        self.tray.show()

    def _create_navigation_rail(self, parent_layout):
        self.nav_rail = QWidget(objectName="nav_rail")
        self.nav_rail.setFixedWidth(70)
        nav_layout = QVBoxLayout(self.nav_rail)
        nav_layout.setContentsMargins(4, 12, 4, 12)
        nav_layout.setSpacing(6)

        self.btn_home = QPushButton("🏠")
        self.btn_home.setProperty("nav", True)
        self.btn_home.clicked.connect(lambda: self.set_page("home"))

        self.btn_tasks = QPushButton("✅")
        self.btn_tasks.setProperty("nav", True)
        self.btn_tasks.clicked.connect(lambda: self.set_page("tasks"))

        self.btn_schedule = QPushButton("📅")
        self.btn_schedule.setProperty("nav", True)
        self.btn_schedule.clicked.connect(lambda: self.set_page("schedule"))

        self.btn_memory = QPushButton("💾")
        self.btn_memory.setProperty("nav", True)
        self.btn_memory.clicked.connect(lambda: self.set_page("memory"))

        self.btn_moneyman = QPushButton("📈")
        self.btn_moneyman.setProperty("nav", True)
        self.btn_moneyman.clicked.connect(lambda: self.set_page("moneyman"))

        self.btn_settings = QPushButton("⚙️")
        self.btn_settings.setProperty("nav", True)
        self.btn_settings.clicked.connect(lambda: self.set_page("settings"))

        nav_layout.addWidget(self.btn_home)
        nav_layout.addWidget(self.btn_tasks)
        nav_layout.addWidget(self.btn_schedule)
        nav_layout.addWidget(self.btn_memory)
        nav_layout.addWidget(self.btn_moneyman)
        nav_layout.addWidget(self.btn_settings)
        nav_layout.addStretch()

        parent_layout.addWidget(self.nav_rail)

    def _create_pages(self):
        self._pages["home"] = self._create_home_page()
        self._stack_layout.addWidget(self._pages["home"])

        self._pages["tasks"] = self._create_tasks_page()
        self._stack_layout.addWidget(self._pages["tasks"])

        self._pages["schedule"] = self._create_schedule_page()
        self._stack_layout.addWidget(self._pages["schedule"])

        self._pages["memory"] = self._create_memory_page()
        self._stack_layout.addWidget(self._pages["memory"])

        self._pages["moneyman"] = self._create_moneyman_page()
        self._stack_layout.addWidget(self._pages["moneyman"])

        self._pages["settings"] = self._create_settings_page()
        self._stack_layout.addWidget(self._pages["settings"])

    def set_page(self, page_name):
        if page_name in self._pages:
            for page in self._pages.values():
                page.hide()
            self._pages[page_name].show()

    # ─── Home Page ──────────────────────────────────────────────────────
    def _create_home_page(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(40, 40, 40, 40)
        layout.setSpacing(20)

        # Welcome section
        title = QLabel("MEUTON")
        title.setObjectName("title")
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)

        # Assistant state
        self.state_label = QLabel("State: Initializing...")
        self.state_label.setAlignment(Qt.AlignCenter)
        self.state_label.setStyleSheet("font-size: 14px; color: #666666;")
        layout.addWidget(self.state_label)

        # Orb indicator with glow effect
        self.orb_indicator = QLabel()
        self.orb_indicator.setAlignment(Qt.AlignCenter)
        self.orb_indicator.setFixedSize(60, 60)
        self.orb_indicator.setStyleSheet(self._orb_indicator_style())
        layout.addWidget(self.orb_indicator, 0, Qt.AlignCenter)

        # Start pulse animation for orb indicator
        self._orb_pulse = 0
        self._animate_orb_indicator()

        # Quick actions
        actions_label = QLabel("Quick Actions")
        actions_label.setStyleSheet("font-weight: 500; margin-top: 15px; color: #00ffff;")
        layout.addWidget(actions_label)

        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(10)

        self.btn_chat = QPushButton("Chat")
        self.btn_chat.clicked.connect(self._on_click_chat_page)
        btn_layout.addWidget(self.btn_chat)

        self.btn_voice = QPushButton("Voice Mode")
        self.btn_voice.clicked.connect(self._toggle_voice_mode)
        btn_layout.addWidget(self.btn_voice)

        layout.addLayout(btn_layout)

        # Chat input field with Send button
        chat_input_layout = QHBoxLayout()
        self.chat_input = QLineEdit()
        self.chat_input.setPlaceholderText("Type a message...")
        self.chat_input.returnPressed.connect(self._on_send_chat)
        chat_input_layout.addWidget(self.chat_input)

        self.btn_send = QPushButton("Send")
        self.btn_send.clicked.connect(self._on_send_chat)
        chat_input_layout.addWidget(self.btn_send)
        layout.addLayout(chat_input_layout)

        # Recent activity
        recent_label = QLabel("Recent Activity")
        recent_label.setStyleSheet("font-weight: 500; margin-top: 15px; color: #00ffff;")
        layout.addWidget(recent_label)

        self.recent_chat = QTextEdit()
        self.recent_chat.setReadOnly(True)
        self.recent_chat.setMaximumHeight(100)
        self.recent_chat.setPlainText("Initializing MEUTON...\nType or speak a message.")
        layout.addWidget(self.recent_chat)

        layout.addStretch()
        return widget

    def _orb_indicator_style(self):
        """Generate orb indicator style with glow effect."""
        return (
            "background: rgba(0, 255, 255, 40);"
            "border-radius: 30px;"
            "border: 2px solid rgba(255, 0, 255, 100);"
        )

    def _animate_orb_indicator(self):
        """Create a breathing/pulsing orb indicator."""
        self._orb_pulse = (self._orb_pulse + 5) % 360
        alpha = 40 + 30 * math.sin(self._orb_pulse * 0.05)
        glow_alpha = 60 + 40 * math.sin(self._orb_pulse * 0.05)
        self.orb_indicator.setStyleSheet(
            f"background: rgba(0, 255, 255, {int(alpha)});"
            f"border-radius: 30px;"
            f"border: 2px solid rgba(255, 0, 255, {int(glow_alpha)});"
        )
        QTimer.singleShot(50, self._animate_orb_indicator)

    def _on_click_chat_page(self):
        """Navigate to the Home/Chat page — does NOT send any automatic greeting."""
        self._show_status("Chat ready. Type a message and click Send.")

    def _on_send_chat(self):
        """Send a typed message through the Brain and display the response."""
        text = self.chat_input.text().strip()
        if not text:
            return
        self.chat_input.clear()
        
        # Append user message to chat display
        current = self.recent_chat.toPlainText()
        if current:
            self.recent_chat.setPlainText(f"{current}\n[You]: {text}\n[MEUTON]: ...")
        else:
            self.recent_chat.setPlainText(f"[You]: {text}\n[MEUTON]: ...")

        def _process():
            try:
                if self._actions:
                    action = self._actions.parse_command(text)
                    if action is not None:
                        result = self._actions.execute(action, confirm=not action.requires_owner)
                        if result.status == ActionStatus.SUCCESS:
                            response = result.message
                        elif result.status == ActionStatus.UNAUTHORIZED:
                            response = "Unauthorized for that action."
                        elif result.status == ActionStatus.NOT_FOUND:
                            response = "I couldn't find that."
                        else:
                            response = f"Action failed: {result.message}"
                    elif self._brain:
                        response = self._brain.chat(text)
                    else:
                        response = "Backend not ready yet."
                elif self._brain:
                    response = self._brain.chat(text)
                else:
                    response = "Backend not ready yet."
                if self._personality:
                    response = self._personality.format_response(response)
            except Exception as e:
                logger.error(f"Chat processing error: {e}")
                response = "Sorry, I couldn't process that."

            # Thread-safe: emit signal to main thread for UI update
            self._pending_response = response
            self.chat_response_signal.emit(response)

        threading.Thread(target=_process, daemon=True).start()

    @Slot(str)
    def _process_chat_result(self, response: str):
        """Update UI with the chat response (called from main thread via invokeMethod)."""
        current_text = self.recent_chat.toPlainText()
        placeholder = "[MEUTON]: ..."
        if placeholder in current_text:
            current_text = current_text.replace(placeholder, f"[MEUTON]: {response}")
        else:
            if not current_text.endswith("\n"):
                current_text += "\n"
            current_text = f"{current_text}[MEUTON]: {response}"
        self.recent_chat.setPlainText(current_text)
        self._speak_response(response)
        self._update_state(AnimationState.SPEAKING)
        QTimer.singleShot(3000, lambda: self._update_state(AnimationState.SLEEPING))

    # ─── Tasks Page ─────────────────────────────────────────────────────
    def _create_tasks_page(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(15)

        title = QLabel("✅ Daily Tasks")
        title.setObjectName("title")
        layout.addWidget(title)

        # Task input form
        form_layout = QHBoxLayout()
        self.task_input = QLineEdit()
        self.task_input.setPlaceholderText("Add new task...")
        form_layout.addWidget(self.task_input)

        add_btn = QPushButton("Add")
        add_btn.clicked.connect(self._add_task)
        form_layout.addWidget(add_btn)

        layout.addLayout(form_layout)

        # Task list
        self.task_list = QTextEdit()
        self.task_list.setReadOnly(True)
        self.task_list.setMaximumHeight(300)
        layout.addWidget(self.task_list)

        # Empty state text
        self.empty_task_msg = QLabel(self._empty_task_text)
        self.empty_task_msg.setAlignment(Qt.AlignCenter)
        self.empty_task_msg.setStyleSheet("color: #666666; font-size: 12px;")
        layout.addWidget(self.empty_task_msg)

        layout.addStretch()
        return widget

    def _refresh_task_list(self):
        try:
            if not self._schedule_store:
                return
            tasks = self._schedule_store.list_tasks()
            if tasks:
                text = f"Total tasks: {len(tasks)}\n"
                for t in tasks:
                    status = "✓" if t.status == "completed" else "○"
                    due = f" (Due: {t.due_date})" if t.due_date else ""
                    text += f"[{status}] [{t.priority}] {t.title}{due}\n"
                self.task_list.setPlainText(text)
                self.empty_task_msg.hide()
            else:
                self.task_list.setPlainText("No tasks yet.")
                self.empty_task_msg.show()
        except Exception as e:
            self._show_status(f"Error loading tasks: {str(e)}")
            self.task_list.setPlainText("Error loading tasks.")
            self.empty_task_msg.show()

    def _add_task(self):
        text = self.task_input.text().strip()
        if not text:
            return
        try:
            if not self._schedule_store:
                self._show_status("Backend not ready yet")
                return
            task = self._schedule_store.create_task(title=text, priority=2)
            self._refresh_task_list()
            self.task_input.clear()
            self._show_status(f"Task added: {text}")
        except Exception as e:
            self._show_status(f"Error adding task: {str(e)}")

    # ─── Schedule Page ──────────────────────────────────────────────────
    def _create_schedule_page(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(15)

        title = QLabel("📅 Schedule & Reminders")
        title.setObjectName("title")
        layout.addWidget(title)

        # Reminder input form
        form_layout = QHBoxLayout()
        self.schedule_input = QLineEdit()
        self.schedule_input.setPlaceholderText("Add reminder (title on YYYY-MM-DD HH:MM)")
        form_layout.addWidget(self.schedule_input)

        add_btn = QPushButton("Add")
        add_btn.clicked.connect(self._add_reminder)
        form_layout.addWidget(add_btn)

        layout.addLayout(form_layout)

        # Reminder display
        self.schedule_display = QTextEdit()
        self.schedule_display.setReadOnly(True)
        self.schedule_display.setMaximumHeight(300)
        layout.addWidget(self.schedule_display)

        # Empty state text
        self.empty_schedule_msg = QLabel(self._empty_schedule_text)
        self.empty_schedule_msg.setAlignment(Qt.AlignCenter)
        self.empty_schedule_msg.setStyleSheet("color: #666666; font-size: 12px;")
        layout.addWidget(self.empty_schedule_msg)

        layout.addStretch()
        return widget

    def _refresh_schedule_display(self):
        try:
            if not self._schedule_store:
                return
            reminders = self._schedule_store.list_reminders(is_active=True)
            if reminders:
                text = f"Active reminders: {len(reminders)}\n"
                for r in reminders:
                    text += f"[{r.id}] {r.title} at {r.reminder_time}\n"
                self.schedule_display.setPlainText(text)
                self.empty_schedule_msg.hide()
            else:
                self.schedule_display.setPlainText("No active reminders.")
                self.empty_schedule_msg.show()
        except Exception as e:
            self._show_status(f"Error loading reminders: {str(e)}")
            self.schedule_display.setPlainText("Error loading reminders.")
            self.empty_schedule_msg.show()

    def _add_reminder(self):
        text = self.schedule_input.text().strip()
        if not text:
            return
        try:
            if not self._schedule_store:
                self._show_status("Backend not ready yet")
                return
            if " on " in text:
                title_part, date_part = text.split(" on ", 1)
                title = title_part.strip()
                date_str = date_part.strip()
                reminder = self._schedule_store.create_reminder(
                    title=title,
                    description=None,
                    reminder_time=date_str,
                    is_recurring=False,
                    recurrence_pattern=None,
                    is_active=True
                )
                self._refresh_schedule_display()
                self.schedule_input.clear()
                self._show_status(f"Reminder added: {text}")
            else:
                self._show_status("Please specify when to be reminded (e.g., 'remind me to study on 2026-10-25 20:00')")
        except Exception as e:
            self._show_status(f"Error adding reminder: {str(e)}")

    # ─── Memory Page ────────────────────────────────────────────────────
    def _create_memory_page(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(15)

        title = QLabel("💾 Memories")
        title.setObjectName("title")
        layout.addWidget(title)

        # Memory display
        self.memory_display = QTextEdit()
        self.memory_display.setReadOnly(True)
        self.memory_display.setMaximumHeight(300)
        layout.addWidget(self.memory_display)

        # Memory input form
        form_layout = QHBoxLayout()
        self.memo_input = QLineEdit()
        self.memo_input.setPlaceholderText("Add memory...")
        form_layout.addWidget(self.memo_input)

        add_btn = QPushButton("Add")
        add_btn.clicked.connect(self._add_memory)
        form_layout.addWidget(add_btn)

        layout.addLayout(form_layout)

        # Empty state text
        self.empty_memory_msg = QLabel(self._empty_memory_text)
        self.empty_memory_msg.setAlignment(Qt.AlignCenter)
        self.empty_memory_msg.setStyleSheet("color: #666666; font-size: 12px;")
        layout.addWidget(self.empty_memory_msg)

        layout.addStretch()
        return widget

    def _refresh_memory_display(self):
        try:
            if not self._memory_store:
                return
            memories = self._memory_store.get_all_memories(limit=10)
            if memories:
                text = f"Total memories: {len(memories)}\n"
                for m in memories:
                    text += f"[{m.id}] ({m.category}) {m.content[:60]}...\n"
                self.memory_display.setPlainText(text)
            else:
                self.memory_display.setPlainText("No memories yet.")
        except Exception as e:
            self._show_status(f"Error loading memories: {str(e)}")
            self.memory_display.setPlainText("Error loading memories.")

    def _add_memory(self):
        text = self.memo_input.text().strip()
        if not text:
            return
        try:
            if not self._memory_store:
                self._show_status("Backend not ready yet")
                return
            memory = self._memory_store.save_memory(text, "general")
            self._refresh_memory_display()
            self.memo_input.clear()
            self._show_status(f"Memory saved: {text[:50]}...")
        except Exception as e:
            self._show_status(f"Error saving memory: {str(e)}")

    # ─── MoneyMan Page ────────────────────────────────────────────────────
    def _create_moneyman_page(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(15)

        title = QLabel("📈 MoneyMan - Stock Analysis")
        title.setObjectName("title")
        layout.addWidget(title)

        # Activation status
        self.mm_status_label = QLabel("MoneyMan: Inactive")
        self.mm_status_label.setStyleSheet(
            "font-size: 16px; font-weight: 500; color: #ff6b6b;"
        )
        layout.addWidget(self.mm_status_label)

        # Selected tickers
        self.mm_tickers_label = QLabel("Tickers: —")
        self.mm_tickers_label.setStyleSheet("font-size: 14px; color: #888888;")
        layout.addWidget(self.mm_tickers_label)

        # Analysis status
        self.mm_progress_label = QLabel("Status: Ready")
        self.mm_progress_label.setStyleSheet("font-size: 14px; color: #888888;")
        layout.addWidget(self.mm_progress_label)

        # Analysis output
        self.mm_output = QTextEdit()
        self.mm_output.setReadOnly(True)
        self.mm_output.setMaximumHeight(300)
        self.mm_output.setPlaceholderText("Stock analysis results will appear here...")
        layout.addWidget(self.mm_output)

        # Quick input
        input_layout = QHBoxLayout()
        self.mm_input = QLineEdit()
        self.mm_input.setPlaceholderText("Enter stock query (e.g., 'Analyze Apple')...")
        self.mm_input.returnPressed.connect(self._on_moneyman_send)
        input_layout.addWidget(self.mm_input)

        self.mm_send_btn = QPushButton("Analyze")
        self.mm_send_btn.clicked.connect(self._on_moneyman_send)
        input_layout.addWidget(self.mm_send_btn)
        layout.addLayout(input_layout)

        # Activation hint
        hint = QLabel(
            "Say 'Money Man activate' to enable stock analysis mode. "
            "Then ask about stocks, markets, or trends."
        )
        hint.setStyleSheet("color: #666666; font-size: 12px;")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        layout.addStretch()
        return widget

    def _on_moneyman_status_change(self, active: bool):
        """Called when MoneyMan activation state changes."""
        if active:
            self.mm_status_label.setText("MoneyMan: Active")
            self.mm_status_label.setStyleSheet(
                "font-size: 16px; font-weight: 500; color: #00d4aa;"
            )
        else:
            self.mm_status_label.setText("MoneyMan: Inactive")
            self.mm_status_label.setStyleSheet(
                "font-size: 16px; font-weight: 500; color: #ff6b6b;"
            )
        self._refresh_moneyman_status()

    def _on_moneyman_progress(self, message: str):
        """Called during analysis progress."""
        self.mm_progress_label.setText(f"Status: {message}")

    def _on_moneyman_complete(self, result):
        """Called when analysis completes."""
        self.mm_progress_label.setText("Status: Complete")
        if result.detailed:
            self.mm_output.setPlainText(result.detailed)
        if result.ticker:
            self.mm_tickers_label.setText(f"Tickers: {', '.join(result.ticker if isinstance(result.ticker, list) else [result.ticker])}")

    def _refresh_moneyman_status(self):
        """Refresh MoneyMan status display from the integration module."""
        if not self._moneyman:
            return
        status = self._moneyman.get_status()
        if status["active"]:
            self.mm_status_label.setText("MoneyMan: Active")
            self.mm_status_label.setStyleSheet(
                "font-size: 16px; font-weight: 500; color: #00d4aa;"
            )
        else:
            self.mm_status_label.setText("MoneyMan: Inactive")
            self.mm_status_label.setStyleSheet(
                "font-size: 16px; font-weight: 500; color: #ff6b6b;"
            )
        available = "Available" if status["available"] else "Unavailable"
        self.mm_progress_label.setText(f"TradingAgents: {available}")

    def _on_moneyman_send(self):
        """Handle MoneyMan query input from the GUI."""
        text = self.mm_input.text().strip()
        if not text:
            return
        self.mm_input.clear()

        if not self._moneyman or not self._moneyman.is_active:
            self.mm_output.setPlainText(
                "MoneyMan is not active. Say 'Money Man activate' to enable stock analysis."
            )
            return

        # Check for stock intent
        if not self._moneyman.detect_stock_intent(text):
            self.mm_output.setPlainText(
                "That doesn't appear to be a stock-market query. "
                "Try: 'Analyze Apple' or 'What's today's market trend?'"
            )
            return

        def _run():
            try:
                result = self._moneyman.handle_stock_query(text)
                if result.success:
                    QMetaObject.invokeMethod(
                        self, "_on_moneyman_result", Qt.QueuedConnection,
                        Q_ARG(str, result.response),
                        Q_ARG(str, result.detailed),
                    )
                else:
                    QMetaObject.invokeMethod(
                        self, "_on_moneyman_error", Qt.QueuedConnection,
                        Q_ARG(str, result.response),
                    )
            except Exception as exc:
                logger.error(f"MoneyMan GUI query failed: {exc}")
                QMetaObject.invokeMethod(
                    self, "_on_moneyman_error", Qt.QueuedConnection,
                    Q_ARG(str, f"Analysis failed: {exc}"),
                )

        threading.Thread(target=_run, daemon=True).start()

    @Slot(str, str)
    def _on_moneyman_result(self, spoken: str, detailed: str):
        """Display MoneyMan result on the GUI (main thread)."""
        self.mm_output.setPlainText(detailed)
        self.mm_progress_label.setText("Status: Complete")
        self._show_status(f"MoneyMan: {spoken[:80]}")

    @Slot(str)
    def _on_moneyman_error(self, message: str):
        """Display MoneyMan error on the GUI (main thread)."""
        self.mm_output.setPlainText(message)
        self.mm_progress_label.setText("Status: Error")

    # ─── Settings Page ──────────────────────────────────────────────────
    def _create_settings_page(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(15)

        title = QLabel("⚙️ Settings")
        title.setObjectName("title")
        layout.addWidget(title)

        # Voice settings
        voice_group = QWidget()
        voice_layout = QVBoxLayout(voice_group)
        voice_label = QLabel("Voice Activation")
        voice_label.setStyleSheet("font-weight: 500; color: #00ffff;")
        voice_layout.addWidget(voice_label)

        self.voice_enabled = QPushButton(
            "Disable Voice" if self._voice_mode else "Enable Voice"
        )
        self.voice_enabled.clicked.connect(self._toggle_voice_mode)
        voice_layout.addWidget(self.voice_enabled)
        layout.addWidget(voice_group)

        # Wake word settings
        wake_group = QWidget()
        wake_layout = QVBoxLayout(wake_group)
        wake_label = QLabel("Wake Word: 'Wake up, Meuton'")
        wake_label.setStyleSheet("font-weight: 500; color: #00ffff;")
        wake_layout.addWidget(wake_label)

        self.wake_enabled = QPushButton("Enable Wake Word")
        self.wake_enabled.clicked.connect(self._on_toggle_wake_word)
        wake_layout.addWidget(self.wake_enabled)
        layout.addWidget(wake_group)

        # TTS settings
        tts_group = QWidget()
        tts_layout = QVBoxLayout(tts_group)
        tts_label = QLabel("Speech Output")
        tts_label.setStyleSheet("font-weight: 500; color: #00ffff;")
        tts_layout.addWidget(tts_label)

        self.tts_enabled = QPushButton("Check TTS")
        self.tts_enabled.clicked.connect(self._check_tts)
        tts_layout.addWidget(self.tts_enabled)
        layout.addWidget(tts_group)

        layout.addStretch()
        return widget

    def _toggle_voice_mode(self):
        """Enable/disable continuous wake-word detection on the orb."""
        self._voice_mode = not self._voice_mode
        self.voice_enabled.setText(
            "Disable Voice" if self._voice_mode else "Enable Voice"
        )

        orb = getattr(self, '_orb', None)
        if not orb:
            self._show_status("Orb not yet available - backend may still be initializing")
            return

        if self._voice_mode:
            # Enable wake-word detection
            if orb._voice_engine:
                orb._start_voice_detection()
                self._show_status("Voice mode enabled - listening for 'Wake up, Meuton'")
            else:
                self._show_status("Voice engine not available - backend may still be initializing")
        else:
            # Disable wake-word detection
            orb._stop_voice_detection()
            self._show_status("Voice mode disabled")

    def _check_tts(self):
        if self._tts and self._tts.is_available:
            self._show_status("TTS engine available")
        else:
            self._show_status("TTS engine not available")

    def _on_toggle_wake_word(self):
        if self._voice_engine:
            self._show_status("Wake word detection ready")
        else:
            self._show_status("Voice engine not available - initializing")

    # ─── Backend integration methods ─────────────────────────────────────
    def _send_chat(self, text):
        """Send a chat message through the Brain."""
        try:
            if not self._brain:
                self._show_status("Backend not ready yet")
                return
            if self._serious_mode:
                response = "I understand you want to be serious. I'll hold the jokes."
            else:
                response = self._brain.chat(text)
            if self._personality:
                response = self._personality.format_response(response)

            self._speak_response(response)
            self._update_state(AnimationState.SPEAKING)
        except Exception as e:
            self._show_status(f"Error: {str(e)}")
            self._update_state(AnimationState.ERROR)

    def _speak_response(self, text):
        """Play text-to-speech asynchronously to avoid blocking the Qt event loop."""
        try:
            if self._tts and self._tts.is_available:
                if hasattr(self._tts, 'speak_async') and callable(getattr(self._tts, 'speak_async', None)):
                    self._tts.speak_async(text)
                else:
                    threading.Thread(target=self._tts.speak, args=(text,), daemon=True).start()
        except Exception as e:
            logger.error(f"TTS error: {e}")

    def _show_status(self, message):
        logger.info(f"MEUTON: {message}")

    def _update_state(self, state):
        """Update the workspace state display."""
        self._state = state
        state_names = {
            AnimationState.SLEEPING: "Sleeping",
            AnimationState.WAKE_DETECTED: "Wake Detected",
            AnimationState.ENERGY_BURST: "Energy Burst",
            AnimationState.EMBLEM_REVEAL: "Emblem Reveal",
            AnimationState.LISTENING: "Listening",
            AnimationState.PROCESSING: "Processing",
            AnimationState.SPEAKING: "Speaking",
            AnimationState.ERROR: "Error",
        }
        self.state_label.setText(f"State: {state_names.get(state, state)}")


# ─── Main Entry Point ────────────────────────────────────────────────────
def run_phase5():
    app = QApplication(sys.argv)
    app.setApplicationName("MEUTON")
    app.setOrganizationName("MEUTON")

    # Initialize workspace first (non-blocking backend init)
    window = MEUTONWorkspace()
    window.show()

    # Create holographic orb — it will use the workspace's backend engines
    # after they are initialized async in _init_backend_async.
    # For now, create placeholder engines; they will be replaced.
    orb = HolographicOrb()
    orb._parent = window  # For backend access
    window._orb = orb     # Store reference so _backend_ready can start detection
    orb.state_changed.connect(window._update_state)
    orb.show()

    return app.exec()


if __name__ == "__main__":
    sys.exit(run_phase5())
