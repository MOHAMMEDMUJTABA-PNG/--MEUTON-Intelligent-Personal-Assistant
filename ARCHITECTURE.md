# MEUTON — System Architecture

## Overview
Meuton is a modular, local-first AI assistant for Windows. The architecture separates concerns into distinct layers: **Interface**, **Core Intelligence**, **Action Engine**, **Persistence**, **Voice I/O**, **Coding**, and **Personality**.

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                          USER INTERFACE                                      │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────────┐   │
│  │   Terminal  │  │   Voice I/O │  │  Saba Coach │  │   Future UI     │   │
│  │  (main.py)  │  │ (voice/tts) │  │  (persona)  │  │  (Phase 4)      │   │
│  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘  └────────┬────────┘   │
└─────────┼────────────────┼────────────────┼──────────────────┼────────────┘
          │                │                │                  │
          ▼                ▼                ▼                  ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                      COMMAND ROUTER (main.py)                               │
│  ┌──────────────┬──────────────────┬──────────────┬────────────────────┐   │
│  │ Explicit CMD │  Memory Patterns │ Action Pat.  │  Special Commands  │   │
│  │ help/quit/.. │ remember/recall  │ open/launch  │ voice/tts/jokes/   │   │
│  │ voice/tts/.. │ forget that...   │ go to/start  │ saba/coding        │   │
│  └──────┬───────┴────────┬─────────┴───────┬──────┴─────────┬──────────┘   │
└─────────┼────────────────┼────────────────┼────────────────┼───────────────┘
          │                │                │                │
          ▼                ▼                ▼                ▼
┌──────────────────┐ ┌──────────────┐ ┌─────────────────┐ ┌────────────────┐
│   CORE BRAIN     │ │   MEMORY     │ │  ACTION ENGINE  │ │ VOICE ENGINE   │
│  (core/brain.py) │ │(memory/      │ │(core/actions.py)│ │(core/voice.py, │
└────────┬─────────┘ │ memory.py)   │ └────────┬────────┘ │ core/tts.py)   │
         │           └──────┬───────┘          │          └───────┬────────┘
         │                  │                  │                  │
         ▼                  ▼                  ▼                  ▼
┌──────────────────┐ ┌──────────────┐ ┌─────────────────┐ ┌────────────────┐
│   OLLAMA API     │ │   SQLite DB  │ │  Windows APIs   │ │ Microphone /   │
│  (localhost:11434)│ │(meuton_memory│ │ subprocess,     │ │ Speaker        │
│  qwen3:1.7b      │ │  .db)        │ │ webbrowser,     │ │ (local HW)     │
└──────────────────┘ └──────────────┘ │ os.startfile    │ └────────────────┘
                                      └─────────────────┘
          │                  │                  │
          │                  │                  ▼
          │                  │         ┌─────────────────┐
          │                  │         │ CODING AGENT    │
          │                  │         │(core/coding_    │
          │                  │         │ agent.py)       │
          │                  │         └────────┬────────┘
          │                  │                  │
          │                  ▼                  ▼
          │         ┌──────────────────┐ ┌────────────────┐
          │         │  TASK PLANNER    │ │ PERSONALITY    │
          │         │(core/task_       │ │(core/          │
          └────────►│ planner.py)      │ │personality.py) │
                    └──────────────────┘ └────────────────┘
```

---

## Component Details

### 1. Terminal Interface (`main.py`)
**Responsibilities:**
- REPL loop with `input()` / `print()`
- Command routing priority: Explicit → Voice → Memory → Joke → Saba → Action → Coding → LLM Chat
- Welcome/help messages with all command references
- Error boundary (catches all exceptions, prints `[ERROR]`)
- CLI argument parsing (`--voice`, `--tts`, `--no-tts`)

**Key Classes:**
- `MeutonApp` — Orchestrates Brain, Memory, Actions, Voice, TTS, Personality, Coding, Task Planner
- `_handle_speak_command()` — Explicit speak / say quoted text requests (verbatim speech preservation)
- `_handle_command()` — Explicit: `help`, `memories`, `forget`, `clear`, `stats`, `actions`, `voice`, `tts`, `jokes`, `saba`, `stop joking`, `joke more`, `exit`
- `_handle_memory_command()` — Regex: "remember that...", "what did I tell you...", "forget that..."
- `_handle_joke_command()` — Comeback detection for "overacting", "lazy", "smart"
- `_handle_saba_command()` — Saba coaching mode entry
- `_handle_action()` — Delegates to `ActionEngine.parse_command()`
- `_handle_chat()` — General chat with personality integration (applies serious mode tone without blocking chat)
- `_search_relevant_memories()` — Pre-loads context for Brain

### 2. Core Brain (`core/brain.py`)
**Responsibilities:**
- Ollama client management (connection, timeouts, retries)
- Conversation history (in-session only)
- System prompt construction (identity, language, memory context)
- Identity question detection (fixed response)
- Language detection (script + keyword based)

**Key Classes:**
- `Brain` — Main conversation engine
- `Message` — Dataclass for role/content pairs
- `IDENTITY_RESPONSE` — Constant fixed response
- `MULTILINGUAL_SYSTEM_PROMPT` — Dynamic prompt template

**Data Flow:**
```
User Input → _is_identity_question()? → Return IDENTITY_RESPONSE
         → _detect_language() → Add language instruction
         → _build_messages(history + memories + language) → Ollama.chat()
         → Append to history → Return response
```

### 3. Memory Store (`memory/memory.py`)
**Responsibilities:**
- SQLite database lifecycle (init, indexes, connections)
- CRUD operations for memories
- Search (SQL `LIKE` on content + category)
- Statistics aggregation

**Schema:**
```sql
CREATE TABLE memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    content TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'general',
    created_at TEXT NOT NULL,      -- ISO format
    updated_at TEXT                -- nullable
);
CREATE INDEX idx_memories_category ON memories(category);
CREATE INDEX idx_memories_content ON memories(content);
```

**Key Classes:**
- `Memory` — Dataclass (id, content, category, created_at, updated_at)
- `MemoryStore` — All persistence operations

### 4. Action Engine (`core/actions.py`)
**Responsibilities:**
- Allowlist management (apps, websites, folders, special)
- Natural language parsing (regex patterns)
- Safe execution with status reporting
- Owner authorization & confirmation logic

**Key Types:**
```python
ActionType: APP | WEBSITE | FOLDER | FILE_LIST
ActionStatus: SUCCESS | FAILURE | NOT_FOUND | UNAUTHORIZED | INVALID
Action: name, type, command, description, patterns[], requires_owner, allowed_paths
ActionResult: status, message, action_type, target
```

**Allowlists (Phase 1+2):**
| Category | Count | Items |
|----------|-------|-------|
| Apps | 6 | Notepad, Calculator, Chrome, Explorer, CMD, PowerShell |
| Websites | 3 | Google, YouTube, GitHub |
| Folders | 4 | Desktop, Documents, Downloads, Project |
| Special | 1 | List Files (FILE_LIST) |

**Execution Flow:**
```
parse_command(input) → Action or None
    → execute(action, confirm) → ActionResult
        → APP: subprocess.Popen(command, shell=False)
        → WEBSITE: webbrowser.open(url)
        → FOLDER: os.startfile(path)
        → FILE_LIST: _safe_list_files(path)
```

### 5. Voice Engine (`core/voice.py`) — Integrated
**Responsibilities:**
- Microphone capture via `sounddevice`
- Transcription via `faster-whisper` (local, CPU, int8)
- Language detection via Whisper (`result.get("language")`)
- Wake phrase detection ("hey meuton")
- Push-to-talk (press ENTER to speak)

**Multilingual Language Passthrough:**
Whisper-detected language is passed through the full pipeline:
- `_get_voice_input()` returns `(text, language)` tuple
- `run()` passes `detected_language` to `_handle_chat()`
- `_handle_chat()` passes it to `brain.chat(user_input, memories, detected_language=detected_language)`
- `brain._build_messages()` uses it to inject language-specific instruction into the system prompt
- Falls back to `brain._detect_language(user_input)` for text input or when Whisper language is "unknown"

**Status:** Fully integrated into main loop with mode toggle.

### 6. TTS Engine (`core/tts.py`) — Integrated
**Responsibilities:**
- Speech synthesis via `pyttsx3`
- Voice selection, rate, volume control
- Mute/unmute support
- Thread-safe async speaking

**Status:** Integrated, toggled via `tts` command or `--tts` flag.

### 7. Coding Agent (`core/coding_agent.py`) — New in Phase 2
**Responsibilities:**
- Safe file creation with sanitization
- Code execution in sandboxed workspace
- Output capture with limits
- Syntax error detection and fix attempts
- Allowlisted command execution

**Key Types:**
```python
ExecutionStatus: SUCCESS | FAILURE | TIMEOUT | PERMISSION_DENIED | INVALID_PATH
ExecutionResult: status, stdout, stderr, exit_code, error_message, timed_out
CodeActionResult: operation, success, message, file_path, execution
```

**Security:**
- Workspace isolation (restricted to workspace directory)
- Path sanitization (blocks traversal, empty names, invalid extensions)
- `shell=False` for all subprocess calls
- Timeout enforcement (default 30s)
- Output size limits (10KB)

### 8. Task Planner (`core/task_planner.py`) — New in Phase 2
**Responsibilities:**
- Interprets user requests into bounded task plans
- Executes steps using registered tools (actions, coding, LLM)
- Tracks step results with status
- Retry logic with configurable limits
- Result summarization

**Key Types:**
```python
StepStatus: PENDING | IN_PROGRESS | SUCCESS | FAILURE | SKIPPED
StepResult: step_name, status, details, error, file_path
TaskPlan: task_description, steps[], max_steps, results[]
```

### 10. Schedule Store (`core/schedule_store.py`) — New in Phase 3 Step 1
**Responsibilities:**
- SQLite-based storage for timetable templates, time blocks, tasks, daily schedules
- Reminders and settings persistence
- Document and page management
- Full CRUD operations with validation

**Key Types:**
```python
TimeTableTemplate: id, name, description, created_at, updated_at
TimeBlock: id, template_id, day_of_week, start_time, end_time, subject, location, notes
Task: id, title, description, priority, status, due_date
DailySchedule: id, schedule_date, template_id, notes
ScheduleEntry: id, daily_schedule_id, time_block_id, task_id, title, description, completed
Reminder: id, title, description, reminder_time, is_recurring, recurrence_pattern, is_active
Setting: id, key, value, description
Document: id, title, content
DocumentPage: id, document_id, page_number, content
```

**Security:**
- Parameterized queries (no SQL injection)
- Input validation (time formats, date ranges, priorities)
- Foreign key constraints with cascading deletes
- Works alongside existing `memory/memory.py` without conflicts

**Schema:**
```sql
-- Key tables (10 total)
CREATE TABLE schema_version (...);
CREATE TABLE timetable_templates (...);
CREATE TABLE time_blocks (...);
CREATE TABLE tasks (...);
CREATE TABLE daily_schedules (...);
CREATE TABLE schedule_entries (...);
CREATE TABLE reminders (...);
CREATE TABLE settings (...);
CREATE TABLE documents (...);
CREATE TABLE document_pages (...);
-- + indexes and foreign keys
```

### 11. Timetable Manager (`core/timetables.py`) — New in Phase 3 Step 2
**Responsibilities:**
- High-level manager for reusable College Day and Holiday timetable templates
- Uses ScheduleStore API for persistence (no duplicate DB logic)
- Creates default templates with editable time block suggestions
- Full CRUD operations for templates and time blocks
- Blocks are editable suggestions, not fixed rules

**Key Types:**
- `TimetableManager` — Main manager class
- `create_college_day_template()` — Creates College Day template with 8 blocks
- `create_holiday_template()` — Creates Holiday template with 9 blocks
- Blocks support edit/update via ScheduleStore API

### 12. Personality Engine (`core/personality.py`) — New in Phase 2
**Responsibilities:**
- JARVIS-style humour and witty comebacks
- Custom joke management (add/list/delete)
- Tone mode switching (Witty, Friendly, Serious, Sarcastic, Supportive)
- Saba coaching and conversation modes
- Context-aware joke selection with repetition avoidance

**Key Types:**
```python
ToneMode: FRIENDLY | SERIOUS | WITTY | SARCASTIC | SUPPORTIVE
PersonalityConfig: owner_name, tone, max_joke_frequency, serious_triggers
JokeExample: id, situation, joke_text, category
```
CREATE TABLE document_pages (...);
-- + indexes and foreign keys
```

## Data Flow Examples

### Chat with Memory Context + Personality
```
User: "What project am I building?"
    │
    ▼
main._handle_command() → False
    │
    ▼
main._handle_memory_command() → False
    │
    ▼
main._handle_action() → False
    │
    ▼
main._search_relevant_memories("project")
    │  → memory.search_memories("project", limit=5)
    │  → returns [Memory(id=1, content="I'm building MEUTON", ...)]
    ▼
brain.chat("What project am I building?", ["[projects] I'm building MEUTON"])
    │  → _build_messages() includes memory context
    │  → Ollama generates response
    ▼
personality.format_response(response, user_input)
    │  → Adds joke if should_tell_joke() and not serious_mode
    ▼
Print: "[MEUTON]: You're building MEUTON...\n\nToday's mission: doing absolutely nothing..."
```

### Voice Input Flow
```
User: presses ENTER
    │
    ▼
main._get_voice_input()
    │  → voice.listen(seconds=8)
    │  → Whisper transcribes audio
    ▼
If wake phrase detected: strip "hey meuton"
    │
    ▼
Process as normal text input through command router
```

### Action Execution (Chrome)
```
User: "Open Chrome"
    │
    ▼
main._handle_action("Open Chrome")
    │  → actions.parse_command("Open Chrome")
    │  → matches chrome.patterns → Action(Chrome, APP, "chrome.exe")
    │  → actions.execute(action, confirm=True)
    │  → _run_app() → subprocess.Popen("chrome.exe", shell=False)
    │  → ActionResult(SUCCESS, "Opened Google Chrome.")
    ▼
Print: "[OK] Opened Google Chrome."
personality._speak_with_personality("Opened Google Chrome.", "task_done")
    │  → Adds task completion joke if appropriate
    ▼
TTS speaks response (if enabled)
```

### Coding Task (Create & Run Calculator)
```
User: "Create a Python calculator and run it"
    │
    ▼
task_planner.plan_task("Create a Python calculator and run it")
    │  → TaskPlan with steps: ["Create file: calculator.py", "Run the created file"]
    ▼
For each step:
  Step 1: _create_file_step("calculator.py")
    │  → brain.chat() for code generation
    │  → coding_agent.create_file("calculator.py", generated_code)
    │  → StepResult(SUCCESS, "Created calculator.py")

  Step 2: _run_last_file_step()
    │  → coding_agent.execute_python(filename="calculator.py")
    │  → StepResult(SUCCESS, "Output: ...") or handles errors
    ▼
task_planner.summarize(plan) → Reports success/failure
```

---

## Integrations

### Ollama (Local LLM)
- **Protocol**: HTTP REST on `http://127.0.0.1:11434`
- **Model**: Configurable via `OLLAMA_MODEL` (default: `qwen3:1.7b`)
- **Client**: `ollama.Client` with 120s timeout
- **Streaming**: Disabled (Phase 1) — full response waited

### SQLite (Memory)
- **File**: `data/meuton_memory.db` (configurable via `MEUTON_DB_PATH`)
- **Driver**: `sqlite3` (stdlib)
- **Connection**: Per-operation (no pooling needed)
- **Threading**: Single-threaded (no concurrent access)

### Windows APIs (Actions)
| Operation | API | Notes |
|-----------|-----|-------|
| Launch app | `subprocess.Popen(cmd, shell=False)` | Allowlisted `.exe` only |
| Open URL | `webbrowser.open(url)` | System default browser |
| Open folder | `os.startfile(path)` | Windows-only, Explorer |
| Desktop path | `Path.home()/Desktop` + OneDrive fallback | Handles redirected folders |
| List files | `Path.iterdir()` | Restricted to workspace |

### Voice (Phase 2)
| Component | Library | Config |
|-----------|---------|--------|
| STT | `faster-whisper` | `tiny` model, CPU, int8 |
| TTS | `pyttsx3` | System voices |
| Audio | `sounddevice` | 16kHz, mono, float32 |

### Coding (Phase 2)
| Component | Library | Config |
|-----------|---------|--------|
| Execution | `subprocess` | 30s timeout, workspace cwd |
| File ops | `pathlib` | Sanitized paths, allowlisted extensions |

---

## Configuration

| Variable | Default | Scope |
|----------|---------|-------|
| `OLLAMA_MODEL` | `qwen3:1.7b` | Brain |
| `OLLAMA_HOST` | `http://127.0.0.1:11434` | Brain |
| `MEUTON_DB_PATH` | `data/meuton_memory.db` | MemoryStore |
| `MEUTON_WORKSPACE` | `workspace` | CodingAgent |

All loaded via `python-dotenv` in `main.py` and passed to components.

---

## Test Architecture

### Test Organization
```
tests/
├── test_memory.py              # MemoryStore (20 tests)
├── test_identity_multilingual.py  # Brain identity/lang (43 tests)
├── test_actions.py             # ActionEngine (35 tests)
├── test_tts.py                 # TTSEngine (10 tests)
├── test_personality.py         # PersonalityEngine (21 tests)
├── test_coding_agent.py        # CodingAgent (18 tests)
└── test_task_planner.py        # TaskPlanner (18 tests)
```

### Test Principles
- **Isolation**: Each test creates temp DB/workspace (no shared state)
- **Mocking**: `unittest.mock.patch` for `subprocess`, `webbrowser`, `os.startfile`, `ollama`
- **No side effects**: Tests never launch real apps/browsers/folders
- **Run command**: `python tests/test_*.py` (each self-contained)

---

## Deployment View

### Runtime Requirements
- Windows 10/11
- Python 3.13+ with venv
- Ollama service running (`ollama serve`)
- Model pulled (`ollama pull qwen3:1.7b`)
- Microphone for voice mode (optional)
- Speakers for TTS (optional)

### Directory Structure at Runtime
```
MEUTON/
├── .env                    # Runtime config (not in git)
├── data/
│   └── meuton_memory.db   # Created on first run
├── workspace/              # Coding agent sandbox (created on first use)
├── .venv/                 # Python environment
└── core/, memory/, tests/ # Source code
```

### Startup Sequence
1. `python main.py` [--voice] [--tts] [--no-tts]
2. Load `.env` → config
3. `Brain._verify_connection()` → Ollama health check
4. `MemoryStore._init_database()` → Ensure tables/indexes
5. `ActionEngine(owner_mode=True)` → Load allowlists
6. `VoiceEngine()` → Initialize (lazy load on first use)
7. `TTSEngine()` → Initialize pyttsx3
8. `PersonalityEngine()` → Load default jokes
9. `CodingAgent()` → Ensure workspace exists
10. `TaskPlanner()` → Initialize
11. Print `WELCOME_MESSAGE` → Enter REPL loop

---

## Future Architecture Considerations

### Phase 3: Advanced Memory + Enhanced Personality
- **Vector DB**: ChromaDB/FAISS alongside SQLite
- **Conversation persistence**: Separate `conversations` table
- **Plugin system**: Dynamic action/memory/personality modules

### Phase 4: UI & Distribution
- **Rich terminal**: Textual for TUI
- **Streaming responses**: `stream=True` for token-by-token output
- **Async architecture**: `asyncio` for concurrent I/O

### Scaling Concerns
| Concern | Current | Future Mitigation |
|---------|---------|-------------------|
| Memory search | O(n) SQL LIKE | Vector index (HNSW) |
| Conversation history | In-memory only | Persistent + summarization |
| Single model | qwen3:1.7b | Model router (task → model) |
| Sync I/O | Blocking | Async/await throughout |
| Voice latency | ~2-3s (tiny model) | Base model or GPU acceleration |

---

## Security Boundaries

```
┌────────────────────────────────────────────────────────────────┐
│                        TRUSTED                                  │
│  User input (text/voice) → Command Router                      │
└────────────────────────┬───────────────────────────────────────┘
                         │
           ┌─────────────┴─────────────┐
           ▼                           ▼
┌──────────────────────┐    ┌──────────────────────┐
│ ALLOWED PATHS        │    │ BLOCKED PATHS        │
│ • Explicit CMD       │    │ • LLM-generated      │
│ • Memory regex       │    │   shell cmds         │
│ • Action regex       │    │ • Arbitrary          │
│   (allowlist)        │    │   paths/URLs         │
│ • Voice → text       │    │ • Voice-only auth    │
│   (no auth)          │    │ • Path traversal     │
└──────────┬───────────┘    └──────────┬───────────┘
           │                           │
           ▼                           ▼
    Safe execution               Routes to LLM
    (subprocess,                chat (no action)
     webbrowser,                 only)
     os.startfile)
```

---

### Logging Configuration
Logging is configured via `logging.basicConfig` in `main.py`:
- Log level controlled by `MEUTON_LOG_LEVEL` environment variable (default: `INFO`)
- Format: `%(asctime)s [%(levelname)s] %(name)s: %(message)s`
- Handler: `StreamHandler(sys.stdout)`
- Logger name: `meuton`

Log messages are emitted at application startup.

---

## Security Principles Enforced
1. **Default-Deny**: Unknown commands never execute actions; they route to LLM
2. **No LLM-Generated Commands**: Actions parsed via explicit regex allowlist only
3. **No Arbitrary Shell**: `shell=False` for all subprocess; only allowlisted executables
4. **Explicit Confirmation**: Required for any future irreversible action
5. **No Voice-Only Auth**: Voice recognition alone is not treated as identity verification
6. **Path Sanitization**: File operations restricted to workspace, traversal blocked
7. **Allowlisted Extensions**: Only `.py`, `.txt`, `.md`, `.json`, `.yaml`, `.yml` for coding
8. **Sandbox Isolation**: Coding agent workspace isolated from system files