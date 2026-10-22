"""
MEUTON Thousif Roast Mode Test Suite.
Verifies:
1. Intent-specific trigger activation ("Babe, Thousif is here", "Roast Thousif").
2. Ordinary conversation protection (accidental triggers blocked).
3. Sequential roast progression and levels.
4. Serious mode and emergency precedence over jokes.

Run with: python tests/test_thousif_roast.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.personality import PersonalityEngine


def test_trigger_activation():
    print("Testing Thousif trigger activation phrases...")
    engine = PersonalityEngine()

    positive_triggers = [
        "Babe, Thousif is here",
        "babe thousif is here",
        "Bebe, Thousif is here",
        "bebe thousif is here",
        "roast thousif",
        "Meuton, roast Thousif",
        "roast thowseef",
        "start roast on thousif",
    ]

    for phrase in positive_triggers:
        assert engine.is_thousif_trigger(phrase) is True, f"Failed to trigger on: {phrase}"
        print(f"  ✅ Triggered as expected: '{phrase}'")


def test_ordinary_conversation_protection():
    print("\nTesting protection against accidental triggers during ordinary conversation...")
    engine = PersonalityEngine()

    ordinary_phrases = [
        "Do you know Thousif?",
        "My colleague Thousif wrote this report",
        "I was talking to Thousif about the project",
        "Thousif is learning Python",
        "Have you seen Thousif today?",
        "Who is Thousif?",
    ]

    for phrase in ordinary_phrases:
        assert engine.is_thousif_trigger(phrase) is False, f"Erroneously triggered on ordinary phrase: {phrase}"
        print(f"  ✅ Protected ordinary conversation: '{phrase}'")


def test_serious_mode_precedence():
    print("\nTesting serious mode and emergency precedence over Thousif roast...")
    engine = PersonalityEngine()

    # Enter serious mode
    engine.enter_serious_mode()
    assert engine.is_serious_mode() is True

    # Triggers must NOT activate when serious mode is active
    assert engine.is_thousif_trigger("Babe, Thousif is here") is False
    assert engine.is_thousif_trigger("roast thousif") is False
    print("  ✅ Roast triggers blocked while in serious mode")

    # Stop / emergency words must override trigger even in normal mode
    engine.exit_serious_mode()
    assert engine.is_thousif_trigger("emergency, thousif is here") is False
    assert engine.is_thousif_trigger("stop joking, roast thousif") is False
    print("  ✅ Stop and emergency words suppress roast trigger")


def test_roast_mode_progression_and_levels():
    print("\nTesting roast mode progression and sequential delivery...")
    engine = PersonalityEngine()

    assert engine.is_thousif_mode_active() is False

    # Activate
    opening = engine.activate_thousif_mode()
    assert engine.is_thousif_mode_active() is True
    assert opening == engine.THOUSIF_ROASTS[0]
    print(f"  ✅ Activated with roast 1: '{opening[:40]}...'")

    # Progress through remaining roasts
    count = 1
    while True:
        next_roast = engine.get_next_thousif_roast()
        if next_roast is None:
            break
        count += 1
        assert "Thousif" in next_roast or "Mujtaba" in next_roast

    assert count == len(engine.THOUSIF_ROASTS), f"Expected {len(engine.THOUSIF_ROASTS)} roasts, got {count}"
    print(f"  ✅ All {count} roasts delivered sequentially")

    # Deactivate
    engine.deactivate_thousif_mode()
    assert engine.is_thousif_mode_active() is False
    print("  ✅ Successfully deactivated roast mode")


def test_false_trigger_regression():
    print("\nTesting false trigger regression (single letters, words containing 'r', ordinary questions)...")
    engine = PersonalityEngine()

    false_triggers = [
        "who created u",
        "who created you",
        "r",
        "R",
        "t",
        "k",
        "tk",
        "t k",
        "TK",
        "open chrome",
        "remind me to buy groceries",
        "what is the weather report",
        "tell me about python programming",
        "remember that my car is red",
        "run tests",
        "restart server",
    ]

    for phrase in false_triggers:
        assert engine.is_thousif_trigger(phrase) is False, f"Erroneously triggered on: '{phrase}'"
        print(f"  ✅ Properly ignored false trigger: '{phrase}'")


def test_roasts_list_integrity():
    print("\nTesting THOUSIF_ROASTS list syntax and content integrity...")
    engine = PersonalityEngine()
    roasts = engine.THOUSIF_ROASTS

    assert isinstance(roasts, list), "THOUSIF_ROASTS must be a list"
    assert len(roasts) >= 5, f"Expected at least 5 roasts, got {len(roasts)}"

    for idx, r in enumerate(roasts):
        assert isinstance(r, str), f"Roast {idx} is not a string"
        assert len(r.strip()) > 20, f"Roast {idx} is too short"
        # Verify English and character references
        assert "Thousif" in r or "Mujtaba" in r, f"Roast {idx} must reference Thousif or Mujtaba"
        # Ensure no accidental fused strings from missing commas
        assert not r.startswith("Thousif you came to roast Meuton, but your argument has less power than a laptop on 1% battery!  Try again champ!Bro,"), "Found fused string in roasts!"
    print(f"  ✅ All {len(roasts)} roasts validated with proper syntax and content integrity")


def test_active_mode_routing_and_battle_prompts():
    print("\nTesting active-mode message routing (battle prompts vs ordinary questions)...")
    from main import MeutonApp
    from unittest.mock import patch

    with patch.dict(os.environ, {"OLLAMA_HOST": "http://127.0.0.1:59999"}):
        app = MeutonApp()
        app.personality.activate_thousif_mode()
        assert app.personality.is_thousif_mode_active() is True

        # 1. Deliberate roast battle prompts must be handled by roast mode (return True)
        assert app._handle_thousif_roast_mode("roast him again") is True
        assert app._handle_thousif_roast_mode("next") is True
        assert app._handle_thousif_roast_mode("hit him again") is True
        print("  ✅ Deliberate battle prompts deliver roasts and return True")

        # 2. Ordinary questions must NOT be intercepted with a roast (return False)
        assert app._handle_thousif_roast_mode("who created u") is False
        assert app._handle_thousif_roast_mode("what is 2 + 2") is False
        assert app._handle_thousif_roast_mode("open notepad") is False
        assert app.personality.is_thousif_mode_active() is True, "Mode should remain active during ordinary questions"
        print("  ✅ Ordinary questions pass through to normal handlers (return False)")

        # 3. Explicit exit command restores normal mode
        assert app._handle_thousif_roast_mode("stop roast") is True
        assert app.personality.is_thousif_mode_active() is False
        print("  ✅ 'stop roast' deactivates roast mode immediately")

        # 4. Emergency / serious request deactivates roast mode and activates serious mode
        app.personality.activate_thousif_mode()
        assert app._handle_thousif_roast_mode("emergency, I need help") is False
        assert app.personality.is_thousif_mode_active() is False
        assert app.personality.is_serious_mode() is True
        print("  ✅ Emergency / serious request deactivates roast mode and triggers serious mode")


def run_all_tests():
    print("=" * 65)
    print("MEUTON Thousif Roast Mode Comprehensive Test Suite")
    print("=" * 65)
    test_trigger_activation()
    test_ordinary_conversation_protection()
    test_false_trigger_regression()
    test_serious_mode_precedence()
    test_roasts_list_integrity()
    test_roast_mode_progression_and_levels()
    test_active_mode_routing_and_battle_prompts()
    print("\n" + "=" * 65)
    print("ALL THOUSIF ROAST TESTS PASSED (100%)!")
    print("=" * 65)


if __name__ == "__main__":
    run_all_tests()
