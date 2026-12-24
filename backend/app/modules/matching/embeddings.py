"""Local multilingual embeddings for skill and requirement comparison.

The selected model is sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2
served through FastEmbed ONNX. It runs on CPU with the existing backend process
and does not call a paid API. Vectors are compared in process. They are not
stored in pgvector, because matching currently compares short skill phrases
rather than persisted document embeddings.
"""

from __future__ import annotations

import logging
import threading
from typing import Any

logger = logging.getLogger(__name__)

EMBEDDING_MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
EMBEDDING_MODEL_VERSION = "fastembed-0.7.4"
EMBEDDING_DIMENSION = 384

_LOCK = threading.Lock()
_MODEL: Any = None
_LOAD_ERROR: str | None = None
_VECTOR_CACHE: dict[str, tuple[float, ...]] = {}


def embedding_model_id() -> str:
    return f"{EMBEDDING_MODEL_NAME}/{EMBEDDING_MODEL_VERSION}"


def embeddings_available() -> bool:
    return _load_model() is not None


def embed_text(text: str) -> tuple[float, ...] | None:
    cleaned = " ".join((text or "").split())
    if not cleaned:
        return None
    cached = _VECTOR_CACHE.get(cleaned)
    if cached is not None:
        return cached
    model = _load_model()
    if model is None:
        return None
    try:
        vector = next(iter(model.embed([cleaned])))
    except Exception:
        logger.exception("Embedding failed for a matching phrase")
        return None
    packed = tuple(float(value) for value in vector)
    _VECTOR_CACHE[cleaned] = packed
    return packed


def cosine_similarity(left: str, right: str) -> float | None:
    left_vector = embed_text(left)
    right_vector = embed_text(right)
    if left_vector is None or right_vector is None:
        return None
    dot = sum(a * b for a, b in zip(left_vector, right_vector, strict=True))
    left_norm = sum(a * a for a in left_vector) ** 0.5
    right_norm = sum(b * b for b in right_vector) ** 0.5
    if left_norm == 0 or right_norm == 0:
        return None
    return max(-1.0, min(1.0, dot / (left_norm * right_norm)))


def _load_model() -> Any:
    global _MODEL, _LOAD_ERROR
    if _MODEL is not None:
        return _MODEL
    if _LOAD_ERROR is not None:
        return None
    with _LOCK:
        if _MODEL is not None:
            return _MODEL
        if _LOAD_ERROR is not None:
            return None
        try:
            from fastembed import TextEmbedding

            _MODEL = TextEmbedding(model_name=EMBEDDING_MODEL_NAME)
            logger.info("Loaded local embedding model %s", embedding_model_id())
            return _MODEL
        except Exception as exc:
            _LOAD_ERROR = str(exc)
            logger.exception("Local embedding model could not be loaded")
            return None
