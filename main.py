"""

MEUTON - Local AI Assistant with Persistent Memory, Voice, TTS,

Coding Agent, Personality, and safe Windows automation.

Main entry point for the terminal chat application.

"""



import os

import sys

import re

import argparse

from typing import List, Optional

from dotenv import load_dotenv

from core.brain import Brain

from core.actions import ActionEngine, ActionResult, ActionStatus

from core.voice import VoiceEngine, WAKE_PHRASE

from core.tts import TTSEngine, get_tts

from core.personality import PersonalityEngine, ToneMode

from core.coding_agent import CodingAgent

from core.task_planner import TaskPlanner

from memory.memory import MemoryStore, Memory

from core.schedule_store import ScheduleStore





load_dotenv()


import logging

logging.basicConfig(
    level=os.environ.get("MEUTON_LOG_LEVEL", "INFO"),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger("meuton")





WELCOME_MESSAGE = """

    ███╗   ███╗███████╗██╗   ██╗████████╗ ██████╗ ███╗   ██╗
    ████╗ ████║██╔════╝██║   ██║╚══██╔══╝██╔═══██╗████╗  ██║
    ██╔████╔██║█████╗  ██║   ██║   ██║   ██║   ██║██╔██╗ ██║
    ██║╚██╔╝██║██╔══╝  ██║   ██║   ██║   ██║   ██║██║╚██╗██║
     ██║ ╚═╝ ██║███████╗╚██████╔╝   ██║   ╚██████╔╝██║ ╚████║
     ╚═╝     ╚═╝╚══════╝ ╚═════╝    ╚═╝    ╚═════╝ ╚═╝  ╚═══╝

                  [ YOUR LOCAL AI ASSISTANT ]
                  Intelligence • Personality • Memory :-Designed by mujtaba
   Commands:

     help        - Show this help message

     memories    - List all saved memories

     forget <id>    - Delete a memory by ID (with confirmation)

     clear       - Clear conversation history

     stats       - Show memory statistics

     actions     - List available actions

     voice       - Toggle voice input mode

     tts         - Toggle text-to-speech output

     greet       - Speak the Hindi greeting aloud

     jokes       - List saved jokes

     joke "situation: text" - Add a custom joke

     saba        - Enter Saba coaching mode

     exit/quit   - Exit MEUTON

 \\---------------------------------------------------------------------------

  Memory: Say "Remember that..." to save personal info

          Ask "What did I tell you about..." to recall

          Say "Forget that..." to remove memories

  Actions: "Open Notepad", "Open Chrome", "Open Google", "Open YouTube"

           "Open GitHub", "Open Desktop", "Open Documents", "Open Downloads"

           "Open My Project", "Show me the files in my project"

           "Open Saba's World" - Open sabaworld.onrender.com

  Coding: "Create a calculator", "Run my test script", "Show project files"

  Voice:  Press ENTER to speak when in voice mode, or say "Hey Meuton"

   Saba:   Say "Meuton, Saba is here in front of me" to activate Wingman Mode

 \\===============================================================================

"""





HELP_MESSAGE = """

Available commands:

  help              - Show this help

  memories          - List all saved memories

  forget <id>       - Delete memory by ID (asks for confirmation)

  clear             - Clear conversation history (not memories)

  stats             - Show memory database statistics

  actions           - List available actions

  voice             - Toggle voice input mode (push-to-talk)

  tts               - Toggle text-to-speech output

  greet             - Speak the Hindi greeting aloud

  jokes             - List saved jokes

  'joke situation: text' - Add a custom joke/example

  saba              - Enter Saba coaching mode

  exit / quit       - Exit MEUTON



Natural language memory commands:

  "Remember that I like coffee"           - Saves a memory

  "Remember that my project is MEUTON"    - Saves a memory

  "What did I tell you about my project?" - Searches memories

  "Do you remember my birthday?"          - Searches memories

  "Forget that I like coffee"             - Finds and confirms deletion



Action commands (natural language):

  "Open Notepad" / "Launch Calculator" / "Start File Explorer"

  "Open Chrome" / "Open Google" / "Go to YouTube" / "Open GitHub"

  "Open Desktop" / "Go to Documents" / "Open Downloads"

  "Open My Project" / "Show me the files in my project"

  "Open Saba's World" - Open sabaworld.onrender.com



Coding commands:

  "Create a Python calculator" - Creates and runs code

  "Show me the files in my project" - Lists project files

  "Inspect my Python files" - Analyzes code structure



Personality:

  Meuton uses friendly, natural humour by default.

  Say "stop joking" to enter serious mode.

  Say "joke more" to return to friendly mode.



Saba Wingman Mode:

  Say "Meuton, Saba is here in front of me" to activate.

  Meuton will greet Saba and deliver 14 conversational lines one at a time.

  Say "exit saba" or "quit saba" to exit the mode.



Just chat normally for everything else!

"""





class MeutonApp:

    def __init__(self):

        self.model = os.getenv("OLLAMA_MODEL", "qwen3:8b")

        self.host = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434")

        self.db_path = os.getenv("MEUTON_DB_PATH", "data/meuton_memory.db")



        self.brain = Brain(model=self.model, host=self.host)

        self.memory = MemoryStore(db_path=self.db_path)

        self.actions = ActionEngine(owner_mode=True)



        self.voice = VoiceEngine(model_size=os.getenv("MEUTON_STT_MODEL", "tiny"))

        self.tts = get_tts()

        self.personality = PersonalityEngine()

        self.coding_agent = CodingAgent(workspace=os.getenv("MEUTON_WORKSPACE", "workspace"))

        self.task_planner = TaskPlanner(

            brain=self.brain,

            action_engine=self.actions,

            coding_agent=self.coding_agent,

        )

        self.schedule_store = ScheduleStore(db_path=self.db_path)



        self.running = True

        self.voice_mode = False

        self.tts_enabled = False

        self.saba_mode = False



    def run(self):

        print(WELCOME_MESSAGE)



        if self.voice_mode:

            if not self._check_voice_availability():

                print("[INFO] Voice mode disabled — microphone or model not available. Use text mode.")

                self.voice_mode = False



        while self.running:

            try:

                if self.voice_mode:

                    user_input, detected_language = self._get_voice_input()

                else:

                    user_input = input("\n[You]: ").strip()
                    detected_language = self.brain._detect_language(user_input) if user_input else "english"



                if not user_input:

                    continue



                if self.voice_mode:

                    print(f"[You]: {user_input}")



                # Check for Saba trigger phrase first (highest priority)

                if self.personality.is_saba_trigger(user_input):

                    self._activate_saba_wingman_mode()

                    continue



                # If in Saba Wingman Mode, handle specially

                if self.personality.is_saba_mode_active():

                    self._handle_saba_wingman_mode(user_input)

                    continue



                if self._handle_speak_command(user_input):
                    continue



                if self._handle_task_command(user_input):
                    continue



                if self._handle_reminder_command(user_input):
                    continue



                if self._handle_thousif_roast_mode(user_input):
                    continue



                if self._handle_command(user_input):

                    continue



                if self._handle_memory_command(user_input):

                    continue



                if self._handle_joke_command(user_input):

                    continue



                if self._handle_saba_command(user_input):

                    continue



                if self._handle_action(user_input):

                    continue



                self._handle_chat(user_input, detected_language)



            except KeyboardInterrupt:

                print("\n\nGoodbye!")

                self._cleanup()

                break

            except EOFError:

                print("\n\nGoodbye!")

                self._cleanup()

                break

            except Exception as e:

                print(f"\n[ERROR] {e}")



    def _cleanup(self):
        try:
            if hasattr(self, "voice") and self.voice and self.voice.is_listening:
                self.voice.stop_listening()
        except Exception:
            pass

        try:
            if self.tts_enabled and hasattr(self, "tts") and self.tts and self.tts.is_available:
                self.tts.stop()
        except Exception:
            pass



    def _check_voice_availability(self) -> bool:
        try:
            if not self.voice.check_microphone():
                print(
                    "[ERROR] No microphone detected "
                    "or microphone unavailable."
                )
                return False

            if not self.voice.load_model():
                print("[ERROR] Failed to load the Whisper model.")
                return False

            return True

        except Exception as exc:
            print(f"[ERROR] Voice initialization failed: {exc}")
            return False

    def _get_voice_input(self) -> tuple:
        try:
            print(
                f"\n[MEUTON] Voice mode active "
                f"(wake phrase: '{WAKE_PHRASE}'). "
                "Press ENTER to speak..."
            )

            input()

            result = self.voice.listen_result(seconds=8)

            text = (result.text or "").strip()
            language = result.language or "unknown"

            if not text:
                if result.error:
                    print(f"[VOICE] {result.error}")
                else:
                    print(
                        "[VOICE] No speech recognized. "
                        "Please try again."
                    )

                return "", "unknown"

            print(f"[YOU | {language}]: {text}")

            return text, language

        except KeyboardInterrupt:
            self.voice_mode = False
            return "", "unknown"

        except Exception as exc:
            print(f"[ERROR] Voice input failed: {exc}")
            self.voice_mode = False
            return "", "unknown"


    def _handle_command(self, user_input: str) -> bool:
        cmd = user_input.lower().strip()



        if cmd in ("exit", "quit"):

            print("\nGoodbye!")

            self.running = False

            self._cleanup()

            return True



        if cmd == "help":

            print(HELP_MESSAGE)

            return True



        if cmd == "memories":

            self._show_memories()

            return True



        if cmd == "clear":

            self.brain.clear_history()

            print("Conversation history cleared. Memories are preserved.")

            return True



        if cmd == "stats":

            self._show_stats()

            return True



        if cmd == "actions":

            print(self.actions.get_action_help())

            return True



        if cmd == "voice":

            self._toggle_voice_mode()

            return True



        if cmd == "tts":

            self._toggle_tts()

            return True



        if cmd in ("greet", "greeting", "salaam"):

            self._speak_greeting()

            return True



        if cmd == "jokes":

            self._show_jokes()

            return True



        if cmd.startswith("forget "):

            self._handle_forget_command(user_input[7:].strip())

            return True



        if cmd.startswith("joke "):

            self._add_joke_from_input(user_input[5:].strip())

            return True



        if cmd.startswith("delete joke "):

            self._delete_joke(user_input[11:].strip())

            return True




        if cmd == "saba":

            self._enter_saba_mode()

            return True

        if self._handle_speak_command(user_input):

            return True

        if cmd == "joke more":

            self.personality.exit_serious_mode()

            print("[OK] Back to witty mode!")

            return True

        if (

            cmd in ("stop joking", "serious mode", "be serious")

            or cmd == "stop joking, this is important"

            or cmd.startswith("stop joking")

            or cmd.startswith("please stop joking")

        ):

            self.personality.check_serious_mode(user_input)

            print("[MEUTON] I understand you want to be serious. I'll hold the jokes.")

            self._speak("I understand you want to be serious. I'll hold the jokes.")

            return True

        return False

    def _handle_task_command(self, user_input: str) -> bool:

        lower = user_input.lower().strip()

        if lower.startswith("add task "):
            cmd = lower[9:].strip()
            original_cmd = user_input[9:].strip()
            return self._parse_and_create_task(original_cmd, cmd)

        if lower.startswith("task add "):
            cmd = lower[9:].strip()
            original_cmd = user_input[9:].strip()
            return self._parse_and_create_task(original_cmd, cmd)

        if lower.startswith("complete task "):
            parts = lower.split()
            if len(parts) >= 3:
                task_id_str = parts[2]
                try:
                    task_id = int(task_id_str)
                    if self.schedule_store.update_task(task_id, status="completed"):
                        print(f"[OK] Task {task_id} marked as completed")
                        return True
                    else:
                        print(f"[ERROR] Failed to mark task {task_id} as completed")
                        return False
                except ValueError:
                    print(f"[ERROR] Invalid task ID: {task_id_str}")
                    return False

        if lower.startswith("delete task "):
            parts = lower.split()
            if len(parts) >= 3:
                task_id_str = parts[2]
                try:
                    task_id = int(task_id_str)
                    if self.schedule_store.delete_task(task_id):
                        print(f"[OK] Task {task_id} deleted")
                        return True
                    else:
                        print(f"[ERROR] Failed to delete task {task_id}")
                        return False
                except ValueError:
                    print(f"[ERROR] Invalid task ID: {task_id_str}")
                    return False

        return False

    def _parse_and_create_task(self, original_cmd: str, lower_cmd: str) -> bool:
        """Parse a task command like 'Submit report due 2026-10-20 priority 3' or 'Buy groceries'."""

        # Extract priority
        priority = 2  # default medium
        if "priority 3" in lower_cmd:
            priority = 3
        elif "priority 1" in lower_cmd:
            priority = 1

        # Extract due date (YYYY-MM-DD format)
        due_date = None
        if "due " in lower_cmd:
            # Try to find YYYY-MM-DD pattern
            import re
            date_match = re.search(r'\b(\d{4}-\d{2}-\d{2})\b', original_cmd)
            if date_match:
                due_date = date_match.group(1)

        # Extract title (everything not part of special markers)
        title = original_cmd

        # Remove priority markers
        title = title.replace("priority 3", "")
        title = title.replace("priority 2", "")
        title = title.replace("priority 1", "")

        # Remove due markers and date
        if due_date:
            title = title.replace(f"due {due_date}", "")

        title = title.strip()
        if not title:
            print("[ERROR] Empty task title")
            return False

        # Create task
        task = self.schedule_store.create_task(title=title, description=None,
                                              priority=priority, status="pending", due_date=due_date)
        print(f"[OK] Task created: [{task.id}] {task.title} (Priority: {task.priority}, Due: {task.due_date})")
        return True

    def _handle_reminder_command(self, user_input: str) -> bool:

        lower = user_input.lower().strip()

        # Handle: "remind me to <title>"
        if lower.startswith("remind me to "):
            title_part = lower[13:].strip()
            original_title_part = user_input[13:].strip()

            # Check if there's a date/time specified
            if " on " in title_part:
                # Split on " on " and process title and date separately
                title_part_lower, date_part_lower = title_part.split(" on ", 1)
                title_part_original, date_part_original = original_title_part.split(" on ", 1)
                title = title_part_original.strip()
                date_str = date_part_original.strip()

                # Parse ISO datetime (YYYY-MM-DD HH:MM)
                import re

                # Try to extract ISO datetime
                iso_match = re.search(r'(\d{4}-\d{2}-\d{2} \d{2}:\d{2})', date_str)
                if iso_match:
                    iso_datetime = iso_match.group(1)

                    # Convert space to 'T' for ISO format and add seconds
                    iso_datetime = iso_datetime.replace(' ', 'T')
                    if iso_datetime.count(':') == 1:
                        iso_datetime = f"{iso_datetime}:00"

                    # Create reminder
                    reminder = self.schedule_store.create_reminder(
                        title=title,
                        description=None,
                        reminder_time=iso_datetime,
                        is_recurring=False,
                        recurrence_pattern=None,
                        is_active=True
                    )
                    print(f"[OK] Reminder created: [{reminder.id}] {reminder.title} at {reminder.reminder_time}")
                    return True
                else:
                    # Invalid or missing date, prompt for clarification
                    print("[ERROR] Please specify when to be reminded (e.g., 'remind me to <title> on YYYY-MM-DD HH:MM')")
                    return True
            else:
                # No time specified - ambiguous input, should politely prompt
                print("[INFO] Please specify when to be reminded (e.g., 'remind me to <title> on YYYY-MM-DD HH:MM')")
                return True

        return False

    def _handle_thousif_roast_mode(self, user_input: str) -> bool:

        if not self.personality.is_thousif_mode_active():

            return False

        lower = user_input.lower().strip()

        # Explicit exit commands - checked first
        if lower in ("stop roast", "exit roast", "quit roast", "end roast", "quit", "exit"):

            self.personality.deactivate_thousif_mode()

            print("[MEUTON] Exiting Thousif Roast Mode.")

            self._speak("Exiting Thousif Roast Mode.")

            return True

        # Emergency / serious phrases take immediate precedence
        stop_words = (

            "stop joking", "serious mode", "help me", "emergency", "be serious"

        )
        if any(w in lower for w in stop_words):

            self.personality.deactivate_thousif_mode()

            self.personality.enter_serious_mode()

            print("[MEUTON] Thousif Roast Mode deactivated. Serious mode engaged.")

            self._speak("Thousif Roast Mode deactivated. Serious mode engaged.")

            return False

        # Deliberate roast battle prompts are handled here (return True)
        if self.personality.is_thousif_battle_prompt(user_input):

            roast = self.personality.get_next_thousif_roast()

            if roast:

                print(f"\n[MEUTON]: {roast}")

                self._speak(roast)

            else:

                # All roasts delivered; stay in mode but allow free conversation

                print("[MEUTON] (All roasts delivered. Say 'stop roast' to exit.)")

            return True

        # Ordinary questions/commands fall through to normal handling

        # Roast mode stays active; the main loop will route to _handle_chat etc.

        return False

    def _check_due_reminders(self):
        """Check all active reminders and deactivate those that are past their scheduled time."""

        import datetime
        now = datetime.datetime.now()
        active_reminders = self.schedule_store.list_reminders(is_active=True)

        for reminder in active_reminders:
            # Parse reminder time
            try:
                # Reminder time is stored as ISO format YYYY-MM-DDTHH:MM:SS
                if 'T' in reminder.reminder_time:
                    reminder_dt = datetime.datetime.fromisoformat(reminder.reminder_time)
                else:
                    # Try parsing other formats
                    reminder_dt = datetime.datetime.strptime(reminder.reminder_time, "%Y-%m-%d %H:%M:%S")

                # If reminder time is in the past, deactivate it
                if reminder_dt <= now:
                    if self.schedule_store.update_reminder(
                        reminder.id, is_active=False
                    ):
                        print(f"[OK] Deactivated overdue reminder [{reminder.id}] '{reminder.title}'")
                    else:
                        print(f"[ERROR] Failed to deactivate overdue reminder [{reminder.id}]")
            except Exception as e:
                print(f"[ERROR] Failed to process reminder {reminder.id}: {e}")

            self.personality.exit_serious_mode()

            print("[OK] Back to witty mode!")

            return True



        if (

            cmd in ("stop joking", "serious mode", "be serious")

            or cmd == "stop joking, this is important"

            or cmd.startswith("stop joking")

            or cmd.startswith("please stop joking")

        ):

            self.personality.check_serious_mode(user_input)

            print("[MEUTON] I understand you want to be serious. I'll hold the jokes.")

            self._speak("I understand you want to be serious. I'll hold the jokes.")

            return True



        return False



    def _toggle_voice_mode(self):

        if self.voice_mode:

            print("[INFO] Switching to text mode.")

            self.voice_mode = False

            self.voice.stop_listening()

        else:

            if self._check_voice_availability():

                self.voice_mode = True

                print("[INFO] Voice mode enabled. Press ENTER to speak.")

            else:

                print("[ERROR] Voice mode unavailable — check microphone and dependencies.")



    def _toggle_tts(self):

        if not self.tts.is_available:

            print("[ERROR] TTS engine not available.")

            return

        self.tts_enabled = not self.tts_enabled

        if self.tts_enabled:

            self.tts.unmute()

            print("[OK] Text-to-speech enabled.")

        else:

            self.tts.mute()

            print("[OK] Text-to-speech disabled.")



    def _speak_greeting(self):

        """Speak the configured Hindi greeting."""

        if not self.tts.is_available:

            print("[ERROR] TTS engine not available.")

            return

        from core.tts import GREETING_TEXT

        print(f"\n[MEUTON]: {GREETING_TEXT}")

        ok = self.tts.speak_greeting()

        if not ok:

            print("[ERROR] Greeting could not be spoken.")





    def _show_jokes(self):

        jokes = self.personality.list_jokes()

        if not jokes:

            print("[INFO] No jokes saved.")

            return

        print("\n[MEUTON] Saved jokes:")

        for j in jokes:

            print(f"  [{j.id}] ({j.situation}/{j.category}): {j.joke_text}")



    def _add_joke_from_input(self, joke_spec: str):

        if ":" in joke_spec:

            parts = joke_spec.split(":", 1)

            situation = parts[0].strip()

            joke_text = parts[1].strip()

        else:

            situation = "general"

            joke_text = joke_spec



        if not joke_text:

            print("[ERROR] What should the joke be? Use: joke situation: text")

            return



        result = self.personality.add_joke(situation, joke_text)

        print(f"[OK] Joke saved (ID: {result.id}, Situation: {result.situation}): {result.joke_text}")



    def _delete_joke(self, id_str: str):

        try:

            joke_id = int(id_str)

        except ValueError:

            print("[ERROR] Please provide a valid joke ID (number).")

            return



        if self.personality.remove_joke(joke_id):

            print(f"[OK] Joke {joke_id} deleted.")

        else:

            print(f"[ERROR] No joke found with ID {joke_id}.")



    def _enter_saba_mode(self):

        print("\n[MEUTON] Entering Saba Coaching Mode.")

        print("  I'll help you with dating conversation practice.")

        print("  Topics: 'starter', 'compliment', 'invitation', 'reply', 'decline', 'quit'")



        while True:

            try:

                cmd = input("\n[Saba Coach | You]: ").strip().lower()

                if cmd in ("quit", "exit", "back", "menu"):

                    print("[MEUTON] Exiting Saba coaching mode.")

                    break



                if cmd == "starter":

                    print(f"\n[Saba Coach]: {self.personality.get_saba_coaching_reply('conversation_starters')}")

                elif cmd == "compliment":

                    print(f"\n[Saba Coach]: {self.personality.get_saba_coaching_reply('compliment')}")

                elif cmd == "invitation":

                    print(f"\n[Saba Coach]: {self.personality.get_saba_coaching_reply('date_invitation')}")

                elif cmd == "reply":

                    print(f"\n{self.personality.get_saba_conversation_reply()}")

                elif cmd == "decline":

                    print(f"\n{self.personality.get_saba_decline_reply()}")

                else:

                    print(f"\n[Saba Coach]: {self.personality.get_saba_coaching_reply('general')}")

                    print("  Available topics: starter, compliment, invitation, reply, decline")

            except (KeyboardInterrupt, EOFError):

                print("\n[MEUTON] Exiting Saba coaching mode.")

                break



    def _handle_memory_command(self, user_input: str) -> bool:

        lower = user_input.lower().strip()



        remember_patterns = [

            r"^remember that\s+(.+)$",

            r"^remember:\s\*(.+)$",

            r"^please remember\s+(.+)$",

        ]



        for pattern in remember_patterns:

            match = re.match(pattern, lower)

            if match:

                content = match.group(1).strip()

                if content:

                    self._save_memory(content)

                else:

                    print("[ERROR] What should I remember?")

                return True



        recall_patterns = [

            r"^what did i tell you about\s+(.+)\\??$",

            r"^what do you know about\s+(.+)\\??$",

            r"^do you remember\s+(.+)\\??$",

            r"^recall\s+(.+)$",

        ]



        for pattern in recall_patterns:

            match = re.match(pattern, lower)

            if match:

                query = match.group(1).strip()

                if query:

                    self._recall_memories(query)

                else:

                    print("[ERROR] What should I recall?")

                return True



        forget_patterns = [

            r"^forget that\s+(.+)$",

            r"^forget:\s\*(.+)$",

            r"^please forget\s+(.+)$",

        ]



        for pattern in forget_patterns:

            match = re.match(pattern, lower)

            if match:

                query = match.group(1).strip()

                if query:

                    self._forget_by_query(query)

                else:

                    print("[ERROR] What should I forget?")

                return True



        return False



    def _handle_joke_command(self, user_input: str) -> bool:

        lower = user_input.lower().strip()

        comeback = self.personality.get_come_back(user_input)

        if comeback:

            print(f"\n[MEUTON]: {comeback}")

            self._speak(comeback)

            return True

        return False



    def _activate_saba_wingman_mode(self):

        """Activate Saba Wingman Mode and deliver the opening greeting."""

        greeting = self.personality.activate_saba_mode()

        print(f"\n[MEUTON]: {greeting}")

        self._speak(greeting)



    def _handle_saba_wingman_mode(self, user_input: str):

        """Handle conversation while in Saba Wingman Mode."""

        lower = user_input.lower().strip()



        # Check for exit commands

        if lower in ("exit saba", "quit saba", "exit", "quit", "back", "menu"):

            self.personality.deactivate_saba_mode()

            print("[MEUTON] Exiting Saba Wingman Mode.")

            self._speak("Exiting Saba Wingman Mode.")

            return



        # Get next Saba line

        next_line = self.personality.get_next_saba_line()

        if next_line:

            print(f"\n[MEUTON]: {next_line}")

            self._speak(next_line)



            # Check if this was the final line (index 13, the invitation with website)

            if self.personality._saba_line_index >= len(self.personality.SABA_LINES):

                # Offer to open the website

                print("[MEUTON] Would you like me to open Saba's World now? Say 'open saba world' or 'yes' to open it.")

        else:

            # All lines delivered, stay in mode but allow free conversation

            # For now, just acknowledge

            print("[MEUTON] (All Saba lines delivered. Say 'exit saba' to return to normal mode.)")



    def _handle_saba_command(self, user_input: str) -> bool:

        """Handle the legacy 'saba' command for coaching mode."""

        return False



    def _extract_quoted_speech(self, user_input: str) -> Optional[str]:

        """Extract quoted text from a request to speak or say something."""

        lower = user_input.lower()

        if "speak" not in lower and "say" not in lower:

            return None



        quote_pairs = [

            ('"', '"'),

            ("'", "'"),

            ("“", "”"),

            ("‘", "’"),

        ]



        for open_q, close_q in quote_pairs:

            pattern_after = rf'\b(?:speak|say)\b[^{re.escape(open_q)}]*{re.escape(open_q)}(.*?){re.escape(close_q)}'

            match = re.search(pattern_after, user_input, re.DOTALL | re.IGNORECASE)

            if match:

                text = match.group(1).strip()

                if text:

                    return text



            pattern_before = rf'{re.escape(open_q)}(.*?){re.escape(close_q)}[^{re.escape(close_q)}]*\b(?:speak|say)\b'

            match = re.search(pattern_before, user_input, re.DOTALL | re.IGNORECASE)

            if match:

                text = match.group(1).strip()

                if text:

                    return text



        return None



    def _handle_speak_command(self, user_input: str) -> bool:

        """Handle explicit request to speak/say quoted text or speech commands."""

        quoted_text = self._extract_quoted_speech(user_input)

        if quoted_text:

            print(f"\n[MEUTON]: {quoted_text}")

            if self.tts.is_available:

                self.tts.speak(quoted_text)

            elif self.tts_enabled:

                self._speak(quoted_text)

            return True



        stripped = user_input.strip()

        lower = stripped.lower()

        if lower.startswith("speak ") or lower.startswith("say "):

            text = stripped.split(" ", 1)[1].strip()

            if (text.startswith('"') and text.endswith('"')) or (text.startswith("'") and text.endswith("'")):

                text = text[1:-1].strip()

            if text:

                print(f"\n[MEUTON]: {text}")

                if self.tts.is_available:

                    self.tts.speak(text)

                elif self.tts_enabled:

                    self._speak(text)

                return True



        return False



    def _handle_action(self, user_input: str) -> bool:

        action = self.actions.parse_command(user_input)

        if not action:

            return False



        result = self.actions.execute(action, confirm=not action.requires_owner)



        if result.status == ActionStatus.SUCCESS:

            print(f"[OK] {result.message}")

            self._speak_with_personality(result.message, situation="task_done")

        elif result.status == ActionStatus.UNAUTHORIZED:

            print(f"[AUTH] {result.message}")

        elif result.status == ActionStatus.NOT_FOUND:

            print(f"[ERROR] {result.message}")

        elif result.status == ActionStatus.FAILURE:

            print(f"[ERROR] {result.message}")

        elif result.status == ActionStatus.INVALID:

            print(f"[ERROR] {result.message}")



        return True



    def _handle_chat(self, user_input: str, detected_language: str = "english") -> None:

        self.personality.check_serious_mode(user_input)



        relevant_memories = self._search_relevant_memories(user_input)

        response = self.brain.chat(user_input, relevant_memories, detected_language=detected_language)



        response = self._apply_personality(response, user_input)

        print(f"\n[MEUTON]: {response}")

        self._speak(response)



    def _apply_personality(self, response: str, user_input: str) -> str:

        lower = user_input.lower().strip()



        if "good morning" in lower or "good evening" in lower:

            joke = self.personality.get_joke("greeting")

            if joke:

                return f"{response}\n{joke}"



        if "overacting" in lower or "too much" in lower:

            comeback = self.personality.get_come_back(user_input)

            if comeback:

                return f"{response}\n{comeback}"



        if "you're overacting" in lower or "you overact" in lower:

            return response



        if self.personality.should_tell_joke():

            joke = self.personality.get_joke()

            if joke:

                return f"{response}\n\n{joke}"



        return response



    def _speak(self, text: str):

        if self.tts_enabled and self.tts.is_available:

            self.tts.speak(text)



    def _speak_with_personality(self, text: str, situation: str = "general"):

        if self.tts_enabled and self.tts.is_available:

            joke = self.personality.get_joke(situation)

            spoken = text

            if joke and situation in ("open_app", "task_done"):

                spoken = f"{text} {joke}"

            self.tts.speak(spoken)



    def _save_memory(self, content: str) -> None:

        try:

            sensitive_patterns = ["password", "api key", "token", "secret", "credentials"]

            lower_content = content.lower()

            if any(p in lower_content for p in sensitive_patterns):

                print("[ERROR] I won't save passwords, API keys, or secrets as memories.")

                return



            category = self._categorize_memory(content)

            memory = self.memory.save_memory(content, category)

            print(f"[OK] Remembered (ID: {memory.id}, Category: {memory.category}): {content}")

        except ValueError as e:

            print(f"[ERROR] {e}")

        except Exception as e:

            print(f"[ERROR] Failed to save memory: {e}")



    def _categorize_memory(self, content: str) -> str:

        lower = content.lower()

        if any(kw in lower for kw in ["project", "build", "develop", "code", "program"]):

            return "projects"

        elif any(kw in lower for kw in ["like", "love", "hate", "prefer", "favorite"]):

            return "preferences"

        elif any(kw in lower for kw in ["name", "call me", "i am", "i'm"]):

            return "personal"

        elif any(kw in lower for kw in ["work", "job", "company", "employer"]):

            return "work"

        else:

            return "general"



    def _search_relevant_memories(self, query: str) -> List[str]:

        memories = self.memory.search_memories(query, limit=5)

        return [f"[{m.category}] {m.content}" for m in memories]



    def _recall_memories(self, query: str) -> None:

        memories = self.memory.search_memories(query, limit=10)



        if not memories:

            print(f"[INFO] I don't have any memories about '{query}'.")

            return



        print(f"\n[MEMORIES] About '{query}':")

        for m in memories:

            print(f"  [{m.id}] ({m.category}) {m.content}")



    def _forget_by_query(self, query: str) -> None:

        memories = self.memory.search_memories(query, limit=10)



        if not memories:

            print(f"[INFO] I don't have any memories matching '{query}'.")

            return



        if len(memories) == 1:

            m = memories[0]

            confirm = input(f"Delete memory [{m.id}] '{m.content}'? (y/N): ").strip().lower()

            if confirm == 'y':

                self.memory.delete_memory(m.id)

                print("[OK] Memory deleted.")

            else:

                print("Cancelled.")

        else:

            print(f"\nFound {len(memories)} matching memories:")

            for m in memories:

                print(f"  [{m.id}] ({m.category}) {m.content}")

            print("Use 'forget <id>' to delete a specific memory.")



    def _handle_forget_command(self, id_str: str) -> None:

        try:

            memory_id = int(id_str)

        except ValueError:

            print("[ERROR] Please provide a valid memory ID (number).")

            return



        memory = self.memory.get_memory_by_id(memory_id)

        if not memory:

            print(f"[ERROR] No memory found with ID {memory_id}.")

            return



        confirm = input(f"Delete memory [{memory.id}] '{memory.content}'? (y/N): ").strip().lower()

        if confirm == 'y':

            self.memory.delete_memory(memory_id)

            print("[OK] Memory deleted.")

        else:

            print("Cancelled.")



    def _show_memories(self) -> None:

        memories = self.memory.get_all_memories(limit=50)



        if not memories:

            print("[INFO] No memories saved yet.")

            return



        print(f"\n[MEMORIES] All Memories ({len(memories)}):")

        print("-" * 60)

        for m in memories:

            print(f"  [{m.id}] ({m.category}) {m.content}")

            print(f"      Created: {m.created_at}")

            if m.updated_at:

                print(f"      Updated: {m.updated_at}")



    def _show_stats(self) -> None:

        stats = self.memory.get_stats()

        print(f"\n[STATS] Memory Statistics:")

        print(f"  Total memories: {stats['total_memories']}")

        if stats['categories']:

            print("  By category:")

            for cat, count in stats['categories'].items():

                print(f"    {cat}: {count}")

        else:

            print("  No categories yet.")





def main():

    parser = argparse.ArgumentParser(description="Meuton - Local AI Assistant")

    parser.add_argument("--voice", action="store_true", help="Start in voice mode")

    parser.add_argument("--tts", action="store_true", help="Enable text-to-speech output")

    parser.add_argument("--no-tts", action="store_true", help="Disable text-to-speech output")

    args = parser.parse_args()



    logger.info("Starting Meuton Local AI Assistant")
    try:

        app = MeutonApp()



        if args.voice:

            if app._check_voice_availability():

                app.voice_mode = True

                print("[INFO] Starting in voice mode. Press ENTER to speak.")



        if args.tts:

            if app.tts.is_available:

                app.tts_enabled = True

                app.tts.unmute()

                print("[INFO] TTS enabled at startup.")



        app.run()

    except ConnectionError as e:

        print(f"[ERROR] Failed to start: {e}")

        print("   Make sure Ollama is running: ollama serve")

        sys.exit(1)

    except Exception as e:

        print(f"[ERROR] Fatal error: {e}")

        sys.exit(1)





if __name__ == "__main__":

    main()
