"""Core Agent Session runtime.

Manages the agent's execution loop:
- Receives prompts and queues them
- Calls LLM providers via litellm
- Executes IPython code through the kernel bridge
- Handles compaction when context grows large
- Manages goals and heartbeats
"""

from __future__ import annotations

import asyncio
import json
import os
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Coroutine, Optional

from prime_agent.harness import (
    ContinualHarness,
    EntityKind,
    Scope,
    HarnessEntity,
)
from prime_agent.rlm import RLMRuntime, SubAgentHandle


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class AgentSessionConfig:
    agent_id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    system_prompt: str | None = None
    max_turns: int = 50
    max_tokens: int = 80000
    model: str | None = None
    cwd: str | None = None
    session_dir: str | None = None


@dataclass
class TurnResult:
    role: str  # "user" | "assistant" | "system" | "tool"
    content: str
    turn_number: int = 0
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    timestamp: str = field(default_factory=lambda: _now())


class AgentSession:
    """Main agent session execution loop.

    Owns:
    - Provider calls and streaming
    - Tool execution (IPython code execution)
    - Queue management
    - Compaction logic
    - Transcript writing (JSONL)
    """

    def __init__(
        self,
        runtime: RLMRuntime,
        config: AgentSessionConfig | None = None,
    ):
        self.runtime = runtime
        self.config = config or AgentSessionConfig()
        self.agent_id = self.config.agent_id
        self.harness = runtime.harness
        self._turns: list[TurnResult] = []
        self._turn_count = 0
        self._prompt_queue: asyncio.Queue[str] = asyncio.Queue()
        self._running = False
        self._current_goal: str | None = None
        self._goal_progress: str = ""
        self._session_dir = Path(
            self.config.session_dir
            or str(Path.home() / ".prime" / "agent" / "sessions" / self.agent_id)
        )
        self._session_dir.mkdir(parents=True, exist_ok=True)
        self._transcript_path = self._session_dir / "transcript.jsonl"
        self._compaction_count = 0

    async def run(self, initial_prompt: str | None = None) -> str:
        self._running = True
        if initial_prompt:
            await self._prompt_queue.put(initial_prompt)

        system_prompt = self.config.system_prompt or self.runtime.get_base_system_prompt()
        self._append_turn(TurnResult(role="system", content=system_prompt))

        while self._running and self._turn_count < self.config.max_turns:
            try:
                user_input = await asyncio.wait_for(
                    self._prompt_queue.get(), timeout=30.0
                )
            except asyncio.TimeoutError:
                if not self._running:
                    break
                continue

            if user_input.lower() in ("exit", "quit", "/quit"):
                self._running = False
                break

            self._turn_count += 1
            self._append_turn(TurnResult(role="user", content=user_input))

            try:
                response = await self._execute_turn(user_input)
                self._append_turn(
                    TurnResult(
                        turn_number=self._turn_count,
                        role="assistant",
                        content=response.get("content", ""),
                        tool_calls=response.get("tool_calls", []),
                        metadata=response.get("metadata", {}),
                    )
                )
            except Exception as e:
                error_msg = f"[ERROR] Turn {self._turn_count} failed: {e}"
                self._append_turn(TurnResult(role="system", content=error_msg))

        await self._finalize()
        return self._get_final_answer()

    async def _execute_turn(self, user_input: str) -> dict[str, Any]:
        messages = self._build_messages(user_input)
        try:
            import litellm
            response = await litellm.acompletion(
                model=self.config.model or os.environ.get(
                    "PRIME_AGENT_MODEL", "openrouter/nvidia/nemotron-3-ultra-550b-a55b:free"
                ),
                messages=messages,
                stream=False,
            )
            choice = response.choices[0]
            content = choice.message.content or ""
            tool_calls = []
            if hasattr(choice.message, "tool_calls") and choice.message.tool_calls:
                for tc in choice.message.tool_calls:
                    tool_calls.append({
                        "id": tc.id,
                        "type": tc.type,
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    })
            return {"content": content, "tool_calls": tool_calls}
        except ImportError:
            return {
                "content": f"[SIMULATED] Received prompt: {user_input[:200]}...\n"
                           f"Please install litellm for actual LLM calls.",
                "tool_calls": [],
            }

    def _build_messages(self, user_input: str) -> list[dict[str, Any]]:
        messages = []
        for turn in self._turns[-20:]:
            if turn.role == "user":
                messages.append({"role": "user", "content": turn.content})
            elif turn.role == "assistant":
                messages.append({"role": "assistant", "content": turn.content})
            elif turn.role == "system":
                messages.append({"role": "system", "content": turn.content})
        messages.append({"role": "user", "content": user_input})
        return messages

    def _append_turn(self, turn: TurnResult) -> None:
        self._turns.append(turn)
        try:
            entry = {
                "turn": self._turn_count,
                "role": turn.role,
                "content": turn.content,
                "timestamp": turn.timestamp,
            }
            if turn.tool_calls:
                entry["tool_calls"] = turn.tool_calls
            with open(self._transcript_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")
        except Exception:
            pass

    def _get_final_answer(self) -> str:
        for turn in reversed(self._turns):
            if turn.role == "assistant" and turn.content.strip():
                return turn.content
        return ""

    async def _finalize(self) -> None:
        self._running = False

    async def enqueue_prompt(self, prompt: str) -> None:
        await self._prompt_queue.put(prompt)

    def stop(self) -> None:
        self._running = False

    @property
    def turn_count(self) -> int:
        return self._turn_count

    @property
    def is_running(self) -> bool:
        return self._running
