from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).resolve().parent.parent


def get_settings() -> dict:
    return {
        "smtp_host": os.getenv("SMTP_HOST", "smtp.gmail.com"),
        "smtp_port": int(os.getenv("SMTP_PORT", "587")),
        "smtp_username": os.getenv("SMTP_USERNAME", ""),
        "smtp_password": os.getenv("SMTP_PASSWORD", ""),
        "smtp_use_tls": os.getenv("SMTP_USE_TLS", "true").lower() == "true",
        "daily_limit": int(os.getenv("DAILY_LIMIT", "30")),
        "min_delay_seconds": int(os.getenv("MIN_DELAY_SECONDS", "30")),
        "max_delay_seconds": int(os.getenv("MAX_DELAY_SECONDS", "90")),
        "batch_size": int(os.getenv("BATCH_SIZE", "10")),
        "max_retries": int(os.getenv("MAX_RETRIES", "3")),
        "skip_previously_contacted": os.getenv("SKIP_PREVIOUSLY_CONTACTED", "true").lower() == "true",
        "attach_resume": os.getenv("ATTACH_RESUME", "false").lower() == "true",
        "test_mode": os.getenv("TEST_MODE", "false").lower() == "true",
        "data_dir": str(ROOT / "data"),
        "db_path": str(ROOT / "data" / "email_campaign.db"),
        "logs_dir": str(ROOT / "data" / "logs"),
    }
