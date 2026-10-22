"""
MEUTON Test Suite
Run with: python -m pytest tests/ -v
Or: python tests/test_memory.py
"""

import os
import sys
import tempfile
import shutil
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from memory.memory import MemoryStore, Memory


class TestMemoryStore:
    def setup_method(self):
        self.temp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.temp_dir, "test_memory.db")
        self.store = MemoryStore(db_path=self.db_path)

    def teardown_method(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_save_memory(self):
        memory = self.store.save_memory("I like coffee", "preferences")

        assert memory.id == 1
        assert memory.content == "I like coffee"
        assert memory.category == "preferences"
        assert memory.created_at is not None
        assert memory.updated_at is None

    def test_save_memory_empty_content_raises(self):
        try:
            self.store.save_memory("", "general")
            assert False, "Should have raised ValueError"
        except ValueError as e:
            assert "empty" in str(e).lower()

    def test_save_memory_whitespace_content_raises(self):
        try:
            self.store.save_memory("   ", "general")
            assert False, "Should have raised ValueError"
        except ValueError as e:
            assert "empty" in str(e).lower()

    def test_save_memory_default_category(self):
        memory = self.store.save_memory("Test memory")
        assert memory.category == "general"

    def test_search_memories_by_content(self):
        self.store.save_memory("I am building MEUTON", "projects")
        self.store.save_memory("I like Python", "preferences")

        results = self.store.search_memories("MEUTON")
        assert len(results) == 1
        assert results[0].content == "I am building MEUTON"

        results = self.store.search_memories("python")
        assert len(results) == 1
        assert results[0].content == "I like Python"

    def test_search_memories_by_category(self):
        self.store.save_memory("Project A", "projects")
        self.store.save_memory("Project B", "projects")
        self.store.save_memory("Like coffee", "preferences")

        results = self.store.search_memories("projects")
        assert len(results) == 2

    def test_search_memories_empty_query_returns_empty(self):
        results = self.store.search_memories("")
        assert results == []

        results = self.store.search_memories("   ")
        assert results == []

    def test_search_memories_limit(self):
        for i in range(15):
            self.store.save_memory(f"Memory {i}", "general")

        results = self.store.search_memories("Memory", limit=5)
        assert len(results) == 5

    def test_search_memories_order_by_created_desc(self):
        self.store.save_memory("First", "general")
        self.store.save_memory("Second", "general")
        self.store.save_memory("Third", "general")

        results = self.store.search_memories("general")
        assert results[0].content == "Third"
        assert results[1].content == "Second"
        assert results[2].content == "First"

    def test_get_all_memories(self):
        self.store.save_memory("Memory 1", "general")
        self.store.save_memory("Memory 2", "projects")

        results = self.store.get_all_memories()
        assert len(results) == 2

    def test_get_all_memories_limit(self):
        for i in range(10):
            self.store.save_memory(f"Memory {i}", "general")

        results = self.store.get_all_memories(limit=3)
        assert len(results) == 3

    def test_delete_memory(self):
        memory = self.store.save_memory("To delete", "general")

        result = self.store.delete_memory(memory.id)
        assert result is True

        deleted = self.store.get_memory_by_id(memory.id)
        assert deleted is None

    def test_delete_nonexistent_memory(self):
        result = self.store.delete_memory(999)
        assert result is False

    def test_delete_memories_by_query(self):
        self.store.save_memory("I like apples", "preferences")
        self.store.save_memory("I like bananas", "preferences")
        self.store.save_memory("I hate oranges", "preferences")

        count = self.store.delete_memories_by_query("like")
        assert count == 2

        remaining = self.store.get_all_memories()
        assert len(remaining) == 1
        assert remaining[0].content == "I hate oranges"

    def test_delete_memories_by_query_empty(self):
        count = self.store.delete_memories_by_query("")
        assert count == 0

    def test_get_memory_by_id(self):
        memory = self.store.save_memory("Find me", "general")

        found = self.store.get_memory_by_id(memory.id)
        assert found is not None
        assert found.content == "Find me"

        not_found = self.store.get_memory_by_id(999)
        assert not_found is None

    def test_persistence_across_reopen(self):
        memory = self.store.save_memory("Persistent memory", "general")
        memory_id = memory.id

        new_store = MemoryStore(db_path=self.db_path)
        found = new_store.get_memory_by_id(memory_id)

        assert found is not None
        assert found.content == "Persistent memory"
        assert found.category == "general"

    def test_get_stats(self):
        assert self.store.get_stats()["total_memories"] == 0

        self.store.save_memory("Memory 1", "general")
        self.store.save_memory("Memory 2", "projects")
        self.store.save_memory("Memory 3", "projects")

        stats = self.store.get_stats()
        assert stats["total_memories"] == 3
        assert stats["categories"]["general"] == 1
        assert stats["categories"]["projects"] == 2

    def test_category_index_exists(self):
        import sqlite3
        with sqlite3.connect(self.db_path) as conn:
            indexes = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='index' AND name='idx_memories_category'"
            ).fetchall()
        assert len(indexes) == 1

    def test_content_index_exists(self):
        import sqlite3
        with sqlite3.connect(self.db_path) as conn:
            indexes = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='index' AND name='idx_memories_content'"
            ).fetchall()
        assert len(indexes) == 1


def run_tests():
    import subprocess
    result = subprocess.run(
        [sys.executable, "-m", "pytest", __file__, "-v"],
        capture_output=True,
        text=True
    )
    print(result.stdout)
    if result.stderr:
        print(result.stderr)
    return result.returncode == 0


if __name__ == "__main__":
    print("Running MEUTON Memory Tests...")
    print("=" * 50)

    test_instance = TestMemoryStore()
    test_methods = [m for m in dir(test_instance) if m.startswith("test_")]

    passed = 0
    failed = 0

    for method_name in test_methods:
        test_instance.setup_method()
        try:
            method = getattr(test_instance, method_name)
            method()
            print(f"[PASS] {method_name}")
            passed += 1
        except Exception as e:
            print(f"[FAIL] {method_name}: {e}")
            failed += 1
        finally:
            test_instance.teardown_method()

    print("=" * 50)
    print(f"Results: {passed} passed, {failed} failed")

    if failed > 0:
        sys.exit(1)