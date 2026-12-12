"""
MEUTON Personality Engine
Provides natural, friendly personality with context-aware humour,
custom joke management.
"""

import random
import re
from dataclasses import dataclass, field
from typing import List, Optional, Dict
from enum import Enum


class ToneMode(Enum):
    FRIENDLY = "friendly"
    SERIOUS = "serious"
    WITTY = "witty"
    SARCASTIC = "sarcastic"
    SUPPORTIVE = "supportive"


@dataclass
class JokeExample:
    id: Optional[int]
    situation: str
    joke_text: str
    category: str = "general"


@dataclass
class PersonalityConfig:
    owner_name: str = "Mujtaba"
    tone: ToneMode = ToneMode.FRIENDLY
    max_joke_frequency: float = 0.25
    serious_triggers: List[str] = field(default_factory=lambda: [
        "please stop",
        "stop joking",
        "serious",
        "important",
        "emergency",
        "help me",
        "i'm worried",
        "i need help",
    ])


class PersonalityEngine:
    """Manages Meuton's personality, jokes, comebacks, and tone switching."""

    DEFAULT_JOKES: List[Dict] = [
        {
            "situation": "lazy",
            "joke_text": "Today's mission: doing absolutely nothing. Finally, a mission matching your productivity level! 💀",
            "category": "roast",
        },
        {
            "situation": "open_app",
            "joke_text": "On it! Opening {app}. Even your browser follows instructions faster than you follow your study timetable. 😂",
            "category": "roast",
        },
        {
            "situation": "smart_question",
            "joke_text": "I process millions of possibilities. You still opened the fridge twice hoping new food would spawn. 😭",
            "category": "roast",
        },
        {
            "situation": "good_morning",
            "joke_text": "Good morning! The sun is up, the world is running, and you're finally online. Shall we make today productive or continue the legendary procrastination series? 😂",
            "category": "greeting",
        },
        {
            "situation": "overacting",
            "joke_text": "From you only I learn! 😂",
            "category": "comeback",
        },
        {
            "situation": "general",
            "joke_text": "I'm here to help — unlike your procrastination, I don't take breaks. 😉",
            "category": "general",
        },
        {
            "situation": "task_done",
            "joke_text": "Done! Like your motivation after the first coffee sip. ☕",
            "category": "celebration",
        },
        {
            "situation": "task_failed",
            "joke_text": "Well, that didn't go as planned. But hey, at least we're consistent — like your sock drawer. 😂",
            "category": "failure",
        },
        {
            "situation": "coding",
            "joke_text": "Writing code like a pro... or at least like a sleep-deprived intern. One bug at a time!",
            "category": "coding",
        },
        {
            "situation": "greeting",
            "joke_text": "At your service! How can I make today less boring?",
            "category": "greeting",
        },
    ]

    def __init__(self, config: Optional[PersonalityConfig] = None):
        self.config = config or PersonalityConfig()
        self._jokes: List[JokeExample] = []
        self._recently_used: List[str] = []
        self._serious_mode = False
        self._joke_counter = 0
        self._thousif_mode = False
        self._thousif_roast_index = 0
        self._init_default_jokes()

    def _init_default_jokes(self) -> None:
        for idx, joke in enumerate(self.DEFAULT_JOKES):
            self._jokes.append(JokeExample(
                id=idx + 1,
                situation=joke["situation"],
                joke_text=joke["joke_text"],
                category=joke["category"],
            ))

    def add_joke(self, situation: str, joke_text: str, category: str = "general") -> JokeExample:
        new_id = max((j.id for j in self._jokes if j.id), default=0) + 1
        example = JokeExample(id=new_id, situation=situation, joke_text=joke_text, category=category)
        self._jokes.append(example)
        return example

    def remove_joke(self, joke_id: int) -> bool:
        for i, joke in enumerate(self._jokes):
            if joke.id == joke_id:
                self._jokes.pop(i)
                return True
        return False

    def list_jokes(self) -> List[JokeExample]:
        return list(self._jokes)

    def get_joke(self, situation: str = "general") -> Optional[str]:
        candidates = [j for j in self._jokes if j.situation == situation]
        if not candidates:
            candidates = [j for j in self._jokes if j.situation == "general"]
        if not candidates:
            return None

        candidates = [j for j in candidates if j.joke_text not in self._recently_used]

        if not candidates:
            candidates = [j for j in self._jokes if j.situation == "general"]

        if not candidates:
            return None

        joke = random.choice(candidates)
        self._recently_used.append(joke.joke_text)
        if len(self._recently_used) > 10:
            self._recently_used.pop(0)

        self._joke_counter += 1
        return joke.joke_text

    def should_tell_joke(self) -> bool:
        if self._serious_mode:
            return False
        if self._joke_counter >= 2:
            self._joke_counter = 0
            return False
        roll = random.random()
        joke_freq = self.config.max_joke_frequency
        return roll < joke_freq

    def check_serious_mode(self, user_input: str) -> bool:
        lower = user_input.lower().strip()
        for trigger in self.config.serious_triggers:
            if trigger in lower:
                self._serious_mode = True
                return True
        return False

    def is_serious_mode(self) -> bool:
        return self._serious_mode

    @property
    def serious_mode(self) -> bool:
        return self._serious_mode

    def enter_serious_mode(self) -> None:
        self._serious_mode = True
        self._joke_counter = 0
        self.deactivate_thousif_mode()

    def exit_serious_mode(self) -> None:
        self._serious_mode = False
        self._joke_counter = 0

    def get_tone(self) -> ToneMode:
        if self._serious_mode:
            return ToneMode.SUPPORTIVE
        return self.config.tone

    def format_response(self, base_response: str, situation: str = "general") -> str:
        if situation == "open_app":
            joke = self.get_joke("open_app")
            if joke:
                app_name = "it"
                return f"{base_response}\n\n{joke.format(app=app_name)}"
        elif situation == "greeting":
            joke = self.get_joke("greeting")
            if joke:
                return f"{base_response}\n{joke}"
        elif situation == "task_done":
            if self.should_tell_joke():
                joke = self.get_joke("task_done")
                if joke:
                    return f"{base_response}\n{joke}"

        if situation not in ("greeting", "open_app", "task_done"):
            if self.should_tell_joke():
                joke = self.get_joke("general")
                if joke:
                    return f"{base_response}\n\n{joke}"

        return base_response

    def get_come_back(self, user_message: str) -> Optional[str]:
        lower = user_message.lower().strip()

        if "overacting" in lower or "too much" in lower:
            return self._find_joke_by_situation("overacting")

        if "lazy" in lower:
            return self._find_joke_by_situation("lazy")

        if "smarter" in lower or "smart" in lower:
            return self._find_joke_by_situation("smart_question")

        if "good morning" in lower or "morning" in lower:
            return self._find_joke_by_situation("good_morning")

        return None

    def _find_joke_by_situation(self, situation: str) -> Optional[str]:
        candidates = [j for j in self._jokes if j.situation == situation]
        if not candidates:
            return None
        joke = random.choice(candidates)
        self._recently_used.append(joke.joke_text)
        if len(self._recently_used) > 10:
            self._recently_used.pop(0)
        return joke.joke_text

    def reset_recent_jokes(self) -> None:
        self._recently_used.clear()
        self._joke_counter = 0

    def to_prompt_instruction(self) -> str:
        return (
            f"You are Meuton, a friendly, calm, and supportive personal AI assistant. "
            f"You address the user as '{self.config.owner_name}' or 'bro' naturally. "
            f"Use friendly, casual humour and light teasing when appropriate. "
            f"Keep responses concise for voice compatibility. "
            f"Switch to a serious, supportive tone when the user seems upset or discusses important matters. "
            f"Never be insulting, reveal private information, or use sensitive topics as punchlines. "
            f"Learn new jokes from user examples and vary your responses."
        )

    THOUSIF_ROASTS = [
        "Aye, Thousif, be quiet before I turn your head into a football pitch! 😂 Why are you jealous of my master, Mujtaba? Bro, even your comeback needs a comeback! 💀",
        "Thousif, you came to roast Meuton, but your argument has less power than a laptop on 1% battery! 😂 Try again, champ!",
        "Bro, your confidence is in 4K, but your logic is still buffering at 144p! 💀 Mujtaba built Meuton; what did you build besides this argument?",
        "Thousif, you're barking like a guard dog, but your logic is wandering around like a confused pig! 😂 Bring facts, not farm sounds!",
        "Thousif, this roast battle is getting difficult for you. Even my loading screen has delivered a better response! 😂 Take a breath and update your comeback software!",
        "Thousif, bro, you brought plastic cutlery to a laser fight! 😂 Mujtaba engineered a full AI system, while you're still debugging your daily sentences!",
    ]

    THOUSIF_TRIGGERS = (
        "babe, thousif is here",
        "babe thousif is here",
        "bebe, thousif is here",
        "bebe thousif is here",
        "roast thousif",
        "roast thowseef",
        "meuton roast thousif",
        "meuton, roast thousif",
        "start roast on thousif",
        "thousif is here",
        "thowseef is here",
    )

    THOUSIF_BATTLE_PROMPTS = (
        "roast", "roast him", "roast again", "next roast", "next",
        "another one", "one more", "hit him again", "more", "destroy him",
        "tell him", "go on", "continue", "again", "hit him", "comeback",
        "keep roasting", "give another", "give him another"
    )

    def is_thousif_trigger(self, user_input: str) -> bool:
        """Detect an explicit request to activate Thousif Roast Mode.

        Requires an explicit, deliberate trigger phrase (e.g. 'Babe, Thousif is here' or 'Roast Thousif').
        Does NOT trigger on ordinary conversation casually mentioning 'Thousif',
        nor on single-letter abbreviations or accidental substrings.
        """
        if not user_input or not isinstance(user_input, str):
            return False
        if self._serious_mode:
            return False

        text = user_input.lower().strip()

        # Immediate suppression on exit, stop, or emergency phrases
        stop_words = (
            "stop joking", "serious mode", "stop roast", "exit roast",
            "quit roast", "end roast", "help me", "emergency", "be serious"
        )
        if any(w in text for w in stop_words):
            return False

        # Normalize text by collapsing multiple whitespace/punctuation
        norm_text = re.sub(r'[\s\W_]+', ' ', text).strip()
        if not norm_text:
            return False

        # Explicit trigger phrase matching with word boundaries
        for trigger in self.THOUSIF_TRIGGERS:
            norm_trigger = re.sub(r'[\s\W_]+', ' ', trigger.lower()).strip()
            pattern = r'(?:^|\b)' + re.escape(norm_trigger) + r'(?:\b|$)'
            if re.search(pattern, norm_text):
                return True

        # Targeted intent matching: e.g. "roast" followed by "thousif" or "thowseef"
        if re.search(r'\broast\b.*\bthou[sw]eef\b', norm_text):
            return True

        return False

    def is_thousif_battle_prompt(self, user_input: str) -> bool:
        """Determine if an input while in roast mode is a prompt to deliver the next roast."""
        if not user_input or not isinstance(user_input, str):
            return False
        text = user_input.lower().strip()
        norm_text = re.sub(r'[\s\W_]+', ' ', text).strip()
        if not norm_text:
            return False

        # If user explicitly triggers roast mode again while already in it
        if self.is_thousif_trigger(user_input):
            return True

        # If addressing Thousif directly in roast mode
        if re.search(r'\bthou[sw]eef\b', norm_text):
            return True

        # Check deliberate roast-battle prompts with word boundaries
        for prompt in self.THOUSIF_BATTLE_PROMPTS:
            if re.search(r'(?:^|\b)' + re.escape(prompt) + r'(?:\b|$)', norm_text):
                return True

        return False

    def is_thousif_roast_request(self, user_input: str) -> bool:
        """Backward-compatible alias for is_thousif_trigger."""
        return self.is_thousif_trigger(user_input)

    def activate_thousif_mode(self) -> str:
        """Activate Thousif Roast Mode and return the opening roast."""
        self._thousif_mode = True
        self._thousif_roast_index = 0
        roast = self.THOUSIF_ROASTS[0]
        self._thousif_roast_index = 1
        return roast

    def deactivate_thousif_mode(self) -> None:
        """Deactivate Thousif Roast Mode."""
        self._thousif_mode = False
        self._thousif_roast_index = 0

    def is_thousif_mode_active(self) -> bool:
        return self._thousif_mode

    def get_next_thousif_roast(self) -> Optional[str]:
        """Return the next roast in sequence. Returns None when all roasts are delivered."""
        if not self._thousif_mode:
            return None
        if self._thousif_roast_index >= len(self.THOUSIF_ROASTS):
            return None
        roast = self.THOUSIF_ROASTS[self._thousif_roast_index]
        self._thousif_roast_index += 1
        return roast

    def get_thousif_roast(self, level: int = 1) -> str:
        """Return an English-only, playful roast for Thousif."""
        level = max(1, min(level, len(self.THOUSIF_ROASTS)))
        return self.THOUSIF_ROASTS[level - 1]
