"""
MEUTON Whisper Upgrade Verification Tests

Verifies the base → small model upgrade across all configuration layers:
1. .env and .env.example consistency
2. Environment variable loading
3. Python fallback defaults
4. VoiceEngine resolved configuration
5. No hardcoded 'base' or 'tiny' overrides remaining
6. Existing voice pipeline (wake-word, normalization, multilingual) intact
"""

import sys
import os
import re
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Ensure .env is loaded before any test
from dotenv import load_dotenv
load_dotenv(override=True)


# ─── 1. Configuration file checks ───────────────────────────────────────

def test_env_file_has_small():
    """Verify .env contains MEUTON_STT_MODEL=small."""
    env_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"
    )
    content = open(env_path, encoding="utf-8").read()
    # Match the active (uncommented) setting
    match = re.search(r"^MEUTON_STT_MODEL\s*=\s*(\S+)", content, re.MULTILINE)
    assert match is not None, ".env does not contain MEUTON_STT_MODEL"
    assert match.group(1) == "small", (
        f".env has MEUTON_STT_MODEL={match.group(1)}, expected 'small'"
    )


def test_env_example_has_small():
    """Verify .env.example contains MEUTON_STT_MODEL=small."""
    env_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        ".env.example",
    )
    content = open(env_path, encoding="utf-8").read()
    match = re.search(r"^MEUTON_STT_MODEL\s*=\s*(\S+)", content, re.MULTILINE)
    assert match is not None, ".env.example does not contain MEUTON_STT_MODEL"
    assert match.group(1) == "small", (
        f".env.example has MEUTON_STT_MODEL={match.group(1)}, expected 'small'"
    )


# ─── 2. Environment variable loading ────────────────────────────────────

def test_env_variable_loaded():
    """Verify os.getenv reads 'small' from the loaded .env."""
    value = os.getenv("MEUTON_STT_MODEL")
    assert value == "small", (
        f"os.getenv('MEUTON_STT_MODEL') returned '{value}', expected 'small'"
    )


# ─── 3. Python fallback defaults ────────────────────────────────────────

def test_voice_py_fallback_is_small():
    """Verify core/voice.py fallback default is 'small', not 'base' or 'tiny'."""
    voice_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "core", "voice.py",
    )
    content = open(voice_path, encoding="utf-8").read()
    # Find the os.getenv fallback in VoiceEngine.__init__
    match = re.search(
        r'os\.getenv\(\s*["\']MEUTON_STT_MODEL["\']\s*,\s*["\'](\w+)["\']\s*\)',
        content,
    )
    assert match is not None, "Could not find MEUTON_STT_MODEL getenv in voice.py"
    assert match.group(1) == "small", (
        f"voice.py fallback is '{match.group(1)}', expected 'small'"
    )


def test_main_py_fallback_is_small():
    """Verify main.py fallback default is 'small', not 'base' or 'tiny'."""
    main_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "main.py",
    )
    content = open(main_path, encoding="utf-8").read()
    # Find the VoiceEngine instantiation line
    match = re.search(
        r'os\.getenv\(\s*["\']MEUTON_STT_MODEL["\']\s*,\s*["\'](\w+)["\']\s*\)',
        content,
    )
    assert match is not None, "Could not find MEUTON_STT_MODEL getenv in main.py"
    assert match.group(1) == "small", (
        f"main.py fallback is '{match.group(1)}', expected 'small'"
    )


# ─── 4. VoiceEngine resolved configuration ──────────────────────────────

def test_voice_engine_resolves_small():
    """VoiceEngine() should resolve model_size to 'small'."""
    from core.voice import VoiceEngine
    engine = VoiceEngine()
    assert engine.model_size == "small", (
        f"VoiceEngine().model_size is '{engine.model_size}', expected 'small'"
    )


def test_voice_engine_explicit_override():
    """VoiceEngine(model_size='medium') should respect the explicit argument."""
    from core.voice import VoiceEngine
    engine = VoiceEngine(model_size="medium")
    assert engine.model_size == "medium"


def test_voice_engine_env_override():
    """VoiceEngine should respect MEUTON_STT_MODEL from environment."""
    from core.voice import VoiceEngine
    with patch.dict(os.environ, {"MEUTON_STT_MODEL": "tiny"}):
        engine = VoiceEngine()
    assert engine.model_size == "tiny", (
        f"Expected 'tiny' from env override, got '{engine.model_size}'"
    )


# ─── 5. No stale hardcoded defaults ─────────────────────────────────────

def test_no_hardcoded_base_or_tiny_defaults():
    """Scan all .py files for stale MEUTON_STT_MODEL defaults of 'base' or 'tiny'."""
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    stale_pattern = re.compile(
        r'os\.getenv\(\s*["\']MEUTON_STT_MODEL["\']\s*,\s*["\'](base|tiny)["\']\s*\)'
    )
    violations = []
    for root, dirs, files in os.walk(project_root):
        # Skip virtual environments and caches
        dirs[:] = [d for d in dirs if d not in (".venv", "__pycache__", ".git", ".kilo")]
        for fname in files:
            if not fname.endswith(".py"):
                continue
            fpath = os.path.join(root, fname)
            try:
                content = open(fpath, encoding="utf-8").read()
            except (UnicodeDecodeError, PermissionError):
                continue
            for m in stale_pattern.finditer(content):
                violations.append(f"{fpath}: fallback='{m.group(1)}'")
    assert not violations, (
        "Found stale MEUTON_STT_MODEL defaults:\n" + "\n".join(violations)
    )


# ─── 6. Device and compute type ─────────────────────────────────────────

def test_whisper_model_init_uses_cpu_int8():
    """Verify WhisperModel is initialized with device='cpu' and compute_type='int8'."""
    import inspect
    from core.voice import VoiceEngine
    source = inspect.getsource(VoiceEngine.load_model)
    assert 'device="cpu"' in source or "device='cpu'" in source, (
        "load_model does not set device='cpu'"
    )
    assert 'compute_type="int8"' in source or "compute_type='int8'" in source, (
        "load_model does not set compute_type='int8'"
    )


# ─── 7. Existing voice pipeline integrity ───────────────────────────────

def test_wake_phrase_constant():
    """WAKE_PHRASE is still the expected value."""
    from core.voice import WAKE_PHRASE
    assert WAKE_PHRASE == "wake up, meuton"


def test_normalize_text_variants():
    """Name normalization handles known variants."""
    from core.voice import VoiceEngine
    assert VoiceEngine.normalize_text("wake up meuton open Google") == "Wake up, Meuton open Google"
    assert VoiceEngine.normalize_text("hey mewton") == "Hey Meuton"
    assert VoiceEngine.normalize_text("mouton is cool") == "Meuton is cool"


def test_wake_detection_with_command():
    """Wake phrase + command detected correctly via listen_with_wake."""
    from core.voice import VoiceEngine, VoiceResult
    engine = VoiceEngine()
    engine.listen_result = MagicMock(
        return_value=VoiceResult(
            text="Wake up, Meuton what time is it", language="en"
        )
    )
    result = engine.listen_with_wake()
    assert result.woken is True
    assert result.command == "what time is it"


def test_wake_detection_alone():
    """Wake phrase alone is detected with no command."""
    from core.voice import VoiceEngine, VoiceResult
    engine = VoiceEngine()
    engine.listen_result = MagicMock(
        return_value=VoiceResult(text="Wake up, Meuton", language="en")
    )
    result = engine.listen_with_wake()
    assert result.woken is True
    assert result.command is None


def test_unrelated_speech_not_waking():
    """Random speech does not trigger wake."""
    from core.voice import VoiceEngine, VoiceResult
    engine = VoiceEngine()
    engine.listen_result = MagicMock(
        return_value=VoiceResult(text="what is the weather", language="en")
    )
    result = engine.listen_with_wake()
    assert result.woken is False


def test_transcribe_handles_empty_audio():
    """transcribe_audio returns error for empty input."""
    from core.voice import VoiceEngine
    engine = VoiceEngine()
    result = engine.transcribe_audio(None)
    assert result.text == ""
    assert result.error is not None


def test_multilingual_language_param_passthrough():
    """VoiceEngine.transcribe_audio accepts language=None for auto-detection."""
    from core.voice import VoiceEngine
    import numpy as np
    engine = VoiceEngine()
    # Don't actually load model — just verify the method signature
    import inspect
    sig = inspect.signature(engine.transcribe_audio)
    assert "language" in sig.parameters
    default = sig.parameters["language"].default
    assert default is None, (
        f"transcribe_audio language default is {default}, expected None"
    )


def test_voice_result_dataclass():
    """VoiceResult has all expected fields."""
    from core.voice import VoiceResult
    r = VoiceResult(text="hello", language="en", language_probability=0.95, duration=2.0)
    assert r.text == "hello"
    assert r.language == "en"
    assert r.error is None


def test_phase5_gui_loads_dotenv():
    """Verify phase5_gui.py contains load_dotenv() call."""
    gui_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "phase5_gui.py",
    )
    content = open(gui_path, encoding="utf-8").read()
    assert "load_dotenv" in content, "phase5_gui.py does not import/call load_dotenv"
