"""
MEUTON Vector Store — Phase 3.1 Semantic Memory.

A small persistent vector index used by semantic memory retrieval.

Indexing
--------
Vectors are L2-normalised before insertion, so FAISS inner-product search
(``IndexFlatIP``) equals cosine similarity. Memory ids are stored alongside the
vectors via ``IndexIDMap`` so entries can be searched and removed individually.

Persistence
-----------
The index is written next to the SQLite database as ``<db>.faiss``. If the file
is missing or unreadable, the store can be rebuilt from the embedding rows that
already live in the database — so no vectors are ever lost by deleting the
index file alone.

Fallback
--------
If FAISS is unavailable the store falls back to a brute-force numpy scan, which
keeps the exact same results (exact nearest-neighbour for both) at the cost of
linear time. This is invisible to callers.
"""

from __future__ import annotations

import os
import struct
import threading
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

try:
    import faiss  # type: ignore

    _FAISS_AVAILABLE = True
except Exception:  # pragma: no cover - depends on environment
    faiss = None
    _FAISS_AVAILABLE = False


HEADER_MAGIC = b"MEV1"


class VectorStoreResult:
    """A single nearest-neighbour hit."""

    __slots__ = ("identifier", "score")

    def __init__(self, identifier: int, score: float):
        self.identifier = int(identifier)
        self.score = float(score)

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"VectorStoreResult(id={self.identifier}, score={self.score:.4f})"


class VectorStore:
    """Persistent vector index keyed by integer ids."""

    def __init__(
        self,
        index_path: str,
        dimension: int,
        enabled: bool = True,
    ):
        self.index_path = index_path
        self.dimension = int(dimension)
        self.enabled = bool(enabled)
        self._lock = threading.RLock()

        self._index = None            # FAISS index (when available)
        self._ids: List[int] = []      # brute-force fallback ids
        self._vectors: Optional[np.ndarray] = None
        self._loaded = False
        self._dirty = False

    # -- properties ---------------------------------------------------------

    @property
    def is_available(self) -> bool:
        return self.enabled and self.dimension > 0

    @property
    def uses_faiss(self) -> bool:
        return _FAISS_AVAILABLE and self._index is not None

    @property
    def size(self) -> int:
        with self._lock:
            self._ensure_loaded()
            if self._index is not None:
                return int(self._index.ntotal)
            return len(self._ids)

    # -- loading ------------------------------------------------------------

    def _ensure_loaded(self) -> None:
        if self._loaded:
            return
        self._loaded = True

        if not self.is_available:
            return

        if _FAISS_AVAILABLE and os.path.exists(self.index_path):
            try:
                self._index = faiss.read_index(self.index_path)
                if int(self._index.d) != self.dimension:
                    # Dimension changed (different model) — rebuild on demand.
                    self._index = None
                return
            except Exception:
                self._index = None

        vectors, ids = self._read_binary()
        if vectors is not None and ids is not None and len(ids):
            self._restore_plain(ids, vectors)

    def _read_binary(self) -> Tuple[Optional[np.ndarray], Optional[List[int]]]:
        """Read the sidecar ``<index>.vec`` file, if present."""
        path = self.index_path + ".vec"
        if not os.path.exists(path):
            return None, None
        try:
            with open(path, "rb") as handle:
                magic = handle.read(4)
                if magic != HEADER_MAGIC:
                    return None, None
                (dimension,) = struct.unpack("<I", handle.read(4))
                (count,) = struct.unpack("<Q", handle.read(8))
                if dimension != self.dimension or count <= 0:
                    return None, None
                raw = handle.read(count * dimension * 4)
                if len(raw) != count * dimension * 4:
                    return None, None
                vectors = np.frombuffer(raw, dtype="<f4").reshape(count, dimension)
                ids_raw = handle.read(count * 4)
                if len(ids_raw) != count * 4:
                    return None, None
                ids = list(np.frombuffer(ids_raw, dtype="<i4").tolist())
            return vectors.astype("float32"), ids
        except Exception:
            return None, None

    def _write_binary(self, ids: Sequence[int], vectors: np.ndarray) -> None:
        """Write the brute-force sidecar file so the store can be restored."""
        path = self.index_path + ".vec"
        try:
            directory = os.path.dirname(self.index_path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            with open(path, "wb") as handle:
                handle.write(HEADER_MAGIC)
                handle.write(struct.pack("<I", int(vectors.shape[1])))
                handle.write(struct.pack("<Q", int(vectors.shape[0])))
                handle.write(vectors.astype("<f4").tobytes())
                handle.write(
                    np.asarray(ids, dtype="<i4").tobytes()
                )
        except Exception:
            pass

    def _restore_plain(self, ids: Sequence[int], vectors: np.ndarray) -> None:
        matrix = np.asarray(vectors, dtype="float32")
        matrix = self._normalize(matrix)
        self._ids = [int(i) for i in ids]
        self._vectors = matrix.copy()
        if _FAISS_AVAILABLE:
            self._index = self._build_faiss(self._ids, matrix)

    def _build_faiss(self, ids: Sequence[int], vectors: np.ndarray):
        if not _FAISS_AVAILABLE or vectors.size == 0:
            return None
        try:
            base = faiss.IndexFlatIP(int(vectors.shape[1]))
            index = faiss.IndexIDMap2(base) if hasattr(faiss, "IndexIDMap2") else faiss.IndexIDMap(base)
            if vectors.shape[0]:
                index.add_with_ids(
                    vectors.astype("float32"),
                    np.asarray(ids, dtype="int64"),
                )
            return index
        except Exception:
            return None

    # -- helpers ------------------------------------------------------------

    @staticmethod
    def _normalize(matrix: np.ndarray) -> np.ndarray:
        if matrix.ndim == 1:
            matrix = matrix.reshape(1, -1)
        matrix = matrix.astype("float32", copy=True)
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        return matrix / np.clip(norms, 1e-9, None)

    def _persist(self) -> None:
        # Always write the plain sidecar: it is the recoverable source of truth
        # that lets the index be rebuilt if the FAISS file is missing or the
        # installed FAISS version cannot read it back.
        if self._ids:
            matrix = self._vectors
            if matrix is None or len(matrix) != len(self._ids):
                matrix = self._reconstruct_matrix()
            if matrix is not None and len(matrix) == len(self._ids):
                self._write_binary(self._ids, matrix)
        else:
            self._remove_file(self.index_path + ".vec")

        if self._index is not None and _FAISS_AVAILABLE:
            try:
                directory = os.path.dirname(self.index_path)
                if directory:
                    os.makedirs(directory, exist_ok=True)
                faiss.write_index(self._index, self.index_path)
            except Exception:
                # The sidecar above is enough to rebuild.
                self._remove_file(self.index_path)

    def _reconstruct_matrix(self) -> Optional[np.ndarray]:
        """Rebuild the plain matrix from the FAISS index, if possible."""
        if self._index is None or not _FAISS_AVAILABLE:
            return None
        ids = self.known_ids()
        if not ids:
            return None
        try:
            rows = [self._index.reconstruct(i) for i in ids]
            return np.vstack(rows).astype("float32")
        except Exception:
            return None

    @staticmethod
    def _remove_file(path: str) -> None:
        try:
            if os.path.exists(path):
                os.remove(path)
        except Exception:
            pass

    # -- mutation -----------------------------------------------------------

    def add(self, identifier: int, vector: Sequence[float]) -> bool:
        """Insert or replace a single ``(id, vector)`` pair."""
        return self.add_many([(int(identifier), vector)])

    def add_many(self, pairs: Iterable[Tuple[int, Sequence[float]]]) -> bool:
        """Insert or replace ``(id, vector)`` pairs."""
        if not self.is_available:
            return False

        prepared: List[Tuple[int, np.ndarray]] = []
        for identifier, vector in pairs:
            if vector is None:
                continue
            values = [float(v) for v in vector]
            if len(values) != self.dimension:
                continue
            prepared.append((int(identifier), np.asarray(values, dtype="float32")))

        if not prepared:
            return False

        with self._lock:
            self._ensure_loaded()
            matrix = self._normalize(np.vstack([row for _, row in prepared]))
            ids = [identifier for identifier, _ in prepared]

            # Replace any existing ids so a re-embed never duplicates.
            self.remove_many(ids, persist=False)

            if self._index is not None and _FAISS_AVAILABLE:
                try:
                    self._index.add_with_ids(
                        matrix.astype("float32"),
                        np.asarray(ids, dtype="int64"),
                    )
                except Exception:
                    self._index = None
                    self._vectors = None
                    self._ids = []

            if self._index is None:
                if self._vectors is None or not len(self._ids):
                    self._ids = list(ids)
                    self._vectors = matrix.copy()
                else:
                    self._ids.extend(ids)
                    self._vectors = np.vstack([self._vectors, matrix])
                if _FAISS_AVAILABLE:
                    self._index = self._build_faiss(self._ids, self._vectors)
            else:
                # Keep the plain representation in sync for the .vec sidecar.
                if self._vectors is None or not len(self._ids):
                    self._ids = list(ids)
                    self._vectors = matrix.copy()
                else:
                    existing = {
                        identifier: position
                        for position, identifier in enumerate(self._ids)
                    }
                    for row, identifier in enumerate(ids):
                        position = existing.get(identifier)
                        if position is None:
                            self._ids.append(identifier)
                            self._vectors = np.vstack([self._vectors, matrix[row:row + 1]])
                            existing[identifier] = len(self._ids) - 1
                        else:
                            self._vectors[position] = matrix[row]

            self._dirty = True
            self._persist()
            return True

    def remove_many(self, identifiers: Sequence[int], persist: bool = True) -> bool:
        """Remove ids if present. Removing unknown ids is a safe no-op."""
        if not identifiers:
            return False

        with self._lock:
            self._ensure_loaded()
            wanted = {int(i) for i in identifiers}
            if not wanted:
                return False

            # Prune the plain representation first; it is the source of truth
            # used to rebuild the index if FAISS cannot service the removal.
            original_count = len(self._ids)
            keep: List[int] = []
            if self._ids:
                keep = [
                    position
                    for position, identifier in enumerate(self._ids)
                    if identifier not in wanted
                ]
                if len(keep) != original_count:
                    self._ids = [self._ids[p] for p in keep]
                    if self._vectors is not None and len(self._vectors):
                        self._vectors = (
                            self._vectors[keep].copy()
                            if keep
                            else np.zeros((0, self.dimension), dtype="float32")
                        )

            changed = len(self._ids) != original_count

            if self._index is not None and _FAISS_AVAILABLE:
                if changed and hasattr(faiss, "IDSelectorBatch"):
                    try:
                        selector = faiss.IDSelectorBatch(
                            np.asarray(sorted(wanted), dtype="int64")
                        )
                        self._index.remove_ids(selector)
                    except Exception:
                        # Rebuild from the pruned plain representation.
                        self._index = None
                elif changed:
                    self._index = None

            if changed:
                if self._index is None and _FAISS_AVAILABLE and self._ids:
                    self._index = self._build_faiss(self._ids, self._vectors)
                if persist:
                    self._persist()
            return changed

    def remove(self, identifier: int) -> bool:
        return self.remove_many([identifier])

    def clear(self) -> None:
        with self._lock:
            self._ensure_loaded()
            self._index = None
            self._ids = []
            self._vectors = None
            for suffix in ("", ".vec"):
                try:
                    if os.path.exists(self.index_path + suffix):
                        os.remove(self.index_path + suffix)
                except Exception:
                    pass

    def rebuild(self, pairs: Iterable[Tuple[int, Sequence[float]]]) -> int:
        """Replace the whole index contents. Returns the number of entries."""
        if not self.is_available:
            return 0

        prepared: List[Tuple[int, np.ndarray]] = []
        for identifier, vector in pairs:
            if vector is None:
                continue
            values = [float(v) for v in vector]
            if len(values) != self.dimension:
                continue
            prepared.append((int(identifier), np.asarray(values, dtype="float32")))

        with self._lock:
            self.clear()
            self._ensure_loaded()
            if not prepared:
                self._persist()
                return 0
            self.add_many(prepared)
            return self.size

    # -- search -------------------------------------------------------------

    def search(
        self,
        vector: Sequence[float],
        k: int = 10,
        allowed: Optional[Iterable[int]] = None,
    ) -> List[VectorStoreResult]:
        """Return the ``k`` most similar ids, best first.

        ``allowed`` optionally restricts the result set to a subset of ids
        (used by the hybrid ranker to intersect with keyword matches).
        """
        if not self.is_available or k <= 0 or vector is None:
            return []
        values = [float(v) for v in vector]
        if len(values) != self.dimension:
            return []

        with self._lock:
            self._ensure_loaded()
            query = self._normalize(np.asarray(values, dtype="float32"))

            allow = None if allowed is None else {int(i) for i in allowed}

            def _collect(scores: Sequence[Sequence[float]], ids: Sequence[Sequence[int]]) -> List[VectorStoreResult]:
                hits: List[VectorStoreResult] = []
                for score, identifier in zip(scores[0].tolist(), ids[0].tolist()):
                    if identifier < 0:
                        continue
                    if allow is not None and identifier not in allow:
                        continue
                    hits.append(VectorStoreResult(identifier, float(score)))
                    if len(hits) >= int(k):
                        break
                return hits

            if self._index is not None and _FAISS_AVAILABLE:
                try:
                    total = int(self._index.ntotal)
                    if total <= 0:
                        return []
                    # Probe generously so an ``allowed`` restriction still
                    # fills ``k`` results without scanning the whole index.
                    probe = min(int(total), max(int(k) * 4, int(k)))
                    scores, ids = self._index.search(query, probe)
                    hits = _collect(scores, ids)
                    if len(hits) < int(k) and probe < int(total):
                        scores, ids = self._index.search(query, int(total))
                        hits = _collect(scores, ids)
                    return hits
                except Exception:
                    return []

            if self._vectors is None or not len(self._ids):
                return []

            matrix = self._vectors
            if allow is not None and len(allow) < len(self._ids):
                positions = [
                    position
                    for position, identifier in enumerate(self._ids)
                    if identifier in allow
                ]
                if not positions:
                    return []
                matrix = matrix[positions]
                id_map = [self._ids[p] for p in positions]
            else:
                id_map = self._ids

            scores = (matrix @ query.reshape(-1)).tolist()
            ranked = sorted(
                zip(id_map, scores), key=lambda pair: pair[1], reverse=True
            )
            return [
                VectorStoreResult(identifier, float(score))
                for identifier, score in ranked[:k]
            ]

    def known_ids(self) -> List[int]:
        with self._lock:
            self._ensure_loaded()
            if self._index is not None and _FAISS_AVAILABLE:
                try:
                    raw = self._index.id_map
                    try:
                        return [int(v) for v in raw.tolist()]
                    except AttributeError:
                        # Some FAISS builds expose an Int64Vector, not ndarray.
                        return [int(v) for v in raw]
                except Exception:
                    pass
            return list(self._ids)
