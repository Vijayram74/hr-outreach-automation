from __future__ import annotations

import re
from typing import Any

from jinja2 import Environment


def normalize_template_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float):
        if value != value:
            return ""
    return str(value).strip()


def safe_render(template: str, context: dict[str, Any]) -> str:
    env = Environment(autoescape=False)
    tpl = env.from_string(template)
    rendered = tpl.render(**context)
    # Collapse multiple spaces on a single line but preserve newlines
    lines = rendered.split("\n")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in lines]
    # Remove more than 2 consecutive blank lines
    result_lines: list[str] = []
    blank_count = 0
    for line in lines:
        if line == "":
            blank_count += 1
            if blank_count <= 2:
                result_lines.append(line)
        else:
            blank_count = 0
            result_lines.append(line)
    return "\n".join(result_lines).strip()


def build_context(profile: dict[str, Any], contact: dict[str, Any], extras: dict[str, Any] | None = None) -> dict[str, Any]:
    base = {
        "candidate_name": profile.get("candidate_name", ""),
        "degree": profile.get("degree", ""),
        "branch": profile.get("branch", ""),
        "graduation_year": profile.get("graduation_year", ""),
        "target_roles": profile.get("target_roles", ""),
        "skills": profile.get("skills", ""),
        "phone": profile.get("phone", ""),
        "email": profile.get("email", ""),
        "linkedin_url": profile.get("linkedin_url", ""),
        "resume_link": profile.get("resume_url", ""),
        "preferred_locations": profile.get("preferred_locations", ""),
        "hr_name": contact.get("hr_name", ""),
        "hr_email": contact.get("hr_email", ""),
        "company_name": contact.get("company_name", ""),
        "job_role": contact.get("job_role", ""),
        "location": contact.get("location", ""),
        "source": contact.get("source", ""),
    }
    if extras:
        for key, value in extras.items():
            base[key] = value
    return base


def template_allowed_variables() -> set[str]:
    return {
        "hr_name", "hr_email", "company_name", "job_role", "location", "source",
        "candidate_name", "degree", "branch", "graduation_year", "target_roles", "skills",
        "phone", "email", "linkedin_url", "resume_link", "preferred_locations",
    }
