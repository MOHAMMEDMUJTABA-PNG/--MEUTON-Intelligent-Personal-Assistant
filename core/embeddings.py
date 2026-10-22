"""
MEUTON Local Embedding Engine — Phase 3.1 Semantic Memory.

Provides a small, fully local text-embedding backend used by the semantic
memory search. Everything runs offline: model weights are downloaded once from
Hugging Face into the local cache and are never fetched again at runtime.

Backends (tried in order)
-------------------------
1. **onnx**      — `onnxruntime` + `transformers` tokenizers. Default. Small
                   (~90 MB model), CPU-only, and does **not** require torch.
2. **sentence**  — `sentence-transformers` (`SentenceTransformer`). Used when
                   torch is available and the user opts in.
3. **hashing**   — Deterministic feature-hashing embedder (stdlib + numpy). No
                   model download at all. Quality is limited, but it keeps
                   semantic ordering functional when nothing else is available.

Configuration
-------------
``MEUTON_EMBEDDING_MODEL``       HF repo id or local path of the embedding model
                                 (default: ``sentence-transformers/all-MiniLM-L6-v2``).
``MEUTON_EMBEDDING_ENABLED``     ``1`` (default) or ``0`` to disable embeddings.
``MEUTON_EMBEDDING_BACKEND``     ``auto`` (default), ``onnx``, ``sentence`` or
                                 ``hashing``.

Every public method is failure-tolerant: a broken backend degrades to the next
one, and if all backends fail the engine reports ``is_available == False``.
No method raises because of a model problem.
"""

from __future__ import annotations

import hashlib
import math
import os
import re
import struct
import threading
from typing import Dict, List, Optional, Sequence, Tuple

# Keep transformers quiet about missing torch — ONNX is the default backend.
os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")
os.environ.setdefault("TRANSFORMERS_NO_ADVISORY_WARNINGS", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")


# --------------------------------------------------------------------------
# Configuration helpers
# --------------------------------------------------------------------------

def _env(name: str, default: str) -> str:
    value = os.environ.get(name)
    return value.strip() if value and value.strip() else default


def _env_bool(name: str, default: bool) -> bool:
    raw = _env(name, "1" if default else "0").lower()
    if raw in ("0", "false", "no", "off", "disabled"):
        return False
    return True


def _env_int(name: str, default: int) -> int:
    try:
        return int(_env(name, str(default)))
    except (TypeError, ValueError):
        return default


DEFAULT_EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
FALLBACK_EMBEDDING_DIMENSION = 384
DEFAULT_MAX_LENGTH = 256


# --------------------------------------------------------------------------
# Public result type
# --------------------------------------------------------------------------

class EmbeddingInfo:
    """Lightweight description of the active embedding backend."""

    def __init__(
        self,
        model_name: str,
        backend: str,
        dimension: int,
        normalized: bool,
        available: bool,
        note: str = "",
    ):
        self.model_name = model_name
        self.backend = backend
        self.dimension = dimension
        self.normalized = normalized
        self.available = available
        self.note = note

    def as_dict(self) -> Dict[str, object]:
        return {
            "model_name": self.model_name,
            "backend": self.backend,
            "dimension": self.dimension,
            "normalized": self.normalized,
            "available": self.available,
            "note": self.note,
        }

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return (
            f"EmbeddingInfo(model={self.model_name!r}, backend={self.backend!r}, "
            f"dim={self.dimension}, normalized={self.normalized}, "
            f"available={self.available})"
        )


# --------------------------------------------------------------------------
# Backends
# --------------------------------------------------------------------------

class _OnnxBackend:
    """Embedding backend based on ONNX Runtime + a transformers tokenizer."""

    name = "onnx"

    def __init__(self, model_name: str, max_length: int = DEFAULT_MAX_LENGTH):
        self.model_name = model_name
        self.max_length = max_length
        self._session = None
        self._tokenizer = None
        self._dimension: Optional[int] = None
        self._init_error = ""

    # -- lifecycle ----------------------------------------------------------

    def _load(self) -> bool:
        if self._session is not None:
            return True
        if self._init_error:
            return False

        try:
            import onnxruntime as ort  # noqa: WPS433 (lazy import by design)
            from huggingface_hub import hf_hub_download
            from transformers import AutoTokenizer
        except Exception as exc:  # pragma: no cover - depends on environment
            self._init_error = f"dependencies unavailable: {exc}"
            return False

        try:
            candidates: List[str] = []
            if os.path.isfile(self.model_name):
                candidates.append(self.model_name)
            elif os.path.isdir(self.model_name):
                for name in (
                    os.path.join("onnx", "model.onnx"),
                    "model.onnx",
                    os.path.join("onnx", "model_O2.onnx"),
                    os.path.join("onnx", "model_O3.onnx"),
                ):
                    candidate = os.path.join(self.model_name, name)
                    if os.path.exists(candidate):
                        candidates.append(candidate)
                        break
            else:
                # Remote HF repo (downloads once, then cached locally).
                for name in (
                    "onnx/model.onnx",
                    "model.onnx",
                    "onnx/model_O2.onnx",
                    "onnx/model_O3.onnx",
                ):
                    try:
                        candidates.append(hf_hub_download(self.model_name, name))
                        break
                    except Exception:
                        continue

            if not candidates:
                self._init_error = f"no ONNX weights found for {self.model_name!r}"
                return False

            so = ort.SessionOptions()
            so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
            so.intra_op_num_threads = max(1, (os.cpu_count() or 2) // 2)
            self._session = ort.InferenceSession(
                candidates[0],
                sess_options=so,
                providers=["CPUExecutionProvider"],
            )
            self._tokenizer = AutoTokenizer.from_pretrained(self.model_name)

            # The pooler output (best case) or the last hidden state.
            outputs = self._session.get_outputs()
            for output in outputs:
                shape = output.shape
                if isinstance(shape, (list, tuple)) and len(shape) >= 3:
                    last = shape[-1]
                    if isinstance(last, int):
                        self._dimension = int(last)
                        break
            if self._dimension is None:
                self._dimension = FALLBACK_EMBEDDING_DIMENSION
            return True
        except Exception as exc:
            self._init_error = f"{type(exc).__name__}: {exc}"
            self._session = None
            self._tokenizer = None
            return False

    @property
    def is_available(self) -> bool:
        return self._load()

    @property
    def error(self) -> str:
        return self._init_error

    @property
    def dimension(self) -> int:
        return self._dimension if self._dimension else FALLBACK_EMBEDDING_DIMENSION

    def encode(self, texts: Sequence[str]):
        if not texts:
            return []
        if not self._load():
            return None
        try:
            import numpy as np
        except Exception:  # pragma: no cover - numpy is a project dependency
            return None

        try:
            encoded = self._tokenizer(
                list(texts),
                padding=True,
                truncation=True,
                max_length=self.max_length,
                return_tensors="np",
            )
            feeds = {
                name: encoded[name].astype("int64")
                for name in encoded
                if name in ("input_ids", "attention_mask", "token_type_ids")
            }
            outputs = self._session.run(None, feeds)
        except Exception:
            return None

        vectors = outputs[0] if outputs else None
        if vectors is None:
            return None

        # Mean pooling with the attention mask — the pooling the reference
        # sentence-transformers models expect.
        mask = encoded.get("attention_mask")
        if mask is None:
            return None
        mask = mask.astype("float32")[..., None]
        summed = np.asarray(vectors, dtype="float32") * mask
        counts = np.clip(mask.sum(axis=1), 1e-9, None)
        pooled = summed.sum(axis=1) / counts

        norms = np.linalg.norm(pooled, axis=1, keepdims=True)
        return pooled / np.clip(norms, 1e-9, None)


class _SentenceBackend:
    """Embedding backend based on the ``sentence-transformers`` package."""

    name = "sentence"

    def __init__(self, model_name: str, max_length: int = DEFAULT_MAX_LENGTH):
        self.model_name = model_name
        self.max_length = max_length
        self._model = None
        self._dimension: Optional[int] = None
        self._init_error = ""

    def _load(self) -> bool:
        if self._model is not None:
            return True
        if self._init_error:
            return False
        try:
            from sentence_transformers import SentenceTransformer  # noqa: WPS433
        except Exception as exc:
            self._init_error = f"sentence-transformers unavailable: {exc}"
            return False
        try:
            self._model = SentenceTransformer(self.model_name, device="cpu")
            self._dimension = int(self._model.get_sentence_embedding_dimension())
            return True
        except Exception as exc:
            self._init_error = f"{type(exc).__name__}: {exc}"
            self._model = None
            return False

    @property
    def is_available(self) -> bool:
        return self._load()

    @property
    def error(self) -> str:
        return self._init_error

    @property
    def dimension(self) -> int:
        return self._dimension if self._dimension else FALLBACK_EMBEDDING_DIMENSION

    def encode(self, texts: Sequence[str]):
        if not texts:
            return []
        if not self._load():
            return None
        try:
            vectors = self._model.encode(
                list(texts),
                batch_size=32,
                convert_to_numpy=True,
                normalize_embeddings=True,
                show_progress_bar=False,
            )
            return vectors
        except Exception:
            return None


class _HashingBackend:
    """Deterministic dependency-free fallback embedder.

    Builds a hashed bag-of-words / character-trigram vector, L2-normalised so
    cosine similarity is meaningful. It is far weaker than a neural model, but
    it keeps semantic ranking working when no model can be loaded.
    """

    name = "hashing"

    def __init__(self, dimension: int = FALLBACK_EMBEDDING_DIMENSION):
        self._dimension = dimension
        self._error = ""

    @property
    def is_available(self) -> bool:
        return True

    @property
    def error(self) -> str:
        return self._error

    @property
    def dimension(self) -> int:
        return self._dimension

    @staticmethod
    def _features(text: str) -> List[str]:
        features: List[str] = []
        for token in re.findall(r"\w+", text.lower()):
            if not token:
                continue
            features.append(f"w:{token}")
            if len(token) > 3:
                features.append(f"s:{token[:4]}")
        for idx, char in enumerate(text.lower()):
            if char.isalnum():
                features.append(f"c:{char}")
                if idx + 2 < len(text) and text[idx + 1].isalnum():
                    features.append(f"t:{char}{text[idx + 1].lower()}")
        return features

    def encode(self, texts: Sequence[str]):
        if not texts:
            return []
        try:
            import numpy as np
        except Exception:  # pragma: no cover
            return None

        matrix = np.zeros((len(texts), self._dimension), dtype="float32")
        for row, text in enumerate(texts):
            for feature in self._features(text):
                digest = hashlib.blake2b(
                    feature.encode("utf-8"), digest_size=8
                ).digest()
                index = struct.unpack("<Q", digest)[0] % self._dimension
                sign = 1.0 if digest[0] & 1 else -1.0
                matrix[row, index] += sign
            norm = float(np.linalg.norm(matrix[row]))
            if norm > 0.0:
                matrix[row] /= norm
        return matrix


# --------------------------------------------------------------------------
# Public engine
# --------------------------------------------------------------------------

class EmbeddingEngine:
    """Thread-safe facade over the embedding backends.

    ``encode()`` always returns either a list of ``float`` lists with the
    engine's dimension, or ``None`` when nothing could be produced.
    """

    def __init__(
        self,
        model_name: Optional[str] = None,
        backend: Optional[str] = None,
        enabled: Optional[bool] = None,
    ):
        self.model_name = model_name or _env("MEUTON_EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL)
        self.backend_pref = (backend or _env("MEUTON_EMBEDDING_BACKEND", "auto")).lower()
        self.enabled = _env_bool("MEUTON_EMBEDDING_ENABLED", True) if enabled is None else bool(enabled)
        self.max_length = _env_int("MEUTON_EMBEDDING_MAX_LENGTH", DEFAULT_MAX_LENGTH)

        self._lock = threading.RLock()
        self._backends: Dict[str, object] = {}
        self._backend: Optional[object] = None
        self._dimension: Optional[int] = None
        self._error = ""
        self._resolved = False

    # -- resolution ---------------------------------------------------------

    def _backend_order(self) -> List[str]:
        if self.backend_pref in ("onnx", "sentence", "hashing"):
            preferred = [self.backend_pref]
        else:
            preferred = ["onnx", "sentence", "hashing"]

        # Always keep at least one resilient option after the preferred ones.
        remaining = [name for name in ("onnx", "sentence", "hashing") if name not in preferred]
        return preferred + remaining

    def _make_backend(self, name: str):
        if name == "onnx":
            return _OnnxBackend(self.model_name, self.max_length)
        if name == "sentence":
            return _SentenceBackend(self.model_name, self.max_length)
        return _HashingBackend()

    def _resolve(self) -> Optional[object]:
        if self._resolved:
            return self._backend
        self._resolved = True

        if not self.enabled:
            self._error = "disabled via MEUTON_EMBEDDING_ENABLED"
            return None

        problems: List[str] = []
        for name in self._backend_order():
            backend = self._backends.get(name)
            if backend is None:
                backend = self._make_backend(name)
                self._backends[name] = backend
            if not backend.is_available:
                if backend.error:
                    problems.append(f"{name}: {backend.error}")
                continue
            self._backend = backend
            self._dimension = getattr(backend, "dimension", None)
            self._error = ""
            return backend

        self._backend = None
        self._dimension = None
        self._error = "; ".join(problems) if problems else "no embedding backend available"
        return None

    # -- properties ---------------------------------------------------------

    @property
    def is_available(self) -> bool:
        with self._lock:
            return self._resolve() is not None

    @property
    def status(self) -> str:
        with self._lock:
            if not self.enabled:
                return "disabled"
            return "ready" if self._resolve() is not None else "unavailable"

    @property
    def dimension(self) -> int:
        with self._lock:
            if self._resolve() is None:
                return 0
            return self._dimension or FALLBACK_EMBEDDING_DIMENSION

    @property
    def backend_name(self) -> str:
        with self._lock:
            backend = self._resolve()
            return getattr(backend, "name", "none") if backend else "none"

    @property
    def error(self) -> str:
        with self._lock:
            self._resolve()
            return self._error

    def describe(self) -> EmbeddingInfo:
        with self._lock:
            backend = self._resolve()
            if backend is None:
                return EmbeddingInfo(
                    model_name=self.model_name,
                    backend="none",
                    dimension=0,
                    normalized=False,
                    available=False,
                    note=self._error or "embeddings disabled",
                )
            note = ""
            if getattr(backend, "name", "") == "hashing":
                note = "hashed fallback — reduced semantic quality"
            elif getattr(backend, "name", "") != self.backend_pref and self.backend_pref != "auto":
                note = f"requested {self.backend_pref}, fell back to {getattr(backend, 'name')}"
            return EmbeddingInfo(
                model_name=self.model_name,
                backend=getattr(backend, "name", "none"),
                dimension=self._dimension or FALLBACK_EMBEDDING_DIMENSION,
                normalized=True,
                available=True,
                note=note,
            )

    # -- encoding -----------------------------------------------------------

    def encode(self, text: str) -> Optional[List[float]]:
        """Encode a single text. Returns ``None`` on failure or empty input."""
        if text is None:
            return None
        text = text.strip()
        if not text:
            return None
        vectors = self.encode_batch([text])
        if not vectors or vectors[0] is None:
            return None
        return vectors[0]

    def encode_batch(
        self, texts: Sequence[str]
    ) -> Optional[List[Optional[List[float]]]]:
        """Encode several texts.

        Returns a list aligned with ``texts`` where each entry is either a
        vector or ``None`` (blank / unencodable). Returns ``None`` only when no
        backend is available at all.
        """
        clean = [t if isinstance(t, str) else "" for t in texts]
        if not clean:
            return []

        with self._lock:
            backend = self._resolve()
            if backend is None:
                return None
            dimension = self._dimension or FALLBACK_EMBEDDING_DIMENSION
            indexable = [i for i, text in enumerate(clean) if text.strip()]

            result: List[Optional[List[float]]] = [None] * len(clean)
            if not indexable:
                return result

            try:
                encoded = backend.encode([clean[i] for i in indexable])
            except Exception as exc:  # pragma: no cover - defensive
                self._error = f"encode failed: {exc}"
                return None

            if encoded is None:
                return None

            length = len(encoded)
            if length != len(indexable):
                return None

            for position, source in enumerate(indexable):
                row = encoded[position]
                try:
                    if row is None or len(row) != dimension:
                        continue
                    result[source] = [float(value) for value in row]
                except Exception:
                    continue
            return result

    def similarity(self, left: Sequence[float], right: Sequence[float]) -> float:
        """Cosine similarity of two vectors (inputs are expected normalised)."""
        if not left or not right or len(left) != len(right):
            return 0.0
        total = 0.0
        norm_left = 0.0
        norm_right = 0.0
        for a, b in zip(left, right):
            total += a * b
            norm_left += a * a
            norm_right += b * b
        if norm_left <= 0.0 or norm_right <= 0.0:
            return 0.0
        cosine = total / (math.sqrt(norm_left) * math.sqrt(norm_right))
        # Guard against tiny floating point overshoot outside [-1, 1].
        return max(-1.0, min(1.0, cosine))

    def close(self) -> None:
        """Release any loaded backend resources."""
        with self._lock:
            for name, backend in self._backends.items():
                closer = getattr(backend, "close", None)
                if callable(closer):
                    try:
                        closer()
                    except Exception:
                        pass
                self._backends[name] = None
            self._backends.clear()
            self._backend = None
            self._resolved = False
            self._dimension = None


# --------------------------------------------------------------------------
# Module-level singleton
# --------------------------------------------------------------------------

_engine: Optional[EmbeddingEngine] = None
_engine_lock = threading.Lock()


def get_embedding_engine() -> EmbeddingEngine:
    """Return the process-wide embedding engine (created lazily)."""
    global _engine
    with _engine_lock:
        if _engine is None:
            _engine = EmbeddingEngine()
        return _engine


def reset_embedding_engine() -> Optional[EmbeddingInfo]:
    """Reset the singleton and return a description of the fresh engine."""
    global _engine
    with _engine_lock:
        if _engine is not None:
            _engine.close()
        _engine = EmbeddingEngine()
        return _engine.describe()
