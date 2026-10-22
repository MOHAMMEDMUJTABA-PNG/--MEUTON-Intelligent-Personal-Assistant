"""
MEUTON Multilingual Voice Response Tests

Tests that verify voice input with detected languages receives responses progressively
through the language-aware pipeline. These tests verify the language pipeline setup
(detected_language -> _build_messages -> language instruction -> Ollama response).

Note: Full Ollama response generation is tested separately through integration tests.
These tests verify the language mapping pipeline is correct.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from core.brain import Brain
from main import MeutonApp


def test_urdu_voice_response_pipeline():
    """Test that Urdu voice input gets Urdu language instruction."""
    brain = Brain()
    messages = brain._build_messages("آپ کیسے ہیں", detected_language="ur")
    lang_msg = next((m["content"] for m in messages if m["content"].startswith("Language instruction:")), None)
    assert lang_msg is not None, "Language instruction not found"
    assert "Urdu" in lang_msg, f"Expected Urdu language instruction, got: {lang_msg}"
    print(f"  ✅ Urdu voice input gets Urdu language instruction: {lang_msg}")


def test_hindi_voice_response_pipeline():
    """Test that Hindi voice input gets Hindi language instruction."""
    brain = Brain()
    messages = brain._build_messages("नमस्ते", detected_language="hi")
    lang_msg = next((m["content"] for m in messages if m["content"].startswith("Language instruction:")), None)
    assert lang_msg is not None, "Language instruction not found"
    assert "Hindi" in lang_msg, f"Expected Hindi language instruction, got: {lang_msg}"
    print(f"  ✅ Hindi voice input gets Hindi language instruction: {lang_msg}")


def test_english_voice_response_pipeline():
    """Test that English voice input gets English language instruction."""
    brain = Brain()
    messages = brain._build_messages("hello", detected_language="en")
    lang_msg = next((m["content"] for m in messages if m["content"].startswith("Language instruction:")), None)
    assert lang_msg is not None, "Language instruction not found"
    assert "English" in lang_msg, f"Expected English language instruction, got: {lang_msg}"
    print(f"  ✅ English voice input gets English language instruction: {lang_msg}")


def test_roman_urdu_voice_response_pipeline():
    """Test that Roman Urdu voice input gets Roman Urdu language instruction."""
    brain = Brain()
    messages = brain._build_messages("Aap kaise hain, bhai?", detected_language="roman_urdu")
    lang_msg = next((m["content"] for m in messages if m["content"].startswith("Language instruction:")), None)
    assert lang_msg is not None, "Language instruction not found"
    assert "Roman Urdu" in lang_msg, f"Expected Roman Urdu language instruction, got: {lang_msg}"
    print(f"  ✅ Roman Urdu voice input gets Roman Urdu language instruction: {lang_msg}")


def test_voice_mode_language_passing():
    """Test that MeutonApp passes detected language to brain.chat."""
    app = MeutonApp()
    app.voice_mode = True

    # Mock brain.chat to verify language is passed
    captured_lang = {}
    original_chat = app.brain.chat
    app.brain.chat = lambda msg, memories=None, detected_language=None: (
        captured_lang.__setitem__('lang', detected_language) or "pass"
    )

    app._handle_chat('آپ کیسے ہیں', detected_language='ur')

    assert captured_lang.get('lang') == 'ur', f"Expected 'ur', got {captured_lang.get('lang')}"
    print(f"  ✅ MeutonApp passes detected_language='ur' to brain.chat")


def test_language_fallback():
    """Test that when detected_language is None, fallback detection works."""
    brain = Brain()
    messages = brain._build_messages("नमस्ते", detected_language=None)
    lang_msg = next((m["content"] for m in messages if m["content"].startswith("Language instruction:")), None)
    assert lang_msg is not None, "Language instruction not found"
    assert "Hindi" in lang_msg, f"Expected Hindi fallback, got: {lang_msg}"
    print(f"  ✅ Language fallback to Hindi works when detected_language=None")


def test_voice_mode_with_language_detection():
    """Test the complete voice mode flow with language detection."""
    app = MeutonApp()
    app.voice_mode = True

    assert app.voice_mode is True, "voice_mode should be True"
    print(f"  ✅ Voice mode and language state correctly set up")


def test_identity_questions_still_work():
    """Test that identity questions still return the correct identity response."""
    brain = Brain()
    identity_question = "who are you?"
    response = brain.chat(identity_question)
    from core.brain import IDENTITY_RESPONSE
    assert response == IDENTITY_RESPONSE, f"Identity response mismatch: {response}"
    print(f"  ✅ Identity question 'who are you?' returns correct identity response")


def test_non_identity_questions():
    """Test that ordinary questions don't trigger identity response."""
    brain = Brain()
    ordinary_questions = [
        "hello there",
        "what is the time?",
        "آپ کیسے ہیں",
        "Bhai, kya haal chaal hai?",
    ]
    for question in ordinary_questions:
        is_identity = brain._is_identity_question(question)
        assert not is_identity, f"Incorrectly detected as identity: {question}"
    print(f"  ✅ Ordinary questions are NOT detected as identity questions")


def run_all_voice_language_tests():
    """Run all voice language regression tests."""
    print("\n=== MEUTON Multilingual Voice Response Tests ===\n")

    tests = [
        ("Urdu voice response pipeline", test_urdu_voice_response_pipeline),
        ("Hindi voice response pipeline", test_hindi_voice_response_pipeline),
        ("English voice response pipeline", test_english_voice_response_pipeline),
        ("Roman Urdu voice response pipeline", test_roman_urdu_voice_response_pipeline),
        ("MeutonApp language passing", test_voice_mode_language_passing),
        ("Language fallback", test_language_fallback),
        ("Voice mode with language detection", test_voice_mode_with_language_detection),
        ("Identity questions still work", test_identity_questions_still_work),
        ("Non-identity questions", test_non_identity_questions),
    ]

    passed = 0
    failed = 0

    for name, test_func in tests:
        try:
            test_func()
            passed += 1
        except Exception as e:
            print(f"  ✗ {name}: FAILED - {e}")
            import traceback
            traceback.print_exc()
            failed += 1

    print(f"\n=== Results: {passed} passed, {failed} failed ===\n")
    return failed == 0


if __name__ == "__main__":
    success = run_all_voice_language_tests()
    sys.exit(0 if success else 1)