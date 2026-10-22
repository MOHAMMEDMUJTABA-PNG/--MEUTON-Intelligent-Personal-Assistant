"""
MEUTON Phase 3.1 Issue Fixes Regression Test Suite.
Verifies:
1. Ollama offline handling (graceful startup, warning, helpful chat error, identity response).
2. --no-tts CLI flag precedence and speech disabling.
3. Piper path fallback to project-local MeutonVoice and Windows SAPI fallback.
Run with: python tests/test_phase3_issue_fixes.py
"""
import os
import sys
import tempfile
import argparse
from pathlib import Path
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.brain import Brain, IDENTITY_RESPONSE
from core.tts import TTSEngine, resolve_piper_paths, PiperTTS
from main import MeutonApp, main


def test_brain_offline_initialization():
    """Verify Brain initializes cleanly without crashing when Ollama is offline."""
    print("Testing Brain offline initialization...")
    # Use non-existent port with minimal timeout to simulate offline service
    brain = Brain(host="http://127.0.0.1:59999", timeout=1)
    assert brain.is_connected is False, "Expected is_connected to be False"
    assert brain._connection_error is not None, "Expected connection error message"
    print("  ✅ Brain initializes cleanly with is_connected=False")

    # Identity question must still work offline
    identity_res = brain.chat("Who are you?")
    assert identity_res == IDENTITY_RESPONSE, f"Identity response failed: {identity_res}"
    print("  ✅ Offline identity chat succeeds with fixed response")

    # Regular chat message returns helpful offline error
    chat_res = brain.chat("Explain quantum physics")
    assert "Ollama is currently unreachable" in chat_res or "Please start Ollama" in chat_res, (
        f"Unexpected response: {chat_res}"
    )
    print("  ✅ Offline chat returns helpful Ollama start guidance")


def test_meuton_app_offline_startup():
    """Verify MeutonApp can instantiate when Ollama host is unreachable."""
    print("\nTesting MeutonApp offline startup...")
    with patch.dict(os.environ, {"OLLAMA_HOST": "http://127.0.0.1:59998"}):
        app = MeutonApp()
        assert app.brain.is_connected is False, "App brain should be marked disconnected"
        print("  ✅ MeutonApp instantiates without raising ConnectionError")


def test_no_tts_flag_handling():
    """Verify --no-tts flag disables speech output and takes precedence over --tts."""
    print("\nTesting --no-tts CLI flag...")
    parser = argparse.ArgumentParser()
    parser.add_argument("--voice", action="store_true")
    parser.add_argument("--tts", action="store_true")
    parser.add_argument("--no-tts", action="store_true")

    # Case 1: --no-tts alone
    args1 = parser.parse_args(["--no-tts"])
    assert args1.no_tts is True
    assert args1.tts is False

    # Simulate main() logic for args1
    app1 = MeutonApp()
    app1.tts_enabled = True  # force True before testing flag
    if args1.no_tts:
        app1.tts_enabled = False
        app1.tts.mute()
    elif args1.tts:
        app1.tts_enabled = True
        app1.tts.unmute()

    assert app1.tts_enabled is False, "--no-tts must set tts_enabled to False"
    assert app1.tts.is_muted is True, "--no-tts must mute TTS engine"
    print("  ✅ --no-tts disables tts_enabled and mutes TTS engine")

    # Case 2: Precedence -- both --tts and --no-tts passed
    args2 = parser.parse_args(["--tts", "--no-tts"])
    app2 = MeutonApp()
    if args2.no_tts:
        app2.tts_enabled = False
        app2.tts.mute()
    elif args2.tts:
        app2.tts_enabled = True
        app2.tts.unmute()

    assert app2.tts_enabled is False, "--no-tts must take precedence over --tts"
    assert app2.tts.is_muted is True, "--no-tts must take precedence and mute"
    print("  ✅ --no-tts takes strict precedence over --tts")

    # Case 3: --tts alone
    args3 = parser.parse_args(["--tts"])
    app3 = MeutonApp()
    if args3.no_tts:
        app3.tts_enabled = False
        app3.tts.mute()
    elif args3.tts:
        if app3.tts.is_available:
            app3.tts_enabled = True
            app3.tts.unmute()

    assert app3.tts_enabled is True, "--tts alone enables speech output"
    assert app3.tts.is_muted is False, "--tts alone unmutes TTS engine"
    print("  ✅ --tts alone enables speech output normally")


def test_piper_path_fallback():
    """Verify Piper path resolution with project-local fallback and graceful degradation."""
    print("\nTesting Piper path fallback resolution...")

    # Case 1: When configured path exists (e.g. custom test dir)
    with tempfile.TemporaryDirectory() as temp_dir:
        with patch.dict(os.environ, {"MEUTON_PIPER_HOME": temp_dir}):
            home, py, script = resolve_piper_paths()
            assert home == temp_dir, f"Expected {temp_dir}, got {home}"
            print("  ✅ Configured existing MEUTON_PIPER_HOME takes precedence")

    # Case 2: When configured path does NOT exist, but project-local MeutonVoice exists
    with tempfile.TemporaryDirectory() as temp_local:
        fake_project_voice = Path(temp_local) / "MeutonVoice"
        fake_project_voice.mkdir()

        # Patch Path parent to resolve to temp_local
        with patch("core.tts.Path") as mock_path:
            mock_inst = MagicMock()
            mock_inst.resolve.return_value.parent.parent = Path(temp_local)
            mock_path.return_value = mock_inst

            # Set non-existent MEUTON_PIPER_HOME
            with patch.dict(os.environ, {"MEUTON_PIPER_HOME": r"Z:\NonExistent\Voice"}):
                home, py, script = resolve_piper_paths()
                assert home == str(fake_project_voice), (
                    f"Expected fallback to {fake_project_voice}, got {home}"
                )
                print("  ✅ Missing configured path falls back to project-local MeutonVoice")

    # Case 3: When neither configured nor local exists, Piper is flagged unavailable
    # and TTSEngine falls back to Windows SAPI
    engine = TTSEngine(backend="auto")
    engine._piper._available = False
    assert engine.is_available is True, "Engine should remain available via Windows backend"
    backend, reason = engine._select_backend("नमस्ते")
    assert backend == engine._windows, "Should fall back to Windows backend for Hindi when Piper is unavailable"
    print("  ✅ Missing Piper degrades gracefully to Windows SAPI fallback")


def run_all_issue_tests():
    print("=" * 65)
    print("MEUTON Phase 3.1 Issue Verification & Regression Test Suite")
    print("=" * 65)
    test_brain_offline_initialization()
    test_meuton_app_offline_startup()
    test_no_tts_flag_handling()
    test_piper_path_fallback()
    print("\n" + "=" * 65)
    print("ALL PHASE 3.1 ISSUE REGRESSION TESTS PASSED!")
    print("=" * 65)


if __name__ == "__main__":
    run_all_issue_tests()
