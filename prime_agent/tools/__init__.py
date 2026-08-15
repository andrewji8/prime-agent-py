"""Native toolset for Prime Agent.

Tools exposed to the LLM inside the IPython kernel:
- shell: execute shell commands
- filesystem: read/write/search files
- web: HTTP requests
- a2a: agent-to-agent messaging
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any


class ShellTool:
    """Execute shell commands safely."""

    name = "shell"
    description = "Execute a shell command and return stdout/stderr"

    def __init__(self, cwd: str | None = None, timeout: int = 120):
        self.cwd = cwd or os.getcwd()
        self.timeout = timeout

    async def run(self, command: str, shell: str = "bash") -> dict[str, Any]:
        try:
            proc = await asyncio.create_subprocess_shell(
                command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=self.cwd,
                shell=True,
            )
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(), timeout=self.timeout
            )
            return {
                "ok": proc.returncode == 0,
                "returncode": proc.returncode,
                "stdout": stdout.decode("utf-8", errors="replace"),
                "stderr": stderr.decode("utf-8", errors="replace"),
            }
        except asyncio.TimeoutError:
            return {
                "ok": False,
                "returncode": -1,
                "stdout": "",
                "stderr": f"Command timed out after {self.timeout}s",
            }
        except Exception as e:
            return {"ok": False, "returncode": -1, "stdout": "", "stderr": str(e)}


class FileSystemTool:
    """File system operations."""

    name = "fs"
    description = "Read, write, and search files"

    def __init__(self, cwd: str | None = None):
        self.cwd = Path(cwd or os.getcwd()).resolve()

    def read(self, path: str, max_bytes: int = 100_000) -> dict[str, Any]:
        try:
            p = (self.cwd / path).resolve()
            if not str(p).startswith(str(self.cwd)):
                return {"ok": False, "error": "Path outside workspace"}
            content = p.read_text(encoding="utf-8", errors="replace")
            if len(content) > max_bytes:
                content = content[:max_bytes] + f"\n... [truncated at {max_bytes} bytes]"
            return {"ok": True, "path": str(p), "content": content}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def write(self, path: str, content: str) -> dict[str, Any]:
        try:
            p = (self.cwd / path).resolve()
            if not str(p).startswith(str(self.cwd)):
                return {"ok": False, "error": "Path outside workspace"}
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
            return {"ok": True, "path": str(p)}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def search(self, pattern: str, glob: str = "**/*.py") -> dict[str, Any]:
        try:
            results = []
            for f in self.cwd.glob(glob):
                try:
                    text = f.read_text(encoding="utf-8", errors="replace")
                    if pattern.lower() in text.lower():
                        results.append(str(f.relative_to(self.cwd)))
                except Exception:
                    continue
            return {"ok": True, "pattern": pattern, "files": results[:50]}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def list_dir(self, path: str = ".") -> dict[str, Any]:
        try:
            p = (self.cwd / path).resolve()
            if not str(p).startswith(str(self.cwd)):
                return {"ok": False, "error": "Path outside workspace"}
            entries = sorted(p.iterdir(), key=lambda x: (x.is_file(), x.name.lower()))
            items = [
                {
                    "name": e.name,
                    "type": "dir" if e.is_dir() else "file",
                    "size": e.stat().st_size if e.is_file() else 0,
                }
                for e in entries
            ]
            return {"ok": True, "path": str(p), "entries": items}
        except Exception as e:
            return {"ok": False, "error": str(e)}


class WebTool:
    """HTTP request tool."""

    name = "web"
    description = "Make HTTP GET/POST requests"

    async def get(self, url: str, **kwargs: Any) -> dict[str, Any]:
        try:
            import httpx
            async with httpx.AsyncClient(follow_redirects=True, timeout=30.0) as client:
                resp = await client.get(url, **kwargs)
                return {
                    "ok": True,
                    "status": resp.status_code,
                    "headers": dict(resp.headers),
                    "body": resp.text[:100_000],
                }
        except ImportError:
            return {"ok": False, "error": "httpx not installed"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    async def post(self, url: str, data: dict[str, Any] | None = None, **kwargs: Any) -> dict[str, Any]:
        try:
            import httpx
            async with httpx.AsyncClient(follow_redirects=True, timeout=30.0) as client:
                resp = await client.post(url, json=data, **kwargs)
                return {
                    "ok": True,
                    "status": resp.status_code,
                    "body": resp.text[:100_000],
                }
        except ImportError:
            return {"ok": False, "error": "httpx not installed"}
        except Exception as e:
            return {"ok": False, "error": str(e)}


class A2AMessageBus:
    """Agent-to-agent message bus using in-memory queues.

    In production, this can be backed by Redis or SQLite pub/sub.
    """

    def __init__(self):
        self._queues: dict[str, asyncio.Queue[dict[str, Any]]] = {}
        self._global_queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()

    def register_agent(self, agent_id: str) -> asyncio.Queue[dict[str, Any]]:
        if agent_id not in self._queues:
            self._queues[agent_id] = asyncio.Queue()
        return self._queues[agent_id]

    def unregister_agent(self, agent_id: str) -> None:
        self._queues.pop(agent_id, None)

    async def send(
        self,
        sender_id: str,
        receiver_id: str,
        content: str,
        message_type: str = "text",
    ) -> bool:
        if receiver_id in self._queues:
            await self._queues[receiver_id].put({
                "sender_id": sender_id,
                "content": content,
                "message_type": message_type,
                "timestamp": _now(),
            })
            return True
        return False

    async def broadcast(self, sender_id: str, content: str) -> None:
        for q in self._queues.values():
            await q.put({
                "sender_id": sender_id,
                "content": content,
                "message_type": "broadcast",
                "timestamp": _now(),
            })


class ToolRegistry:
    """Registry of available tools for the agent."""

    def __init__(self, cwd: str | None = None):
        self.cwd = cwd or os.getcwd()
        self.shell = ShellTool(cwd=self.cwd)
        self.fs = FileSystemTool(cwd=self.cwd)
        self.web = WebTool()
        self.a2a_bus = A2AMessageBus()
        self._tools: dict[str, Any] = {
            "shell": self.shell,
            "fs": self.fs,
            "web": self.web,
        }

    def get_tool(self, name: str) -> Any | None:
        return self._tools.get(name)

    def list_tools(self) -> list[dict[str, str]]:
        result = []
        for name, tool in self._tools.items():
            result.append({
                "name": name,
                "description": getattr(tool, "description", ""),
            })
        return result
