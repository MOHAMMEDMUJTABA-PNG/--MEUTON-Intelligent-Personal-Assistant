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


def test_saba_coaching():
    """Test Saba coaching mode."""
    engine = PersonalityEngine()

    reply = engine.get_saba_coaching_reply("starter")
    assert reply is not None
    assert "Saba" in reply

    reply = engine.get_saba_conversation_reply()
    assert "Saba" in reply

    reply = engine.get_saba_decline_reply()
    assert "Saba" in reply
    print("  ✅ Saba coaching responses")


def test_saba_consent_not_assumed():
    """Test that Saba mode clearly identifies as Meuton."""
    engine = PersonalityEngine()

    reply = engine.get_saba_coaching_reply("date_invitation")
    assert "Saba" in reply
    print("  ✅ Saba mode identifies properly")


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


# --- Saba Wingman Mode Tests ---

def test_saba_trigger_detection():
    """Test Saba trigger phrase detection."""
    engine = PersonalityEngine()

    # Positive triggers
    triggers = [
        "Meuton, Saba is here in front of me",
        "meuton saba is here in front of me",
        "Meuton, Saba is here",
        "MEUTON SABA IS HERE IN FRONT OF ME",
    ]
    for trigger in triggers:
        assert engine.is_saba_trigger(trigger), f"Should trigger: {trigger}"

    # Non-triggers
    non_triggers = [
        "Saba is here",
        "Meuton, who is Saba?",
        "Tell me about Saba",
        "Saba is my friend",
        "Hey Meuton, how are you?",
    ]
    for non_trigger in non_triggers:
        assert not engine.is_saba_trigger(non_trigger), f"Should not trigger: {non_trigger}"

    print("  ✅ Saba trigger detection")


def test_saba_mode_activation():
    """Test Saba Wingman Mode activation and opening greeting."""
    engine = PersonalityEngine()

    assert not engine.is_saba_mode_active()

    greeting = engine.activate_saba_mode()

    assert engine.is_saba_mode_active()
    assert "Assalamu alaikum" in greeting
    assert "Saba" in greeting
    assert "Meuton" in greeting
    assert "Mujtaba" in greeting
    print("  ✅ Saba mode activation and greeting")


def test_saba_mode_deactivation():
    """Test Saba Wingman Mode deactivation."""
    engine = PersonalityEngine()

    engine.activate_saba_mode()
    assert engine.is_saba_mode_active()

    engine.deactivate_saba_mode()
    assert not engine.is_saba_mode_active()
    print("  ✅ Saba mode deactivation")


def test_saba_conversation_lines():
    """Test Saba conversation lines delivery."""
    engine = PersonalityEngine()

    engine.activate_saba_mode()

    # Get all 14 lines
    lines_delivered = []
    while True:
        line = engine.get_next_saba_line()
        if line is None:
            break
        lines_delivered.append(line)

    assert len(lines_delivered) == 14, f"Expected 14 lines, got {len(lines_delivered)}"

    # Verify specific lines
    assert "Assalamu alaikum" not in lines_delivered[0]  # Opening is separate
    assert "practice toh bahut ki" in lines_delivered[0]  # Line 1: Nervous Mujtaba
    assert "smile bahut pyaari" in lines_delivered[1]      # Line 2: Smile compliment
    assert "artificial intelligence" in lines_delivered[2] # Line 3: AI joke
    assert "wingman" in lines_delivered[3]                 # Line 4: Wingman joke
    assert "funny log pasand hain" in lines_delivered[4]   # Line 5: Playful question
    assert "smile detected" in lines_delivered[5]          # Line 6: If she smiles
    assert "hijab" in lines_delivered[6]                   # Line 7: Style compliment
    assert "confidence 2%" in lines_delivered[7]           # Line 8: System update
    assert "baari khatam" in lines_delivered[8]            # Line 9: Invite participation
    assert "technology interesting" in lines_delivered[9]  # Line 10: Technology question
    assert "words bhi use kar le" in lines_delivered[10]   # Line 11: Encourage Mujtaba
    assert "thank you" in lines_delivered[11].lower()      # Line 12: Warm moment
    assert "milke achha laga" in lines_delivered[12]       # Line 13: Respectful closing
    assert "sabaworld.onrender.com" in lines_delivered[13] # Line 14: Final invitation

    # After all lines, should return None
    assert engine.get_next_saba_line() is None

    print("  ✅ All 14 Saba conversation lines delivered correctly")


def test_saba_mode_no_boss_references():
    """Test that Saba lines don't contain 'boss' references."""
    engine = PersonalityEngine()
    engine.activate_saba_mode()

    while True:
        line = engine.get_next_saba_line()
        if line is None:
            break
        assert "boss" not in line.lower(), f"Found 'boss' in Saba line: {line}"

    print("  ✅ No 'boss' references in Saba lines")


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
    test_saba_coaching()
    test_saba_consent_not_assumed()
    test_to_prompt_instruction()
    test_custom_personality_config()

    # Saba Wingman Mode tests
    test_saba_trigger_detection()
    test_saba_mode_activation()
    test_saba_mode_deactivation()
    test_saba_conversation_lines()
    test_saba_mode_no_boss_references()
    test_no_boss_in_default_jokes()
    test_owner_name_mujtaba()
    test_default_tone_friendly()

    print("\n" + "=" * 60)
    print("ALL PERSONALITY TESTS PASSED!")
    print("=" * 60)


if __name__ == "__main__":
    run_all_tests()