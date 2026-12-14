from __future__ import annotations

import re
from typing import Any

from email_validator import EmailNotValidError, validate_email


def is_valid_email(email: str, check_deliverability: bool = False) -> bool:
    if not email or not isinstance(email, str):
        return False
    email = email.strip()
    if not email:
        return False
    if re.search(r"@.*@", email) or email.count("@") != 1:
        return False
    try:
        result = validate_email(email, check_deliverability=check_deliverability)
        return bool(result.normalized)
    except EmailNotValidError:
        return False


def is_deliverable_email(email: str) -> bool:
    """Checks both email syntax and domain deliverability (DNS MX / RFC 7505)."""
    return is_valid_email(email, check_deliverability=True)


def email_status(email: str) -> str:
    if not email or not str(email).strip():
        return "MISSING_EMAIL"
    value = str(email).strip()
    if not is_valid_email(value):
        return "INVALID_EMAIL"
    return "READY"


def detect_unknown_variables(template: str, allowed_vars: set[str]) -> list[str]:
    pattern = r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}"
    matches = re.findall(pattern, template)
    unknown = []
    for item in matches:
        if item not in allowed_vars:
            unknown.append(item)
    return sorted(set(unknown))


def validate_template_vars(template: str, allowed_vars: set[str]) -> list[str]:
    errors = []
    unknowns = detect_unknown_variables(template, allowed_vars)
    if unknowns:
        errors.extend([f"Unknown variable: {{ {item} }}" for item in unknowns])
    if "{{" in template and "}}" not in template:
        errors.append("Unmatched braces in template.")
    if "}}" in template and "{{" not in template:
        errors.append("Unmatched braces in template.")
    return errors

