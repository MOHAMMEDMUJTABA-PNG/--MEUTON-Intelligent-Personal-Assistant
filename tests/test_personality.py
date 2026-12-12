"""
MEUTON Personality Engine Tests
Run with: python tests/test_personality.py
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from core.personality import PersonalityEngine, PersonalityConfig, ToneMode


def test_personality_init():
    """Test personality engine initialization."""
    engine = PersonalityEngine()
    assert engine is not None
    assert engine.config.owner_name == "Mujtaba"
    assert engine.config.tone == ToneMode.FRIENDLY
    assert len(engine.list_jokes()) > 0
    # Verify no "boss" references in default jokes
    for joke in engine.list_jokes():
        assert "boss" not in joke.joke_text.lower(), f"Found 'boss' in joke: {joke.joke_text}"
    print("  ✅ Personality initialization with new defaults")


def test_add_joke():
    """Test adding a custom joke."""
    engine = PersonalityEngine()

    joke = engine.add_joke("lazy", "Even your shadow is tired today.")
    assert joke is not None
    assert joke.situation == "lazy"
    assert joke.joke_text == "Even your shadow is tired today."
    print("  ✅ Add custom joke")


def test_list_jokes():
    """Test listing all jokes."""
    engine = PersonalityEngine()

    jokes = engine.list_jokes()
    assert len(jokes) > 0
    assert all(hasattr(j, "id") for j in jokes)
    assert all(hasattr(j, "situation") for j in jokes)
    assert all(hasattr(j, "joke_text") for j in jokes)
    print(f"  ✅ List jokes ({len(jokes)} found)")


def test_remove_joke():
    """Test removing a joke."""
    engine = PersonalityEngine()

    initial_count = len(engine.list_jokes())
    first_joke = engine.list_jokes()[0]

    result = engine.remove_joke(first_joke.id)
    assert result is True

    assert len(engine.list_jokes()) == initial_count - 1
    print("  ✅ Remove joke")


def test_remove_nonexistent_joke():
    """Test removing a non-existent joke."""
    engine = PersonalityEngine()

    result = engine.remove_joke(99999)
    assert result is False
    print("  ✅ Remove non-existent joke returns False")


def test_get_joke_by_situation():
    """Test getting a joke for a specific situation."""
    engine = PersonalityEngine()

    joke = engine.get_joke("greeting")
    assert joke is not None
    print(f"  ✅ Get joke for situation: {joke[:50]}...")


def test_get_joke_general_fallback():
    """Test getting a general joke as fallback."""
    engine = PersonalityEngine()

    joke = engine.get_joke("nonexistent_situation")
    assert joke is not None
    print(f"  ✅ Get general joke as fallback")


def test_avoid_repetition():
    """Test that jokes don't repeat immediately."""
    engine = PersonalityEngine()

    joke1 = engine.get_joke("general")
    jokes = engine.list_jokes()
    general_jokes = [j for j in jokes if j.situation == "general"]

    if len(general_jokes) >= 2:
        recently_used = engine._recently_used
        assert len(recently_used) > 0
        assert joke1 in recently_used
    print("  ✅ Joke repetition tracking")


def test_should_tell_joke():
    """Test joke frequency control."""
    engine = PersonalityEngine()

    engine.exit_serious_mode()
    results = [engine.should_tell_joke() for _ in range(10)]
    assert all(isinstance(r, bool) for r in results)
    print("  ✅ Should tell joke returns boolean")


def test_serious_mode():
    """Test serious mode activation and exit."""
    engine = PersonalityEngine()

    assert engine.check_serious_mode("I need to talk about something serious") is True
    assert engine.should_tell_joke() is False
    print("  ✅ Serious mode activated - jokes disabled")

    engine.exit_serious_mode()
    assert engine.should_tell_joke() in (True, False)
    print("  ✅ Serious mode exited")


def test_serious_triggers():
    """Test that serious triggers are detected."""
    engine = PersonalityEngine()

    triggers = ["stop joking", "serious", "important matter", "I'm worried"]
    for trigger in triggers:
        engine.exit_serious_mode()
        assert engine.check_serious_mode(trigger) is True, f"Failed for: {trigger}"
    print("  ✅ Serious trigger detection")


def test_serious_mode_unrelated_messages():
    """Test that unrelated messages do not trigger serious mode, even when active."""
    engine = PersonalityEngine()
    engine.check_serious_mode("This is important")
    assert engine.is_serious_mode() is True
    # Unrelated requests should return False from check_serious_mode
    assert engine.check_serious_mode("What is the weather today?") is False
    assert engine.check_serious_mode("Speak a compliment for Maaz and Fathima") is False
    # Serious mode state remains active
    assert engine.is_serious_mode() is True
    assert engine.should_tell_joke() is False
    print("  ✅ Unrelated message does not re-trigger serious mode")


def test_get_come_back():
    """Test comeback generation for specific situations."""
    engine = PersonalityEngine()

    comeback = engine.get_come_back("You're overacting")
    assert comeback is not None
    print("  ✅ Comeback for 'overacting'")

    comeback = engine.get_come_back("I'm feeling lazy")
    assert comeback is not None
    print("  ✅ Comeback for 'lazy'")


def test_get_come_back_unrelated():
    """Test that unrelated messages return None or a joke."""
    engine = PersonalityEngine()

    result = engine.get_come_back("What is the weather today?")
    assert result is None
    print("  ✅ Unrelated message returns None comeback")


def test_get_tone():
    """Test tone mode switching."""
    engine = PersonalityEngine()

    engine.exit_serious_mode()
    tone = engine.get_tone()
    assert tone == ToneMode.FRIENDLY

    engine.check_serious_mode("This is important")
    tone = engine.get_tone()
    assert tone == ToneMode.SUPPORTIVE
    print("  ✅ Tone switching (default FRIENDLY)")


def test_format_response_with_joke():
    """Test formatting response with personality."""
    engine = PersonalityEngine()
    engine.exit_serious_mode()

    response = engine.format_response("Task completed.", situation="task_done")
    assert isinstance(response, str)
    assert "Task completed." in response
    print("  ✅ Format response with joke")


def test_format_response_no_joke():
    """Test formatting response without joke (serious mode)."""
    engine = PersonalityEngine()
    engine.check_serious_mode("Serious business")

    response = engine.format_response("Task completed.", situation="task_done")
    assert "Task completed." in response
    print("  ✅ Format response without joke (serious mode)")


def test_to_prompt_instruction():
    """Test generating prompt instruction."""
    engine = PersonalityEngine()

    instruction = engine.to_prompt_instruction()
    assert "Meuton" in instruction
    assert "friendly" in instruction.lower()
    assert "Mujtaba" in instruction
    print("  ✅ Prompt instruction generation")


def test_custom_personality_config():
    """Test custom personality configuration."""
    config = PersonalityConfig(
        owner_name="bro",
        tone=ToneMode.FRIENDLY,
        max_joke_frequency=0.5,
    )
    engine = PersonalityEngine(config=config)

    assert engine.config.owner_name == "bro"
    assert engine.config.tone == ToneMode.FRIENDLY
    assert engine.config.max_joke_frequency == 0.5
    print("  ✅ Custom personality config")


def test_no_boss_in_default_jokes():
    """Test that default jokes don't contain 'boss' references."""
    engine = PersonalityEngine()

    for joke in engine.list_jokes():
        assert "boss" not in joke.joke_text.lower(), f"Found 'boss' in joke: {joke.joke_text}"

    print("  ✅ No 'boss' references in default jokes")


def test_owner_name_mujtaba():
    """Test that default owner_name is Mujtaba."""
    engine = PersonalityEngine()
    assert engine.config.owner_name == "Mujtaba"
    print("  ✅ Default owner_name is Mujtaba")


def test_default_tone_friendly():
    """Test that default tone is FRIENDLY."""
    engine = PersonalityEngine()
    assert engine.config.tone == ToneMode.FRIENDLY
    engine.exit_serious_mode()
    assert engine.get_tone() == ToneMode.FRIENDLY
    print("  ✅ Default tone is FRIENDLY")


def run_all_tests():
    print("=" * 60)
    print("MEUTON Personality Engine Tests")
    print("=" * 60)

    # Core personality tests
    test_personality_init()
    test_add_joke()
    test_list_jokes()
    test_remove_joke()
    test_remove_nonexistent_joke()
    test_get_joke_by_situation()
    test_get_joke_general_fallback()
    test_avoid_repetition()
    test_should_tell_joke()
    test_serious_mode()
    test_serious_triggers()
    test_serious_mode_unrelated_messages()
    test_get_come_back()
    test_get_come_back_unrelated()
    test_get_tone()
    test_format_response_with_joke()
    test_format_response_no_joke()
    test_to_prompt_instruction()
    test_custom_personality_config()

    test_no_boss_in_default_jokes()
    test_owner_name_mujtaba()
    test_default_tone_friendly()

    print("\n" + "=" * 60)
    print("ALL PERSONALITY TESTS PASSED!")
    print("=" * 60)


if __name__ == "__main__":
    run_all_tests()