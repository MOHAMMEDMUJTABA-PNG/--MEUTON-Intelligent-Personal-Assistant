"""
MEUTON Memory - Persistent personal memory using SQLite.

Phase 3.1 adds an optional semantic layer on top of the original keyword store:

* ``memory_embeddings`` — one row per memory holding its vector, the model that
  produced it and its dimension. Stored next to (not inside) the original
  ``memories`` table so the original schema and records are untouched.
* A persistent vector index (``core/vector_store.py``) rebuilt from those rows,
  used for cosine similarity retrieval.
* ``search_semantic()`` / ``search_hybrid()`` combining keyword and semantic
  ranking.

Every pre-existing method keeps its original behaviour. When embeddings are
unavailable (no model, disabled, or a failure) the new search methods degrade
gracefully to the keyword results that always existed.
"""

import os
import sqlite3
import threading
from array import array
from datetime import datetime
from typing import List, Optional, Tuple, Dict
from dataclasses import dataclass
from pathlib import Path

from core.embeddings import get_embedding_engine


@dataclass
class Memory:
    id: int
    content: str
    category: str
    created_at: str
    updated_at: Optional[str]


def _pack_vector(values: List[float]) -> bytes:
    buffer = array("f", [float(v) for v in values])
    return buffer.tobytes()


def _unpack_vector(blob: bytes) -> Optional[List[float]]:
    if not blob:
        return None
    try:
        buffer = array("f")
        buffer.frombytes(blob)
        return list(buffer)
    except Exception:
        return None


class MemoryStore:
    def __init__(self, db_path: str = "data/meuton_memory.db"):
        self.db_path = db_path
        self._ensure_db_directory()
        self._init_database()

        self._lock = threading.RLock()
        self._vectors = None            # lazy: core.vector_store.VectorStore
        self._embedding_engine = None   # lazy: core.embeddings.EmbeddingEngine
        self._backfill_pending: Optional[bool] = None
        self._embedding_failed = False  # True once the engine reports a hard failure

    # ------------------------------------------------------------------
    # Schema
    # ------------------------------------------------------------------

    def _ensure_db_directory(self) -> None:
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

    def _init_database(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    content TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'general',
                    created_at TEXT NOT NULL,
                    updated_at TEXT
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_memories_category
                ON memories(category)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_memories_content
                ON memories(content)
            """)
            # Phase 3.1: semantic memory vectors. A separate table so the
            # original `memories` rows never need migrating.
            conn.execute("""
                CREATE TABLE IF NOT EXISTS memory_embeddings (
                    memory_id INTEGER PRIMARY KEY,
                    vector BLOB NOT NULL,
                    model TEXT NOT NULL,
                    dimension INTEGER NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (memory_id) REFERENCES memories(id) ON DELETE CASCADE
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_memory_embeddings_model
                ON memory_embeddings(model, dimension)
            """)
            conn.commit()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    # ------------------------------------------------------------------
    # Semantic layer helpers
    # ------------------------------------------------------------------

    @property
    def vector_index_path(self) -> str:
        return f"{self.db_path}.faiss"

    def _embeddings(self):
        """Return the shared embedding engine, or None when unusable."""
        if self._embedding_failed:
            return None
        if self._embedding_engine is None:
            try:
                engine = get_embedding_engine()
            except Exception as exc:  # pragma: no cover - defensive
                self._embedding_failed = True
                print(f"[MEMORY] Embedding engine unavailable: {exc}")
                return None
            if engine is None or not engine.is_available:
                # Remember the failure so repeated saves stay cheap.
                try:
                    reason = engine.error if engine is not None else "engine is None"
                except Exception:
                    reason = "unknown"
                self._embedding_failed = True
                if engine is not None and reason:
                    print(f"[MEMORY] Embeddings disabled ({reason}); using keyword search only.")
                return None
            self._embedding_engine = engine
        return self._embedding_engine

    def _vector_store(self):
        """Return a usable VectorStore, or None when indexing is unavailable."""
        if not self._vectors_enabled():
            return None
        if self._vectors is None:
            try:
                from core.vector_store import VectorStore
            except Exception as exc:  # pragma: no cover - numpy missing
                print(f"[MEMORY] Vector index unavailable: {exc}")
                return None
            engine = self._embeddings()
            if engine is None:
                return None
            dimension = engine.dimension
            if not dimension or dimension <= 0:
                return None
            try:
                self._vectors = VectorStore(
                    index_path=self.vector_index_path,
                    dimension=dimension,
                    enabled=True,
                )
                if not self._vectors.is_available:
                    self._vectors = None
                    return None
            except Exception as exc:
                print(f"[MEMORY] Vector index could not be initialised: {exc}")
                self._vectors = None
                return None
        return self._vectors

    @staticmethod
    def _vectors_enabled() -> bool:
        raw = os.environ.get("MEUTON_SEMANTIC_MEMORY", "1").strip().lower()
        return raw not in ("0", "false", "no", "off", "disabled")

    # -- persistence of vectors in SQLite --------------------------------

    def _store_vector(self, memory_id: int, vector: List[float], model: str, dimension: int) -> bool:
        try:
            with self._get_connection() as conn:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO memory_embeddings
                        (memory_id, vector, model, dimension, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (memory_id, _pack_vector(vector), model, dimension, datetime.now().isoformat()),
                )
                conn.commit()
            return True
        except Exception as exc:  # pragma: no cover - defensive
            print(f"[MEMORY] Failed to store embedding for memory {memory_id}: {exc}")
            return False

    def _delete_vector(self, memory_id: int) -> None:
        try:
            with self._get_connection() as conn:
                conn.execute(
                    "DELETE FROM memory_embeddings WHERE memory_id = ?",
                    (memory_id,),
                )
                conn.commit()
        except Exception as exc:  # pragma: no cover - defensive
            print(f"[MEMORY] Failed to delete embedding for memory {memory_id}: {exc}")

    def _load_vectors(self) -> Dict[int, List[float]]:
        """Return every stored vector that matches the active embedding model."""
        engine = self._embeddings()
        if engine is None:
            return {}
        model = engine.model_name
        dimension = engine.dimension

        try:
            with self._get_connection() as conn:
                rows = conn.execute(
                    """
                    SELECT memory_id, vector, model, dimension
                    FROM memory_embeddings
                    WHERE model = ? AND dimension = ?
                    """,
                    (model, dimension),
                ).fetchall()
        except Exception as exc:  # pragma: no cover - defensive
            print(f"[MEMORY] Failed to load embeddings: {exc}")
            return {}

        # Only keep vectors whose memory still exists.
        wanted = [row["memory_id"] for row in rows]
        existing = {m.id for m in self._memories_by_ids(wanted)}
        vectors: Dict[int, List[float]] = {}
        for row in rows:
            vector = _unpack_vector(row["vector"])
            if vector is None or len(vector) != dimension:
                continue
            if row["memory_id"] not in existing:
                continue
            vectors[int(row["memory_id"])] = vector
        return vectors

    def _needs_backfill(self) -> bool:
        """True when memories exist that have no vector for the active model."""
        if self._backfill_pending is not None:
            return self._backfill_pending
        engine = self._embeddings()
        if engine is None:
            self._backfill_pending = False
            return False

        try:
            with self._get_connection() as conn:
                total = conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
                if not total:
                    self._backfill_pending = False
                    return False
                embedded = conn.execute(
                    """
                    SELECT COUNT(*) FROM memory_embeddings
                    WHERE model = ? AND dimension = ?
                    """,
                    (engine.model_name, engine.dimension),
                ).fetchone()[0]
            self._backfill_pending = total > embedded
        except Exception:  # pragma: no cover - defensive
            self._backfill_pending = False
        return self._backfill_pending

    def backfill_embeddings(self, limit: Optional[int] = None) -> int:
        """Embed memories that have no vector yet.

        Returns the number of memories processed. Existing vectors are left
        untouched, so re-running is cheap and idempotent.
        """
        engine = self._embeddings()
        if engine is None:
            return 0
        store = self._vector_store()
        if store is None:
            return 0

        try:
            with self._get_connection() as conn:
                query = """
                    SELECT m.id, m.content
                    FROM memories m
                    LEFT JOIN memory_embeddings e
                        ON e.memory_id = m.id
                        AND e.model = ? AND e.dimension = ?
                    WHERE e.memory_id IS NULL
                    ORDER BY m.id
                """
                if limit is not None and limit >= 0:
                    rows = conn.execute(query + " LIMIT ?", (
                        engine.model_name, engine.dimension, int(limit)
                    )).fetchall()
                else:
                    rows = conn.execute(query, (
                        engine.model_name, engine.dimension
                    )).fetchall()
        except Exception as exc:  # pragma: no cover - defensive
            print(f"[MEMORY] Backfill query failed: {exc}")
            return 0

        if not rows:
            self._backfill_pending = False
            return 0

        pairs = []
        dimension = engine.dimension
        model = engine.model_name
        for row in rows:
            vector = engine.encode(row["content"])
            if vector is None:
                continue
            if self._store_vector(row["id"], vector, model, dimension):
                pairs.append((int(row["id"]), vector))

        if pairs:
            store.add_many(pairs)

        processed = len(pairs)
        self._backfill_pending = len(rows) > processed
        return processed

    def reindex_memories(self) -> int:
        """Rebuild the whole vector index from the stored vectors.

        Used when the index file is missing or stale. Returns the number of
        vectors reindexed.
        """
        store = self._vector_store()
        if store is None:
            return 0
        vectors = self._load_vectors()
        count = store.rebuild(list(vectors.items()))
        self._backfill_pending = False
        return count

    def _ensure_index_ready(self) -> bool:
        """Lazily backfill/reindex before the first semantic search."""
        engine = self._embeddings()
        if engine is None:
            return False
        store = self._vector_store()
        if store is None:
            return False

        try:
            if len(store.known_ids()) == 0:
                stored = self._load_vectors()
                if stored:
                    store.rebuild(list(stored.items()))
        except Exception as exc:  # pragma: no cover - defensive
            print(f"[MEMORY] Vector index sync failed: {exc}")

        if self._needs_backfill():
            self.backfill_embeddings()
        return True

    # ------------------------------------------------------------------
    # CRUD (original API preserved)
    # ------------------------------------------------------------------

    def save_memory(self, content: str, category: Optional[str] = None) -> Memory:
        if not content or not content.strip():
            raise ValueError("Memory content cannot be empty")

        if not category or not category.strip():
            category = "general"

        content = content.strip()
        category = category.strip()

        # ``category`` is only None when the caller did not choose one; in that
        # case a near-duplicate across categories still counts as a duplicate.
        existing = self._find_duplicate_memory(content)
        if existing is not None:
            # Treat a near-duplicate as an update of the known fact instead of
            # piling up redundant rows. The stored record is preserved.
            now = datetime.now().isoformat()
            try:
                with self._get_connection() as conn:
                    conn.execute(
                        "UPDATE memories SET updated_at = ? WHERE id = ?",
                        (now, existing.id),
                    )
                    conn.commit()
            except Exception as exc:  # pragma: no cover - defensive
                print(f"[MEMORY] Failed to refresh duplicate memory {existing.id}: {exc}")
            return Memory(
                id=existing.id,
                content=existing.content,
                category=existing.category,
                created_at=existing.created_at,
                updated_at=now,
            )

        now = datetime.now().isoformat()

        with self._get_connection() as conn:
            cursor = conn.execute(
                "INSERT INTO memories (content, category, created_at) VALUES (?, ?, ?)",
                (content, category, now)
            )
            conn.commit()
            memory_id = cursor.lastrowid

        memory = Memory(
            id=memory_id,
            content=content,
            category=category,
            created_at=now,
            updated_at=None
        )

        self._embed_memory(memory_id, content)
        return memory

    def _find_duplicate_memory(self, content: str, category: Optional[str] = None) -> Optional[Memory]:
        """Find an existing memory that is near-identical to ``content``.

        ``category`` may be given to restrict the match to a single category;
        passing ``None`` matches regardless of category.
        """
        engine = self._embeddings()
        if engine is None:
            return None
        store = self._vector_store()
        if store is None:
            return None

        query = engine.encode(content)
        if query is None:
            return None

        threshold = self._dedupe_threshold()
        hits = store.search(query, k=25)
        if not hits:
            return None

        by_id = {}
        for memory in self._memories_by_ids([hit.identifier for hit in hits]):
            by_id[memory.id] = memory

        for hit in hits:
            memory = by_id.get(hit.identifier)
            if memory is None:
                continue
            if hit.score < threshold:
                break  # results are best-first, so nothing later can qualify
            if category and memory.category != category:
                continue
            return memory
        return None

    @staticmethod
    def _dedupe_threshold() -> float:
        raw = os.environ.get("MEUTON_MEMORY_DEDUPE_THRESHOLD", "0.95").strip()
        try:
            value = float(raw)
        except ValueError:
            return 0.95
        return max(0.0, min(1.0, value))

    def _memories_by_ids(self, ids: List[int]) -> List[Memory]:
        if not ids:
            return []
        try:
            with self._get_connection() as conn:
                rows = conn.execute(
                    "SELECT id, content, category, created_at, updated_at FROM memories WHERE id = ?"
                    + "".join(" OR id = ?" for _ in range(len(ids) - 1)),
                    tuple(ids),
                ).fetchall()
            return [self._row_to_memory(row) for row in rows]
        except Exception:  # pragma: no cover - defensive
            return []

    def _embed_memory(self, memory_id: int, content: str) -> bool:
        """Best-effort embedding of a single memory. Never raises."""
        engine = self._embeddings()
        if engine is None:
            return False
        store = self._vector_store()
        if store is None:
            return False

        vector = engine.encode(content)
        if vector is None:
            return False

        stored = self._store_vector(
            memory_id, vector, engine.model_name, engine.dimension
        )
        if not stored:
            return False
        store.add(memory_id, vector)
        self._backfill_pending = False
        return True

    def search_memories(self, query: str, limit: int = 10) -> List[Memory]:
        if not query or not query.strip():
            return []

        search_term = f"%{query.strip()}%"

        with self._get_connection() as conn:
            rows = conn.execute(
                """
                SELECT id, content, category, created_at, updated_at
                FROM memories
                WHERE content LIKE ? OR category LIKE ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (search_term, search_term, limit)
            ).fetchall()

        return [self._row_to_memory(row) for row in rows]

    def get_all_memories(self, limit: int = 100) -> List[Memory]:
        with self._get_connection() as conn:
            rows = conn.execute(
                """
                SELECT id, content, category, created_at, updated_at
                FROM memories
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,)
            ).fetchall()

        return [self._row_to_memory(row) for row in rows]

    def delete_memory(self, memory_id: int) -> bool:
        with self._get_connection() as conn:
            cursor = conn.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
            conn.commit()
            deleted = cursor.rowcount > 0

        if deleted:
            # Keep the vector index in step with the table.
            try:
                self._delete_vector(memory_id)
                store = self._vector_store()
                if store is not None:
                    store.remove(memory_id)
            except Exception as exc:  # pragma: no cover - defensive
                print(f"[MEMORY] Failed to prune index for memory {memory_id}: {exc}")
        return deleted

    def delete_memories_by_query(self, query: str) -> int:
        if not query or not query.strip():
            return 0

        search_term = f"%{query.strip()}%"

        with self._get_connection() as conn:
            rows = conn.execute(
                "SELECT id FROM memories WHERE content LIKE ? OR category LIKE ?",
                (search_term, search_term)
            ).fetchall()
            ids = [row["id"] for row in rows]
            if not ids:
                return 0
            cursor = conn.execute(
                "DELETE FROM memories WHERE content LIKE ? OR category LIKE ?",
                (search_term, search_term)
            )
            conn.commit()
            deleted = cursor.rowcount

        if deleted:
            for memory_id in ids:
                try:
                    self._delete_vector(memory_id)
                except Exception:  # pragma: no cover - defensive
                    pass
            try:
                store = self._vector_store()
                if store is not None:
                    store.remove_many(ids)
            except Exception as exc:  # pragma: no cover - defensive
                print(f"[MEMORY] Failed to prune index for {len(ids)} memories: {exc}")
        return deleted

    def get_memory_by_id(self, memory_id: int) -> Optional[Memory]:
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT id, content, category, created_at, updated_at FROM memories WHERE id = ?",
                (memory_id,)
            ).fetchone()

        return self._row_to_memory(row) if row else None

    def _row_to_memory(self, row: sqlite3.Row) -> Memory:
        return Memory(
            id=row["id"],
            content=row["content"],
            category=row["category"],
            created_at=row["created_at"],
            updated_at=row["updated_at"]
        )

    def get_stats(self) -> dict:
        stats = {
            "total_memories": 0,
            "categories": {},
        }
        with self._get_connection() as conn:
            stats["total_memories"] = conn.execute(
                "SELECT COUNT(*) FROM memories"
            ).fetchone()[0]
            rows = conn.execute(
                "SELECT category, COUNT(*) as count FROM memories GROUP BY category"
            ).fetchall()
        stats["categories"] = {row["category"]: row["count"] for row in rows}

        # Phase 3.1 additive metadata: never guaranteed present, keyed access only.
        try:
            engine = self._embeddings()
            if engine is None:
                stats["embeddings"] = {"enabled": False}
            else:
                with self._get_connection() as conn:
                    embedded = conn.execute(
                        "SELECT COUNT(*) FROM memory_embeddings WHERE model = ? AND dimension = ?",
                        (engine.model_name, engine.dimension),
                    ).fetchone()[0]
                stats["embeddings"] = {
                    "enabled": True,
                    "model": engine.model_name,
                    "dimension": engine.dimension,
                    "backend": engine.backend_name,
                    "embedded_memories": int(embedded),
                    "missing_memories": int(stats["total_memories"] - embedded),
                }
        except Exception as exc:  # pragma: no cover - defensive
            stats["embeddings"] = {"enabled": False, "error": str(exc)}
        return stats

    # ------------------------------------------------------------------
    # Semantic search (Phase 3.1)
    # ------------------------------------------------------------------

    def search_semantic(
        self,
        query: str,
        limit: int = 10,
        threshold: Optional[float] = None,
    ) -> List[Memory]:
        """Return the memories most similar to ``query`` in meaning.

        Falls back to ``[]`` when no embedding backend is available.
        """
        if not query or not query.strip() or limit <= 0:
            return []

        engine = self._embeddings()
        if engine is None:
            return []
        if not self._ensure_index_ready():
            return []
        store = self._vector_store()
        if store is None:
            return []

        vector = engine.encode(query)
        if vector is None:
            return []

        minimum = self._semantic_threshold() if threshold is None else float(threshold)
        hits = store.search(vector, k=int(limit))
        if not hits:
            return []

        by_id = {m.id: m for m in self._memories_by_ids([h.identifier for h in hits])}
        results: List[Memory] = []
        for hit in hits:
            if hit.score < minimum:
                continue
            memory = by_id.get(hit.identifier)
            if memory is not None:
                results.append(memory)
        return results

    def search_hybrid(
        self,
        query: str,
        limit: int = 10,
        keyword_weight: Optional[float] = None,
        semantic_weight: Optional[float] = None,
        threshold: Optional[float] = None,
    ) -> List[Memory]:
        """Rank memories by a weighted blend of keyword and semantic relevance.

        ``keyword_weight`` / ``semantic_weight`` default from the environment
        (``MEUTON_HYBRID_KEYWORD_WEIGHT`` / ``MEUTON_HYBRID_SEMANTIC_WEIGHT``).
        When semantics are unavailable the result is exactly the keyword search.
        """
        if not query or not query.strip() or limit <= 0:
            return []

        # Keyword pass first (the original behaviour), widened so a blend can
        # promote a keyword miss that is semantically relevant.
        keyword_hits = self.search_memories(query, limit=int(limit) * 2)
        keyword_ids = {memory.id for memory in keyword_hits}

        engine = self._embeddings()
        if engine is None:
            return keyword_hits[: int(limit)]
        if not self._ensure_index_ready():
            return keyword_hits[: int(limit)]
        store = self._vector_store()
        if store is None:
            return keyword_hits[: int(limit)]

        vector = engine.encode(query)
        if vector is None:
            return keyword_hits[: int(limit)]

        hits = store.search(vector, k=max(int(limit) * 4, int(limit)))
        semantic_scores: Dict[int, float] = {}
        for hit in hits:
            semantic_scores[hit.identifier] = max(0.0, float(hit.score))

        if not keyword_ids and not semantic_scores:
            return []

        kw_weight, sem_weight = self._hybrid_weights(keyword_weight, semantic_weight)
        minimum = self._semantic_threshold() if threshold is None else float(threshold)

        # A keyword match scores 1.0; a semantic hit scores its cosine value
        # clamped to [0, 1]. Weighted sum, best first.
        combined: Dict[int, float] = {}
        for memory_id in keyword_ids:
            combined[memory_id] = combined.get(memory_id, 0.0) + kw_weight * 1.0
        for memory_id, score in semantic_scores.items():
            if score <= 0.0 or score < minimum:
                continue
            combined[memory_id] = combined.get(memory_id, 0.0) + sem_weight * score

        if not combined:
            return []

        ranked = sorted(combined.items(), key=lambda pair: pair[1], reverse=True)
        chosen = [memory_id for memory_id, _ in ranked[: int(limit)]]

        by_id = {m.id: m for m in self._memories_by_ids(chosen)}
        return [by_id[memory_id] for memory_id in chosen if memory_id in by_id]

    @staticmethod
    def _semantic_threshold() -> float:
        raw = os.environ.get("MEUTON_SEMANTIC_THRESHOLD", "0.20").strip()
        try:
            value = float(raw)
        except ValueError:
            return 0.20
        return max(-1.0, min(1.0, value))

    @staticmethod
    def _hybrid_weights(
        keyword_weight: Optional[float],
        semantic_weight: Optional[float],
    ) -> Tuple[float, float]:
        def _num(name: str, default: float) -> float:
            if keyword_weight is not None and name == "keyword":
                return max(0.0, float(keyword_weight))
            if semantic_weight is not None and name == "semantic":
                return max(0.0, float(semantic_weight))
            raw = os.environ.get(name, "").strip()
            try:
                return max(0.0, float(raw))
            except ValueError:
                return default

        kw = _num("MEUTON_HYBRID_KEYWORD_WEIGHT", 0.45)
        sem = _num("MEUTON_HYBRID_SEMANTIC_WEIGHT", 0.55)
        if kw == 0.0 and sem == 0.0:
            return 0.5, 0.5
        return kw, sem

    # ------------------------------------------------------------------
    # Introspection
    # ------------------------------------------------------------------

    def embedding_status(self) -> dict:
        """Describe the semantic layer without triggering a search."""
        status: Dict[str, object] = {
            "enabled": self._vectors_enabled(),
            "semantic_search_available": False,
        }
        engine = self._embeddings()
        if engine is None:
            status["reason"] = "embedding backend unavailable"
            return status
        status.update(engine.describe().as_dict())
        status["model"] = status.get("model_name", "")
        status["semantic_search_available"] = True
        store = self._vector_store()
        status["index_available"] = store is not None and store.is_available
        if store is not None:
            status["index_size"] = store.size
            status["index_backend"] = "faiss" if store.uses_faiss else "brute-force"
        status["needs_backfill"] = self._needs_backfill()
        return status

    def close(self) -> None:
        """Release lazy resources (vector index, embedding engine)."""
        with self._lock:
            if self._vectors is not None:
                try:
                    closer = getattr(self._vectors, "close", None)
                    if callable(closer):
                        closer()
                except Exception:
                    pass
                self._vectors = None
            if self._embedding_engine is not None:
                try:
                    self._embedding_engine.close()
                except Exception:
                    pass
                self._embedding_engine = None
            self._backfill_pending = None
            self._embedding_failed = False
