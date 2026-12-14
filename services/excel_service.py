from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pandas as pd


def read_excel_file(file_path: str | Path) -> pd.DataFrame:
    df = pd.read_excel(file_path)
    return df


def normalize_column_name(value: Any) -> str:
    if value is None or str(value).strip() == "":
        return ""
    cleaned = str(value).strip()
    cleaned = re.sub(r"[^a-zA-Z0-9]+", " ", cleaned)
    cleaned = cleaned.lower().strip()
    return cleaned.replace(" ", "_")


def normalize_company_name(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    return " ".join(part.strip() for part in re.split(r"\s+", text))


def normalize_hr_name(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    text = text.replace("- HR", "").replace("- hr", "")
    parts = [p.strip() for p in re.split(r"[|/\\]+", text) if p.strip()]
    if not parts:
        return ""
    cleaned = parts[0]
    cleaned = re.sub(r"^(Mr\.|Ms\.|Mrs\.|Dr\.)\s*", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned.title() if cleaned and cleaned.lower() not in {"hr", "hiring", "recruiter"} else cleaned


def safe_value(value: Any) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    if isinstance(value, str):
        return value.strip()
    return str(value)


def build_alias_map() -> dict[str, list[str]]:
    return {
        "company_name": [
            "company_name", "company name", "company",
            "organization", "organisation", "firm",
        ],
        "hr_name": [
            "hr_name", "hr name", "person name", "person_name",
            "hr", "recruiter", "recruiter name", "hiring manager",
            "contact name", "name",
        ],
        "hr_email": [
            "hr_email", "hr email", "email", "email address",
            "recruiter email", "email id", "mail",
        ],
        "job_role": ["job_role", "job role", "role", "position", "designation"],
        "location": ["location", "city", "place", "office location"],
        "source": ["source", "contact source", "found via"],
    }

