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

from core.brain import Brain
from core.personality import PersonalityEngine
from core.schedule_store import ScheduleStore
from core.voice import VoiceEngine, WAKE_PHRASE
from core.tts import TTSEngine, get_tts
from memory.memory import MemoryStore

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
    """The animated S ♥ M emblem for MEUTON's visual identity."""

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

        # Draw "S ♥ M" text clearly
        text_color = QColor(0, 255, 255, max(100, glow_alpha))
        painter.setPen(text_color)
        painter.setFont(QFont("Segoe UI", int(size * 0.16), QFont.Bold))

        # Draw "S"
        painter.drawText(
            QRect(cx - heart_size * 0.8, cy - heart_size * 0.2, heart_size * 0.6, heart_size * 0.4),
            Qt.AlignCenter, "S"
        )

        # Draw "♥"
        painter.drawText(
            QRect(cx - heart_size * 0.15, cy - heart_size * 0.2, heart_size * 0.6, heart_size * 0.4),
            Qt.AlignCenter, "♥"
        )

        # Draw "M"
        painter.drawText(
            QRect(cx + heart_size * 0.5, cy - heart_size * 0.2, heart_size * 0.6, heart_size * 0.4),
            Qt.AlignCenter, "M"
        )

        painter.end()


# ─── Holographic Orb Widget ───────────────────────────────────────────────
class HolographicOrb(QWidget):
    """Premium holographic orb with animated rings, particles, and S ♥ M emblem."""

    state_changed = Signal(str)
    update_level = Signal(int)

    def __init__(self, parent=None, voice_engine=None, tts_engine=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)

        self._state = AnimationState.SLEEPING
        self._audio_level = 0
        self._orb_radius = 80
        self._voice_engine = voice_engine
        self._tts = tts_engine
        self._animation_time = 0.0
        self._breathing = 0.0
        self._breathing_direction = 0.002
        self._pending_command = ""
        self._wake_stop_event = None
        self._wake_thread = None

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
            self._reset_after_speaking()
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
        """Start continuous wake-word detection in a background thread."""
        if not self._voice_engine:
            self.set_state(AnimationState.SLEEPING)
            return

        # Start listening in background daemon thread
        self._wake_stop_event = threading.Event()
        thread = threading.Thread(target=self._detect_wake_word, daemon=True)
        thread.start()
        self._wake_thread = thread

    def _detect_wake_word(self):
        """
        Continuous background wake-word detection loop.

        Keeps listening for the wake phrase and triggers the UI state machine
        when detected. Returns to listening state after processing.
        """
        try:
            if not self._voice_engine.check_microphone():
                QMetaObject.invokeMethod(
                    self, "set_state", Qt.QueuedConnection,
                    Q_ARG(str, AnimationState.ERROR)
                )
                return

            if not self._voice_engine.load_model():
                QMetaObject.invokeMethod(
                    self, "set_state", Qt.QueuedConnection,
                    Q_ARG(str, AnimationState.ERROR)
                )
                return

            while not self._wake_stop_event.is_set():
                # Ensure we're in SLEEPING state before each detection attempt
                QMetaObject.invokeMethod(
                    self, "set_state", Qt.QueuedConnection,
                    Q_ARG(str, AnimationState.SLEEPING)
                )

                # listen_with_wake blocks until recording completes or timeout
                command = self._voice_engine.listen_with_wake(
                    wake_phrase=WAKE_PHRASE,
                    seconds=None
                )

                if self._wake_stop_event.is_set():
                    break

                if command:
                    QMetaObject.invokeMethod(
                        self, "_handle_wake_command", Qt.QueuedConnection,
                        Q_ARG(str, command)
                    )
                    # After handling the command, the state will be set to
                    # SPEAKING. _reset_after_speaking will restart the loop
                    # via _start_voice_detection.
                    return
                else:
                    # No wake phrase detected, loop continues to listen again
                    # set_state(SLEEPING) at the top of the loop handles this
                    continue

        except Exception as e:
            logger.error(f"Wake-word detection failed: {e}")
            QMetaObject.invokeMethod(
                self, "set_state", Qt.QueuedConnection,
                Q_ARG(str, AnimationState.ERROR)
            )

    @Slot(str)
    def _handle_wake_command(self, command):
        """Handle the detected wake command."""
        self._pending_command = command
        # First show wake detected animation states
        self.set_state(AnimationState.WAKE_DETECTED)
        QTimer.singleShot(500, lambda: self.set_state(AnimationState.ENERGY_BURST))
        QTimer.singleShot(1200, lambda: self.set_state(AnimationState.EMBLEM_REVEAL))
        QTimer.singleShot(1800, self._start_listening_for_command)

    def _start_listening_for_command(self):
        """Transition to LISTENING state and process the command."""
        self.set_state(AnimationState.LISTENING)
        command = self._pending_command

        # Process command through backend
        try:
            if hasattr(self, '_parent') and self._parent:
                parent = self._parent
                if hasattr(parent, '_brain') and parent._brain:
                    response = parent._brain.chat(command)
                    self._speak_response(response)
                else:
                    self._speak_response(f"Heard: {command}")
            else:
                self._speak_response(f"Heard: {command}")
        except Exception as e:
            logger.error(f"Command processing error: {e}")
            self._speak_response("Sorry, I couldn't process that.")

        self.set_state(AnimationState.SPEAKING)
        self._reset_after_speaking()

    def _speak_response(self, text):
        """Speak a response via TTS."""
        if self._tts and self._tts.is_available:
            try:
                self._tts.speak(text)
            except Exception as e:
                logger.error(f"TTS error: {e}")

    def _reset_after_speaking(self):
        """Reset to sleeping state after speaking and resume wake detection."""
        def _reset():
            self.set_state(AnimationState.SLEEPING)
            # Resume continuous wake-word detection
            self._start_voice_detection()
        QTimer.singleShot(3000, _reset)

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

        # --- Draw S ♥ M Emblem inside the orb ---
        if self._state in (AnimationState.EMBLEM_REVEAL, AnimationState.LISTENING,
                           AnimationState.PROCESSING, AnimationState.SPEAKING):
            emblem_alpha = 1.0
            if self._state == AnimationState.EMBLEM_REVEAL:
                emblem_alpha = min(1.0, self._animation_time % 1.0)

            painter.save()
            painter.setOpacity(emblem_alpha)
            # Draw "S ♥ M" text in the center
            text_color = QColor(0, 255, 255, 200)
            painter.setPen(text_color)
            painter.setFont(QFont("Segoe UI", 18, QFont.Bold))
            painter.drawText(
                QRect(int(cx - 60), int(cy - 12), 120, 30),
                Qt.AlignCenter, "S ♥ M"
            )
            painter.restore()

        # --- Status Label ---
        self.status_label.move(int(cx - self.status_label.width() / 2), int(cy + self._orb_radius + 15))

        painter.end()


# ─── Main Workspace Window ───────────────────────────────────────────────
class MEUTONWorkspace(QMainWindow):
    """Full desktop application for MEUTON assistant with holographic theme."""

    def __init__(self):
        super().__init__()

        # Backend integration - will be initialized in background
        self._brain = None
        self._personality = None
        self._schedule_store = None
        self._tts = None
        self._voice_engine = None
        self._memory_store = None

        self._state = AnimationState.SLEEPING
        self._voice_mode = False
        self._serious_mode = False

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
        self._show_status("Backend initialized successfully")
        self._refresh_task_list()
        self._refresh_schedule_display()
        self._refresh_memory_display()
        # Start continuous wake-word detection in background
        self._orb._start_voice_detection() if hasattr(self, '_orb') and self._orb else None

    def _init_backend_async(self):
        """Initialize backend components in a background thread to prevent UI freeze."""
        def init_backend():
            try:
                self._brain = Brain()
                self._personality = PersonalityEngine()
                self._schedule_store = ScheduleStore()
                self._tts = get_tts()
                self._voice_engine = VoiceEngine()
                self._voice_engine.load_model()
                self._memory_store = MemoryStore()
                logger.info("Backend initialization complete")
            except Exception as e:
                logger.error(f"Backend init failed: {e}")
            finally:
                # Signal back to main thread using call_sobject mechanism
                from PySide6.QtCore import QTimer
                QTimer.singleShot(0, self._backend_ready)

        thread = threading.Thread(target=init_backend, daemon=True)
        thread.start()

    def _load_settings(self):
        """Load application settings from environment variables."""
        import os
        self._serious_mode = False
        self._voice_mode = os.getenv("MEUTON_VOICE_MODE", "false").lower() == "true"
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

        # Create a custom icon with S ♥ M
        icon_pixmap = QPixmap(64, 64)
        icon_pixmap.fill(Qt.transparent)
        painter = QPainter(icon_pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(QColor(0, 255, 255))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(12, 12, 40, 40)
        painter.setPen(QColor(255, 0, 255))
        painter.setFont(QFont("Segoe UI", 14, QFont.Bold))
        painter.drawText(18, 42, "S ♥ M")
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

        self.btn_settings = QPushButton("⚙️")
        self.btn_settings.setProperty("nav", True)
        self.btn_settings.clicked.connect(lambda: self.set_page("settings"))

        nav_layout.addWidget(self.btn_home)
        nav_layout.addWidget(self.btn_tasks)
        nav_layout.addWidget(self.btn_schedule)
        nav_layout.addWidget(self.btn_memory)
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
        self.btn_chat.clicked.connect(self._start_chat)
        btn_layout.addWidget(self.btn_chat)

        self.btn_voice = QPushButton("Voice Mode")
        self.btn_voice.clicked.connect(self._toggle_voice_mode)
        btn_layout.addWidget(self.btn_voice)

        layout.addLayout(btn_layout)

        # Recent activity
        recent_label = QLabel("Recent Activity")
        recent_label.setStyleSheet("font-weight: 500; margin-top: 15px; color: #00ffff;")
        layout.addWidget(recent_label)

        self.recent_chat = QTextEdit()
        self.recent_chat.setReadOnly(True)
        self.recent_chat.setMaximumHeight(100)
        self.recent_chat.setPlainText("Initializing MEUTON...\nSay 'Hey Meuton' to start.")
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

    def _start_chat(self):
        """Start a chat interaction."""
        if self._brain:
            response = self._brain.chat("Hello, MEUTON is online.")
            self.recent_chat.setPlainText(f"[You]: Hello\n[MEUTON]: {response}")
            self._update_state(AnimationState.SPEAKING)
            self._speak_response(response)
            QTimer.singleShot(3000, lambda: self._update_state(AnimationState.SLEEPING))
        else:
            self.recent_chat.setPlainText("Backend initializing... Please wait.")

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
        self._voice_mode = not self._voice_mode
        self.voice_enabled.setText(
            "Disable Voice" if self._voice_mode else "Enable Voice"
        )
        self._show_status(f"Voice mode {'enabled' if self._voice_mode else 'disabled'}")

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
        """Play text-to-speech."""
        try:
            if self._tts and self._tts.is_available:
                self._tts.speak(text)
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

    # Create holographic orb with shared voice and TTS engines
    voice_engine = VoiceEngine()
    tts_engine = get_tts()
    orb = HolographicOrb(voice_engine=voice_engine, tts_engine=tts_engine)
    orb._parent = window  # For backend access
    orb.state_changed.connect(window._update_state)
    orb.show()

    return app.exec()


if __name__ == "__main__":
    sys.exit(run_phase5())
