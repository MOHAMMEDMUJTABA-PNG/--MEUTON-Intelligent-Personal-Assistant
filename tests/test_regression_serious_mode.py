"""
MEUTON Regression Test - Serious Mode & Quoted Speech Preservation
Tests that:
1. Unrelated requests never return the canned response:
   "I understand you want to be serious. I'll hold the jokes."
2. Requests to speak quoted text preserve the entire requested text,
   including specific names like Maaz and Fathima.
3. Serious mode suppresses jokes without blocking normal responses.
4. Explicit commands like 'stop joking' enter serious mode properly.
"""

import sys
import os
import io
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from core.personality import PersonalityEngine, PersonalityConfig, ToneMode
from main import MeutonApp


def test_personality_check_serious_mode_unrelated():
    """PersonalityEngine.check_serious_mode must return False for unrelated messages."""
    engine = PersonalityEngine()

    # Activate serious mode
    assert engine.check_serious_mode("I need to talk about something serious") is True
    assert engine.is_serious_mode() is True

    # Unrelated queries must NOT return True from check_serious_mode
    unrelated_inputs = [
        "What is the capital of France?",
        "Please speak a compliment for Maaz and Fathima",
        "2 + 2",
        "How do airplanes fly?",
        "Tell me a story about a friendly robot",
    ]

    for user_input in unrelated_inputs:
        result = engine.check_serious_mode(user_input)
        assert result is False, f"check_serious_mode incorrectly returned True for: {user_input}"

    # State must remain in serious mode
    assert engine.is_serious_mode() is True
    assert engine.should_tell_joke() is False
    print("  ✅ PersonalityEngine: unrelated queries return False even while in serious mode")


def test_unrelated_chat_not_returning_canned_serious_response():
    """Unrelated chat message must be answered by the brain, not canned response."""
    app = MeutonApp()
    app.personality.enter_serious_mode()
    assert app.personality.is_serious_mode() is True

    # Mock brain to avoid latency/dependency on Ollama
    app.brain.chat = MagicMock(return_value="The capital of France is Paris.")

    captured_output = io.StringIO()
    with patch("sys.stdout", captured_output):
        app._handle_chat("What is the capital of France?")

    output = captured_output.getvalue()
    canned_phrase = "I understand you want to be serious. I'll hold the jokes."

    assert canned_phrase not in output, (
        f"Canned phrase '{canned_phrase}' was unexpectedly returned for an unrelated query!"
    )
    assert "Paris" in output, "Expected brain response in output"
    app.brain.chat.assert_called_once()
    print("  ✅ MeutonApp: unrelated chat receives actual answer instead of canned phrase")


def test_speak_quoted_compliment_preserves_maaz_and_fathima():
    """Request to speak quoted text must preserve the entire text, including Maaz and Fathima."""
    app = MeutonApp()

    compliment_text = (
        "Maaz and Fathima are truly wonderful friends whose kindness, patience, "
        "and warmth bring happiness to everyone who knows them."
    )
    long_user_message = (
        f'Please speak this compliment for Maaz and Fathima: "{compliment_text}"'
    )

    spoken_phrases = []
    mock_tts = MagicMock()
    mock_tts.is_available = True
    mock_tts.speak = MagicMock(side_effect=lambda text: spoken_phrases.append(text))
    app.tts = mock_tts
    app._speak = MagicMock(side_effect=lambda text: spoken_phrases.append(text))

    captured_output = io.StringIO()
    with patch("sys.stdout", captured_output):
        handled = app._handle_speak_command(long_user_message)

    assert handled is True, "Speak command should have been handled"
    output = captured_output.getvalue()

    canned_phrase = "I understand you want to be serious. I'll hold the jokes."
    assert canned_phrase not in output, "Canned phrase must not be returned"

    # Verify complete text preservation
    assert compliment_text in output, "Printed output must contain the exact quoted compliment"
    assert "Maaz" in output, "Output must preserve 'Maaz'"
    assert "Fathima" in output, "Output must preserve 'Fathima'"

    # Verify speech preservation
    assert any(compliment_text in p for p in spoken_phrases), (
        "Spoken text must preserve the exact compliment including Maaz and Fathima"
    )
    print("  ✅ MeutonApp: speak quoted text preserves full content including Maaz and Fathima")


def test_speak_quoted_text_in_serious_mode():
    """Quoted speech command works even when serious mode is active."""
    app = MeutonApp()
    app.personality.enter_serious_mode()

    user_message = 'Can you speak: "Maaz and Fathima make a brilliant team!"'
    spoken_phrases = []
    mock_tts = MagicMock()
    mock_tts.is_available = True
    mock_tts.speak = MagicMock(side_effect=lambda text: spoken_phrases.append(text))
    app.tts = mock_tts
    app._speak = MagicMock(side_effect=lambda text: spoken_phrases.append(text))

    captured_output = io.StringIO()
    with patch("sys.stdout", captured_output):
        handled = app._handle_speak_command(user_message)

    assert handled is True
    output = captured_output.getvalue()

    canned_phrase = "I understand you want to be serious. I'll hold the jokes."
    assert canned_phrase not in output
    assert "Maaz and Fathima make a brilliant team!" in output
    assert any("Maaz and Fathima make a brilliant team!" in p for p in spoken_phrases)
    print("  ✅ MeutonApp: speak quoted text works seamlessly during serious mode")


def test_explicit_stop_joking_command():
    """Explicit 'stop joking' command acknowledges serious mode, but subsequent chats answer normally."""
    app = MeutonApp()
    app.personality.exit_serious_mode()

    # 1. User says "stop joking, this is important"
    captured_output = io.StringIO()
    with patch("sys.stdout", captured_output):
        handled = app._handle_command("stop joking, this is important")

    assert handled is True
    output = captured_output.getvalue()
    assert "I understand you want to be serious. I'll hold the jokes." in output
    assert app.personality.is_serious_mode() is True

    # 2. Subsequent unrelated chat message
    app.brain.chat = MagicMock(return_value="Mars is the fourth planet from the Sun.")
    captured_chat = io.StringIO()
    with patch("sys.stdout", captured_chat):
        app._handle_chat("Tell me about Mars.")

    chat_output = captured_chat.getvalue()
    assert "I understand you want to be serious. I'll hold the jokes." not in chat_output
    assert "Mars" in chat_output
    print("  ✅ MeutonApp: explicit stop joking command acknowledges, subsequent chats answer normally")


def test_chat_with_serious_trigger_answers_request():
    """A chat message that contains a serious trigger like 'help me' is answered, not dismissed."""
    app = MeutonApp()
    app.brain.chat = MagicMock(return_value="Here is how to create a Python dictionary: d = {}")

    captured_output = io.StringIO()
    with patch("sys.stdout", captured_output):
        app._handle_chat("Can you please help me understand Python dictionaries?")

    output = captured_output.getvalue()
    canned_phrase = "I understand you want to be serious. I'll hold the jokes."
    assert canned_phrase not in output, "Message with 'help me' should be answered, not dismissed with canned phrase"
    assert "Python dictionary" in output
    app.brain.chat.assert_called_once()
    print("  ✅ MeutonApp: message containing trigger words is answered properly")


def run_all_tests():
    print("=" * 60)
    print("MEUTON Regression Tests: Serious Mode & Quoted Speech")
    print("=" * 60)

    test_personality_check_serious_mode_unrelated()
    test_unrelated_chat_not_returning_canned_serious_response()
    test_speak_quoted_compliment_preserves_maaz_and_fathima()
    test_speak_quoted_text_in_serious_mode()
    test_explicit_stop_joking_command()
    test_chat_with_serious_trigger_answers_request()

    print("\n" + "=" * 60)
    print("ALL REGRESSION TESTS PASSED!")
    print("=" * 60)


if __name__ == "__main__":
    run_all_tests()
