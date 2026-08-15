"""Tests for the Continual Harness module."""

from __future__ import annotations

import pytest
import tempfile
import os

from prime_agent.harness import (
    ContinualHarness,
    EntityKind,
    Scope,
    HarnessEntity,
)


@pytest.fixture
def temp_harness():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "test.db")
        harness = ContinualHarness(db_path=db_path, scope=Scope.LOCAL)
        yield harness
        harness.close()


class TestContinualHarness:
    def test_create_memory(self, temp_harness: ContinualHarness) -> None:
        entity = temp_harness.create(EntityKind.MEMORY, "test_fact", "Python is a programming language")
        assert entity.id is not None
        assert entity.kind == "memory"
        assert entity.name == "test_fact"
        assert entity.content == "Python is a programming language"

    def test_get_by_name(self, temp_harness: ContinualHarness) -> None:
        temp_harness.create(EntityKind.MEMORY, "my_fact", "Some fact")
        entity = temp_harness.get_by_name(EntityKind.MEMORY, "my_fact")
        assert entity is not None
        assert entity.content == "Some fact"

    def test_get_not_found(self, temp_harness: ContinualHarness) -> None:
        entity = temp_harness.get(99999)
        assert entity is None

    def test_list_entities(self, temp_harness: ContinualHarness) -> None:
        temp_harness.create(EntityKind.MEMORY, "f1", "Fact 1")
        temp_harness.create(EntityKind.SKILL, "s1", "skill code", metadata={"desc": "test"})
        entities = temp_harness.list()
        assert len(entities) == 2

    def test_list_by_kind(self, temp_harness: ContinualHarness) -> None:
        temp_harness.create(EntityKind.MEMORY, "f1", "Fact 1")
        temp_harness.create(EntityKind.SKILL, "s1", "code")
        memories = temp_harness.list(kind=EntityKind.MEMORY)
        assert len(memories) == 1
        assert memories[0].kind == "memory"

    def test_update_entity(self, temp_harness: ContinualHarness) -> None:
        entity = temp_harness.create(EntityKind.MEMORY, "f1", "Old fact")
        updated = temp_harness.update(entity.id, content="New fact")
        assert updated is not None
        assert updated.content == "New fact"
        assert updated.updated_at != updated.created_at

    def test_delete_entity(self, temp_harness: ContinualHarness) -> None:
        entity = temp_harness.create(EntityKind.MEMORY, "f1", "Fact")
        assert temp_harness.delete(entity.id) is True
        assert temp_harness.get(entity.id) is None

    def test_log_refinement(self, temp_harness: ContinualHarness) -> None:
        ref = temp_harness.log_refinement("Added skill for X", [{"action": "create", "kind": "skill"}])
        assert ref.kind == "refinement"
        assert "Added skill for X" in ref.content

    def test_export_import(self, temp_harness: ContinualHarness) -> None:
        temp_harness.create(EntityKind.MEMORY, "f1", "Fact 1")
        temp_harness.create(EntityKind.SKILL, "s1", "code")
        exported = temp_harness.export_all()
        assert "memory" in exported
        assert "skill" in exported

    def test_scope_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            local = ContinualHarness(os.path.join(tmpdir, "local.db"), scope=Scope.LOCAL)
            global_ = ContinualHarness(os.path.join(tmpdir, "global.db"), scope=Scope.GLOBAL)
            local.create(EntityKind.MEMORY, "local_fact", "local")
            global_.create(EntityKind.MEMORY, "global_fact", "global")
            local_entities = local.list()
            global_entities = global_.list()
            assert len(local_entities) == 1
            assert len(global_entities) == 1
            local.close()
            global_.close()

    def test_search(self, temp_harness: ContinualHarness) -> None:
        temp_harness.create(EntityKind.MEMORY, "python_tip", "Use list comprehensions")
        results = temp_harness.search("python")
        assert len(results) == 1
        assert results[0].name == "python_tip"
