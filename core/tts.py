"""
MEUTON Text-to-Speech Engine — hybrid backends.

Backends
--------
1. **Piper (Hindi)** — local ONNX neural TTS using the isolated environment at
   ``D:\\MeutonVoice``. Selected automatically for Devanagari (Hindi) text.
2. **Windows native** (PowerShell ``System.Speech.Synthesis``) — used for
   English and any text that is not Hindi. Kept from the previous revision so
   existing behaviour is preserved.

Routing
-------
The default backend is ``auto``: Hindi script text goes to Piper, everything
else goes to the Windows backend. Set ``MEUTON_TTS_BACKEND`` to ``piper`` or
``windows`` to force one backend.

The model installed is **Hindi** (``hi_IN-pratham-medium``). Urdu/Arabic
expressions written in Devanagari will be spoken with Hindi pronunciation and
may sound approximate — the voice is **not** Urdu-native.

Public interface (unchanged): ``is_available``, ``is_muted``, ``mute()``,
``unmute()``, ``stop()``, ``set_rate()``, ``set_volume()``, ``list_voices()``,
``set_voice()``, ``speak()``, ``speak_async()``, ``get_tts()``, ``reset_tts()``.
"""

import base64
import json
import os
import subprocess
import sys
import tempfile
import threading
import wave
from pathlib import Path
from typing import Optional, List, Tuple


# --------------------------------------------------------------------------
# Configuration
# --------------------------------------------------------------------------

def _env(name: str, default: str) -> str:
    value = os.environ.get(name)
    return value.strip() if value and value.strip() else default


def resolve_piper_paths() -> Tuple[str, str, str]:
    """Resolve Piper directory and executable paths.

    Checks in order:
    1. Explicit MEUTON_PIPER_HOME environment variable (if directory exists)
    2. Configured D:\\MeutonVoice (if directory exists)
    3. Project-local MeutonVoice directory (if directory exists)
    4. Fallback configured path
    """
    env_home = os.environ.get("MEUTON_PIPER_HOME", "").strip()
    default_d = r"D:\MeutonVoice"
    project_local = str(Path(__file__).resolve().parent.parent / "MeutonVoice")

    if env_home and os.path.isdir(env_home):
        home = env_home
    elif not env_home and os.path.isdir(default_d):
        home = default_d
    elif os.path.isdir(project_local):
        home = project_local
    else:
        home = env_home if env_home else default_d

    python_path = _env("MEUTON_PIPER_PYTHON", os.path.join(home, ".venv", "Scripts", "python.exe"))
    script_path = _env("MEUTON_PIPER_SCRIPT", os.path.join(home, "piper_speak.py"))
    return home, python_path, script_path


# Isolated Piper environment (do not install Piper into Meuton's own venv).
PIPER_HOME, PIPER_PYTHON, PIPER_SCRIPT = resolve_piper_paths()

# Piper model selection via environment variable
PIPER_MODEL = _env("MEUTON_PIPER_MODEL", "hi_IN-pratham-medium")

# Backend selection: auto | piper | windows
TTS_BACKEND = _env("MEUTON_TTS_BACKEND", "auto").lower()

# Configurable greeting. English by default.
GREETING_TEXT = _env("MEUTON_TTS_GREETING", "Assalamu Alaikum, Mujtaba bhai.")

# Script detection ranges
_HINDI_RANGES = ((0x0900, 0x097F),)

_URDU_ARABIC_RANGES = ((0x0600, 0x06FF),)

# Available Piper models (voice profiles)
PIPER_MODELS = {
    "hi_IN-pratham-medium": "Pratham (Hindi)",
    "hi_IN-rohan-medium": "Rohan (Hindi)",
}


def detect_hindi(text: str) -> bool:
    """Return True if the text contains Devanagari (Hindi) characters."""
    if not text:
        return False
    for ch in text:
        code = ord(ch)
        for low, high in _HINDI_RANGES:
            if low <= code <= high:
                return True
    return False


def detect_urdu_arabic(text: str) -> bool:
    """Return True if the text contains Arabic-script characters (Urdu/Arabic)."""
    if not text:
        return False
    for ch in text:
        code = ord(ch)
        for low, high in _URDU_ARABIC_RANGES:
            if low <= code <= high:
                return True
    return False


def is_valid_wav(path: str) -> bool:
    """Check the file exists and is a readable, non-empty WAV file."""
    try:
        if not os.path.exists(path):
            return False
        if os.path.getsize(path) <= 44:  # header only
            return False
        with wave.open(path, "rb") as w:
            if w.getnframes() <= 0:
                return False
        return True
    except Exception:
        return False


def _wav_duration_seconds(path: str) -> float:
    """Return the playback duration of a WAV file in seconds (best-effort)."""
    try:
        with wave.open(path, "rb") as w:
            frames = w.getnframes()
            rate = w.getframerate()
            if rate > 0 and frames > 0:
                return frames / rate
    except Exception:
        pass
    return 0.0


# --------------------------------------------------------------------------
# Backend implementations
# --------------------------------------------------------------------------

class WindowsTTS:
    """Windows native TTS via PowerShell System.Speech.Synthesis."""

    name = "windows"

    def __init__(self):
        self._available = False
        self._rate = 0          # -10 .. 10
        self._volume = 100      # 0 .. 100
        self._voice_name: Optional[str] = None
        self._proc: Optional[subprocess.Popen] = None
        self._proc_lock = threading.Lock()
        self._probe()

    def _probe(self) -> None:
        try:
            result = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "Add-Type -AssemblyName System.Speech; "
                 "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                 "$s.GetInstalledVoices().Count"],
                capture_output=True, text=True, timeout=15,
            )
            if result.returncode == 0 and result.stdout.strip().isdigit():
                self._available = int(result.stdout.strip()) > 0
        except Exception:
            self._available = False

    @property
    def is_available(self) -> bool:
        return self._available

    def set_rate(self, rate: int) -> None:
        self._rate = max(-10, min(10, int(rate)))

    def set_volume(self, volume: float) -> None:
        volume = max(0.0, min(1.0, float(volume)))
        self._volume = int(volume * 100)

    def list_voices(self) -> List[str]:
        if not self._available:
            return []
        try:
            result = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "Add-Type -AssemblyName System.Speech; "
                 "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                 "$s.GetInstalledVoices() | ForEach-Object { $_.VoiceInfo.Name }"],
                capture_output=True, text=True, timeout=15,
            )
            if result.returncode == 0:
                return [ln.strip() for ln in result.stdout.strip().split("\n") if ln.strip()]
            return []
        except Exception:
            return []

    def list_voices_with_info(self) -> List[dict]:
        """Return list of voices with name, culture, and gender info."""
        if not self._available:
            return []
        try:
            result = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "Add-Type -AssemblyName System.Speech; "
                 "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                 "$s.GetInstalledVoices() | ForEach-Object { "
                 "Write-Host ('{0}|{1}|{2}' -f $_.VoiceInfo.Name, $_.VoiceInfo.Culture, $_.VoiceInfo.Gender) "
                 "}"],
                capture_output=True, text=True, timeout=15,
            )
            if result.returncode == 0:
                voices = []
                for ln in result.stdout.strip().split("\n"):
                    ln = ln.strip()
                    if ln:
                        parts = ln.split("|")
                        if len(parts) >= 3:
                            voices.append({
                                "name": parts[0].strip(),
                                "culture": parts[1].strip(),
                                "gender": parts[2].strip(),
                            })
                return voices
            return []
        except Exception:
            return []

    def has_hindi_voice(self) -> bool:
        """Check if any installed Windows voice supports Hindi (hi-IN)."""
        for voice in self.list_voices_with_info():
            if voice.get("culture", "").lower().startswith("hi"):
                return True
        return False

    def get_hindi_voice_name(self) -> Optional[str]:
        """Return the name of a Hindi voice if available, else None."""
        for voice in self.list_voices_with_info():
            if voice.get("culture", "").lower().startswith("hi"):
                return voice["name"]
        return None

    def get_urdu_arabic_voice_name(self) -> Optional[str]:
        """Return the name of an Urdu/Arabic voice if available, else None."""
        for voice in self.list_voices_with_info():
            culture = voice.get("culture", "").lower()
            if culture.startswith("ur") or culture.startswith("ar"):
                return voice["name"]
        return None

    def set_voice(self, voice_name: str) -> bool:
        if not self._available or not voice_name:
            return False
        for v in self.list_voices():
            if voice_name.lower() in v.lower():
                self._voice_name = v
                return True
        return False

    def _script(self, text: str) -> str:
        # PowerShell requires proper escaping for single quotes within strings
        # To embed a single quote in a PowerShell single-quoted string,
        # we replace it with two single quotes. Additionally, we need to handle
        # line breaks by replacing them with spaces to prevent PowerShell syntax errors.
        escaped = text.replace("'", "''").replace("\r", " ").replace("\n", " ").replace("`", "``")
        parts = [
            "Add-Type -AssemblyName System.Speech",
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer",
        ]
        if self._rate != 0:
            parts.append(f"$s.Rate = {self._rate}")
        parts.append(f"$s.Volume = {self._volume}")
        if self._voice_name:
            parts.append(f"$s.SelectVoice('{self._voice_name.replace(chr(39), chr(39)*2)}')")
        # Ensure the speech text is properly quoted and escaped for PowerShell
        parts.append(f"$s.Speak('{escaped}')")
        parts.append("$s.Dispose()")
        return "; ".join(parts)

    def speak(self, text: str, timeout: int = 60) -> bool:
        if not self._available:
            return False
        try:
            encoded = base64.b64encode(self._script(text).encode("utf-16le")).decode("ascii")
            proc = subprocess.Popen(
                ["powershell", "-NoProfile", "-EncodedCommand", encoded],
            )
            with self._proc_lock:
                self._proc = proc
            try:
                proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                try:
                    proc.kill()
                    proc.wait(timeout=5)
                except Exception:
                    pass
                with self._proc_lock:
                    self._proc = None
                return False
            with self._proc_lock:
                self._proc = None
            return proc.returncode == 0
        except Exception:
            with self._proc_lock:
                self._proc = None
            return False

    def stop(self) -> None:
        """Terminate the active PowerShell speech process promptly."""
        with self._proc_lock:
            proc = self._proc
            self._proc = None
        if proc is None:
            return
        try:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except Exception:
                    proc.kill()
                    try:
                        proc.wait(timeout=5)
                    except Exception:
                        pass
        except Exception:
            pass


class PiperTTS:
    """Hindi neural TTS using the isolated Piper environment via subprocess.

    The model load dominates the cost (~14s for the medium ONNX file) while
    synthesis itself is fast (<1s), so a persistent ``--serve`` process is
    started on first use and reused. If it cannot be started or dies, the
    engine falls back to one-shot subprocess calls.

    Supports multiple voice models via MEUTON_PIPER_MODEL environment variable
    or set_voice() method.
    """

    name = "piper"

    def __init__(self):
        self._rate = 0
        self._volume = 1.0
        self._voice_name: Optional[str] = PIPER_MODEL
        self._proc = None          # persistent helper process
        self._use_server = True    # set False after a start/communication failure
        self._server_started = False
        self._home, self._python, self._script = resolve_piper_paths()
        self._available_models = self._discover_models()
        self._probe()

    def _discover_models(self) -> List[str]:
        """Discover available Piper models in the models directory."""
        models = []
        models_dir = os.path.join(self._home, "models")
        if os.path.exists(models_dir):
            for f in os.listdir(models_dir):
                if f.endswith(".onnx"):
                    model_name = f[:-5]  # remove .onnx
                    if os.path.exists(os.path.join(models_dir, f"{model_name}.onnx.json")):
                        models.append(model_name)
        return models

    def _probe(self) -> None:
        # Available if any model exists
        self._available = (
            os.path.exists(self._python)
            and os.path.exists(self._script)
            and len(self._available_models) > 0
        )

    @property
    def is_available(self) -> bool:
        return self._available

    def set_rate(self, rate: int) -> None:
        """rate -10..10; Piper uses length_scale where >1 is slower."""
        self._rate = max(-10, min(10, int(rate)))

    @property
    def _length_scale(self) -> float:
        # rate > 0 => faster (smaller length_scale)
        if self._rate == 0:
            return 1.0
        return 1.0 / (1.0 + self._rate * 0.1)

    def set_volume(self, volume: float) -> None:
        self._volume = max(0.0, min(1.0, float(volume)))

    def list_voices(self) -> List[str]:
        if not self._available:
            return []
        voices = []
        for model in self._available_models:
            display_name = PIPER_MODELS.get(model, model)
            voices.append(f"{model} ({display_name})")
        return voices

    def set_voice(self, voice_name: str) -> bool:
        if not self._available or not voice_name:
            return False
        # Check if the voice_name matches a known model (by key or display name)
        for model_key, display_name in PIPER_MODELS.items():
            if voice_name.lower() in model_key.lower() or voice_name.lower() in display_name.lower():
                if model_key in self._available_models:
                    self._voice_name = model_key
                    return True
        # Also check if it's an exact model name match
        if voice_name in self._available_models:
            self._voice_name = voice_name
            return True
        return False

    def get_current_model(self) -> str:
        """Return the currently selected model name."""
        return self._voice_name or PIPER_MODEL

    def synthesize(self, text: str, wav_path: str, timeout: int = 90) -> Tuple[bool, str]:
        """Synthesize text into a WAV at ``wav_path``.

        Prefers the persistent helper process; falls back to one-shot mode.
        """
        try:
            parent = os.path.dirname(os.path.abspath(wav_path))
            if parent:
                os.makedirs(parent, exist_ok=True)
        except Exception as e:
            return False, f"failed to create output directory: {e}"

        if self._use_server:
            ok, reason = self._synthesize_via_server(text, wav_path, timeout)
            if ok or self._use_server:
                return ok, reason
            # server gave up -> fall through to one-shot
        return self._synthesize_oneshot(text, wav_path, timeout)

    # -- persistent helper --------------------------------------------------

    def _start_server(self, startup_timeout: int = 120) -> bool:
        """Start the persistent Piper helper and wait until the model is loaded."""
        if self._proc is not None and self._proc.poll() is None:
            return True
        try:
            # Pass the model name as first argument after --serve
            self._proc = subprocess.Popen(
                [self._python, self._script, "--serve", self.get_current_model()],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                bufsize=1,  # line buffered
            )
        except Exception:
            self._proc = None
            self._use_server = False
            return False

        try:
            line = self._proc.stdout.readline()  # blocks until model is ready
        except Exception:
            self._kill_server()
            self._use_server = False
            return False

        if not line:
            self._kill_server()
            self._use_server = False
            return False

        try:
            data = json.loads(line)
            self._server_started = bool(data.get("ready"))
        except Exception:
            self._server_started = False

        if not self._server_started:
            self._kill_server()
            self._use_server = False
            return False
        return True

    def _kill_server(self) -> None:
        proc, self._proc = self._proc, None
        self._server_started = False
        if proc is None:
            return
        try:
            if proc.poll() is None:
                proc.stdin.close()
                proc.wait(timeout=5)
        except Exception:
            pass
        try:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except Exception:
                    pass
        except Exception:
            pass
        try:
            if proc.poll() is None:
                proc.kill()
        except Exception:
            pass

    def _synthesize_via_server(self, text: str, wav_path: str, timeout: int) -> Tuple[bool, str]:
        if not self._start_server():
            return False, "piper server unavailable"

        payload = json.dumps(
            {"text": text, "output_wav": wav_path, "length_scale": self._length_scale},
            ensure_ascii=False,
        )

        try:
            self._proc.stdin.write(payload + "\n")
            self._proc.stdin.flush()
        except Exception as e:
            self._kill_server()
            return False, f"piper server write failed: {e}"

        # A request should be fast once the model is loaded; allow slack.
        wait = max(30, timeout // 2)
        try:
            line = self._proc.stdout.readline()
        except Exception as e:
            self._kill_server()
            self._use_server = False
            return False, f"piper server read failed: {e}"

        if not line:
            self._kill_server()
            self._use_server = False
            return False, "piper server closed the stream"

        try:
            data = json.loads(line)
        except Exception:
            self._kill_server()
            return False, f"piper server returned invalid output: {line.strip()[:200]}"

        if not data.get("ok"):
            return False, f"piper error: {str(data.get('error', 'unknown'))[:200]}"

        if not is_valid_wav(wav_path):
            return False, "piper produced missing or empty WAV"

        return True, "ok"

    # -- one-shot fallback --------------------------------------------------

    def _synthesize_oneshot(self, text: str, wav_path: str, timeout: int) -> Tuple[bool, str]:
        payload = json.dumps(
            {"text": text, "output_wav": wav_path, "length_scale": self._length_scale, "model": self.get_current_model()},
            ensure_ascii=False,
        )
        try:
            result = subprocess.run(
                [self._python, self._script],
                input=payload, capture_output=True, text=True,
                encoding="utf-8", timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return False, "piper subprocess timed out"
        except Exception as e:
            return False, f"piper subprocess failed: {e}"

        stdout = (result.stdout or "").strip()
        try:
            data = json.loads(stdout) if stdout else {}
        except Exception:
            data = {}

        if result.returncode != 0:
            error = data.get("error") or stdout or result.stderr or "unknown error"
            return False, f"piper exit {result.returncode}: {str(error)[:200]}"

        if not data.get("ok"):
            return False, f"piper reported failure: {str(data)[:200]}"

        if not is_valid_wav(wav_path):
            return False, "piper produced missing or empty WAV"

        return True, "ok"

    def stop(self) -> None:
        """Cancel active WAV playback without shutting down the persistent helper.

        The helper process is intentionally left running so repeated utterances
        stay fast. Only the in-progress audio playback is purged.
        """
        try:
            import winsound
            winsound.PlaySound(None, winsound.SND_PURGE)
        except Exception:
            pass

    def shutdown(self) -> None:
        """Terminate the persistent helper process (no lingering processes)."""
        self._kill_server()


# --------------------------------------------------------------------------
# Public engine (unchanged interface)
# --------------------------------------------------------------------------

class TTSEngine:
    """Hybrid TTS engine. Routes Hindi to Piper, other text to Windows."""

    def __init__(self, backend: Optional[str] = None):
        # RLock because _speak_piper() may fall back to _speak_windows()
        # while already holding the lock.
        self._lock = threading.RLock()
        # Lightweight lock for playback state, NOT held during playback.
        self._playback_lock = threading.Lock()
        self._muted = False

        self._backend_name = (backend or TTS_BACKEND or "auto").lower()
        self._windows = WindowsTTS()
        self._piper = PiperTTS()

        # Rate/volume are shared values applied to whichever backend speaks.
        self._rate = 0
        self._volume = 1.0
        self._voice_name: Optional[str] = None

        self._temp_dir: Optional[str] = None
        # Track the current playback WAV so stop() can cancel it and
        # playback cleanup never deletes a file that is still being played.
        self._active_wav: Optional[str] = None

    # -- availability -------------------------------------------------------

    @property
    def is_available(self) -> bool:
        if self._backend_name == "piper":
            return self._piper.is_available or self._windows.is_available
        if self._backend_name == "windows":
            return self._windows.is_available
        return self._windows.is_available or self._piper.is_available

    @property
    def backend_name(self) -> str:
        return self._backend_name

    def describe_backends(self) -> str:
        hindi_info = self.get_hindi_voice_info()
        hindi_str = f"hindi={hindi_info['backend']}:{hindi_info['name']}" if hindi_info else "hindi=unavailable"
        return (
            f"active='{self._backend_name}' "
            f"(piper={'ok' if self._piper.is_available else 'unavailable'}, "
            f"windows={'ok' if self._windows.is_available else 'unavailable'}, "
            f"{hindi_str})"
        )

    # -- mute ---------------------------------------------------------------

    @property
    def is_muted(self) -> bool:
        return self._muted

    def mute(self) -> None:
        self._muted = True

    def unmute(self) -> None:
        self._muted = False

    # -- playback / stop ----------------------------------------------------

    def stop(self) -> None:
        """Stop any audio that is currently playing.

        Must NOT acquire the main speech lock (``_lock``); callers may invoke
        this from another thread while ``speak()`` holds ``_lock`` during
        playback. Only the lightweight ``_playback_lock`` is used to atomically
        clear the active WAV reference.
        """
        # Purge any active winsound playback (Piper WAV playback path).
        try:
            import winsound
            winsound.PlaySound(None, winsound.SND_PURGE)
        except Exception:
            pass
        # Terminate active PowerShell speech process (Windows TTS path).
        self._windows.stop()
        # Clear the active WAV reference; playback thread will detect this
        # and skip its cleanup.
        with self._playback_lock:
            self._active_wav = None

    @property
    def is_speaking(self) -> bool:
        """Return True if TTS audio is currently synthesizing or playing."""
        with self._playback_lock:
            if self._active_wav is not None:
                return True
        with getattr(self._windows, '_proc_lock', threading.Lock()):
            if getattr(self._windows, '_proc', None) is not None:
                return True
        return False

    def wait_for_playback(self, timeout: float = 120.0) -> None:
        """Block until the current async playback finishes or is cancelled.

        Monitors both Piper WAV playback and Windows TTS process execution.
        """
        import time as _time
        deadline = _time.monotonic() + timeout
        while _time.monotonic() < deadline:
            with self._playback_lock:
                wav_active = self._active_wav is not None
            with getattr(self._windows, '_proc_lock', threading.Lock()):
                win_active = getattr(self._windows, '_proc', None) is not None
            if not wav_active and not win_active:
                return
            _time.sleep(0.05)

    # -- settings -----------------------------------------------------------

    def set_rate(self, rate: int) -> None:
        self._rate = max(-10, min(10, int(rate)))
        self._windows.set_rate(self._rate)
        self._piper.set_rate(self._rate)

    def set_volume(self, volume: float) -> None:
        self._volume = max(0.0, min(1.0, float(volume)))
        self._windows.set_volume(self._volume)
        self._piper.set_volume(self._volume)

    def list_voices(self) -> List[str]:
        voices: List[str] = []
        if self._piper.is_available:
            voices.extend(self._piper.list_voices())
        if self._windows.is_available:
            voices.extend(self._windows.list_voices())
        return voices

    def set_voice(self, voice_name: str) -> bool:
        if not voice_name:
            return False
        ok = False
        # Try both backends; each will match against its own voice list
        ok = self._piper.set_voice(voice_name) or ok
        ok = self._windows.set_voice(voice_name) or ok
        if ok:
            self._voice_name = voice_name
        return ok

    def list_voices_with_info(self) -> List[dict]:
        """Return list of all available voices with detailed info (name, culture, gender, backend)."""
        voices: List[dict] = []
        if self._piper.is_available:
            current_model = self._piper.get_current_model()
            display_name = PIPER_MODELS.get(current_model, current_model)
            voices.append({"name": f"{current_model} ({display_name})", "culture": "hi-IN", "gender": "neutral", "backend": "piper"})
        if self._windows.is_available:
            for v in self._windows.list_voices_with_info():
                v["backend"] = "windows"
                voices.append(v)
        return voices

    def has_hindi_voice(self) -> bool:
        """Check if any backend has a Hindi voice available."""
        if self._piper.is_available:
            return True
        return self._windows.has_hindi_voice()

    def get_hindi_voice_info(self) -> Optional[dict]:
        """Return info about the available Hindi voice."""
        if self._piper.is_available:
            current_model = self._piper.get_current_model()
            display_name = PIPER_MODELS.get(current_model, current_model)
            return {"name": f"{current_model} ({display_name})", "culture": "hi-IN", "gender": "neutral", "backend": "piper"}
        hindi_name = self._windows.get_hindi_voice_name()
        if hindi_name:
            for v in self._windows.list_voices_with_info():
                if v["name"] == hindi_name:
                    v["backend"] = "windows"
                    return v
        return None

    # -- routing ------------------------------------------------------------

    def _select_backend(self, text: str) -> Tuple[object, str]:
        """Return (backend, reason). Falls back to Windows when forced backend is unusable."""
        if self._backend_name == "windows":
            if self._windows.is_available:
                return self._windows, "forced windows"
            if self._piper.is_available:
                return self._piper, "windows unavailable, fell back to piper"
            return self._windows, "windows unavailable"

        if self._backend_name == "piper":
            if self._piper.is_available:
                return self._piper, "forced piper"
            if self._windows.is_available:
                return self._windows, "piper unavailable, fell back to windows"
            return self._piper, "piper unavailable"

        # auto
        if detect_hindi(text):
            if self._piper.is_available:
                return self._piper, "hindi script detected, piper"
            if self._windows.has_hindi_voice():
                return self._windows, "hindi script detected, windows hindi voice"
        if detect_urdu_arabic(text):
            if self._windows.is_available:
                ua_name = self._windows.get_urdu_arabic_voice_name()
                if ua_name:
                    self._windows.set_voice(ua_name)
                    return self._windows, "urdu/arabic script detected, windows urdu/arabic voice"
                return self._windows, "urdu/arabic script detected, windows default voice (no ur/ar voice installed)"
        if self._windows.is_available:
            return self._windows, "non-hindi text, windows"
        if self._piper.is_available:
            return self._piper, "windows unavailable, fell back to piper"
        return self._windows, "no backend available"

    # -- speaking -----------------------------------------------------------

    def speak(self, text: str) -> bool:
        if self._muted:
            return False
        if not text or not text.strip():
            return False

        backend, _reason = self._select_backend(text)
        if not backend.is_available:
            return False

        if backend is self._piper:
            return self._speak_piper(text)
        return self._speak_windows(text, backend)

    def _speak_piper(self, text: str) -> bool:
        with self._lock:
            temp_dir = self._ensure_temp_dir()
            wav_path = os.path.join(temp_dir, f"meuton_tts_{os.getpid()}_{threading.get_ident()}.wav")
            ok, reason = self._piper.synthesize(text, wav_path)
            if not ok:
                print(f"[TTS] Piper failed ({reason}); falling back to Windows voice.")
                return self._speak_windows(text, self._windows)

            # Register the WAV for interruptible playback (no lock held
            # during actual playback, so stop() can cancel it).
            with self._playback_lock:
                self._active_wav = wav_path

            result = self._play_wav_async(wav_path)
            if not result:
                # Playback failed to start; clean up immediately.
                with self._playback_lock:
                    if self._active_wav == wav_path:
                        self._active_wav = None
                self._remove_file(wav_path)
            return result

    def _speak_windows(self, text: str, backend: WindowsTTS) -> bool:
        with self._lock:
            return backend.speak(text)

    def _play_wav_async(self, wav_path: str) -> bool:
        """Play a WAV asynchronously and spawn a monitor thread.

        Uses ``SND_ASYNC`` so the caller is not blocked. A daemon thread
        waits either for natural playback completion (detected via the WAV
        duration from the header) or for ``stop()`` to purge the sound
        (detected via ``_active_wav`` being cleared). The WAV file is
        removed only after playback has definitively stopped, so a newer
        utterance's WAV is never touched.
        """
        try:
            import winsound
        except Exception as e:
            print(f"[TTS] winsound unavailable ({e}); cannot play audio.")
            return False
        if not is_valid_wav(wav_path):
            print("[TTS] playback skipped: WAV file invalid or missing.")
            return False
        try:
            flags = winsound.SND_FILENAME | winsound.SND_ASYNC
            winsound.PlaySound(wav_path, flags)
        except Exception as e:
            print(f"[TTS] playback failed: {e}")
            return False

        duration = _wav_duration_seconds(wav_path)

        def _monitor(path: str, dur: float) -> None:
            """Wait for playback to finish, then clean up the WAV."""
            import time as _time
            # Wait for either natural completion (duration elapsed) or
            # cancellation (stop() clears _active_wav).
            deadline = _time.monotonic() + dur + 5  # +5s safety margin
            while _time.monotonic() < deadline:
                with self._playback_lock:
                    if self._active_wav != path:
                        # Cleared by stop() — playback purged.
                        break
                _time.sleep(0.1)
            # Playback finished or was purged — safe to clean up this WAV.
            with self._playback_lock:
                if self._active_wav == path:
                    self._active_wav = None
            self._remove_file(path)

        threading.Thread(target=_monitor, args=(wav_path, duration), daemon=True).start()
        return True

    def speak_async(self, text: str) -> Optional[threading.Thread]:
        if self._muted:
            return None
        if not text or not text.strip():
            return None
        thread = threading.Thread(target=self.speak, args=(text,), daemon=True)
        thread.start()
        return thread

    def speak_greeting(self) -> bool:
        """Speak the configured greeting (Hindi by default)."""
        return self.speak(GREETING_TEXT)

    # -- helpers ------------------------------------------------------------

    def _ensure_temp_dir(self) -> str:
        if self._temp_dir and os.path.isdir(self._temp_dir):
            return self._temp_dir
        base = _env("MEUTON_TTS_TEMP", "")
        if base:
            os.makedirs(base, exist_ok=True)
            self._temp_dir = base
        else:
            self._temp_dir = tempfile.mkdtemp(prefix="meuton_tts_")
        return self._temp_dir

    @staticmethod
    def _remove_file(path: str) -> None:
        try:
            if os.path.exists(path):
                os.remove(path)
        except Exception:
            pass

    def cleanup(self) -> None:
        """Stop audio, shut down the Piper helper, and remove temp WAV files."""
        self.stop()
        self._piper.shutdown()
        if self._temp_dir and os.path.isdir(self._temp_dir):
            try:
                for entry in os.listdir(self._temp_dir):
                    if entry.lower().endswith(".wav"):
                        self._remove_file(os.path.join(self._temp_dir, entry))
                os.rmdir(self._temp_dir)
            except Exception:
                pass
            self._temp_dir = None


_tts: Optional[TTSEngine] = None


def get_tts() -> TTSEngine:
    global _tts
    if _tts is None:
        _tts = TTSEngine()
    return _tts


def reset_tts() -> None:
    global _tts
    if _tts is not None:
        _tts.stop()
        _tts.cleanup()
    _tts = None