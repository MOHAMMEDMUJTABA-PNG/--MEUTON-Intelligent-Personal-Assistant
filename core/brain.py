
"""
MEUTON Core Brain - Conversation engine using Ollama.
"""

import re
from dataclasses import dataclass
from typing import Dict, List, Optional

from ollama import Client, ResponseError


@dataclass
class Message:
    role: str
    content: str


IDENTITY_RESPONSE = (
    "All praise be to the Lord Allah, who created the human brain beautifully. "
    "I am Meuton, the friend and personal assistant of Mujtaba. Mujtaba is my boss who created me."
)


MULTILINGUAL_SYSTEM_PROMPT = (
    "You are Meuton, a helpful, friendly, and concise local AI assistant. "
    "You run locally on the user's machine using a Qwen3 model via Ollama. "
    "You may use a persistent memory system for personal information that the "
    "user explicitly asks you to remember. Answer naturally and concisely. "
    "Never pretend to have performed actions you have not actually performed. "
    "Do not save information to memory unless explicitly asked.\n\n"

    "IDENTITY: If the user asks who you are, who created you, or similar "
    "identity questions, respond exactly: "
    "\"All praise be to the Lord Allah, who created the human brain beautifully. "
    "I am Meuton, the friend and personal assistant of Mujtaba.\"\n\n"

    "LANGUAGE: Detect the language the user writes in and reply in the same "
    "language by default. Support English, Hindi, Urdu (including Roman Urdu), "
    "Kannada, Telugu, Arabic, and other languages the model can handle. "
    "If the user explicitly requests another language, use that language. "
    "Preserve the user's intended meaning. Keep responses natural, friendly, "
    "and easy to understand.\n\n"

    "UNICODE: Preserve Unicode characters correctly across different scripts "
    "to support text-to-speech."
)


class Brain:
    def __init__(
        self,
        model: str = "qwen3:1.7b",
        host: str = "http://127.0.0.1:11434",
        system_prompt: Optional[str] = None,
        timeout: int = 120,
    ):
        self.model = model
        self.host = host
        self.timeout = timeout

        self.client = Client(host=host, timeout=timeout)
        self.conversation_history: List[Message] = []

        self.system_prompt = (
            system_prompt or MULTILINGUAL_SYSTEM_PROMPT
        )

        self.is_connected: bool = False
        self._connection_error: Optional[str] = None
        self._verify_connection()

    def _is_identity_question(self, user_message: str) -> bool:
        """Detect common questions about Meuton's identity."""

        latin_patterns = [
            r"\bwho are you\b",
            r"\bwhat are you\b",
            r"\bwho created you\b",
            r"\bwho made you\b",
            r"\bwhat is your name\b",
            r"\bwhat's your name\b",
            r"\bidentify yourself\b",
            r"\btell me about yourself\b",
            r"\bhey meuton,?\s+who\b",
            r"\bwake up,?\s+meuton,?\s+who\b",
            r"\bmeuton,?\s+who\b",
        ]

        non_latin_patterns = [
            "आप कौन हैं",
            "तुम कौन हो",
            "आपका नाम क्या है",
            "آپ کون ہیں",
            "آپ کا نام کیا ہے",
            "ನೀವು ಯಾರು",
            "ನಿಮ್ಮ ಹೆಸರು ಏನು",
            "మీరు ఎవరు",
            "మీ పేరు ఏమిటి",
            "من أنت",
            "ما اسمك",
        ]

        text = user_message.lower().strip()

        if any(re.search(pattern, text) for pattern in latin_patterns):
            return True

        return any(
            pattern in text for pattern in non_latin_patterns
        )

    def _detect_language(self, text: str) -> str:
        """Script and vocabulary-based language detection.

        Distinguishes Urdu from Arabic, prevents English 'the' false positives
        in Roman Urdu, and detects Hindi, Kannada, Telugu, and English.
        """
        # Check Arabic/Perso-Arabic script
        if re.search(r"[\u0600-\u06FF]", text):
            # Characters unique to Urdu / Perso-Arabic (not used in Standard Arabic):
            # ٹ (0679), ڈ (0688), ڑ (0691), ں (06BA), ے (06D2), ہ (06C1), ۂ (06C2),
            # پ (067E), چ (0686), ژ (0698), گ (06AF), ھ (06BE), ۓ (06D3)
            urdu_char_pattern = (
                r"[\u0679\u0688\u0691\u06BA\u06D2\u06C1\u06C2\u067E\u0686\u0698\u06AF\u06BE\u06D3]"
            )
            # Common Urdu words in Perso-Arabic script
            urdu_word_pattern = (
                r"\b(کیا|ہیں|ہوں|تھا|تھی|تھے|نہیں|کون|بہت|مجھے|آپ|کیسے|اور|کہ|سے|کو|کا|کی|کے)\b"
            )
            if re.search(urdu_char_pattern, text) or re.search(urdu_word_pattern, text):
                return "urdu"
            return "arabic"

        if re.search(r"[\u0900-\u097F]", text):
            return "hindi"

        if re.search(r"[\u0C80-\u0CFF]", text):
            return "kannada"

        if re.search(r"[\u0C00-\u0C7F]", text):
            return "telugu"

        lower_text = text.lower()

        # Strong Roman Urdu keywords (specific to Hindustani, virtually zero false positives in English)
        strong_matches = len(
            re.findall(
                r"\b(kya|kaise|kaisa|kyun|kahan|kaun|kaisay|theek|acha|accha|"
                r"bohot|bahut|shukriya|mujhe|tujhe|humein|aapka|aapke|aapki|"
                r"tumhara|tumhari|tumhare|uska|uski|unka|unki|hamara|hamari|hamare|"
                r"chahiye|karo|karna|karein|karunga|karoge|karenge|hota|hoti|hote|"
                r"raha|rahi|rahe|hoon|hain|dost|shuru|khatam|batao|bolo|suno|haal)\b",
                lower_text,
            )
        )

        # Secondary Roman Urdu tokens
        secondary_matches = len(
            re.findall(
                r"\b(tha|thi|thay|nahi|nahin|ji|bhi|aur|yeh|woh|hai|kar|aap|hum|kab)\b",
                lower_text,
            )
        )

        # Ambiguous tokens (can collide with common English words like 'the', 'main', 'han', 'sab', 'koi')
        ambiguous_matches = len(
            re.findall(r"\b(the|han|sab|koi|main)\b", lower_text)
        )

        # English indicator words
        english_matches = len(
            re.findall(
                r"\b(what|where|when|why|who|how|which|is|are|was|were|am|"
                r"have|has|had|do|does|did|can|could|should|would|will|"
                r"the|this|that|these|those|with|from|about|for|of|in|on|at|to|by|an|a|please)\b",
                lower_text,
            )
        )

        urdu_score = (
            (strong_matches * 2)
            + secondary_matches
            + (1 if (ambiguous_matches > 0 and strong_matches > 0) else 0)
        )

        if strong_matches > 0 or (
            secondary_matches >= 2 and urdu_score > english_matches
        ):
            return "roman_urdu"

        return "english"

    def _verify_connection(self) -> bool:
        """Check whether the Ollama service is reachable."""

        try:
            self.client.list()
            self.is_connected = True
            self._connection_error = None
            return True
        except Exception as exc:
            self.is_connected = False
            self._connection_error = str(exc)
            return False

    def _build_messages(
        self,
        user_message: str,
        relevant_memories: Optional[List[str]] = None,
        detected_language: Optional[str] = None,
    ) -> List[Dict[str, str]]:
        """Build the messages sent to Ollama."""

        messages = [
            {
                "role": "system",
                "content": self.system_prompt,
            }
        ]

        whisper_lang_map = {
            "en": "english",
            "hi": "hindi",
            "ur": "urdu",
            "ar": "arabic",
            "kn": "kannada",
            "te": "telugu",
        }

        lang = None
        if detected_language:
            norm = detected_language.lower().strip()
            lang = whisper_lang_map.get(norm, norm)

        if not lang or lang == "unknown":
            lang = self._detect_language(user_message)

        language_instructions = {
            "english": "Reply in English.",
            "hindi": "Reply in Hindi using Devanagari script.",
            "urdu": "Reply in Urdu using Nastaliq/Arabic script.",
            "roman_urdu": "Reply in Roman Urdu/Hindi using Latin script.",
            "arabic": "Reply in Arabic.",
            "kannada": "Reply in Kannada.",
            "telugu": "Reply in Telugu.",
        }

        instruction = language_instructions.get(
            lang,
            "Reply in English.",
        )

        messages.append(
            {
                "role": "system",
                "content": f"Language instruction: {instruction}",
            }
        )

        if relevant_memories:
            memory_context = "\n".join(
                f"- {memory}" for memory in relevant_memories
            )

            messages.append(
                {
                    "role": "system",
                    "content": (
                        "Relevant memories for this conversation:\n"
                        f"{memory_context}"
                    ),
                }
            )

        for message in self.conversation_history:
            messages.append(
                {
                    "role": message.role,
                    "content": message.content,
                }
            )

        messages.append(
            {
                "role": "user",
                "content": user_message,
            }
        )

        return messages

    def chat(
        self,
        user_message: str,
        relevant_memories: Optional[List[str]] = None,
        detected_language: Optional[str] = None,
    ) -> str:
        """Generate a response to the user's message.

        Calls the Ollama model and returns the full assistant response string.
        Conversation history is updated with the user message and the full
        response. When the model is unavailable an informative message is
        returned and no exception propagates.
        """

        if not user_message or not user_message.strip():
            return "I didn't catch that. Could you say it again?"

        user_message = user_message.strip()

        if self._is_identity_question(user_message):
            assistant_response = IDENTITY_RESPONSE

            self.conversation_history.extend(
                [
                    Message(role="user", content=user_message),
                    Message(
                        role="assistant",
                        content=assistant_response,
                    ),
                ]
            )

            return assistant_response

        if not self.is_connected and not self._verify_connection():
            return (
                "Ollama is currently unreachable. "
                f"Please start Ollama (e.g. 'ollama serve') to chat with Meuton. (Host: {self.host})"
            )

        messages = self._build_messages(
            user_message,
            relevant_memories,
            detected_language=detected_language,
        )

        try:
            response = self.client.chat(
                model=self.model,
                messages=messages,
                stream=False,
            )

            assistant_response = response["message"]["content"] or ""

            self.conversation_history.extend(
                [
                    Message(role="user", content=user_message),
                    Message(
                        role="assistant",
                        content=assistant_response,
                    ),
                ]
            )

            return assistant_response

        except ResponseError as exc:
            return f"Model error: {exc.error}"

        except Exception as exc:
            self.is_connected = False
            self._connection_error = str(exc)
            return (
                "I couldn't generate a response. "
                f"Please check that Ollama is running. Details: {exc}"
            )

    def clear_history(self) -> None:
        """Clear the in-memory conversation history."""
        self.conversation_history.clear()

    def get_history(self) -> List[Message]:
        """Return a copy of the conversation history."""
        return self.conversation_history.copy()

    def set_system_prompt(self, prompt: str) -> None:
        """Update the system prompt used for future messages."""

        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("System prompt must be a non-empty string.")

        self.system_prompt = prompt.strip()
