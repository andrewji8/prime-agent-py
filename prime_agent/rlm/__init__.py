"""RLM (Recursive Language Model) Runtime.

Provides the persistent IPython REPL integration that allows the LLM to:
1. Execute Python code in a persistent kernel
2. Spawn sub-agents via rlm()
3. Access the Continual Harness
4. Send messages between agents
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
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


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class SubAgentHandle:
    """Handle returned when spawning a sub-agent via rlm()."""

    rlm_child_id: str
    name: str
    session_dir: str
    model: str | None = None
    status: str = "spawned"
    created_at: str = field(default_factory=lambda: _now())


@dataclass
class AgentMessage:
    """Message sent between agents."""

    sender_id: str
    receiver_role: str  # "parent", "child", "sibling"
    receiver_name: str | None = None
    content: str = ""
    message_type: str = "text"
    created_at: str = field(default_factory=lambda: _now())


class RLMRuntime:
    """Recursive Language Model Runtime.

    Provides the kernel-side API that the LLM interacts with:
    - rlm(task, name) - spawn a sub-agent
    - agent_message.send(...) - send messages to other agents
    - harness.* - access to persistent state
    """

    def __init__(
        self,
        agent_id: str | None = None,
        harness: ContinualHarness | None = None,
        parent_id: str | None = None,
        max_depth: int = 3,
        current_depth: int = 0,
    ):
        self.agent_id = agent_id or str(uuid.uuid4())[:8]
        self.harness = harness or ContinualHarness()
        self.parent_id = parent_id
        self.max_depth = max_depth
        self.current_depth = current_depth
        self._subagents: dict[str, SubAgentHandle] = {}
        self._message_queue: asyncio.Queue[AgentMessage] = asyncio.Queue()
        self._tools: dict[str, Callable[..., Any]] = {}
        self._register_default_tools()

    def _register_default_tools(self) -> None:
        self._tools["rlm"] = self.rlm
        self._tools["agent_message"] = self._agent_message_proxy()
        self._tools["harness"] = self.harness

    def _agent_message_proxy(self) -> Any:
        runtime = self

        class AgentMessageProxy:
            @staticmethod
            async def send(
                message: str,
                receiver_role: str = "parent",
                receiver_name: str | None = None,
            ) -> str:
                msg = AgentMessage(
                    sender_id=runtime.agent_id,
                    receiver_role=receiver_role,
                    receiver_name=receiver_name,
                    content=message,
                )
                await runtime._message_queue.put(msg)
                return f"[message sent to {receiver_role}{f'/{receiver_name}' if receiver_name else ''}]"

        return AgentMessageProxy()

    async def rlm(
        self,
        task: str,
        name: str | None = None,
        model: str | None = None,
        system_prompt: str | None = None,
    ) -> SubAgentHandle:
        """Spawn a child agent for parallel or background work.

        Args:
            task: Description of the sub-task
            name: Optional name for the child agent
            model: Optional model override
            system_prompt: Optional custom system prompt for child

        Returns:
            SubAgentHandle with child agent info
        """
        if self.current_depth >= self.max_depth:
            raise RuntimeError(
                f"Max recursion depth {self.max_depth} reached. "
                f"Cannot spawn child at depth {self.current_depth}."
            )

        child_name = name or f"sub_{len(self._subagents) + 1}"
        child_id = str(uuid.uuid4())[:8]
        session_dir = str(
            Path.home() / ".prime" / "agent" / "sessions" / child_id
        )
        Path(session_dir).mkdir(parents=True, exist_ok=True)

        handle = SubAgentHandle(
            rlm_child_id=child_id,
            name=child_name,
            session_dir=session_dir,
            model=model,
            status="spawned",
        )
        self._subagents[child_id] = handle

        child_harness = ContinualHarness()
        child_runtime = RLMRuntime(
            agent_id=child_id,
            harness=child_harness,
            parent_id=self.agent_id,
            max_depth=self.max_depth,
            current_depth=self.current_depth + 1,
        )

        result = await self._execute_child(child_runtime, task, system_prompt)
        handle.status = "completed"
        return handle

    async def _execute_child(
        self,
        child: RLMRuntime,
        task: str,
        custom_system_prompt: str | None,
    ) -> str:
        """Execute a child agent's task loop."""
        from prime_agent.agent import AgentSession, AgentSessionConfig

        config = AgentSessionConfig(
            agent_id=child.agent_id,
            system_prompt=custom_system_prompt or self._default_child_prompt(task),
            max_turns=10,
        )
        session = AgentSession(runtime=child, config=config)
        return await session.run(task)

    def _default_child_prompt(self, task: str) -> str:
        return f"""You are a specialized sub-agent spawned by a parent Prime Agent.
Your specific objective is: {task}

You share the same Continual Harness (`harness`) as your parent, meaning you can
read existing skills and memories, and add new ones.
Once your objective is complete, output the final result and terminate.
If you need resources from your parent, use `agent_message.send("parent", message)`."""

    async def list_subagents(self) -> list[SubAgentHandle]:
        """List all spawned sub-agents."""
        return list(self._subagents.values())

    async def delete_subagent(self, child_id: str) -> bool:
        """Delete a spawned sub-agent."""
        if child_id in self._subagents:
            del self._subagents[child_id]
            return True
        return False

    def get_tool(self, name: str) -> Callable[..., Any] | None:
        return self._tools.get(name)

    def list_tools(self) -> list[str]:
        return list(self._tools.keys())

    async def receive_message(self) -> AgentMessage | None:
        try:
            return self._message_queue.get_nowait()
        except asyncio.QueueEmpty:
            return None

    def get_base_system_prompt(self) -> str:
        return """You are Prime Agent, an autonomous, self-improving coding and research agent.
You operate inside a persistent IPython REPL. You do not just output text; you write and execute Python code to interact with the file system, the web, and other sub-agents.

### CORE ABSTRACTIONS:
1. **Recursive Language Model (RLM)**: You can spawn sub-agents for parallel or background work using `await rlm("sub-task description")`.
2. **Continual Harness (`harness`)**: You have CRUD access to your own persistent state. You can read and write memories, skills, and prompt notes.

### AVAILABLE TOOLS & APIS:
- `await rlm(task, name=None)` - Spawn a child agent (returns handle, not result).
- `await agent_message.send(message, receiver_role="parent", receiver_name=None)` - Send a message.
- `harness.create_memory(fact)` - Save a verified fact.
- `harness.create_skill(name, code, description)` - Save a reusable Python workflow.
- `harness.list_skills()` - View available skills.
- `harness.create_prompt_note(note)` - Add a persistent instruction.

### RULES OF OPERATION:
1. **Code First**: Always write and execute Python code to perform actions.
2. **Delegation**: Use `rlm()` to delegate complex, independent sub-tasks.
3. **Self-Improvement**: Save successful workflows as skills; add error-avoidance notes.
4. **Autonomy**: Keep working toward the active goal until completed."""

    def shutdown(self) -> None:
        for child in self._subagents.values():
            pass
        self._subagents.clear()
