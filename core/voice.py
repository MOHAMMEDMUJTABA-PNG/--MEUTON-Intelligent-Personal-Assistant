
"""
MEUTON voice input and speech recognition.

Dependencies:
    pip install numpy sounddevice faster-whisper

Environment:
    MEUTON_STT_MODEL=tiny | base | small | medium
"""

from __future__ import annotations

import logging
import os
import re
import threading
from dataclasses import dataclass
from typing import Optional

import numpy as np
import sounddevice as sd
from faster_whisper import WhisperModel

logger = logging.getLogger(__name__)

WAKE_PHRASE: str = "wake up, meuton"


@dataclass
class VoiceResult:
    text: str
    language: Optional[str] = None
    language_probability: float = 0.0
    duration: float = 0.0
    error: Optional[str] = None


class VoiceEngine:
    def __init__(
        self,
        model_size: Optional[str] = None,
        sample_rate: int = 16000,
        channels: int = 1,
        silence_threshold: float = 0.006,
        silence_duration: float = 1.2,
        max_duration: float = 15.0,
        min_speech_duration: float = 0.25,
        pre_roll_duration: float = 0.35,
        device=None,
    ):
        self.model_size = (
            model_size or os.getenv("MEUTON_STT_MODEL", "base")
        ).strip()

        self.sample_rate = sample_rate
        self.channels = channels
        self.silence_threshold = silence_threshold
        self.silence_duration = silence_duration
        self.max_duration = max_duration
        self.min_speech_duration = min_speech_duration
        self.pre_roll_duration = pre_roll_duration
        self.device = device

        self.model = None
        self.last_error = None
        self._stop_event = threading.Event()
        self._model_lock = threading.Lock()
        self._record_lock = threading.Lock()

    def load_model(self) -> bool:
        """Load Whisper once, on demand."""
        if self.model is not None:
            return True

        with self._model_lock:
            if self.model is not None:
                return True

            try:
                logger.info("Loading Whisper model: %s", self.model_size)
                self.model = WhisperModel(
                    self.model_size,
                    device="cpu",
                    compute_type="int8",
                    cpu_threads=min(4, os.cpu_count() or 2),
                    num_workers=1,
                )
                self.last_error = None
                return True

            except Exception as exc:
                self.last_error = f"Could not load Whisper: {exc}"
                logger.exception(self.last_error)
                return False

    def check_microphone(self) -> bool:
        """Check that an input device is available."""
        try:
            sd.check_input_settings(
                device=self.device,
                channels=self.channels,
                samplerate=self.sample_rate,
            )
            self.last_error = None
            return True
        except Exception as exc:
            self.last_error = f"Microphone unavailable: {exc}"
            logger.error(self.last_error)
            return False

    @staticmethod
    def list_microphones() -> list[dict]:
        """Return available audio devices."""
        devices = sd.query_devices()
        return [
            {
                "index": index,
                "name": device["name"],
                "inputs": device["max_input_channels"],
                "outputs": device["max_output_channels"],
            }
            for index, device in enumerate(devices)
        ]

    @staticmethod
    def normalize_text(text: str) -> str:
        """
        Normalize known variants of MEUTON.

        Keep this conservative: only replace known name variants.
        Do not rewrite unrelated words such as 'brother'.
        """
        variants = re.compile(
            r"\b(?:wake\s+up\s+meuton|wake\s+up\s+mewton|"
            r"meuton|mewton|mouton|hymnuton|"
            r"hey\s+mutant|hey\s+mewton)\b",
            flags=re.IGNORECASE,
        )

        def replace_name(match):
            value = match.group(0).lower()
            if value.startswith("wake up"):
                return "Wake up, Meuton"
            if value.startswith("hey "):
                return "Hey Meuton"
            return "Meuton"

        return variants.sub(replace_name, text).strip()

    def record(self, seconds: Optional[float] = None) -> Optional[np.ndarray]:
        """
        Record until silence follows speech or the duration limit is reached.

        Returns normalized float32 mono audio, or None on failure.
        """
        if not self._record_lock.acquire(blocking=False):
            self.last_error = "Another recording is already in progress."
            return None

        try:
            self.last_error = None
            self._stop_event.clear()

            limit = max(
                1.0,
                min(float(seconds or self.max_duration), self.max_duration),
            )
            block_size = 1024
            block_seconds = block_size / self.sample_rate
            silence_blocks_needed = max(
                1, int(self.silence_duration / block_seconds)
            )
            pre_roll_blocks = max(
                1, int(self.pre_roll_duration / block_seconds)
            )

            from collections import deque

            pre_roll = deque(maxlen=pre_roll_blocks)
            captured = []
            speech_started = False
            silence_blocks = 0
            speech_blocks = 0
            total_blocks = int(limit / block_seconds)

            with sd.InputStream(
                samplerate=self.sample_rate,
                channels=self.channels,
                dtype="float32",
                blocksize=block_size,
                device=self.device,
            ) as stream:
                for _ in range(total_blocks):
                    if self._stop_event.is_set():
                        break

                    block, overflowed = stream.read(block_size)
                    if overflowed:
                        logger.warning("Microphone input overflow detected")

                    mono = np.asarray(block, dtype=np.float32).reshape(-1)
                    rms = float(np.sqrt(np.mean(mono * mono) + 1e-12))

                    if not speech_started:
                        pre_roll.append(mono.copy())

                        if rms >= self.silence_threshold:
                            speech_started = True
                            captured.extend(item.copy() for item in pre_roll)
                            speech_blocks = len(pre_roll)
                            silence_blocks = 0
                    else:
                        captured.append(mono.copy())
                        speech_blocks += 1

                        if rms < self.silence_threshold:
                            silence_blocks += 1
                        else:
                            silence_blocks = 0

                        if silence_blocks >= silence_blocks_needed:
                            break

            if not speech_started or not captured:
                self.last_error = (
                    "No speech detected. Check the selected microphone "
                    "and recording level."
                )
                return None

            audio = np.concatenate(captured).astype(np.float32, copy=False)

            if speech_blocks * block_seconds < self.min_speech_duration:
                self.last_error = "Speech was too short to transcribe."
                return None

            if not np.all(np.isfinite(audio)):
                audio = np.nan_to_num(audio)

            return audio

        except Exception as exc:
            self.last_error = f"Recording failed: {exc}"
            logger.exception(self.last_error)
            return None

        finally:
            self._record_lock.release()

    def transcribe_audio(
        self,
        audio: np.ndarray,
        language: Optional[str] = None,
    ) -> VoiceResult:
        """Transcribe audio. Pass language='en', 'hi', 'ur', or 'ar'
        to force a language; None lets Whisper detect it automatically.
        """
        if audio is None or len(audio) == 0:
            self.last_error = "No audio provided."
            return VoiceResult(text="", error=self.last_error)

        if not self.load_model():
            return VoiceResult(text="", error=self.last_error)

        try:
            audio = np.asarray(audio, dtype=np.float32).reshape(-1)
            audio = np.nan_to_num(audio)

            duration = len(audio) / self.sample_rate

            segments, info = self.model.transcribe(
                audio,
                language=language,
                task="transcribe",
                beam_size=3,
                best_of=3,
                temperature=0.0,
                condition_on_previous_text=False,
                vad_filter=True,
                initial_prompt=(
                    "Meuton is a personal voice assistant. "
                    "Common commands include: open the browser, "
                    "open Google, show today's tasks, create a schedule."
                ),
            )

            text = " ".join(
                segment.text.strip()
                for segment in segments
                if segment.text.strip()
            ).strip()

            text = self.normalize_text(text)

            self.last_error = None
            return VoiceResult(
                text=text,
                language=getattr(info, "language", None),
                language_probability=float(
                    getattr(info, "language_probability", 0.0) or 0.0
                ),
                duration=duration,
            )

        except Exception as exc:
            self.last_error = f"Transcription failed: {exc}"
            logger.exception(self.last_error)
            return VoiceResult(text="", error=self.last_error)

    def listen_result(
        self,
        seconds: Optional[float] = None,
        language: Optional[str] = None,
    ) -> VoiceResult:
        """Record and return text plus recognition metadata."""
        audio = self.record(seconds=seconds)

        if audio is None:
            return VoiceResult(text="", error=self.last_error)

        return self.transcribe_audio(audio, language=language)

    def listen(
        self,
        seconds: Optional[float] = None,
        language: Optional[str] = None,
    ) -> str:
        """Compatibility method: return recognized text as a string."""
        return self.listen_result(
            seconds=seconds,
            language=language,
        ).text

    def listen_with_wake(
        self,
        wake_phrase: str = WAKE_PHRASE,
        seconds: Optional[float] = None,
    ) -> Optional[str]:
        """
        Listen to one utterance and return its command if the wake phrase
        appears in the transcription.

        This is NOT continuous background wake-word detection.
        """
        result = self.listen_result(seconds=seconds)
        text = result.text

        if not text:
            return None

        normalized_wake = self.normalize_text(wake_phrase).lower()
        normalized_text = self.normalize_text(text).lower()

        if normalized_wake in normalized_text:
            command = re.sub(
                re.escape(normalized_wake),
                "",
                normalized_text,
                count=1,
            ).strip(" ,.!?:;-")

            return command or None

        # Also accept a normalized utterance beginning with the assistant name.
        if normalized_text.startswith("meuton "):
            return normalized_text[len("meuton "):].strip(" ,.!?:;-") or None

        # Accept "wake up, meuton" or "wake up meuton" as a wake prefix
        if normalized_text.startswith("wake up"):
            remainder = re.sub(r"^wake\s+up\s*,?\s*meuton\s*", "", normalized_text, flags=re.IGNORECASE).strip(" ,.!?:;-")
            return remainder or None

        return None

    @property
    def is_listening(self) -> bool:
        """Return True if a recording is currently in progress."""
        return self._record_lock.locked()

    @property
    def is_available(self) -> bool:
        """Return True if dependencies are importable and microphone is reachable."""
        return self.check_microphone()

    def is_microphone_available(self) -> bool:
        """Compatibility alias for check_microphone()."""
        return self.check_microphone()

    def start_listening(self) -> None:
        """Clear the stop flag before a caller-managed listening session."""
        self._stop_event.clear()

    def stop_listening(self) -> None:
        """Request the current recording loop to stop."""
        self._stop_event.set()
