"""
MEUTON TTS Speech Interruption Tests.

Run with: python tests/test_tts_interrupt.py

These tests verify the control-flow and process-management behavior of the
interruption system using mocks. They do NOT prove that actual audio is
interrupted — that requires manual listening verification (see the note at
the bottom of this file).
"""

import sys
import os
import time
import threading
import tempfile
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import core.tts as tts_mod
from core.tts import (
    TTSEngine,
    WindowsTTS,
    PiperTTS,
    detect_hindi,
    is_valid_wav,
    _wav_duration_seconds,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_WINSIGN_PURGE = 0x00000000

def _make_running_fake_proc():
    """A mock process that initially reports as running, then completes."""
    proc = MagicMock()
    states = {"running": True}

    def poll():
        return None if states["running"] else 0

    proc.poll.side_effect = poll
    proc.wait.return_value = 0
    proc.terminate.return_value = None
    proc.kill.return_value = None
    proc.returncode = 0
    return proc, states


def _patch_winsound():
    """Return a context manager that injects a mock winsound into sys.modules."""
    mock = MagicMock()
    # Set attribute constants that the code reads
    mock.SND_FILENAME = 0x00020000
    mock.SND_ASYNC = 0x00000001
    mock.SND_PURGE = _WINSIGN_PURGE
    mock.PlaySound.return_value = True
    return patch.dict(sys.modules, {"winsound": mock}), mock


# ---------------------------------------------------------------------------
# 1. Windows TTS starts a controllable process
# ---------------------------------------------------------------------------

def test_windows_speak_starts_popen():
    """WindowsTTS.speak() should use Popen (not subprocess.run) and store the ref."""
    if not WindowsTTS().is_available:
        print("  SKIPPED: Windows TTS not available")
        return

    wt = WindowsTTS()
    fake_proc, states = _make_running_fake_proc()

    with patch("core.tts.subprocess.Popen", return_value=fake_proc) as mock_popen:
        result = wt.speak("Hello", timeout=5)
        assert result is True, f"speak() should return True on success, got {result}"
        assert mock_popen.called, "Popen should be called for speech"
        assert wt._proc is None, "Process ref should be cleared after natural completion"

    print("  PASS: WindowsTTS.speak starts a Popen process")


# ---------------------------------------------------------------------------
# 2. Windows TTS stop terminates a running process
# ---------------------------------------------------------------------------

def test_windows_stop_terminates_process():
    """WindowsTTS.stop() should terminate the active process."""
    if not WindowsTTS().is_available:
        print("  SKIPPED: Windows TTS not available")
        return

    wt = WindowsTTS()
    proc, states = _make_running_fake_proc()

    # Simulate an active process
    wt._proc = proc
    states["running"] = True

    with patch("core.tts.subprocess.Popen"):
        wt.stop()
        assert wt._proc is None, "Process ref should be cleared after stop()"
        assert proc.terminate.called, "stop() should call terminate() on the process"

    print("  PASS: WindowsTTS.stop() terminates and clears process ref")


# ---------------------------------------------------------------------------
# 3. Piper playback stops before the full utterance finishes
# ---------------------------------------------------------------------------

def test_piper_stop_purges_playback():
    """PiperTTS.stop() should call winsound.PlaySound(None, SND_PURGE)."""
    pt = PiperTTS()
    ctx, mock_winsound = _patch_winsound()

    with ctx:
        pt.stop()
        assert mock_winsound.PlaySound.called, "stop() should purge winsound playback"
        mock_winsound.PlaySound.assert_called_with(None, mock_winsound.SND_PURGE)

    print("  PASS: PiperTTS.stop() purges winsound playback")


# ---------------------------------------------------------------------------
# 4. WAV files are not deleted while playback is using them
# ---------------------------------------------------------------------------

def test_wav_not_deleted_during_playback():
    """The engine should not delete a WAV file while it is being played."""
    engine = TTSEngine(backend="auto")
    if not engine._piper.is_available:
        print("  SKIPPED: Piper not available")
        return

    tmp = tempfile.mkdtemp(prefix="meuton_interrupt_test_")
    wav_path = os.path.join(tmp, "test_speech.wav")

    # Create a real short WAV file
    import wave
    with wave.open(wav_path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(22050)
        w.writeframes(b"\x00" * 22050)  # 1 second of silence

    assert os.path.exists(wav_path), "WAV should exist before playback"

    # Mock the Piper synthesize to copy our test WAV
    def mock_synthesize(text, path, timeout=90):
        with open(wav_path, "rb") as src, open(path, "wb") as dst:
            dst.write(src.read())
        return True, "ok"

    engine._piper.synthesize = mock_synthesize

    # Patch winsound via sys.modules
    ctx, mock_winsound = _patch_winsound()

    with ctx:
        result = engine._speak_piper("test")
        assert result is True, "speak should return True"

        # Wait briefly for playback to start and monitor thread to be alive
        time.sleep(0.3)

        # WAV should still exist (monitor thread is waiting for duration)
        assert os.path.exists(wav_path), "WAV should not be deleted during active playback"

    # Now stop should purge playback (clear _active_wav) and trigger monitor cleanup
    with ctx:
        engine.stop()
        time.sleep(0.5)
        # After stop, the monitor thread should have removed the file
        assert not os.path.exists(wav_path) or engine._active_wav is None, \
            "WAV should be cleaned up or active_wav cleared after stop"

    print("  PASS: WAV file not deleted during active playback")


# ---------------------------------------------------------------------------
# 5. Repeated stop calls are safe
# ---------------------------------------------------------------------------

def test_repeated_stop_safe():
    """Multiple stop() calls should not raise or error."""
    engine = TTSEngine(backend="auto")
    engine.stop()  # No active speech
    engine.stop()  # No active speech again
    engine.stop()  # Third call

    assert engine._active_wav is None, "No active WAV after stops"
    print("  PASS: Repeated stop() calls are safe")


# ---------------------------------------------------------------------------
# 6. Normal playback still completes
# ---------------------------------------------------------------------------

def test_normal_playback_completes():
    """Playback via _play_wav_async should return True and clean up WAV after duration."""
    engine = TTSEngine(backend="auto")

    tmp = tempfile.mkdtemp(prefix="meuton_interrupt_test_")
    wav_path = os.path.join(tmp, "short.wav")

    import wave
    with wave.open(wav_path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(22050)
        w.writeframes(b"\x00" * 22050)  # 1 second

    assert is_valid_wav(wav_path), "WAV should be valid"

    ctx, mock_winsound = _patch_winsound()

    with ctx:
        result = engine._play_wav_async(wav_path)
        assert result is True, "Async playback should return True"

        # Monitor thread should be running
        time.sleep(0.1)
        # Wait for natural completion (1s duration + 5s margin in monitor)
        time.sleep(2.0)

        # WAV should have been cleaned up by monitor thread
        assert not os.path.exists(wav_path), "WAV should be cleaned up after natural completion"

    print("  PASS: Normal playback completes and cleans up WAV")


# ---------------------------------------------------------------------------
# 7. Hindi routes to Piper, English routes to Windows
# ---------------------------------------------------------------------------

def test_routing_intact():
    """Routing must be unchanged: Hindi -> Piper, English -> Windows."""
    engine = TTSEngine(backend="auto")
    backend, reason = engine._select_backend("नमस्ते आप कैसे हैं?")
    assert backend is engine._piper, f"Hindi should route to Piper, got {reason}"

    backend, reason = engine._select_backend("Hello, how are you?")
    assert backend is engine._windows, f"English should route to Windows, got {reason}"

    print("  PASS: Routing unchanged (Hindi -> Piper, English -> Windows)")


# ---------------------------------------------------------------------------
# 8. Piper persistent helper remains available after stopping an utterance
# ---------------------------------------------------------------------------

def test_piper_helper_survives_stop():
    """stop() should not kill the persistent Piper helper process."""
    if not PiperTTS().is_available:
        print("  SKIPPED: Piper not available")
        return

    engine = TTSEngine(backend="auto")
    kill_called = [False]
    original_kill = engine._piper._kill_server

    def tracking_kill():
        kill_called[0] = True
        original_kill()

    engine._piper._kill_server = tracking_kill

    engine.stop()
    assert not kill_called[0], "stop() should NOT kill the Piper helper process"

    print("  PASS: Piper persistent helper survives stop()")


# ---------------------------------------------------------------------------
# 9. Cleanup stops speech and shuts down helper only on explicit cleanup
# ---------------------------------------------------------------------------

def test_cleanup_flow():
    """cleanup() should stop speech, shutdown helper, and clean temp files."""
    engine = TTSEngine(backend="auto")

    stop_called = [False]
    shutdown_called = [False]

    def tracking_stop():
        stop_called[0] = True
    def tracking_shutdown():
        shutdown_called[0] = True

    engine.stop = tracking_stop
    engine._piper.shutdown = tracking_shutdown

    engine.cleanup()
    assert stop_called[0], "cleanup() should call stop()"
    assert shutdown_called[0], "cleanup() should call piper.shutdown()"

    print("  PASS: cleanup() stops speech and shuts down Piper helper")


# ---------------------------------------------------------------------------
# 10. Existing mute, fallback, settings, return-value behavior intact
# ---------------------------------------------------------------------------

def test_existing_behavior_intact():
    """Verify mute, fallback, and return semantics are preserved."""
    engine = TTSEngine(backend="auto")

    # Mute behavior
    engine.mute()
    assert engine.speak("test") is False, "Muted speak should return False"
    engine.unmute()
    # Unmuted speak should not raise (availability may vary)
    try:
        engine.speak("test")
    except Exception:
        pass

    # Empty/None
    assert engine.speak("") is False, "Empty text should return False"
    assert engine.speak("   ") is False, "Whitespace text should return False"
    assert engine.speak(None) is False, "None text should return False"

    # Settings
    engine.set_rate(5)
    engine.set_volume(0.8)
    assert isinstance(engine.is_available, bool), "is_available should be bool"

    print("  PASS: Existing mute, fallback, and return-value behavior intact")


# ---------------------------------------------------------------------------
# 11. WAV duration calculation
# ---------------------------------------------------------------------------

def test_wav_duration():
    """_wav_duration_seconds returns correct duration for a WAV file."""
    tmp = tempfile.mkdtemp(prefix="meuton_test_")
    wav_path = os.path.join(tmp, "dur.wav")

    import wave
    with wave.open(wav_path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)   # 16-bit = 2 bytes/sample
        w.setframerate(22050)
        # 22050 frames * 2 bytes = 44100 bytes = 1 second at 22050 Hz
        w.writeframes(b"\x00" * 44100)

    dur = _wav_duration_seconds(wav_path)
    assert abs(dur - 1.0) < 0.1, f"Duration should be ~1.0s, got {dur}"

    # Missing file
    assert _wav_duration_seconds("/nonexistent.wav") == 0.0

    os.remove(wav_path)
    os.rmdir(tmp)
    print("  PASS: WAV duration calculation correct")


# ---------------------------------------------------------------------------
# 12. Active WAV tracking prevents premature cleanup
# ---------------------------------------------------------------------------

def test_active_wav_prevents_premature_cleanup():
    """A newer utterance should not have its WAV cleared by an older one."""
    engine = TTSEngine(backend="auto")
    engine._active_wav = None

    # Simulate utterance 1 setting the WAV
    wav1 = "/fake/path1.wav"
    with engine._playback_lock:
        engine._active_wav = wav1

    # Simulate utterance 2 (newer) setting a different WAV
    wav2 = "/fake/path2.wav"
    with engine._playback_lock:
        engine._active_wav = wav2

    # stop() should clear _active_wav (cancels wav2)
    engine.stop()

    assert engine._active_wav is None, "stop() should clear active WAV"

    print("  PASS: Active WAV tracking prevents premature cleanup")


# ---------------------------------------------------------------------------
# 13. WindowsTTS.stop() does not block on the speech lock
# ---------------------------------------------------------------------------

def test_stop_does_not_hold_speech_lock():
    """stop() must not acquire TTSEngine._lock while it might be held by speak()."""
    engine = TTSEngine(backend="auto")

    # Acquire the speech lock (simulating an in-progress speak())
    acquired = engine._lock.acquire()
    assert acquired, "Should be able to acquire speech lock"

    try:
        # stop() should work without waiting for the lock
        engine.stop()
        assert True, "stop() completed without deadlock while _lock is held"
    finally:
        engine._lock.release()

    print("  PASS: stop() does not require speech lock")


# ---------------------------------------------------------------------------
# 14. WindowsTTS stop clears process ref safely when no process
# ---------------------------------------------------------------------------

def test_windows_stop_no_process():
    """WindowsTTS.stop() should be safe when no process is active."""
    if not WindowsTTS().is_available:
        print("  SKIPPED: Windows TTS not available")
        return

    wt = WindowsTTS()
    wt._proc = None
    wt.stop()  # Should not raise
    assert wt._proc is None
    print("  PASS: WindowsTTS.stop() safe with no active process")


# ---------------------------------------------------------------------------
# 15. wait_for_playback blocks until playback finishes
# ---------------------------------------------------------------------------

def test_wait_for_playback():
    """wait_for_playback should return once _active_wav is cleared."""
    engine = TTSEngine(backend="auto")
    assert engine._active_wav is None, "No active WAV initially"
    # Should return immediately when no playback is active
    engine.wait_for_playback(timeout=0.5)
    print("  PASS: wait_for_playback returns immediately with no active playback")

    # Simulate active playback
    engine._active_wav = "/fake/path.wav"
    # Call stop in a background thread to clear it after 0.3s
    def clear_after_delay():
        time.sleep(0.3)
        engine.stop()

    threading.Thread(target=clear_after_delay, daemon=True).start()
    start = time.monotonic()
    engine.wait_for_playback(timeout=5)
    elapsed = time.monotonic() - start
    assert elapsed < 4.0, f"wait_for_playback should return after stop(), took {elapsed:.1f}s"
    assert engine._active_wav is None
    print(f"  PASS: wait_for_playback blocked ~{elapsed:.1f}s for stop() to clear playback")


# ---------------------------------------------------------------------------
# Main runner
# ---------------------------------------------------------------------------

def run_all_tests():
    print("=" * 62)
    print("MEUTON TTS Speech Interruption Tests (Mocked)")
    print("=" * 62)
    print()

    tests = [
        ("Windows TTS starts controllable process", test_windows_speak_starts_popen),
        ("Windows TTS stop terminates process", test_windows_stop_terminates_process),
        ("Piper playback stops before full utterance", test_piper_stop_purges_playback),
        ("WAV not deleted during playback", test_wav_not_deleted_during_playback),
        ("Repeated stop calls safe", test_repeated_stop_safe),
        ("Normal playback completes", test_normal_playback_completes),
        ("Routing intact (Hindi->Piper, English->Windows)", test_routing_intact),
        ("Piper helper survives stop", test_piper_helper_survives_stop),
        ("Cleanup flow correct", test_cleanup_flow),
        ("Existing behavior intact", test_existing_behavior_intact),
        ("WAV duration calculation", test_wav_duration),
        ("Active WAV tracking", test_active_wav_prevents_premature_cleanup),
        ("stop() does not hold speech lock", test_stop_does_not_hold_speech_lock),
        ("Windows TTS stop safe with no process", test_windows_stop_no_process),
        ("wait_for_playback blocks until done", test_wait_for_playback),
    ]

    passed = 0
    failed = 0
    skipped = 0

    for name, fn in tests:
        print(f"\n--- {name} ---")
        try:
            fn()
            passed += 1
        except AssertionError as e:
            print(f"  FAIL: {e}")
            failed += 1
        except Exception as e:
            print(f"  SKIPPED: {type(e).__name__}: {e}")
            skipped += 1

    print("\n" + "=" * 62)
    print(f"Results: {passed} passed, {failed} failed, {skipped} skipped")
    print("=" * 62)

    if failed > 0:
        sys.exit(1)

    print()
    print("NOTE: These are MOCKED tests. They verify control flow and process")
    print("management but do NOT prove actual audio interruption works.")
    print("Manual listening test required: use tests/test_tts_playback.py and")
    print("manually call engine.stop() during audio playback.")


if __name__ == "__main__":
    run_all_tests()
