# Prime Agent Python — Installation & Usage Guide (English)

> Prime Agent Python is a **pure Python refactor** of [PrimeIntellect/prime-agent](https://github.com/PrimeIntellect-ai/prime-agent).
> It is a **self-improving RLM (Recursive Language Model) agent framework** built on a persistent IPython REPL and a SQLite-backed Continual Harness.

---

## Table of Contents

1. [Project Architecture](#1-project-architecture)
2. [Requirements](#2-requirements)
3. [Installation](#3-installation)
4. [Quick Start (CLI)](#4-quick-start-cli)
5. [CLI Commands](#5-cli-commands)
6. [Interactive Mode & Built-in Commands](#6-interactive-mode--built-in-commands)
7. [Model Configuration](#7-model-configuration)
8. [Programmatic Usage (Python API)](#8-programmatic-usage-python-api)
9. [Core Concepts](#9-core-concepts)
10. [State Storage & Persistence](#10-state-storage--persistence)
11. [Development & Testing](#11-development--testing)
12. [Environment Variables](#12-environment-variables)
13. [FAQ](#13-faq)

---

## 1. Project Architecture

```
prime_agent/
├── harness/       # SQLite-backed persistent state (memories, skills, prompts, refinements)
├── rlm/           # RLM runtime (IPython kernel + sub-agent spawning)
├── daemon/        # Background session management + crash recovery
├── agent/         # Core agent session loop + LLM integration
├── tools/         # Native toolset (shell, fs, web, A2A messaging)
├── prompts/       # System prompts and templates
├── tui/           # Textual terminal UI
└── cli/           # Typer CLI entry point
```

### Highlights

- **Persistent IPython REPL**: the model's primary interface is writing/executing Python, not scattered JSON tool calls
- **Continual Harness (SQLite)**: durable memories, skills, prompt notes, and refinement logs
- **First-class sub-agents**: `await rlm(task, name=...)` spawns a real child agent (own IPython kernel + harness)
- **Self-improvement**: `/refine` analyzes trajectories and writes evidence-backed harness updates

---

## 2. Requirements

| Item | Requirement |
|---|---|
| OS | Cross-platform (Windows / Linux / macOS) |
| Python | **>= 3.11** |
| Network | Access to an LLM provider (OpenAI / Anthropic / OpenRouter, etc.) for real model calls |
| GPU (optional) | Not required |

## 3. Installation

### 3.1 Clone

```bash
git clone https://github.com/PrimeIntellect-ai/prime-agent.git
# Or, if using the local refactor, cd into your prime-agent-py directory
cd prime-agent-py
```

### 3.2 Create a virtual environment (recommended)

```bash
# Windows
python -m venv .venv
.venv\Scripts\activate

# Linux / macOS
python3 -m venv .venv
source .venv/bin/activate
```

### 3.3 Install dependencies

Editable install with dev extras (tests + linting), per `pyproject.toml`:

```bash
pip install -e ".[dev]"
```

Core runtime deps: `ipython`, `ipykernel`, `nest-asyncio`, `typer`, `textual`, `sqlite-utils`, `pydantic`, `litellm`, `aiofiles`, `aiohttp`, `httpx`, `rich`, `tenacity`.

> Note: model calls go through **litellm**. Without litellm (or without a provider key) the agent falls back to a simulated response so it won't crash — but to use a real model, set e.g. `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `OPENROUTER_API_KEY`.

### 3.4 Verify installation

```bash
python -m prime_agent --help        # should print CLI help
python -m pytest -q                  # runs unit tests (34 tests, all pass by default)
prime-agent status                   # daemon status
```

---

## 4. Quick Start (CLI)

### 4.1 Interactive session

```bash
python -m prime_agent
# or, after install, use the script
prime-agent
```

### 4.2 One-shot prompt (non-interactive)

```bash
prime-agent "List the files in the current directory"
```

### 4.3 List sessions

```bash
prime-agent agents
prime-agent agents --all    # include stopped sessions
```

### 4.4 Daemon status

```bash
prime-agent status
```

### 4.5 Shut everything down

```bash
prime-agent shutdown
```
---

## 5. CLI Commands

### 5.1 `main` (default command — interactive / one-shot)

```bash
prime-agent [PROMPT] [OPTIONS]
```

| Option | Description |
|---|---|
| `PROMPT` (positional) | Initial prompt; if given, runs once and exits, otherwise opens interactive mode |
| `-m, --model <MODEL>` | Model to use (defaults to `PRIME_AGENT_MODEL` or built-in default) |
| `-s, --session <ID>` | Resume a specific session ID |
| `-c, --continue` | Continue the most recent session |
| `--no-session` | Ephemeral mode (don't save session state) |
| `-v, --verbose` | Verbose output |

### 5.2 `agents`

```bash
prime-agent agents [--all]
```
Lists running / idle / saved sessions; `--all` includes stopped ones.

### 5.3 `status`

```bash
prime-agent status
```
Shows active/total sessions and the state directory path.

### 5.4 `shutdown`

```bash
prime-agent shutdown [--force]
```
Stops all agents, workers, and background services; `--force` halts forcibly.

---

## 6. Interactive Mode & Built-in Commands

Inside an interactive session, type commands starting with `/`:

| Command | Description |
|---|---|
| `/help`   | Show help |
| `/goal`   | Show / set the current goal |
| `/refine` | Run refinement analysis on the trajectory (self-improvement) |
| `/agents` | List spawned sub-agents |
| `/clear`  | Clear context |
| `/quit`   | Exit (also `exit` / `quit`) |

---

## 7. Model Configuration

Model resolution order (highest first):

1. **CLI `--model` / programmatic `AgentSessionConfig.model`**
2. **Environment variable `PRIME_AGENT_MODEL`**
3. **Built-in default**: `openrouter/nvidia/nemotron-3-ultra-550b-a55b:free`

Calls are routed through **litellm**, so model strings follow litellm naming across providers:

| Provider | Example model string | Key needed |
|---|---|---|
| OpenAI | `gpt-4o` | `OPENAI_API_KEY` |
| Anthropic | `claude-sonnet-4-20250514` | `ANTHROPIC_API_KEY` |
| OpenRouter | `openrouter/<model>` | `OPENROUTER_API_KEY` |
| Google | `gemini/gemini-2.5-pro` | `GEMINI_API_KEY` |
| Local Ollama | `ollama/qwen3` | none |

### Example with an OpenRouter model (the built-in default)

```bash
# PowerShell
$env:OPENROUTER_API_KEY = "sk-or-v1-..."
$env:PRIME_AGENT_MODEL = "openrouter/nvidia/nemotron-3-ultra-550b-a55b:free"
prime-agent "Analyze the current directory"

# or per-invocation via --model
prime-agent --model "openrouter/nvidia/nemotron-3-ultra-550b-a55b:free" "Hello"
```

---

## 8. Programmatic Usage (Python API)

Call asynchronously from Python:

```python
import asyncio
from prime_agent.harness import ContinualHarness
from prime_agent.rlm import RLMRuntime
from prime_agent.agent import AgentSession, AgentSessionConfig

async def main():
    harness = ContinualHarness()                       # SQLite persistent state
    runtime = RLMRuntime(harness=harness)
    config = AgentSessionConfig(model="openrouter/nvidia/nemotron-3-ultra-550b-a55b:free")
    session = AgentSession(runtime=runtime, config=config)
    result = await session.run("Analyze the structure of the current directory")
    print(result)

asyncio.run(main())
```

Spawning a sub-agent (independent context & kernel):

```python
result = await runtime.rlm("Complete the subtask", name="child")
```

Sub-agents communicate back to the app via `agent_message.send()`.
---

## 9. Core Concepts

- **RLM (Recursive Language Model)**: the LLM operates inside a persistent IPython REPL — it writes and runs Python to interact, rather than emitting text-only tool calls
- **Continual Harness**: SQLite-backed state store:
  - **Memories** — verified facts learned during execution
  - **Skills** — reusable Python code blocks / workflows
  - **Prompt Notes** — persistent instructions appended to the system prompt
  - **Refinements** — `/refine` update log with rollback support
- **Sub-agents are first-class**: `rlm()` is a native Python async call, not a REST API

---

## 10. State Storage & Persistence

All state lives under the user home directory at `~/.prime/agent/`:

| Path | Content |
|---|---|
| `~/.prime/agent/daemon/sessions.json` | background session records (daemon) |
| `~/.prime/agent/sessions/<agent_id>/transcript.jsonl` | per-session dialogue / trajectory transcript |
| `~/.prime/agent/harness_local.db` | local-scope harness state (SQLite) |
| `~/.prime/agent/harness_global.db` | global-scope harness state (SQLite) |

The harness supports `local`/`global` scopes, and data can be exported/imported (`export_all` / `import_entities`).

---

## 11. Development & Testing

Toolchain (from `pyproject.toml`): `pytest`, `pytest-asyncio` (`asyncio_mode = "auto"`), `ruff`, `mypy`.

```bash
# Run all tests (default path tests/, currently 34)
python -m pytest

# Run a specific file
python -m pytest tests/test_harness.py -v

# Lint / type-check
ruff check prime_agent
mypy prime_agent
```

---

## 12. Environment Variables

| Variable | Purpose |
|---|---|
| `PRIME_AGENT_MODEL` | Default model name (higher priority than the built-in default, lower than `--model`) |
| `OPENROUTER_API_KEY` | OpenRouter provider key (used by the default model) |
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `GEMINI_API_KEY` | Keys for other providers, set as needed |

---

## 13. FAQ

**Q1: `Model not provided / LLM Provider NOT provided`**
The model string must be recognizable by litellm. OpenRouter models need an `openrouter/` prefix (e.g. `openrouter/nvidia/nemotron-3-ultra-550b-a55b:free`) — a bare model name is not enough.

**Q2: Output shows `[SIMULATED] ... Please install litellm`**
`litellm` is missing or the real call path isn't reached. Run `pip install "litellm>=1.40"` and configure a provider key.

**Q3: Auth / quota errors**
Set the matching provider key (see sections 7 & 12) and make sure your account has usable quota.

**Q4: Interactive mode seems unresponsive?**
For a one-shot call, pass a `PROMPT`. In interactive mode, press `Ctrl+C` or type `/quit` to exit.

**Q5: Where is session state stored?**
See section 10 under `~/.prime/agent/`; use `prime-agent agents` / `status` to inspect.

**Q6: How do I change the model?**
Use `--model` or set `PRIME_AGENT_MODEL` (see section 7).

---

## License

MIT