"""Periodic health and readiness checks with rotating logs."""

from __future__ import annotations

import json
import logging
import os
import ssl
import time
import urllib.error
import urllib.request
from logging.handlers import RotatingFileHandler


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


def check(url: str, *, insecure: bool) -> tuple[bool, str]:
    context = ssl._create_unverified_context() if insecure else None
    try:
        with urllib.request.urlopen(url, context=context, timeout=20) as response:
            body = response.read().decode("utf-8")
            payload = json.loads(body) if body else {}
            ok = response.status == 200
            return ok, json.dumps({"status_code": response.status, "body": payload})
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ValueError) as exc:
        return False, str(exc)


def main() -> None:
    log_dir = _env("MONITOR_LOG_DIR", "/var/log/jobpilot")
    os.makedirs(log_dir, exist_ok=True)
    handler = RotatingFileHandler(
        os.path.join(log_dir, "monitor.log"),
        maxBytes=int(_env("MONITOR_LOG_MAX_BYTES", "1048576")),
        backupCount=int(_env("MONITOR_LOG_BACKUP_COUNT", "5")),
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger = logging.getLogger("jobpilot.monitor")
    logger.setLevel(logging.INFO)
    logger.addHandler(handler)
    logger.addHandler(logging.StreamHandler())

    health_url = _env("MONITOR_URL", "https://proxy/api/v1/health")
    ready_url = _env("MONITOR_READY_URL", "http://api:8000/api/v1/ready")
    interval = int(_env("MONITOR_INTERVAL_SECONDS", "60"))

    while True:
        health_ok, health_detail = check(health_url, insecure=True)
        ready_ok, ready_detail = check(ready_url, insecure=False)
        if health_ok and ready_ok:
            logger.info("health=ok ready=ok")
        else:
            logger.error(
                "health=%s ready=%s health_detail=%s ready_detail=%s",
                health_ok,
                ready_ok,
                health_detail,
                ready_detail,
            )
        time.sleep(interval)


if __name__ == "__main__":
    main()
