from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config" / "settings.json"


def ensure_directories() -> None:
    for folder in [
        ROOT / "data",
        ROOT / "data" / "imports",
        ROOT / "data" / "exports",
        ROOT / "data" / "logs",
        ROOT / "config",
        ROOT / "templates",
    ]:
        folder.mkdir(parents=True, exist_ok=True)


def load_settings() -> dict:
    if not CONFIG_PATH.exists():
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_PATH.write_text(json.dumps({
            "daily_limit": 30,
            "min_delay_seconds": 30,
            "max_delay_seconds": 90,
            "batch_size": 10,
            "max_retries": 3,
            "skip_previously_contacted": True,
            "attach_resume": False,
            "test_mode": False,
        }, indent=2), encoding="utf-8")

    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def save_settings(settings: dict) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(settings, f, indent=2)
