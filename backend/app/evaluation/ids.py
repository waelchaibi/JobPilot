"""Stable identifiers so unchanged fixtures stay comparable across runs."""

from __future__ import annotations

import uuid

NAMESPACE = uuid.UUID("8f3c1a20-7b64-4d11-9e2a-0c5f18d4a901")


def eval_uuid(kind: str, key: str) -> uuid.UUID:
    return uuid.uuid5(NAMESPACE, f"jobpilot-eval:{kind}:{key}")
