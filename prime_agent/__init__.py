"""Prime Agent Python - A self-improving RLM agent framework.

Pure Python refactor of PrimeIntellect's prime-agent, built around:
- IPython persistent REPL as the model-facing control environment
- SQLite-backed Continual Harness for durable state
- Async multi-agent orchestration with subprocess isolation
- Textual TUI for terminal interaction
"""

from prime_agent.harness import ContinualHarness
from prime_agent.rlm import RLMRuntime
from prime_agent.agent import AgentSession
from prime_agent.daemon import SessionManager

__all__ = [
    "ContinualHarness",
    "RLMRuntime",
    "AgentSession",
    "SessionManager",
]

__version__ = "0.1.0"
