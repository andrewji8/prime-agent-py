"""Daemon process management for Prime Agent sessions.

Handles background session persistence, crash recovery,
and inter-process communication via local sockets.
"""

from __future__ import annotations

import asyncio
import json
import os
import signal
import socket
import time
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Coroutine, Optional


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class SessionState(str, Enum):
    RUNNING = "running"
    IDLE = "idle"
    PAUSED = "paused"
    STOPPED = "stopped"
    ERROR = "error"


@dataclass
class SessionRecord:
    session_id: str
    agent_id: str
    name: str
    state: str = SessionState.RUNNING.value
    pid: int | None = None
    cwd: str = ""
    model: str | None = None
    created_at: str = field(default_factory=lambda: _now())
    updated_at: str = field(default_factory=lambda: _now())
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def is_active(self) -> bool:
        return self.state in (SessionState.RUNNING.value, SessionState.IDLE.value)


class DaemonSupervisor:
    """Manages background Prime Agent sessions.

    Responsibilities:
    - Track active/idle/stopped sessions
    - Handle daemon startup and shutdown
    - Route commands to correct session workers
    - Crash recovery from JSONL transcripts
    """

    def __init__(self, state_dir: Path | None = None):
        if state_dir is None:
            state_dir = Path.home() / ".prime" / "agent" / "daemon"
        self.state_dir = Path(state_dir)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self._sessions: dict[str, SessionRecord] = {}
        self._tasks: dict[str, asyncio.Task] = {}
        self._lock = asyncio.Lock()
        self._load_state()

    def _load_state(self) -> None:
        state_file = self.state_dir / "sessions.json"
        if state_file.exists():
            try:
                data = json.loads(state_file.read_text())
                for item in data:
                    record = SessionRecord(**item)
                    self._sessions[record.session_id] = record
            except Exception:
                pass

    def _save_state(self) -> None:
        state_file = self.state_dir / "sessions.json"
        data = [asdict(s) for s in self._sessions.values()]
        state_file.write_text(json.dumps(data, indent=2))

    async def register_session(self, record: SessionRecord) -> None:
        async with self._lock:
            self._sessions[record.session_id] = record
            self._save_state()

    async def update_session_state(
        self, session_id: str, state: SessionState | str
    ) -> SessionRecord | None:
        async with self._lock:
            if session_id not in self._sessions:
                return None
            self._sessions[session_id].state = (
                state.value if isinstance(state, SessionState) else state
            )
            self._sessions[session_id].updated_at = _now()
            self._save_state()
            return self._sessions[session_id]

    async def unregister_session(self, session_id: str) -> bool:
        async with self._lock:
            if session_id in self._sessions:
                del self._sessions[session_id]
                self._save_state()
                return True
            return False

    def list_sessions(
        self,
        state_filter: SessionState | str | None = None,
    ) -> list[SessionRecord]:
        state_str = state_filter.value if isinstance(state_filter, SessionState) else state_filter
        sessions = list(self._sessions.values())
        if state_str:
            sessions = [s for s in sessions if s.state == state_str]
        return sorted(sessions, key=lambda s: s.updated_at, reverse=True)

    async def start_session_worker(
        self,
        session_id: str,
        coro: Coroutine[Any, Any, None],
    ) -> asyncio.Task:
        task = asyncio.create_task(coro, name=f"session-{session_id}")
        self._tasks[session_id] = task
        return task

    async def stop_session_worker(self, session_id: str, force: bool = False) -> bool:
        task = self._tasks.get(session_id)
        if task is None:
            return False
        if force:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        else:
            await self.update_session_state(session_id, SessionState.PAUSED)
        if session_id in self._tasks:
            del self._tasks[session_id]
        return True

    async def shutdown(self, force: bool = False) -> None:
        for session_id in list(self._tasks.keys()):
            await self.stop_session_worker(session_id, force=force)
        self._sessions.clear()
        self._save_state()


class SessionManager:
    """High-level session lifecycle manager.

    Wraps DaemonSupervisor with:
    - Session creation and naming
    - Crash recovery from JSONL transcripts
    - Resume/reattach support
    """

    def __init__(self, supervisor: DaemonSupervisor | None = None):
        self.supervisor = supervisor or DaemonSupervisor()
        self._active_sessions: dict[str, Any] = {}

    def create_session(
        self,
        name: str,
        cwd: str | None = None,
        model: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> SessionRecord:
        session_id = str(uuid.uuid4())[:12]
        record = SessionRecord(
            session_id=session_id,
            agent_id=str(uuid.uuid4())[:8],
            name=name,
            cwd=cwd or os.getcwd(),
            model=model,
            metadata=metadata or {},
        )
        asyncio.get_event_loop().run_until_complete(
            self.supervisor.register_session(record)
        )
        return record

    def list_sessions(self, **kwargs: Any) -> list[SessionRecord]:
        return self.supervisor.list_sessions(**kwargs)

    async def stop_session(self, session_id: str, force: bool = False) -> bool:
        return await self.supervisor.stop_session_worker(session_id, force=force)
