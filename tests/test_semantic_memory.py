"""
MEUTON Semantic Memory Tests — Phase 3.1 & Phase 3 Master Completion.

Covers:
1. embedding_status reports actual configured state.
2. Semantic search returns relevant results using the local embedding engine.
3. Hybrid search combines keyword and semantic scores correctly.
4. Disabling semantic memory preserves keyword-search fallback.
5. Empty or invalid queries are handled safely.
6. Backfilling and reindexing maintain consistent records and indexes.
7. Memory and embedding persistence survive closing and reopening the database.
8. Duplicate detection does not overwrite unrelated memories.
9. Vector indexes remain consistent with SQLite records upon deletions.
"""

import os
import sqlite3
import pytest
from pathlib import Path

from core.embeddings import EmbeddingEngine, get_embedding_engine
from core.vector_store import VectorStore
from memory.memory import Memory, MemoryStore


@pytest.fixture
def temp_db(tmp_path):
    """Provide a clean, isolated SQLite DB path and vector index path for testing."""
    db_file = str(tmp_path / "test_memory.db")
    store = MemoryStore(db_path=db_file)
    yield store, db_file
    store.close()


def test_embedding_engine_status():
    """Verify EmbeddingEngine exposes .status and reports actual configured state."""
    engine = EmbeddingEngine()
    assert engine.status in ("ready", "disabled", "unavailable")

    # When enabled and onnx/hashing is available
    if engine.is_available:
        assert engine.status == "ready"

    # When explicitly disabled
    disabled_engine = EmbeddingEngine(enabled=False)
    assert disabled_engine.status == "disabled"
    assert disabled_engine.is_available is False


def test_memory_store_embedding_status(temp_db, monkeypatch):
    """Verify MemoryStore.embedding_status() accurately reports the semantic state."""
    store, _ = temp_db
    status = store.embedding_status()

    assert isinstance(status, dict)
    assert "enabled" in status
    assert "semantic_search_available" in status

    if status.get("enabled"):
        assert "model" in status
        assert "backend" in status
        assert "dimension" in status
        assert status["dimension"] > 0
        assert status.get("index_size", 0) == 0

    # Test with semantic memory disabled via env
    monkeypatch.setenv("MEUTON_SEMANTIC_MEMORY", "0")
    store_disabled = MemoryStore(db_path=store.db_path)
    try:
        disabled_status = store_disabled.embedding_status()
        assert disabled_status["enabled"] is False
    finally:
        store_disabled.close()


def test_semantic_search_returns_relevant_results(temp_db):
    """Verify semantic search retrieves meaning-related items even without keyword matches."""
    store, _ = temp_db
    engine = store._embeddings()
    if engine is None or not engine.is_available:
        pytest.skip("No embedding engine backend available in environment")

    store.save_memory("I enjoy cooking Italian pasta and pizza", category="food")
    store.save_memory("Python is an awesome programming language for AI", category="tech")
    store.save_memory("The weather is pleasant and sunny today", category="general")

    # Query with semantic synonyms not literally present in the content
    tech_results = store.search_semantic("software development and machine learning", limit=5)
    assert len(tech_results) > 0
    assert any("Python" in r.content for r in tech_results)

    food_results = store.search_semantic("culinary dishes and recipes", limit=5)
    assert len(food_results) > 0
    assert any("pasta" in r.content for r in food_results)


def test_hybrid_search_combines_keyword_and_semantic_scores(temp_db):
    """Verify hybrid search ranks matches by blending keyword and semantic scores."""
    store, _ = temp_db
    engine = store._embeddings()
    if engine is None or not engine.is_available:
        pytest.skip("No embedding engine backend available in environment")

    # Memory A: Exact keyword match
    m_exact = store.save_memory("Django framework tutorial for web developers", category="code")
    # Memory B: Semantically relevant to web development
    m_semantic = store.save_memory("Frontend HTML and React user interface design", category="code")
    # Memory C: Unrelated
    store.save_memory("Car maintenance and oil changes", category="auto")

    results = store.search_hybrid("Django web development", limit=3)
    assert len(results) >= 1
    # Django should be ranked first because it has both keyword match and semantic relevance
    assert results[0].id == m_exact.id

    # Verify custom weights
    weighted = store.search_hybrid("Django web development", limit=3, keyword_weight=0.8, semantic_weight=0.2)
    assert len(weighted) >= 1
    assert weighted[0].id == m_exact.id


def test_disabling_semantic_memory_preserves_keyword_fallback(temp_db, monkeypatch):
    """Verify that disabling MEUTON_SEMANTIC_MEMORY falls back cleanly to keyword search."""
    store, _ = temp_db
    store.save_memory("The quick brown fox jumps over the lazy dog", category="test")

    # Disable semantic memory
    monkeypatch.setenv("MEUTON_SEMANTIC_MEMORY", "0")
    store_no_sem = MemoryStore(db_path=store.db_path)
    try:
        # Semantic search returns empty list when disabled
        assert store_no_sem.search_semantic("fox") == []

        # Hybrid search falls back to keyword results
        hybrid_results = store_no_sem.search_hybrid("fox", limit=5)
        assert len(hybrid_results) == 1
        assert "fox" in hybrid_results[0].content
    finally:
        store_no_sem.close()


def test_empty_or_invalid_queries_handled_safely(temp_db):
    """Verify empty, whitespace, and invalid queries are handled without raising exceptions."""
    store, _ = temp_db
    store.save_memory("Sample memory for testing safe queries", category="general")

    assert store.search_semantic("") == []
    assert store.search_semantic("   ") == []
    assert store.search_semantic("test", limit=0) == []
    assert store.search_semantic("test", limit=-1) == []

    assert store.search_hybrid("") == []
    assert store.search_hybrid("   ") == []
    assert store.search_hybrid("test", limit=0) == []
    assert store.search_hybrid("test", limit=-5) == []


def test_backfilling_and_reindexing(temp_db):
    """Verify backfill_embeddings and reindex_memories synchronize SQLite rows and vector store."""
    store, db_path = temp_db
    engine = store._embeddings()
    if engine is None or not engine.is_available:
        pytest.skip("No embedding engine backend available in environment")

    # Manually insert memories directly into SQLite without embedding rows
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "INSERT INTO memories (content, category, created_at) VALUES (?, ?, ?)",
            ("Legacy memory 1 inserted without embeddings", "legacy", "2026-01-01T00:00:00")
        )
        conn.execute(
            "INSERT INTO memories (content, category, created_at) VALUES (?, ?, ?)",
            ("Legacy memory 2 inserted without embeddings", "legacy", "2026-01-01T00:00:00")
        )
        conn.commit()

    # Backfill pending check
    store._backfill_pending = None
    assert store._needs_backfill() is True

    # Run backfill
    processed = store.backfill_embeddings()
    assert processed == 2
    assert store._needs_backfill() is False

    # Check memory_embeddings table has 2 rows
    with sqlite3.connect(db_path) as conn:
        count = conn.execute("SELECT COUNT(*) FROM memory_embeddings").fetchone()[0]
    assert count == 2

    # Reindex
    reindexed = store.reindex_memories()
    assert reindexed == 2
    assert store.embedding_status().get("index_size") == 2


def test_memory_and_embedding_persistence_across_reopen(temp_db):
    """Verify that memories and embeddings persist across closing and reopening the database."""
    store, db_path = temp_db
    engine = store._embeddings()
    if engine is None or not engine.is_available:
        pytest.skip("No embedding engine backend available in environment")

    m1 = store.save_memory("Remember to attend Mujtaba's presentation at 10 AM", category="agenda")
    m2 = store.save_memory("Buy organic milk and eggs on the way home", category="errands")

    # Close store
    store.close()

    # Reopen in new instance
    store2 = MemoryStore(db_path=db_path)
    try:
        loaded1 = store2.get_memory_by_id(m1.id)
        assert loaded1 is not None
        assert loaded1.content == m1.content

        results = store2.search_hybrid("presentation Mujtaba", limit=5)
        assert len(results) >= 1
        assert results[0].id == m1.id
    finally:
        store2.close()


def test_duplicate_detection_preserves_unrelated_memories(temp_db):
    """Verify near-identical memories update updated_at while unrelated memories are saved."""
    store, _ = temp_db
    engine = store._embeddings()
    if engine is None or not engine.is_available:
        pytest.skip("No embedding engine backend available in environment")

    original = store.save_memory("I like eating spicy Hyderabadi chicken biryani", category="food")

    # Near identical duplicate
    dup = store.save_memory("I like eating spicy Hyderabadi chicken biryani", category="food")
    assert dup.id == original.id
    assert dup.updated_at is not None

    # Distinct, unrelated memory
    unrelated = store.save_memory("Quantum computing utilizes qubits and superposition", category="science")
    assert unrelated.id != original.id

    all_memories = store.get_all_memories()
    assert len(all_memories) == 2


def test_vector_indexes_consistent_with_sqlite_deletions(temp_db):
    """Verify vector index and memory_embeddings are pruned when memories are deleted."""
    store, db_path = temp_db
    engine = store._embeddings()
    if engine is None or not engine.is_available:
        pytest.skip("No embedding engine backend available in environment")

    m1 = store.save_memory("First memory for deletion test", category="temp")
    m2 = store.save_memory("Second memory for deletion test", category="temp")

    # Delete single memory
    store.delete_memory(m1.id)

    with sqlite3.connect(db_path) as conn:
        emb_rows = conn.execute("SELECT memory_id FROM memory_embeddings").fetchall()
        emb_ids = [r[0] for r in emb_rows]

    assert m1.id not in emb_ids
    assert m2.id in emb_ids

    # Delete by query
    store.delete_memories_by_query("Second memory")

    with sqlite3.connect(db_path) as conn:
        count = conn.execute("SELECT COUNT(*) FROM memory_embeddings").fetchone()[0]
    assert count == 0

    assert store.search_semantic("deletion test") == []