# Prime Agent Python
[![License: MITNC-1.1](https://img.shields.io/badge/License-MITNC--1.1-red.svg)](LICENSE)


**Pure Python refactor of [PrimeIntellect/prime-agent](https://github.com/PrimeIntellect-ai/prime-agent)** ！ a self-improving RLM (Recursive Language Model) agent framework built on a persistent IPython REPL and a SQLite-backed Continual Harness.

## Architecture

```
prime_agent/
  harness/         # SQLite-backed persistent state (CRUD)
  rlm/             # RLM runtime: IPython kernel + sub-agent spawning
  daemon/          # Background session management + crash recovery
  agent/           # Core agent session loop + LLM integration
  tools/           # Native toolset: shell, fs, web, A2A messaging
  prompts/         # System prompts and prompt templates
  tui/             # Textual-based terminal UI
  cli/             # Typer CLI entry point
```

## Key Concepts

### Recursive Language Model (RLM)
The LLM operates inside a persistent IPython REPL. It writes and executes Python code to interact with the environment, rather than emitting text-only tool calls.

### Continual Harness
Durable state store (SQLite) for:
- **Memories** ！ verified facts learned during execution
- **Skills** ！ reusable Python code blocks/workflows
- **Prompt Notes** ！ persistent instructions appended to the system prompt
- **Refinements** ！ log of `/refine` updates with rollback support

### Sub-Agent Spawning
`await rlm(task, name=...)` spawns a real child agent in an independent context, with its own IPython kernel and harness access. Children communicate back via `agent_message.send()`.

## Quickstart

```bash
# Install
pip install -e ".[dev]"

# Run interactive session
python -m prime_agent

# Or via installed script
prime-agent "List files in the current directory"

# List sessions
prime-agent agents

# Check daemon status
prime-agent status
```

## Programmatic Usage

```python
import asyncio
from prime_agent.rlm.runtime import RLMRuntime
from prime_agent.agent.session import AgentSession, AgentSessionConfig
from prime_agent.harness.continual_harness import ContinualHarness

async def main():
    harness = ContinualHarness()
    runtime = RLMRuntime(harness=harness)
    config = AgentSessionConfig(model="gpt-4o")
    session = AgentSession(runtime=runtime, config=config)
    result = await session.run("Analyze the README.md file and summarize it.")
    print(result)

asyncio.run(main())
```

## Design Principles

1. **Everything is programmatic** ！ the model's primary interface is a persistent Python REPL, not separate JSON tool calls.
2. **State outlives turns** ！ harness state persists across sessions; auto-compaction preserves recent context.
3. **Sub-agents are first-class** ！ `rlm()` is a native Python async call, not a REST API.
4. **Self-improvement by design** ！ `/refine` analyzes trajectories and writes minimal, evidence-backed harness updates.

## Comparison with TypeScript Original

| Feature | TypeScript (Original) | Python (This Refactor) |
|---|---|---|
| Runtime | Node.js + IPython bridge | Pure Python + asyncio |
| State Store | JSON files | SQLite |
| TUI | Ink/Bun React | Textual |
| CLI | Commander | Typer |
| LLM Router | Custom provider system | litellm |
| IPC | Local protocol (TS) | asyncio Queues (Python) |

## License

MIT
