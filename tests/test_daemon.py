"""Tests for the daemon session manager module."""

from __future__ import annotations

import pytest
import asyncio

from prime_agent.daemon import (
    DaemonSupervisor,
    SessionManager,
    SessionRecord,
    SessionState,
)


@pytest.fixture
def supervisor(tmp_path):
    return DaemonSupervisor(state_dir=tmp_path)


class TestDaemonSupervisor:
    def test_create_and_list_sessions(self, supervisor: DaemonSupervisor) -> None:
        record = SessionRecord(
            session_id="sess-001",
            agent_id="agent-001",
            name="test-session",
            cwd="/tmp",
        )
        asyncio.get_event_loop().run_until_complete(
            supervisor.register_session(record)
        )
        sessions = supervisor.list_sessions()
        assert len(sessions) == 1
        assert sessions[0].session_id == "sess-001"

    def test_update_session_state(self, supervisor: DaemonSupervisor) -> None:
        record = SessionRecord(
            session_id="sess-002",
            agent_id="agent-002",
            name="test-2",
        )
        asyncio.get_event_loop().run_until_complete(
            supervisor.register_session(record)
        )
        updated = asyncio.get_event_loop().run_until_complete(
            supervisor.update_session_state("sess-002", SessionState.IDLE)
        )
        assert updated is not None
        assert updated.state == "idle"

    def test_unregister_session(self, supervisor: DaemonSupervisor) -> None:
        record = SessionRecord(
            session_id="sess-003",
            agent_id="agent-003",
            name="test-3",
        )
        asyncio.get_event_loop().run_until_complete(
            supervisor.register_session(record)
        )
        result = asyncio.get_event_loop().run_until_complete(
            supervisor.unregister_session("sess-003")
        )
        assert result is True
        assert len(supervisor.list_sessions()) == 0

    def test_list_sessions_filter_by_state(self, supervisor: DaemonSupervisor) -> None:
        r1 = SessionRecord(session_id="s1", agent_id="a1", name="s1", state="running")
        r2 = SessionRecord(session_id="s2", agent_id="a2", name="s2", state="stopped")
        asyncio.get_event_loop().run_until_complete(
            supervisor.register_session(r1)
        )
        asyncio.get_event_loop().run_until_complete(
            supervisor.register_session(r2)
        )
        active = supervisor.list_sessions(state_filter=SessionState.RUNNING)
        assert len(active) == 1
        assert active[0].session_id == "s1"

    def test_session_manager_create(self, supervisor: DaemonSupervisor) -> None:
        mgr = SessionManager(supervisor=supervisor)
        record = mgr.create_session(name="managed-session")
        assert record.session_id is not None
        assert record.name == "managed-session"
        assert record.is_active
