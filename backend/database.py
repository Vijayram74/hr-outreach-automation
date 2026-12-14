from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _connect(db_path: str | None = None) -> sqlite3.Connection:
    target = db_path or str(Path(__file__).resolve().parent.parent / "data" / "email_campaign.db")
    Path(target).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(target)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: str | None = None) -> None:
    conn = _connect(db_path)
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS campaigns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                campaign_name TEXT,
                created_at TEXT,
                started_at TEXT,
                completed_at TEXT,
                total_records INTEGER,
                valid_records INTEGER,
                sent_count INTEGER,
                failed_count INTEGER,
                skipped_count INTEGER,
                daily_limit INTEGER,
                status TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS contacts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                campaign_id INTEGER,
                company_name TEXT,
                hr_name TEXT,
                hr_email TEXT,
                job_role TEXT,
                location TEXT,
                source TEXT,
                notes TEXT,
                validation_status TEXT,
                duplicate_status TEXT,
                previous_contact_status TEXT,
                imported_at TEXT,
                UNIQUE(campaign_id, hr_email, company_name)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS candidate_profile (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                candidate_name TEXT,
                degree TEXT,
                branch TEXT,
                graduation_year TEXT,
                target_roles TEXT,
                skills TEXT,
                phone TEXT,
                email TEXT,
                linkedin_url TEXT,
                resume_url TEXT,
                preferred_locations TEXT,
                updated_at TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS email_jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                campaign_id INTEGER,
                contact_id INTEGER,
                subject TEXT,
                body TEXT,
                status TEXT,
                attempt_count INTEGER,
                last_attempt_at TEXT,
                sent_at TEXT,
                error_message TEXT,
                message_id TEXT,
                created_at TEXT,
                test_mode INTEGER DEFAULT 0
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS send_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                campaign_id INTEGER,
                datetime TEXT,
                hr_name TEXT,
                company_name TEXT,
                email TEXT,
                status TEXT,
                attempt INTEGER,
                error_message TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS app_settings (
                setting_key TEXT PRIMARY KEY,
                setting_value TEXT,
                updated_at TEXT
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def upsert_candidate_profile(profile: dict[str, Any], db_path: str | None = None) -> int:
    conn = _connect(db_path)
    try:
        now = datetime.now(timezone.utc).isoformat()
        row = conn.execute("SELECT id FROM candidate_profile ORDER BY id DESC LIMIT 1").fetchone()
        if row:
            conn.execute(
                """
                UPDATE candidate_profile SET candidate_name=?, degree=?, branch=?, graduation_year=?, target_roles=?, skills=?, phone=?, email=?, linkedin_url=?, resume_url=?, preferred_locations=?, updated_at=?
                WHERE id=?
                """,
                (
                    profile.get("candidate_name"),
                    profile.get("degree"),
                    profile.get("branch"),
                    profile.get("graduation_year"),
                    profile.get("target_roles"),
                    profile.get("skills"),
                    profile.get("phone"),
                    profile.get("email"),
                    profile.get("linkedin_url"),
                    profile.get("resume_url"),
                    profile.get("preferred_locations"),
                    now,
                    row["id"],
                ),
            )
            conn.commit()
            return row["id"]
        cursor = conn.execute(
            """
            INSERT INTO candidate_profile (candidate_name, degree, branch, graduation_year, target_roles, skills, phone, email, linkedin_url, resume_url, preferred_locations, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                profile.get("candidate_name"),
                profile.get("degree"),
                profile.get("branch"),
                profile.get("graduation_year"),
                profile.get("target_roles"),
                profile.get("skills"),
                profile.get("phone"),
                profile.get("email"),
                profile.get("linkedin_url"),
                profile.get("resume_url"),
                profile.get("preferred_locations"),
                now,
            ),
        )
        conn.commit()
        return cursor.lastrowid
    finally:
        conn.close()


def create_campaign(name: str, daily_limit: int, db_path: str | None = None) -> int:
    conn = _connect(db_path)
    try:
        now = datetime.now(timezone.utc).isoformat()
        cursor = conn.execute(
            """
            INSERT INTO campaigns (campaign_name, created_at, total_records, valid_records, sent_count, failed_count, skipped_count, daily_limit, status)
            VALUES (?, ?, 0, 0, 0, 0, 0, ?, 'DRAFT')
            """,
            (name, now, daily_limit),
        )
        conn.commit()
        return cursor.lastrowid
    finally:
        conn.close()


def insert_contacts(campaign_id: int, contacts: list[dict[str, Any]], db_path: str | None = None) -> None:
    conn = _connect(db_path)
    try:
        now = datetime.now(timezone.utc).isoformat()
        for contact in contacts:
            conn.execute(
                """
                INSERT OR IGNORE INTO contacts (campaign_id, company_name, hr_name, hr_email, job_role, location, source, notes, validation_status, duplicate_status, previous_contact_status, imported_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    campaign_id,
                    contact.get("company_name"),
                    contact.get("hr_name"),
                    contact.get("hr_email"),
                    contact.get("job_role"),
                    contact.get("location"),
                    contact.get("source"),
                    contact.get("notes"),
                    contact.get("validation_status", "READY"),
                    contact.get("duplicate_status", "NONE"),
                    contact.get("previous_contact_status", "NONE"),
                    now,
                ),
            )
        conn.commit()
    finally:
        conn.close()


def add_send_log(campaign_id: int, hr_name: str, company_name: str, email: str, status: str, error_message: str, db_path: str | None = None) -> None:
    conn = _connect(db_path)
    try:
        conn.execute(
            """
            INSERT INTO send_log (campaign_id, datetime, hr_name, company_name, email, status, attempt, error_message)
            VALUES (?, ?, ?, ?, ?, ?, 1, ?)
            """,
            (campaign_id, datetime.now(timezone.utc).isoformat(), hr_name, company_name, email, status, error_message),
        )
        conn.commit()
    finally:
        conn.close()


def get_campaign_summary(campaign_id: int, db_path: str | None = None) -> dict[str, int]:
    conn = _connect(db_path)
    try:
        total_records = conn.execute("SELECT COUNT(*) FROM contacts WHERE campaign_id = ?", (campaign_id,)).fetchone()[0]
        valid_records = conn.execute("SELECT COUNT(*) FROM contacts WHERE campaign_id = ? AND validation_status = 'READY'", (campaign_id,)).fetchone()[0]
        sent_count = conn.execute("SELECT COUNT(*) FROM send_log WHERE campaign_id = ? AND status = 'SENT'", (campaign_id,)).fetchone()[0]
        failed_count = conn.execute("SELECT COUNT(*) FROM send_log WHERE campaign_id = ? AND status = 'FAILED'", (campaign_id,)).fetchone()[0]
        skipped_count = conn.execute("SELECT COUNT(*) FROM contacts WHERE campaign_id = ? AND validation_status IN ('MISSING_COMPANY', 'MISSING_EMAIL', 'INVALID_EMAIL', 'SKIPPED')", (campaign_id,)).fetchone()[0]

        return {
            "total_records": int(total_records or 0),
            "valid_records": int(valid_records or 0),
            "sent_count": int(sent_count or 0),
            "failed_count": int(failed_count or 0),
            "skipped_count": int(skipped_count or 0),
        }
    finally:
        conn.close()
