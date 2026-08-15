"""Tests for prompt templates."""

from __future__ import annotations

import pytest

from prime_agent.prompts import (
    get_default_system_prompt,
    get_subagent_prompt,
    get_refinement_prompt,
    PromptManager,
)


class TestPromptTemplates:
    def test_base_prompt_contains_rlm(self) -> None:
        prompt = get_default_system_prompt()
        assert "RLM" in prompt
        assert "harness" in prompt
        assert "Code First" in prompt

    def test_subagent_prompt_substitution(self) -> None:
        prompt = get_subagent_prompt("Review auth flow")
        assert "Review auth flow" in prompt
        assert "sub-agent" in prompt

    def test_refinement_prompt_substitution(self) -> None:
        prompt = get_refinement_prompt("harness_state_here", "trajectory_here")
        assert "harness_state_here" in prompt
        assert "trajectory_here" in prompt
        assert "Refinement Engine" in prompt

    def test_prompt_manager_load_and_get(self, tmp_path) -> None:
        import os
        os.environ["PRIME_AGENT_PROMPTS_DIR"] = str(tmp_path)
        (tmp_path / "custom.md").write_text("Hello $target", encoding="utf-8")
        manager = PromptManager(prompts_dir=tmp_path)
        manager.load_prompts()
        result = manager.get_prompt("custom", target="World")
        assert "Hello World" in result

    def test_prompt_manager_fallback(self) -> None:
        manager = PromptManager()
        result = manager.get_prompt("nonexistent")
        assert result == ""
