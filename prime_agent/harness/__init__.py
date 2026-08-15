"""Continual Harness - SQLite-backed durable state for Prime Agent.

The harness stores four entity types:
- prompt_notes: supplemental prompt instructions
- memories: factual memories learned during execution
- skills: reusable Python code blocks/workflows
- subagent_specs: reusable subagent configurations

Refinement events are also logged for rollback support.
"""

from __future__ import annotations

import sqlite3
import json
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional
from enum import Enum


class EntityKind(str, Enum):
    PROMPT = "prompt"
    MEMORY = "memory"
    SKILL = "skill"
    SUBAGENT = "subagent"
    REFINEMENT = "refinement"


class Scope(str, Enum):
    LOCAL = "local"
    GLOBAL = "global"


@dataclass
class HarnessEntity:
    kind: str
    scope: str
    name: str
    content: str
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=lambda: _now())
    updated_at: str = field(default_factory=lambda: _now())
    id: Optional[int] = None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ContinualHarness:
    """SQLite-backed persistent state store for Prime Agent.

    Stores prompt notes, memories, skills, and subagent specs.
    Supports local (session) and global scopes.
    """

    def __init__(self, db_path: str | Path | None = None, scope: Scope = Scope.LOCAL):
        if db_path is None:
            agent_dir = Path.home() / ".prime" / "agent"
            agent_dir.mkdir(parents=True, exist_ok=True)
            suffix = "global" if scope == Scope.GLOBAL else "local"
            db_path = agent_dir / f"harness_{suffix}.db"

        self.db_path = Path(db_path)
        self.scope = scope
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_db()

    def _init_db(self) -> None:
        self._conn.executescript("""
            CREATE TABLE IF NOT EXISTS harness_entities (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                kind TEXT NOT NULL CHECK(kind IN ('prompt', 'memory', 'skill', 'subagent', 'refinement')),
                scope TEXT NOT NULL DEFAULT 'local',
                name TEXT NOT NULL,
                content TEXT NOT NULL,
                metadata TEXT DEFAULT '{}',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_harness_kind ON harness_entities(kind);
            CREATE INDEX IF NOT EXISTS idx_harness_scope ON harness_entities(scope);
            CREATE INDEX IF NOT EXISTS idx_harness_name ON harness_entities(name);
        """)
        self._conn.commit()

    def create(
        self,
        kind: EntityKind | str,
        name: str,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> HarnessEntity:
        kind_str = kind.value if isinstance(kind, EntityKind) else kind
        now = _now()
        cursor = self._conn.execute(
            "INSERT INTO harness_entities (kind, scope, name, content, metadata, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                kind_str,
                self.scope.value,
                name,
                content,
                json.dumps(metadata or {}),
                now,
                now,
            ),
        )
        self._conn.commit()
        return HarnessEntity(
            id=cursor.lastrowid,
            kind=kind_str,
            scope=self.scope.value,
            name=name,
            content=content,
            metadata=metadata or {},
            created_at=now,
            updated_at=now,
        )

    def get(self, entity_id: int) -> HarnessEntity | None:
        row = self._conn.execute(
            "SELECT * FROM harness_entities WHERE id = ?", (entity_id,)
        ).fetchone()
        if row is None:
            return None
        return self._row_to_entity(row)

    def get_by_name(self, kind: EntityKind | str, name: str) -> HarnessEntity | None:
        kind_str = kind.value if isinstance(kind, EntityKind) else kind
        row = self._conn.execute(
            "SELECT * FROM harness_entities WHERE kind = ? AND name = ? AND scope = ?",
            (kind_str, name, self.scope.value),
        ).fetchone()
        if row is None:
            return None
        return self._row_to_entity(row)

    def list(
        self,
        kind: EntityKind | str | None = None,
        name_pattern: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[HarnessEntity]:
        kind_str = kind.value if isinstance(kind, EntityKind) else kind
        query = "SELECT * FROM harness_entities WHERE scope = ?"
        params: list[Any] = [self.scope.value]
        if kind_str:
            query += " AND kind = ?"
            params.append(kind_str)
        if name_pattern:
            query += " AND name LIKE ?"
            params.append(f"%{name_pattern}%")
        query += " ORDER BY updated_at DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])
        rows = self._conn.execute(query, params).fetchall()
        return [self._row_to_entity(r) for r in rows]

    def update(
        self,
        entity_id: int,
        content: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> HarnessEntity | None:
        existing = self.get(entity_id)
        if existing is None:
            return None
        now = _now()
        new_content = content if content is not None else existing.content
        new_metadata = metadata if metadata is not None else existing.metadata
        self._conn.execute(
            "UPDATE harness_entities SET content = ?, metadata = ?, updated_at = ? WHERE id = ?",
            (new_content, json.dumps(new_metadata), now, entity_id),
        )
        self._conn.commit()
        return self.get(entity_id)

    def delete(self, entity_id: int) -> bool:
        cursor = self._conn.execute("DELETE FROM harness_entities WHERE id = ?", (entity_id,))
        self._conn.commit()
        return cursor.rowcount > 0

    def log_refinement(
        self,
        summary: str,
        changes: list[dict[str, Any]],
        trajectory_turns: int = 0,
    ) -> HarnessEntity:
        content = json.dumps({
            "summary": summary,
            "changes": changes,
            "trajectory_turns": trajectory_turns,
        })
        return self.create(EntityKind.REFINEMENT, f"refine_{_now().replace(':', '-')}", content)

    def get_recent_refinements(self, limit: int = 20) -> list[HarnessEntity]:
        return self.list(kind=EntityKind.REFINEMENT, limit=limit)

    def search(self, query: str, limit: int = 20) -> list[HarnessEntity]:
        rows = self._conn.execute(
            "SELECT * FROM harness_entities WHERE scope = ? AND (name LIKE ? OR content LIKE ?) "
            "ORDER BY updated_at DESC LIMIT ?",
            (self.scope.value, f"%{query}%", f"%{query}%", limit),
        ).fetchall()
        return [self._row_to_entity(r) for r in rows]

    def export_all(self) -> dict[str, Any]:
        rows = self._conn.execute(
            "SELECT * FROM harness_entities WHERE scope = ?", (self.scope.value,)
        ).fetchall()
        entities = [self._row_to_entity(r) for r in rows]
        by_kind: dict[str, list[dict[str, Any]]] = {}
        for e in entities:
            by_kind.setdefault(e.kind, []).append(asdict(e))
        return by_kind

    def import_entities(self, entities: list[dict[str, Any]]) -> int:
        count = 0
        for ent in entities:
            try:
                self.create(
                    kind=ent["kind"],
                    name=ent["name"],
                    content=ent["content"],
                    metadata=ent.get("metadata", {}),
                )
                count += 1
            except Exception:
                continue
        return count

    def clear(self, kind: EntityKind | str | None = None) -> int:
        kind_str = kind.value if isinstance(kind, EntityKind) else kind
        if kind_str:
            cursor = self._conn.execute(
                "DELETE FROM harness_entities WHERE kind = ? AND scope = ?",
                (kind_str, self.scope.value),
            )
        else:
            cursor = self._conn.execute(
                "DELETE FROM harness_entities WHERE scope = ?", (self.scope.value,)
            )
        self._conn.commit()
        return cursor.rowcount

    def _row_to_entity(self, row: sqlite3.Row) -> HarnessEntity:
        return HarnessEntity(
            id=row["id"],
            kind=row["kind"],
            scope=row["scope"],
            name=row["name"],
            content=row["content"],
            metadata=json.loads(row["metadata"] or "{}"),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> ContinualHarness:
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()
