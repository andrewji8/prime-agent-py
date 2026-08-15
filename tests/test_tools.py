"""Tests for the native tools module."""

from __future__ import annotations

import pytest
import asyncio
import os
import tempfile

from prime_agent.tools import (
    ShellTool,
    FileSystemTool,
    WebTool,
    ToolRegistry,
)


@pytest.fixture
def tmp_workspace():
    with tempfile.TemporaryDirectory() as tmpdir:
        yield tmpdir


class TestShellTool:
    @pytest.mark.asyncio
    async def test_run_echo(self, tmp_workspace: str) -> None:
        tool = ShellTool(cwd=tmp_workspace)
        result = await tool.run("echo hello")
        assert result["ok"] is True
        assert "hello" in result["stdout"]

    @pytest.mark.asyncio
    async def test_run_failing_command(self, tmp_workspace: str) -> None:
        tool = ShellTool(cwd=tmp_workspace)
        result = await tool.run("false")
        assert result["ok"] is False
        assert result["returncode"] != 0


class TestFileSystemTool:
    def test_write_and_read(self, tmp_workspace: str) -> None:
        tool = FileSystemTool(cwd=tmp_workspace)
        write_result = tool.write("test.txt", "hello world")
        assert write_result["ok"] is True
        read_result = tool.read("test.txt")
        assert read_result["ok"] is True
        assert read_result["content"] == "hello world"

    def test_list_dir(self, tmp_workspace: str) -> None:
        tool = FileSystemTool(cwd=tmp_workspace)
        result = tool.list_dir(".")
        assert result["ok"] is True
        assert "entries" in result

    def test_search(self, tmp_workspace: str) -> None:
        tool = FileSystemTool(cwd=tmp_workspace)
        tool.write("hello.py", "print('hello world')")
        result = tool.search("hello", glob="**/*.py")
        assert result["ok"] is True
        assert len(result["files"]) >= 1


class TestToolRegistry:
    def test_list_tools(self, tmp_workspace: str) -> None:
        registry = ToolRegistry(cwd=tmp_workspace)
        tools = registry.list_tools()
        assert any(t["name"] == "shell" for t in tools)
        assert any(t["name"] == "fs" for t in tools)

    def test_get_tool(self, tmp_workspace: str) -> None:
        registry = ToolRegistry(cwd=tmp_workspace)
        assert registry.get_tool("shell") is not None
        assert registry.get_tool("nonexistent") is None
