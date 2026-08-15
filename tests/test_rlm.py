"""Tests for the RLM runtime module."""

from __future__ import annotations

import pytest

from prime_agent.rlm import RLMRuntime
from prime_agent.harness import ContinualHarness, Scope


@pytest.fixture
def runtime():
    harness = ContinualHarness()
    rt = RLMRuntime(harness=harness)
    yield rt


class TestRLMRuntime:
    def test_agent_id(self, runtime: RLMRuntime) -> None:
        assert runtime.agent_id is not None
        assert len(runtime.agent_id) > 0

    def test_list_tools(self, runtime: RLMRuntime) -> None:
        tools = runtime.list_tools()
        assert "rlm" in tools
        assert "harness" in tools

    def test_get_base_prompt(self, runtime: RLMRuntime) -> None:
        prompt = runtime.get_base_system_prompt()
        assert "Prime Agent" in prompt
        assert "RLM" in prompt
        assert "harness" in prompt

    def test_list_subagents_empty(self, runtime: RLMRuntime) -> None:
        import asyncio
        subs = asyncio.get_event_loop().run_until_complete(runtime.list_subagents())
        assert len(subs) == 0

    def test_delete_subagent_not_found(self, runtime: RLMRuntime) -> None:
        import asyncio
        result = asyncio.get_event_loop().run_until_complete(
            runtime.delete_subagent("nonexistent")
        )
        assert result is False

    def test_harness_accessible(self, runtime: RLMRuntime) -> None:
        assert runtime.harness is not None
        entity = runtime.harness.create(
            "memory", "test_rlm", "Testing harness access from RLM"
        )
        assert entity.id is not None
        fetched = runtime.harness.get(entity.id)
        assert fetched is not None
        assert fetched.content == "Testing harness access from RLM"
