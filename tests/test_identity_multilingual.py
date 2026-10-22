"""
MEUTON Identity and Multilingual Tests
Run with: python tests/test_identity_multilingual.py
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from core.brain import Brain, IDENTITY_RESPONSE


def test_identity_response():
    """Test that identity questions return the fixed response."""
    brain = Brain()

    identity_questions = [
        "Who are you?",
        "what are you",
        "who created you?",
        "Who made you?",
        "what is your name?",
        "what's your name?",
        "identify yourself",
        "tell me about yourself",
        "hey meuton, who are you",
        "meuton who are you",
        "wake up, meuton who are you",
        # Hindi
        "आप कौन हैं?",
        "तुम कौन हो",
        "आपका नाम क्या है",
        # Urdu
        "آپ کون ہیں؟",
        "آپ کا نام کیا ہے",
        # Kannada
        "ನೀವು ಯಾರು?",
        "ನಿಮ್ಮ ಹೆಸರು ಏನು",
        # Telugu
        "మీరు ఎవరు?",
        "మీ పేరు ఏమిటి",
        # Arabic
        "من أنت؟",
        "ما اسمك",
    ]

    print("Testing identity response...")
    for question in identity_questions:
        response = brain.chat(question)
        assert response == IDENTITY_RESPONSE, f"Failed for: {question}"
        print(f"  ✅ {repr(question)}")

    print(f"\nAll {len(identity_questions)} identity tests passed!")


def test_non_identity_questions():
    """Test that non-identity questions are detected correctly (without calling Ollama)."""
    brain = Brain()

    non_identity = [
        "hello there",
        "how are you?",
        "what is python?",
        "tell me a joke",
        "नमस्ते",
        "kya haal hai",
    ]

    print("\nTesting non-identity questions are NOT detected as identity...")
    for question in non_identity:
        is_identity = brain._is_identity_question(question)
        assert not is_identity, f"Incorrectly detected as identity: {question}"
        print(f"  ✅ {repr(question)} -> not identity")

    print(f"\nAll {len(non_identity)} non-identity detection tests passed!")


def test_language_detection():
    """Test language detection for supported languages."""
    brain = Brain()

    test_cases = [
        # English (including phrases with common word 'the')
        ("Hello how are you", "english"),
        ("what is the time?", "english"),
        ("the book is on the table", "english"),
        ("where is the car?", "english"),
        ("is the sun shining?", "english"),
        # Hindi
        ("नमस्ते आप कैसे हैं", "hindi"),
        # Arabic (pure Arabic vocabulary and letters)
        ("مرحبا كيف حالك", "arabic"),
        ("من أنت؟", "arabic"),
        ("صباح الخير", "arabic"),
        # Urdu (Perso-Arabic script with Urdu-specific markers)
        ("آپ کیسے ہیں", "urdu"),
        ("آپ کا نام کیا ہے", "urdu"),
        ("یہ کتاب میری ہے", "urdu"),
        ("ہم ٹھیک ہیں", "urdu"),
        # Kannada
        ("ನಮಸ್ತೆ ನೀವು ಹೇಗಿದ್ದೀರ", "kannada"),
        # Telugu
        ("నమస్తే మీరు ఎలా ఉన్నారు", "telugu"),
        # Roman Urdu
        ("kya haal hai aap ka", "roman_urdu"),
        ("main theek hoon", "roman_urdu"),
        ("mujhe madad chahiye", "roman_urdu"),
        ("aap kaise hain", "roman_urdu"),
    ]

    print("\nTesting language detection...")
    for text, expected in test_cases:
        detected = brain._detect_language(text)
        assert detected == expected, f"Expected {expected}, got {detected} for: {text}"
        print(f"  ✅ {repr(text)} -> {detected}")

    print(f"\nAll {len(test_cases)} language detection tests passed!")


def test_whisper_language_passthrough():
    """Test passing Whisper's detected language into Brain's message builder."""
    brain = Brain()

    # When explicit Whisper ISO code is provided, it should determine the language instruction
    test_mappings = [
        ("en", "Language instruction: Reply in English."),
        ("hi", "Language instruction: Reply in Hindi using Devanagari script."),
        ("ur", "Language instruction: Reply in Urdu using Nastaliq/Arabic script."),
        ("ar", "Language instruction: Reply in Arabic."),
        ("kn", "Language instruction: Reply in Kannada."),
        ("te", "Language instruction: Reply in Telugu."),
    ]

    print("\nTesting Whisper language passthrough...")
    for lang_code, expected_instruction in test_mappings:
        messages = brain._build_messages("test input", detected_language=lang_code)
        lang_msg = next((m["content"] for m in messages if m["content"].startswith("Language instruction:")), None)
        assert lang_msg == expected_instruction, f"For {lang_code}: expected {expected_instruction}, got {lang_msg}"
        print(f"  ✅ Whisper code {repr(lang_code)} -> {expected_instruction}")

    # When detected_language is None or 'unknown', it falls back to text-based detection
    messages_fallback = brain._build_messages("नमस्ते", detected_language=None)
    lang_msg = next((m["content"] for m in messages_fallback if m["content"].startswith("Language instruction:")), None)
    assert lang_msg == "Language instruction: Reply in Hindi using Devanagari script."
    print("  ✅ None/unknown detected_language safely falls back to text detection")

    print(f"\nAll Whisper language passthrough tests passed!")


def test_unicode_preservation():
    """Test that Unicode characters are preserved in responses."""
    brain = Brain()

    # Test identity response contains expected text
    response = brain.chat("Who are you?")
    assert "Allah" in response
    assert "Meuton" in response
    assert "Mujtaba" in response
    print("  ✅ Identity response contains expected text")

    # Test that non-Latin scripts in input don't break processing
    hindi_response = brain.chat("आप कौन हैं?")
    assert hindi_response == IDENTITY_RESPONSE
    print("  ✅ Hindi input handled correctly")

    urdu_response = brain.chat("آپ کون ہیں؟")
    assert urdu_response == IDENTITY_RESPONSE
    print("  ✅ Urdu input handled correctly")

    kannada_response = brain.chat("ನೀವು ಯಾರು?")
    assert kannada_response == IDENTITY_RESPONSE
    print("  ✅ Kannada input handled correctly")

    telugu_response = brain.chat("మీరు ఎవరు?")
    assert telugu_response == IDENTITY_RESPONSE
    print("  ✅ Telugu input handled correctly")

    arabic_response = brain.chat("من أنت؟")
    assert arabic_response == IDENTITY_RESPONSE
    print("  ✅ Arabic input handled correctly")

    print("\nAll Unicode preservation tests passed!")


def test_empty_input():
    """Test empty input handling."""
    brain = Brain()

    response = brain.chat("")
    assert "didn't catch" in response.lower() or "catch" in response.lower()
    print("  ✅ Empty string handled")

    response = brain.chat("   ")
    assert "didn't catch" in response.lower() or "catch" in response.lower()
    print("  ✅ Whitespace handled")

    print("\nEmpty input tests passed!")


def run_all_tests():
    """Run all tests."""
    print("=" * 60)
    print("MEUTON Identity & Multilingual Tests")
    print("=" * 60)

    test_identity_response()
    test_non_identity_questions()
    test_language_detection()
    test_whisper_language_passthrough()
    test_unicode_preservation()
    test_empty_input()

    print("\n" + "=" * 60)
    print("ALL TESTS PASSED!")
    print("=" * 60)


if __name__ == "__main__":
    run_all_tests()