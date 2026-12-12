<<<<<<< HEAD
# MEUTON — Local AI Assistant with Persistent Memory, Action Engine, Voice & Personality

A personal AI assistant that runs entirely on your machine using Ollama and Qwen3, with SQLite-based persistent memory, an allowlisted action engine for safe Windows automation, local voice I/O, a coding agent, and a JARVIS-style personality.

## Features

- 🤖 **Local AI Chat** — Uses Qwen3:1.7b via Ollama (no cloud APIs)
- 💾 **Persistent Memory** — SQLite database stores personal facts permanently
- 🔍 **Smart Recall** — Natural language memory search and retrieval
- 🗑️ **Controlled Forgetting** — Explicit confirmation before deleting memories
- 🛡️ **Privacy First** — All data stays on your machine
- 💬 **Natural Conversation** — Friendly, witty personality with comebacks
- 😂 **JARVIS-Style Humour** — Context-aware jokes, custom joke memory, tone switching
- 🌍 **Multilingual Support** — Detects and replies in your language (English, Hindi, Urdu, Kannada, Telugu, Arabic, and more)
- 🆔 **Consistent Identity** — Fixed response for "Who are you?" questions
- 🎤 **Voice Input** — Local Whisper STT with push-to-talk and wake phrase ("hey meuton")
- 🔊 **Text-to-Speech** — Local pyttsx3 TTS with mute, rate, and volume control
- ⚡ **Action Engine** — Safe, allowlisted Windows actions (apps, websites, folders, file listing)
- 🧠 **Streaming Responses** — Token-by-token display from Ollama model; answers appear progressively in the terminal
- 🧑‍💻 **Coding Agent** — Creates, runs, and debugs Python code in a sandboxed workspace
- 🤖 **Multi-Step Agent** — Bounded task planning with verification and retry
- 💕 **Saba Mode** — Dating conversation coach with consent-aware behaviour
- 🔐 **Owner Authorization** — Sensitive actions require explicit owner confirmation

## Prerequisites

- Windows 10/11
- Python 3.13+
- [Ollama](https://ollama.ai) installed and running
- Qwen3:1.7b model pulled: `ollama pull qwen3:1.7b`

## Setup

1. **Clone or navigate to the project:**
   ```powershell
   cd C:\Users\Dell\MEUTON
   ```

2. **Activate the virtual environment:**
   ```powershell
   .venv\Scripts\Activate.ps1
   ```

3. **Install dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```

4. **Verify Ollama is running:**
   ```powershell
   ollama serve
   # In another terminal:
   ollama list
   # Should show qwen3:1.7b
   ```

5. **Run MEUTON:**
   ```powershell
   python main.py
   ```

## Launch Options

```powershell
python main.py                    # Text mode
python main.py --voice            # Voice mode (push-to-talk)
python main.py --tts              # Enable speech output
python main.py --voice --tts      # Voice mode with speech output
python main.py --no-tts           # Explicitly disable TTS
```

## Usage

### Basic Chat
Just type naturally:
```
[You]: Hello, how are you?
[MEUTON]: I'm doing well! How can I help you today, boss?
```

### Personality & Comebacks
```
[You]: Meuton, you're overacting.
[MEUTON]: From you only I learn, daddyyy! 😂

[You]: I'm feeling lazy today.
[MEUTON]: Today's mission: doing absolutely nothing. Finally, a mission matching your productivity level, boss! 💀

[You]: Are you smarter than me?
[MEUTON]: Boss, I process millions of possibilities. You still opened the fridge twice hoping new food would spawn. 😭

[You]: Good morning, Meuton.
[MEUTON]: Good morning, boss! The sun is up, the world is running, and you're finally online...
```

### Serious Mode
```
[You]: Stop joking, this is important.
[MEUTON]: I understand you want to be serious. I'll hold the jokes.

[You]: Joke more
[OK] Back to witty mode!
```

### Custom Jokes
```
[You]: joke tired: Even your shadow is tired today.
[OK] Joke saved (ID: 11, Situation: tired): Even your shadow is tired today.

[You]: jokes
[MEUTON] Saved jokes:
  [11] (tired/general): Even your shadow is tired today.

[You]: delete joke 11
[OK] Joke 11 deleted.
```

### Identity Questions
Ask who Meuton is in any supported language:
```
[You]: Who are you?
[MEUTON]: All praise be to the Lord Allah, who created the human brain beautifully. I am Meuton, the friend and personal assistant of Mujtaba.

[You]: आप कौन हैं?
[MEUTON]: All praise be to the Lord Allah, who created the human brain beautifully. I am Meuton, the friend and personal assistant of Mujtaba.

[You]: آپ کون ہیں؟
[MEUTON]: All praise be to the Lord Allah, who created the human brain beautifully. I am Meuton, the friend and personal assistant of Mujtaba.
```

### Multilingual Conversation
```
[You]: नमस्ते, आप कैसे हैं?
[MEUTON]: नमस्ते! मैं ठीक हूँ, धन्यवाद। आप कैसे हैं?

[You]: kya haal hai?
[MEUTON]: main theek hoon, shukriya! aap kaise hain?
```

### Save a Memory
```
[You]: Remember that I'm building MEUTON
[OK] Remembered (ID: 1, Category: projects): I'm building MEUTON

# Secrets are rejected for your safety
[You]: Remember that my password is hunter2
[ERROR] I won't save passwords, API keys, or secrets as memories.
```

### Recall Memories
```
[You]: What project am I building?
[MEMORIES] About 'project':
  [1] (projects) I'm building MEUTON
```

### Action Commands
```
[You]: Open Chrome
[OK] Opened Google Chrome.

[You]: Open Calculator
[OK] Opened Calculator.

[You]: Open My Project
[OK] Opened Meuton Project folder.

[You]: Show me the files in my project
[OK] Files in List Files:
  C:\Users\Dell\MEUTON\main.py
  C:\Users\Dell\MEUTON\requirements.txt
  ...
```

### Voice Mode
```
[You]: voice
[INFO] Voice mode enabled. Press ENTER to speak.

[MEUTON] Voice mode active (wake phrase: 'hey meuton'). Press ENTER to speak...
<ENTER>
[MEUTON] Listening for 8 seconds...
[YOU — english]: Open calculator
[OK] Opened Calculator.
```

### Coding Agent
```
[You]: Create a calculator
[MEUTON] Creating calculator.py...
[OK] Created calculator.py
Running...
Result: 2 + 3 = 5
```

Voice is treated as text input only — it never grants owner authorization.

## Commands

| Command | Description |
|---------|-------------|
| `help` | Show help message |
| `memories` | List all saved memories |
| `forget <id>` | Delete memory by ID (with confirmation) |
| `clear` | Clear conversation history |
| `stats` | Show memory statistics |
| `actions` | List available actions |
| `voice` | Toggle voice mode |
| `tts` | Toggle text-to-speech |
| `jokes` | List saved jokes |
| `joke <situation>: <text>` | Add a custom joke |
| `delete joke <id>` | Delete a joke |
| `saba` | Enter Saba coaching mode |
| `stop joking` | Enter serious mode |
| `joke more` | Re-enable jokes |
| `exit` / `quit` | Exit MEUTON |

## Natural Language Memory Commands

| Intent | Example |
|--------|---------|
| Save | "Remember that I like coffee" |
| Save | "Remember: my birthday is January 1st" |
| Recall | "What did I tell you about coffee?" |
| Recall | "Do you remember my birthday?" |
| Forget | "Forget that I like coffee" |

## Action Commands (Natural Language)

| Category | Examples |
|----------|----------|
| **Apps** | "Open Notepad", "Launch Calculator", "Open Chrome", "Start File Explorer", "Open CMD", "Open PowerShell" |
| **Websites** | "Open Google", "Go to YouTube", "Open GitHub" |
| **Folders** | "Open Desktop", "Go to Documents", "Open Downloads", "Open My Project" |
| **Files** | "Show me the files in my project", "List files" |

Just chat normally for everything else!

## Supported Languages

Meuton automatically detects and responds in:

| Language | Script | Example |
|----------|--------|---------|
| English | Latin | "Hello, how are you?" |
| Hindi | Devanagari | "नमस्ते, आप कैसे हैं?" |
| Urdu | Arabic | "آپ کیسے ہیں؟" |
| Roman Urdu/Hindi | Latin | "kya haal hai?" |
| Kannada | Kannada | "ನಮಸ್ತೆ, ನೀವು ಹೇಗಿದ್ದೀರ?" |
| Telugu | Telugu | "నమస్తे, మీరు ఎలా ఉన్నారు?" |
| Arabic | Arabic | "مرحبا، كيف حالك؟" |

Additional languages supported by the Qwen3 model will also work.

## Saba Mode

Dating conversation coaching:
```
[You]: saba
[MEUTON] Entering Saba Coaching Mode.
  I'll help you with dating conversation practice.
  Topics: 'starter', 'compliment', 'invitation', 'reply', 'decline', 'quit'

[Saba Coach | You]: starter
[Saba Coach]: Saba, what's the most interesting thing that happened to you this week?
```

Saba mode is coaching only. It never impersonates you, never assumes consent, and never sends messages or makes contact through any external service.

## Project Structure

```
MEUTON/
├── main.py                  # Entry point - terminal chat app
├── .env                     # Configuration (not in git)
├── .env.example             # Example configuration
├── .gitignore               # Git ignore rules
├── requirements.txt         # Python dependencies
├── README.md                # This file
├── MEMORY.md                # Memory architecture documentation
├── PRD.md                   # Product requirements
├── ARCHITECTURE.md          # System architecture
├── PHASE.md                 # Development phases & roadmap
├── RULES.md                 # Project rules & guidelines
├── core/
│   ├── __init__.py
│   ├── brain.py             # Ollama conversation engine
│   ├── actions.py           # Action engine (allowlisted Windows actions)
│   ├── voice.py             # Local speech recognition (Whisper)
│   ├── tts.py               # Text-to-speech (pyttsx3)
│   ├── personality.py       # Personality engine (jokes, comebacks, Saba)
│   ├── coding_agent.py      # Sandboxed code creation & execution
│   └── task_planner.py      # Multi-step task planning & verification
├── memory/
│   ├── __init__.py
│   └── memory.py            # SQLite memory store
├── tests/
│   ├── test_memory.py
│   ├── test_identity_multilingual.py
│   ├── test_actions.py
│   ├── test_tts.py
│   ├── test_personality.py
│   ├── test_coding_agent.py
│   ├── test_task_planner.py
│   ├── test_voice_language.py
│   ├── test_phase3_issue_fixes.py
│   ├── test_thousif_roast.py
│   ├── test_regression_serious_mode.py
│   ├── test_semantic_memory.py
│   ├── test_schedule_store.py
│   ├── test_timetables.py
│   ├── test_scheduler.py
│   ├── test_tasks_reminders_integration.py
│   └── test_tts_fallback.py
├── workspace/               # Coding agent sandbox (created at runtime)
└── data/
    └── .gitkeep             # Keeps data/ in git
    └── meuton_memory.db     # SQLite database (created at runtime)
```

## Configuration

Edit `.env` to customize:

```env
OLLAMA_MODEL=qwen3:1.7b                # Ollama model to use
OLLAMA_HOST=http://127.0.0.1:11434     # Ollama API endpoint
MEUTON_DB_PATH=data/meuton_memory.db   # Database location
MEUTON_WORKSPACE=workspace             # Coding agent workspace
```

## Running Tests

```powershell
# Run each test suite
python tests/test_memory.py
python tests/test_identity_multilingual.py
python tests/test_actions.py
python tests/test_tts.py
python tests/test_personality.py
python tests/test_coding_agent.py
python tests/test_task_planner.py

# Or run all with pytest
python -m pytest tests/ -v

# Individual test suites
python tests/test_voice_language.py          # Multilingual voice pipeline
python tests/test_tts_fallback.py            # TTS fallback behavior
python tests/test_phase3_issue_fixes.py      # Phase 3.1 issue fixes
python tests/test_thousif_roast.py           # Thousif roast mode
python tests/test_regression_serious_mode.py # Serious mode regression
python tests/test_semantic_memory.py         # Semantic/hybrid memory
python tests/test_tasks_reminders_integration.py # Task/reminder commands
```

## Tests

| Suite | Tests | Status |
|-------|-------|--------|
| `test_memory.py` | 20 | ✅ Passing |
| `test_identity_multilingual.py` | 43 | ✅ Passing |
| `test_actions.py` | 33 | ✅ Passing |
| `test_tts.py` | 10 | ✅ Passing |
| `test_personality.py` | 21 | ✅ Passing |
| `test_coding_agent.py` | 18 | ✅ Passing |
| `test_task_planner.py` | 18 | ✅ Passing |
| `test_voice_language.py` | 9 | ✅ Passing |
| `test_phase3_issue_fixes.py` | 4 | ✅ Passing |
| `test_thousif_roast.py` | 7 | ✅ Passing |
| `test_regression_serious_mode.py` | 6 | ✅ Passing |
| `test_semantic_memory.py` | 13 | ✅ Passing |
| `test_schedule_store.py` | 100 | ✅ Passing |
| `test_timetables.py` | 21 | ✅ Passing |
| `test_scheduler.py` | 74 | ✅ Passing |
| `test_tasks_reminders_integration.py` | 5 | ✅ Passing |
| `test_tts_fallback.py` | 3 | ✅ Passing |
| **Total** | **397** | **✅ All Passing** |

## Troubleshooting

### "Cannot connect to Ollama"
- Ensure Ollama is running: `ollama serve`
- Check the host in `.env` matches your Ollama setup

### "Model not found"
- Pull the model: `ollama pull qwen3:1.7b`
- Verify: `ollama list`

### "Voice mode unavailable"
- Check that a microphone is connected and enabled in Windows
- Confirm dependencies: `pip install sounddevice faster-whisper`
- Fall back to text mode (typed input always works)

### "TTS engine not available"
- Confirm dependency: `pip install pyttsx3`
- Check Windows has a speech voice installed

### Coding agent "workspace" errors
- Delete the `workspace/` directory to reset it
- Check write permissions on the project directory

### Virtual environment not activating
```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
.venv\Scripts\Activate.ps1
```

### Database errors
- Delete `data/meuton_memory.db` to reset (loses all memories)
- Check write permissions on `data/` directory

## Privacy

- All conversations and memories stay on your local machine
- No data is sent to external services
- Voice transcription (Whisper) and speech synthesis (pyttsx3) run locally
- The only network connection is to your local Ollama instance
- Database is excluded from git via `.gitignore`
- Secrets (passwords, API keys, tokens) are never saved as memories

## Security Model

- **Default-deny**: Unknown commands never execute actions
- **No LLM-generated shell**: Actions parsed via explicit regex allowlist only
- **No arbitrary shell**: `shell=False` for all subprocess calls
- **Owner authorization**: Sensitive actions require explicit confirmation
- **No voice-only auth**: Voice recognition is never identity verification
- **Path sanitization**: File operations restricted to the workspace
- **Sandbox isolation**: Coding agent cannot access system files

## Known Limitations

- **No conversation persistence** — chat history is in-session only (memories persist)
- **qwen3:1.7b is a small model** — best for chat and simple coding tasks, not heavy reasoning
- **Voice mode is push-to-talk** — press ENTER to speak, no continuous background listening
- **TTS Unicode support varies** — English is reliable; other scripts depend on installed voices
- **Coding agent is not a hardened sandbox** — it restricts paths, extensions, and timeouts, but it is not OS-level isolation
- **Semantic memory requires local embedding engine** — ONNX backend (384-dim); sentence-transformers backend needs torch; hashing fallback has limited quality. All offline, no paid APIs.

## Next Steps (Phase 3)

- [x] Vector embeddings for semantic memory search (local ONNX + FAISS, hybrid keyword+semantic)
- [x] Memory near-duplicate detection and auto-update
- [x] Hybrid search (keyword + semantic cosine fusion)
- [x] Ollama offline resilience (graceful startup without crash)
- [x] `--no-tts` CLI flag strict precedence over `--tts`
- [x] Piper path fallback with project-local MeutonVoice/ and Windows SAPI degradation
- Memory update/modify operations
- Conversation history persistence and resume
- Memory tagging system
- Style adaptation and joke categorization
- Richer terminal UI and streaming responses
- Richer terminal UI and streaming responses

## License

Personal project — MIT License
=======
# mohammed-mujtaba
just for pratice
>>>>>>> origin/main
