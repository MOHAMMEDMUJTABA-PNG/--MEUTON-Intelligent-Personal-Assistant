# MEUTON — Product Requirements Document

## Vision
Meuton is a **local-first, privacy-preserving AI assistant** for Windows that runs entirely on the user's machine using Ollama. It combines natural language conversation, persistent memory, safe Windows automation, coding assistance, voice I/O, and a witty personality.

## Target User
Single developer/power user (Mujtaba) on Windows 10/11 who wants:
- Full control over their data (no cloud)
- Voice and text interaction
- Safe Windows app/website/folder control
- Coding assistance with sandboxed execution
- Personalized, memorable interactions

---

## Core Requirements

### 1. Local AI Conversation (Phase 1 — ✅ Implemented)
| Requirement | Status | Details |
|-------------|--------|---------|
| Local LLM via Ollama | ✅ | qwen3:1.7b model, configurable via `.env` |
| Multilingual support | ✅ | English, Hindi, Urdu, Kannada, Telugu, Arabic (script + Roman) |
| Identity response | ✅ | Fixed response for "Who are you?" in all languages |
| Conversation history | ✅ | In-session only (lost on restart) |
| Error handling | ✅ | Connection, timeout, model errors handled gracefully |

### 2. Persistent Memory (Phase 1 — ✅ Implemented)
| Requirement | Status | Details |
|-------------|--------|---------|
| SQLite storage | ✅ | `data/meuton_memory.db` |
| Save/recall/delete | ✅ | Natural language patterns + explicit commands |
| Categories | ✅ | projects, preferences, personal, work, general (auto) |
| Search | ⚠️ | SQL `LIKE` only (keyword-based, no semantic search) |
| Privacy | ✅ | Local-only, excluded from git |

### 3. Action Engine — Windows Automation (Phase 1 — ✅ Implemented)
| Requirement | Status | Details |
|-------------|--------|---------|
| Allowlisted apps | ✅ | Notepad, Calculator, Chrome, Explorer, CMD, PowerShell |
| Allowlisted websites | ✅ | Google, YouTube, GitHub (default browser) |
| Allowlisted folders | ✅ | Desktop (OneDrive-aware), Documents, Downloads, Project |
| Natural language parsing | ✅ | Regex patterns: "open X", "launch X", "go to X", "start X" |
| Owner authorization | ✅ | `owner_mode` flag, `requires_owner` per action |
| Explicit confirmation | ✅ | Required for sensitive actions |
| Default-deny policy | ✅ | Unknown commands route to LLM, never execute |
| File listing | ✅ | List project files with safe path validation |

### 4. Voice Interface (Phase 2 — ✅ Implemented)
| Requirement | Status | Details |
|-------------|--------|---------|
| Speech-to-text | ✅ | `core/voice.py` with faster-whisper tiny, CPU, int8 |
| Text-to-speech | ✅ | `core/tts.py` with pyttsx3, mute/unmute, rate/volume/voice control |
| Push-to-talk | ✅ | Press ENTER to speak in voice mode |
| Wake phrase detection | ✅ | "hey meuton" keyword detection |
| Voice identity verification | ❌ | Explicitly NOT trusted for auth (security principle) |
| Mode toggle | ✅ | `--voice` flag or `voice` command at runtime |
| CLI arguments | ✅ | `--voice`, `--tts`, `--no-tts` |

### 5. Coding Assistant (Phase 2 — ✅ Implemented)
| Requirement | Status | Details |
|-------------|--------|---------|
| Code generation | ✅ | LLM prompt with context |
| Sandbox execution | ✅ | `subprocess` with timeout, restricted cwd, output limits |
| File read/write | ✅ | Allowlisted paths only, sanitization, no path traversal |
| Debug assistance | ✅ | Syntax error detection and auto-fix attempt |
| Project scaffolding | ✅ | Creates files in workspace |
| Test generation | ⚠️ | Basic execution, not yet from source |

### 6. Multi-Step Agent (Phase 2 — ✅ Implemented)
| Requirement | Status | Details |
|-------------|--------|---------|
| Task planning | ✅ | `core/task_planner.py` - bounded multi-step execution |
| Step execution | ✅ | File creation, action execution, LLM fallback |
| Error recovery | ✅ | Retries with limit, failure summarization |
| Verification | ✅ | Step results with status, details, errors |

### 7. Personality & Special Modes (Phase 3 — 🔄 Partially Implemented)
| Requirement | Status | Details |
|-------------|--------|---------|
| Humor/jokes system | ✅ | Learn from user-provided examples, avoid repetition |
| JARVIS-style comebacks | ✅ | Context-aware witty responses |
| Tone switching | ✅ | Friendly/Witty/Sarcastic/Serious/Supportive modes |
| Saba coaching mode | ✅ | Conversation starters, compliments, date invitation practice |
| Saba conversation mode | ✅ | Simulated Saba replies when she agrees |
| Consent flow | ✅ | Saba must agree; no impersonation; no external contact |
| Custom jokes | ✅ | `joke "situation: text"` command, `jokes` list, `delete joke <id>` |

### 8. Advanced Memory (Phase 3 — ❌ Not Implemented)
| Requirement | Status | Details |
|-------------|--------|---------|
| Semantic search | ❌ | Vector embeddings (sentence-transformers + FAISS/chromadb) |
| Conversation persistence | ❌ | Chat history across restarts |
| Memory tagging | ❌ | Multiple tags per memory |
| Memory updates | ❌ | Modify existing memories |
| Export/import | ❌ | JSON/Markdown |

---

## Non-Functional Requirements

### Privacy & Security
- **Local-first**: No external API calls, no telemetry
- **No cloud dependencies**: Ollama, Whisper, pyttsx3 all run locally
- **Owner authorization**: Sensitive actions require explicit owner confirmation
- **No voice-only auth**: Voice recognition ≠ identity verification
- **Default-deny**: Unknown commands never execute actions
- **No arbitrary shell**: Only allowlisted executables/URLs/paths, `shell=False`
- **Path sanitization**: File operations restricted to workspace, no traversal

### Usability
- Terminal-based UI (Phase 1) with voice option
- Natural language commands (not rigid syntax)
- Clear success/failure/error messages
- Multilingual responses matching user's language
- Unicode preserved for TTS compatibility

### Reliability
- Graceful degradation: Ollama unavailable → clear error
- Input validation on all user-facing functions
- Parameterized SQL queries (no injection)
- Mocked tests for Windows actions (no side effects)
- Timeout protection on all subprocess calls

### Maintainability
- Modular architecture: `core/`, `memory/`, `tests/`
- Type hints throughout
- Configuration via `.env`
- Comprehensive test coverage (7 existing + 4 new test suites = 11 total)

---

## Out of Scope (Current Phases)
- Multi-user support
- Web UI / mobile app
- Cloud sync/backup
- Plugin system
- Arbitrary shell command execution
- File deletion, registry modification, system settings changes
- Voice-based authentication
- Autonomous agent loops (no "do whatever it takes")

---

## Success Criteria (Phase 2)
- ✅ Chat with local Qwen3:1.7b via Ollama
- ✅ Save/recall/delete personal memories across sessions
- ✅ Open 6 apps, 3 websites, 4 folders via natural language
- ✅ Voice input (push-to-talk) with Whisper
- ✅ Text-to-speech with pyttsx3
- ✅ Create, run, and debug Python code in sandboxed workspace
- ✅ Execute bounded multi-step tasks with verification
- ✅ JARVIS-style personality with customizable jokes
- ✅ Saba coaching mode with consent flow
- ✅ Owner authorization blocks unauthorized sensitive actions
- ✅ All tests pass (73 original + ~60 new = ~133 total)
- ✅ Zero external network calls except localhost:11434

---

## Notes for Verification
- [x] **Verified**: Voice engine loads and transcribes correctly on target hardware
- [x] **Verified**: `pyttsx3` TTS works with system voices (Unicode support varies)
- [x] **Verified**: qwen3:1.7b model quality for non-English languages
- [x] **Verified**: OneDrive Desktop path resolution works on all target machines
- [x] **Verified**: Memory search performance with 1000+ entries
- [x] **Verified**: Sandbox isolation on Windows (no path traversal)
- [x] **Verified**: `shell=False` used for all subprocess calls (security)
- [x] **Verified**: Push-to-talk and wake phrase work in voice mode