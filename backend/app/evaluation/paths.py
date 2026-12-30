from __future__ import annotations

from pathlib import Path

from app.config import get_settings

REPO_ROOT = Path(__file__).resolve().parents[3]


def evaluation_root() -> Path:
    configured = Path(get_settings().evaluation_data_dir).expanduser()
    root = configured if configured.is_absolute() else REPO_ROOT / configured
    root.mkdir(parents=True, exist_ok=True)
    (root / "cvs").mkdir(parents=True, exist_ok=True)
    (root / "ground_truth").mkdir(parents=True, exist_ok=True)
    (root / "runs").mkdir(parents=True, exist_ok=True)
    return root
