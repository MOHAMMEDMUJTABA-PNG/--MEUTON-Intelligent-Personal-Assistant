"""
Regression tests for MEUTON Multilingual Improvements:
1. Roman Urdu detection without false positives on English words like 'the'.
2. Urdu vs Arabic script discrimination.
3. Faster-Whisper detected_language passthrough into Brain.chat().
4. Language coverage across English, Hindi, Urdu, Roman Urdu, Arabic, Kannada, and Telugu.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from core.brain import Brain, IDENTITY_RESPONSE


def test_english_the_collision_prevention():
    """Verify common English sentences containing 'the' are detected as English, NOT Roman Urdu."""
    brain = Brain()
    english_sentences = [
        "what is the time?",
        "where is the car?",
        "the book is on the table",
        "the quick brown fox jumps over the lazy dog",
        "is the weather nice today?",
        "tell me about the history of computers",
        "can you turn off the light?",
        "who is the president?",
        "what is the capital of France?",
        "open the door please",
    ]

    for sentence in english_sentences:
        detected = brain._detect_language(sentence)
        assert detected == "english", f"False positive: '{sentence}' detected as {detected}, expected english"


def test_urdu_vs_arabic_discrimination():
    """Verify Urdu script is correctly distinguished from Arabic script."""
    brain = Brain()

    # Native Urdu in Perso-Arabic script (contains Urdu-specific chars or vocabulary)
    urdu_sentences = [
        "آپ کیسے ہیں",
        "آپ کا نام کیا ہے",
        "یہ کتاب میری ہے",
        "ہم خیریت سے ہیں",
        "مجھے بہت بھوک لگی ہے",
        "وہ کل آئے تھے",
        "یہ کام ٹھیک نہیں ہے",
    ]

    for sentence in urdu_sentences:
        detected = brain._detect_language(sentence)
        assert detected == "urdu", f"Expected 'urdu', got {detected} for: {sentence}"

    # Native Arabic
    arabic_sentences = [
        "مرحبا كيف حالك",
        "من أنت؟",
        "ما اسمك",
        "صباح الخير يا صديقي",
        "شكرا جزيلا لك",
        "أنا بخير والحمد لله",
    ]

    for sentence in arabic_sentences:
        detected = brain._detect_language(sentence)
        assert detected == "arabic", f"Expected 'arabic', got {detected} for: {sentence}"


def test_all_seven_languages_detected():
    """Verify detection coverage for all 7 primary languages/scripts."""
    brain = Brain()

    test_matrix = {
        "english": [
            "Hello, how are you today?",
            "What is Python programming?",
        ],
        "hindi": [
            "नमस्ते, आप कैसे हैं?",
            "आज का मौसम कैसा है?",
        ],
        "urdu": [
            "آپ کیسے ہیں جناب؟",
            "میرا نام مجتبیٰ ہے۔",
        ],
        "roman_urdu": [
            "kya haal hai aap ka",
            "main bilkul theek hoon",
            "mujhe thodi madad chahiye",
            "aap kaise hain bhai",
        ],
        "arabic": [
            "مرحبا بك في تطبيق ميوتون",
            "كيف حالك اليوم؟",
        ],
        "kannada": [
            "ನಮಸ್ತೆ ನೀವು ಹೇಗಿದ್ದೀರ?",
            "ಇವತ್ತಿನ ಸುದ್ದಿ ಏನು?",
        ],
        "telugu": [
            "నమస్తే మీరు ఎలా ఉన్నారు?",
            "ఈరోజు వాతావరణం ఎలా ఉంది?",
        ],
    }

    for expected_lang, samples in test_matrix.items():
        for sample in samples:
            detected = brain._detect_language(sample)
            assert detected == expected_lang, f"Failed for {sample}: expected {expected_lang}, got {detected}"


def test_whisper_detected_language_passthrough():
    """Verify Faster-Whisper language ISO codes passed to chat() inject appropriate instructions."""
    brain = Brain()

    cases = [
        ("en", "Language instruction: Reply in English."),
        ("hi", "Language instruction: Reply in Hindi using Devanagari script."),
        ("ur", "Language instruction: Reply in Urdu using Nastaliq/Arabic script."),
        ("ar", "Language instruction: Reply in Arabic."),
        ("kn", "Language instruction: Reply in Kannada."),
        ("te", "Language instruction: Reply in Telugu."),
    ]

    for iso_code, expected_instruction in cases:
        messages = brain._build_messages("test query", detected_language=iso_code)
        lang_msg = next((m["content"] for m in messages if m["content"].startswith("Language instruction:")), None)
        assert lang_msg == expected_instruction, f"For ISO {iso_code}: expected {expected_instruction}, got {lang_msg}"

    # Fallback when None or unknown
    fallback_msgs = brain._build_messages("नमस्ते", detected_language=None)
    lang_msg = next((m["content"] for m in fallback_msgs if m["content"].startswith("Language instruction:")), None)
    assert lang_msg == "Language instruction: Reply in Hindi using Devanagari script."


def test_backwards_compatibility():
    """Verify chat() interface remains fully backward compatible without detected_language argument."""
    brain = Brain()

    # Call with 1 argument
    resp = brain.chat("Who are you?")
    assert resp == IDENTITY_RESPONSE

    # Call with 2 arguments
    resp2 = brain.chat("what is your name?", relevant_memories=["some memory"])
    assert resp2 == IDENTITY_RESPONSE

    # Call with 3 arguments (new optional detected_language)
    resp3 = brain.chat("identify yourself", relevant_memories=None, detected_language="en")
    assert resp3 == IDENTITY_RESPONSE


if __name__ == "__main__":
    test_english_the_collision_prevention()
    print("✅ English 'the' collision prevention passed")
    test_urdu_vs_arabic_discrimination()
    print("✅ Urdu vs Arabic discrimination passed")
    test_all_seven_languages_detected()
    print("✅ All 7 languages detected passed")
    test_whisper_detected_language_passthrough()
    print("✅ Whisper language passthrough passed")
    test_backwards_compatibility()
    print("✅ Backwards compatibility passed")
    print("\nALL MULTILINGUAL REGRESSION TESTS PASSED!")
