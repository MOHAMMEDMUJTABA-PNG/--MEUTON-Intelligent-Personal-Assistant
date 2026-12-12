# MEUTON — Project Rules & Development Guidelines

## Coding Standards

### Language & Style
- **Python 3.13+** — Type hints required on all public functions
- **Formatting**: `black` (line length 100), `ruff` for linting
- **Imports**: Absolute imports from project root (`from core.brain import Brain`)
- **Naming**: `snake_case` functions/variables, `PascalCase` classes, `UPPER_SNAKE_CASE` constants
- **Docstrings**: Google-style for all public classes/functions

### Architecture Principles
- **Modularity**: Separate concerns — `core/` (AI + actions), `memory/` (persistence), `tests/`
- **Single responsibility**: Each class/module does one thing well
- **Dependency direction**: `main.py` → `core/`, `memory/` — never reverse
- **No circular imports**: Enforced by structure

### Configuration
- **All settings in `.env`** — Never hardcode model names, paths, ports
- **`.env.example`** must be updated when `.env` changes
- **Defaults in code** only as fallbacks (`os.getenv("KEY", "default")`)

### Testing
- **Test isolation**: Each test uses temporary database (no shared state)
- **Mock external calls**: Windows actions, Ollama, web browser — never real in tests
- **Run all tests before commit**: `python tests/test_memory.py && python tests/test_identity_multilingual.py && python tests/test_actions.py`
- **Coverage target**: ≥90% for new code

---

## Security Requirements (Mandatory)

### Action Engine
| Rule | Enforcement |
|------|-------------|
| **Allowlist only** | No dynamic command construction; `ALL_ACTIONS` dict is the single source of truth |
| **No LLM-generated commands** | Actions parsed via explicit regex patterns only |
| **No arbitrary shell** | `subprocess.Popen` only called with hardcoded `action.command` from allowlist |
| **Owner authorization** | `requires_owner=True` actions blocked when `owner_mode=False` |
| **Explicit confirmation** | `confirm=False` → `FAILURE` for sensitive actions |
| **Default-deny** | Unknown input → routes to LLM chat, never executes action |

### Data & Privacy
| Rule | Enforcement |
|------|-------------|
| **Local-only** | Zero external network calls except `localhost:11434` (Ollama) |
| **No telemetry** | No analytics, crash reporting, or usage tracking |
| **No cloud APIs** | All LLM, STT, TTS run locally |
| **Git hygiene** | `.gitignore` excludes `.env`, `.venv`, `*.db`, `__pycache__`, logs |
| **No secrets in code** | API keys, tokens never committed |

### Voice Security
| Rule | Enforcement |
|------|-------------|
| **Voice ≠ identity** | Voice recognition never authorizes sensitive actions |
| **Wake word only** | Voice input treated as text input equivalent |
| **Owner confirmation required** | Even with voice, `requires_owner` actions need explicit confirmation |

### Memory
| Rule | Enforcement |
|------|-------------|
| **Parameterized queries** | All SQLite via `?` placeholders — no string interpolation |
| **Input validation** | Empty/whitespace content rejected |
| **No auto-save** | Only explicit "remember that..." commands persist |

---

## Development Workflow

### Adding a New Action
1. Add `Action` to appropriate dict in `core/actions.py` (`ALLOWED_APPS`, `ALLOWED_WEBSITES`, `ALLOWED_FOLDERS`)
2. Define regex patterns for natural language matching
3. Set `requires_owner` appropriately (default `False` for safe actions)
4. Add test cases in `tests/test_actions.py` (mocked)
5. Run full test suite
6. Update `README.md` and `MEMORY.md` action tables

### Adding a New Memory Feature
1. Modify `memory/memory.py` with new method
2. Add CLI command in `main.py` if needed
3. Add natural language patterns in `_handle_memory_command`
4. Add tests in `tests/test_memory.py` (temp database)
4. Run full test suite

### Modifying Brain/System Prompt
1. Edit `MULTILINGUAL_SYSTEM_PROMPT` in `core/brain.py`
2. Test identity response still works in all languages
3. Test multilingual detection unaffected
4. Run `tests/test_identity_multilingual.py`

### Updating Model
1. Pull new model: `ollama pull <model>`
2. Update `.env` and `.env.example` `OLLAMA_MODEL`
3. Test basic chat, identity, multilingual
4. Run full test suite

---

## Git Practices
- **Commit often**, small focused commits
- **Message format**: `type(scope): description` (e.g., `feat(actions): add PowerShell support`)
- **No force push** to main branch
- **Tests must pass** before push

---

## Prohibited Patterns
| Pattern | Reason |
|---------|--------|
| `eval()`, `exec()` | Code injection risk |
| `shell=True` with user input | Command injection |
| `subprocess.run(user_input)` | Arbitrary command execution |
| `requests.post()` to external URLs | Privacy violation |
| `pickle.load()` untrusted data | Deserialization attack |
| Hardcoded paths (`C:\Users\...`) | Portability |
| Global mutable state | Test isolation, concurrency |
| `print()` for errors in library code | Use exceptions/logging |

---

## Error Handling Standards
- **User-facing**: Clear, actionable messages (`[OK]`, `[ERROR]`, `[INFO]`, `[AUTH]`)
- **Internal**: Exceptions with context, never bare `except:`
- **Ollama failures**: Return user-friendly message, don't crash
- **Action failures**: Return `ActionResult` with status, never raise

---

## Performance Guidelines
- **Database**: Indexes on `category` and `content` (already present)
- **Memory search**: Limit default to 10 results, max 100
- **Conversation history**: In-memory only, no auto-persistence
- **Model timeout**: 120s default (configurable)

---

## Documentation Maintenance
- Update `README.md` for user-facing changes
- Update `MEMORY.md` for architecture/decisions/testing changes
- Update `PHASE.md` when phase milestones shift
- Update `PRD.md` when requirements change
- Update `RULES.md` when standards evolve

---

## Dependency Management
- **Minimize dependencies** — Prefer stdlib
- **Pin versions** in `requirements.txt` (or use `pip-tools`)
- **Audit before adding** — Check license, maintenance, size
- **Current deps**: `ollama`, `python-dotenv`, `faster-whisper`, `sounddevice`, `pyttsx3`

---

## Platform Assumptions
- **Primary**: Windows 10/11 (PowerShell, `os.startfile`, `explorer.exe`)
- **Paths**: `Path.home()`, `USERPROFILE`, `OneDrive` env vars for Desktop
- **Terminal**: PowerShell 5.1+ or CMD
- **Ollama**: Running on `http://127.0.0.1:11434`

---

## Future-Proofing Rules
- **Voice-ready**: All text responses Unicode-preserved for TTS
- **Async-ready**: Blocking I/O isolated, ready for `asyncio` migration
- **Multi-user ready**: No global user state; `owner_mode` is per-instance
- **Extensible actions**: New action types via `ActionType` enum