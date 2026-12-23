from __future__ import annotations

import time
from collections import defaultdict, deque
from threading import Lock

WINDOW_SECONDS = 15 * 60
MAX_FAILURES = 5

_failures: dict[str, deque[float]] = defaultdict(deque)
_lock = Lock()


def reset_rate_limit() -> None:
    with _lock:
        _failures.clear()


def too_many_failures(client_key: str, *, now: float | None = None) -> bool:
    current = now if now is not None else time.time()
    with _lock:
        stamps = _failures[client_key]
        while stamps and current - stamps[0] > WINDOW_SECONDS:
            stamps.popleft()
        return len(stamps) >= MAX_FAILURES


def record_failure(client_key: str, *, now: float | None = None) -> None:
    current = now if now is not None else time.time()
    with _lock:
        _failures[client_key].append(current)


def clear_failures(client_key: str) -> None:
    with _lock:
        _failures.pop(client_key, None)
