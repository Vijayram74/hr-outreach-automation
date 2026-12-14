from __future__ import annotations

"""
HR Cold Email Automation — Terminal CLI
Run with:  python main.py
"""

import json
import os
import random
import re
import sys
import time
from pathlib import Path

# ── Bootstrap path so sub-packages resolve correctly ──────────────────────────
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from backend.config import get_settings
from backend.database import (
    _connect,
    add_send_log,
    create_campaign,
    get_campaign_summary,
    init_db,
    insert_contacts,
    upsert_candidate_profile,
)
from backend.smtp_client import send_email
from services.config_service import ensure_directories, load_settings, save_settings
from services.excel_service import (
    build_alias_map,
    normalize_column_name,
    normalize_company_name,
    normalize_hr_name,
    read_excel_file,
    safe_value,
)
from services.personalization_service import build_context, safe_render, template_allowed_variables
from services.validation_service import is_valid_email, validate_template_vars


# ── ANSI colours ──────────────────────────────────────────────────────────────
def _c(code: str, text: str) -> str:
    """Wrap text in an ANSI colour code."""
    return f"\033[{code}m{text}\033[0m"

GREEN  = lambda t: _c("92", t)
RED    = lambda t: _c("91", t)
YELLOW = lambda t: _c("93", t)
CYAN   = lambda t: _c("96", t)
BOLD   = lambda t: _c("1",  t)
DIM    = lambda t: _c("2",  t)


# ── Helpers ───────────────────────────────────────────────────────────────────
def _hr(char: str = "-", width: int = 60) -> None:
    print(DIM(char * width))


def _banner(title: str) -> None:
    _hr("=")
    print(BOLD(CYAN(f"  {title}")))
    _hr("=")


def _prompt(label: str, default: str = "") -> str:
    hint = f" [{default}]" if default else ""
    val = input(f"  {label}{hint}: ").strip()
    return val if val else default


def _prompt_int(label: str, default: int, lo: int = 1, hi: int = 9999) -> int:
    while True:
        raw = _prompt(label, str(default))
        try:
            v = int(raw)
            if lo <= v <= hi:
                return v
            print(RED(f"  Enter a number between {lo} and {hi}."))
        except ValueError:
            print(RED("  Invalid number."))


def _confirm(question: str, default: bool = False) -> bool:
    hint = "Y/n" if default else "y/N"
    ans = input(f"  {question} [{hint}]: ").strip().lower()
    if not ans:
        return default
    return ans in ("y", "yes")


# ── Candidate profile ─────────────────────────────────────────────────────────
PROFILE_PATH = ROOT / "config" / "candidate_profile.json"

_DEFAULT_PROFILE: dict = {
    "candidate_name": "",
    "degree": "",
    "branch": "",
    "graduation_year": "",
    "target_roles": "",
    "skills": "",
    "phone": "",
    "email": "",
    "linkedin_url": "",
    "resume_url": "",
    "preferred_locations": "",
    "experience_level": "Fresher",
    "short_profile_summary": "",
}


def _load_profile() -> dict:
    if PROFILE_PATH.exists():
        return {**_DEFAULT_PROFILE, **json.loads(PROFILE_PATH.read_text(encoding="utf-8"))}
    return dict(_DEFAULT_PROFILE)


def _save_profile(profile: dict) -> None:
    PROFILE_PATH.parent.mkdir(parents=True, exist_ok=True)
    PROFILE_PATH.write_text(json.dumps(profile, indent=2, ensure_ascii=False), encoding="utf-8")


def cmd_edit_profile() -> None:
    _banner("👤  Candidate Profile")
    p = _load_profile()

    fields = [
        ("candidate_name",      "Full Name *"),
        ("degree",              "Degree (e.g. B.E. / B.Tech)"),
        ("branch",              "Branch / Specialization"),
        ("graduation_year",     "Graduation Year"),
        ("target_roles",        "Target Roles (comma-separated)"),
        ("skills",              "Key Skills (comma-separated)"),
        ("email",               "Your Email Address *"),
        ("phone",               "Phone Number"),
        ("linkedin_url",        "LinkedIn Profile URL"),
        ("resume_url",          "Resume Link (Google Drive / Dropbox)"),
        ("preferred_locations", "Preferred Locations (comma-separated)"),
        ("short_profile_summary", "Short Summary (2-3 sentences, optional)"),
    ]

    for key, label in fields:
        p[key] = _prompt(label, p.get(key, ""))

    _save_profile(p)
    try:
        upsert_candidate_profile(p)
    except Exception:
        pass
    print(GREEN("\n  ✅  Profile saved.\n"))


def cmd_show_profile() -> None:
    _banner("👤  Current Candidate Profile")
    p = _load_profile()
    if not p.get("candidate_name"):
        print(YELLOW("  No profile set yet. Run option 1 to create one.\n"))
        return
    for k, v in p.items():
        if k not in ("experience_level",):
            print(f"  {DIM(k+':'):<30} {v or DIM('(not set)')}")
    print()


# ── Settings ──────────────────────────────────────────────────────────────────
ENV_PATH = ROOT / ".env"


def _load_env() -> dict:
    defaults = {
        "SMTP_HOST": "smtp.gmail.com",
        "SMTP_PORT": "587",
        "SMTP_USERNAME": "",
        "SMTP_PASSWORD": "",
        "SMTP_USE_TLS": "true",
    }
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and "=" in line and not line.startswith("#"):
                k, _, v = line.partition("=")
                defaults[k.strip()] = v.strip()
    return defaults


def _save_env(env: dict) -> None:
    ENV_PATH.write_text("\n".join(f"{k}={v}" for k, v in env.items()) + "\n", encoding="utf-8")


def cmd_settings() -> None:
    _banner("⚙️   SMTP / Settings")
    env = _load_env()
    settings = load_settings()

    print(CYAN("  — SMTP Credentials —"))
    env["SMTP_HOST"]     = _prompt("SMTP Host",          env["SMTP_HOST"])
    env["SMTP_PORT"]     = _prompt("SMTP Port",          env["SMTP_PORT"])
    env["SMTP_USERNAME"] = _prompt("Sender Email",       env["SMTP_USERNAME"])
    env["SMTP_PASSWORD"] = _prompt("App Password",       env["SMTP_PASSWORD"])
    tls = _confirm("Use TLS (STARTTLS)?", env["SMTP_USE_TLS"].lower() == "true")
    env["SMTP_USE_TLS"]  = "true" if tls else "false"

    print(CYAN("\n  — Sending Behaviour —"))
    settings["daily_limit"]               = _prompt_int("Daily Email Limit",          settings.get("daily_limit", 30),        1, 500)
    settings["min_delay_seconds"]         = _prompt_int("Min Delay Between Emails (s)", settings.get("min_delay_seconds", 30), 5, 300)
    settings["max_delay_seconds"]         = _prompt_int("Max Delay Between Emails (s)", settings.get("max_delay_seconds", 90), 5, 600)
    settings["max_retries"]               = _prompt_int("Max Retry Attempts",          settings.get("max_retries", 3),         1, 10)
    settings["skip_previously_contacted"] = _confirm("Skip previously contacted?",    settings.get("skip_previously_contacted", True))

    _save_env(env)
    save_settings(settings)
    print(GREEN("\n  ✅  Settings saved.\n"))


# ── Import contacts ───────────────────────────────────────────────────────────
def _auto_map(columns: list[str], alias_map: dict) -> dict:
    normalized = {normalize_column_name(c): c for c in columns}
    detected: dict = {}
    for field, aliases in alias_map.items():
        for alias in aliases:
            key = alias.replace(" ", "_")
            if key in normalized:
                detected[field] = normalized[key]
                break
        if field not in detected:
            for alias in aliases:
                for norm, orig in normalized.items():
                    if alias.replace(" ", "_") in norm or norm in alias.replace(" ", "_"):
                        detected[field] = orig
                        break
    return detected


def _validate_rows(rows: list[dict]) -> list[dict]:
    seen: set = set()
    for row in rows:
        status = "READY"
        if not row.get("company_name"):
            status = "MISSING_COMPANY"
        elif not row.get("hr_email"):
            status = "MISSING_EMAIL"
        elif not is_valid_email(str(row["hr_email"])):
            status = "INVALID_EMAIL"
        key = (str(row.get("hr_email", "")).lower(), str(row.get("company_name", "")).lower())
        if status == "READY" and key in seen:
            status = "DUPLICATE"
        elif status == "READY":
            seen.add(key)
        row["_status"] = status
    return rows


def _get_prev_contacted() -> set[str]:
    try:
        init_db()
        conn = _connect()
        try:
            rows = conn.execute("SELECT DISTINCT email FROM send_log WHERE status='SENT'").fetchall()
            return {r["email"].lower().strip() for r in rows if r["email"]}
        finally:
            conn.close()
    except Exception:
        return set()


DEFAULT_IMPORT_PATH = ROOT / "data" / "imports" / "hr_recruiter_outreach.xlsx"


def _quick_load_default_contacts() -> list[dict]:
    if not DEFAULT_IMPORT_PATH.exists():
        return []
    try:
        df = read_excel_file(DEFAULT_IMPORT_PATH)
        alias_map = build_alias_map()
        auto = _auto_map(list(df.columns), alias_map)
        if not auto.get("hr_email"):
            return []
        cleaned = []
        for _, row in df.iterrows():
            record: dict = {}
            for field, src_col in auto.items():
                val = safe_value(row.get(src_col, ""))
                if field == "hr_name":
                    val = normalize_hr_name(val)
                elif field == "company_name":
                    val = normalize_company_name(val)
                record[field] = val
            cleaned.append(record)
        return _validate_rows(cleaned)
    except Exception:
        return []


def cmd_import_excel() -> dict[str, list]:
    _banner("📂  Import Contacts from Excel")
    default_hint = str(DEFAULT_IMPORT_PATH.relative_to(ROOT)) if DEFAULT_IMPORT_PATH.exists() else ""
    path_str = _prompt("Excel file path (.xlsx / .xls)", default_hint)
    if not path_str:
        print(RED("  No path entered.\n"))
        return {"contacts": []}

    path = Path(path_str.strip('"').strip("'"))
    if not path.is_absolute():
        path = ROOT / path
    if not path.exists():
        print(RED(f"  File not found: {path}\n"))
        return {"contacts": []}

    try:
        df = read_excel_file(path)
    except Exception as exc:
        print(RED(f"  Failed to read file: {exc}\n"))
        return {"contacts": []}

    print(GREEN(f"  Loaded {len(df)} rows, {len(df.columns)} columns."))
    print(DIM(f"  Columns found: {', '.join(df.columns)}"))

    alias_map = build_alias_map()
    auto = _auto_map(list(df.columns), alias_map)
    print(CYAN(f"\n  Auto-detected {len(auto)}/{len(alias_map)} columns:"))
    for k, v in auto.items():
        print(f"    • {k} -> {v}")

    # Let user confirm or customize mapping
    mapping: dict = {}
    if auto.get("hr_email") and _confirm("\n  Accept auto-detected column mappings?", default=True):
        mapping = dict(auto)
    else:
        print(CYAN("\n  Column Mapping  (press Enter to accept auto-detection, or type exact column name)"))
        for field in alias_map:
            default_col = auto.get(field, "")
            val = _prompt(f"  Map '{field}' to column", default_col)
            if val and val in df.columns:
                mapping[field] = val
            elif val == "" and default_col:
                mapping[field] = default_col

    if "hr_email" not in mapping:
        print(RED("  'hr_email' column must be mapped. Aborting.\n"))
        return {"contacts": []}

    cleaned = []
    for _, row in df.iterrows():
        record: dict = {}
        for field, src_col in mapping.items():
            val = safe_value(row.get(src_col, ""))
            if field == "hr_name":
                val = normalize_hr_name(val)
            elif field == "company_name":
                val = normalize_company_name(val)
            record[field] = val
        cleaned.append(record)

    validated = _validate_rows(cleaned)
    ready   = sum(1 for r in validated if r["_status"] == "READY")
    issues  = len(validated) - ready

    print(f"\n  {GREEN(str(ready))} ready   {YELLOW(str(issues))} with issues   {DIM(str(len(validated)))} total\n")

    _hr()
    print(f"  {'STATUS':<16} {'COMPANY':<25} {'HR NAME':<20} EMAIL")
    _hr()
    for r in validated[:30]:
        status = r["_status"]
        colour = GREEN if status == "READY" else YELLOW if status == "DUPLICATE" else RED
        print(f"  {colour(status):<25} {r.get('company_name',''):<25} {r.get('hr_name',''):<20} {r.get('hr_email','')}")
    if len(validated) > 30:
        print(DIM(f"  … and {len(validated)-30} more rows (showing first 30)"))
    print()

    return {"contacts": validated}


# ── Template management ───────────────────────────────────────────────────────
TEMPLATE_PATH = ROOT / "templates" / "cold_email.txt"
SUBJECTS_PATH = ROOT / "templates" / "cold_email_subjects.json"

_DEFAULT_TEMPLATE = """\
Dear {{ hr_name if hr_name else 'Hiring Team' }},

I hope this message finds you well.

My name is {{ candidate_name }}, a recent {{ degree }} graduate in {{ branch }} ({{ graduation_year }}). \
I am actively exploring entry-level opportunities where I can contribute meaningfully.

I am reaching out to enquire whether {{ company_name }} currently has, or anticipates having, \
any openings suitable for freshers in roles such as {{ target_roles }}.

A brief overview of my profile:
  • Degree  : {{ degree }} in {{ branch }}, {{ graduation_year }}
  • Skills  : {{ skills }}
  • Location: {{ preferred_locations }}

I would be delighted to share my resume and discuss how I could add value to your team.

Thank you for your time and consideration.

Warm regards,
{{ candidate_name }}
📞 {{ phone if phone else 'Available on request' }}
📧 {{ email if email else 'Not provided' }}
🔗 {{ linkedin_url if linkedin_url else 'Not provided' }}
📄 Resume: {{ resume_link if resume_link else 'Available on request' }}\
"""


def _load_template() -> str:
    if TEMPLATE_PATH.exists():
        return TEMPLATE_PATH.read_text(encoding="utf-8-sig")
    return _DEFAULT_TEMPLATE


def _load_subjects() -> list[str]:
    if SUBJECTS_PATH.exists():
        return json.loads(SUBJECTS_PATH.read_text(encoding="utf-8-sig"))
    return ["Fresher Opportunities at {{ company_name }} - {{ candidate_name }}"]


def cmd_view_template() -> None:
    _banner("✍️   Email Template")
    template = _load_template()
    subjects = _load_subjects()
    print(CYAN("  Subject options:"))
    for i, s in enumerate(subjects, 1):
        print(f"    {i}. {s}")
    print()
    _hr()
    print(template)
    _hr()
    print()


def cmd_edit_template() -> None:
    _banner("✍️   Edit Email Template")
    template = _load_template()
    print(DIM("  Current template shown below. Opening in system editor (notepad / nano)...\n"))

    # Write to a temp copy, open with default editor, then reload
    import tempfile, subprocess
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".txt", delete=False, encoding="utf-8", prefix="hr_template_"
    ) as tf:
        tf.write(template)
        tmp = tf.name

    editor = os.environ.get("EDITOR", "notepad" if sys.platform == "win32" else "nano")
    try:
        subprocess.run([editor, tmp], check=False)
    except FileNotFoundError:
        # Fallback: ask for inline replacement
        print(YELLOW(f"  Editor '{editor}' not found. Paste new template below (type END on a new line to finish):"))
        lines = []
        while True:
            line = input()
            if line.strip() == "END":
                break
            lines.append(line)
        new_text = "\n".join(lines)
        Path(tmp).write_text(new_text, encoding="utf-8")

    new_template = Path(tmp).read_text(encoding="utf-8")
    Path(tmp).unlink(missing_ok=True)

    allowed = template_allowed_variables()
    errors = validate_template_vars(new_template, allowed) if allowed else []
    if errors:
        print(YELLOW("  ⚠️  Template warnings:"))
        for e in errors:
            print(f"     {e}")

    TEMPLATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    TEMPLATE_PATH.write_text(new_template, encoding="utf-8")
    print(GREEN("\n  ✅  Template saved.\n"))


# ── Preview emails ────────────────────────────────────────────────────────────
def cmd_preview(contacts: list[dict]) -> None:
    _banner("👁️   Preview Emails")
    if not contacts and DEFAULT_IMPORT_PATH.exists():
        if _confirm(f"  No contacts loaded in session. Load {DEFAULT_IMPORT_PATH.name}?", default=True):
            contacts.extend(_quick_load_default_contacts())
            print(GREEN(f"  ✅ Loaded {len(contacts)} contacts into session.\n"))

    if not contacts:
        print(YELLOW("  No contacts loaded. Import from Excel first (option 3).\n"))
        return

    profile = _load_profile()
    template = _load_template()
    subjects = _load_subjects()

    print(CYAN("  Choose a subject template:"))
    for i, s in enumerate(subjects, 1):
        print(f"    {i}. {s}")
    choice = _prompt_int("Subject number", 1, 1, len(subjects))
    subject_tpl = subjects[choice - 1]

    ready = [c for c in contacts if c.get("_status") == "READY"]
    n = min(len(ready), _prompt_int(f"How many to preview (max {len(ready)})", min(5, len(ready)), 1, len(ready)))

    print()
    for i, contact in enumerate(ready[:n], 1):
        ctx = build_context(profile, contact)
        subj = safe_render(subject_tpl, ctx)
        body = safe_render(template, ctx)
        _hr("-", 60)
        print(BOLD(f"  [{i}] To: {contact.get('hr_email','')}"))
        print(f"  Subject: {CYAN(subj)}")
        _hr("-", 60)
        # Indent body for readability
        for line in body.splitlines():
            print(f"    {line}")
    print()


# ── Campaign launch ───────────────────────────────────────────────────────────
def cmd_launch(contacts: list[dict]) -> None:
    _banner("🚀  Launch Campaign")
    if not contacts and DEFAULT_IMPORT_PATH.exists():
        if _confirm(f"  No contacts loaded in session. Load {DEFAULT_IMPORT_PATH.name}?", default=True):
            contacts.extend(_quick_load_default_contacts())
            print(GREEN(f"  ✅ Loaded {len(contacts)} contacts into session.\n"))

    ready = [c for c in contacts if c.get("_status") == "READY"]
    if not ready:
        print(YELLOW("  No READY contacts. Import contacts first.\n"))
        return

    profile = _load_profile()
    if not profile.get("candidate_name") or not profile.get("email"):
        print(RED("  ⚠️  Candidate profile incomplete. Set Name and Email (option 1).\n"))
        return

    settings  = load_settings()
    smtp_cfg  = get_settings()

    print(CYAN("\n  — Campaign Configuration —"))
    campaign_name = _prompt("Campaign name", f"Outreach_{time.strftime('%Y%m%d_%H%M')}")
    daily_limit   = _prompt_int("Daily email limit", settings.get("daily_limit", 30), 1, 500)
    min_delay     = _prompt_int("Min delay between emails (s)", settings.get("min_delay_seconds", 30), 5, 300)
    max_delay     = _prompt_int("Max delay between emails (s)", settings.get("max_delay_seconds", 90), 5, 600)
    dry_run       = _confirm("Dry run mode? (no real emails sent)", True)
    skip_prev     = _confirm("Skip previously contacted?", settings.get("skip_previously_contacted", True))
    attach_resume = _confirm("Attach resume PDF?", False)
    resume_path   = _prompt("Resume file path (leave blank to skip)") if attach_resume else ""

    subjects = _load_subjects()
    print(CYAN("\n  Choose a subject template:"))
    for i, s in enumerate(subjects, 1):
        print(f"    {i}. {s}")
    choice = _prompt_int("Subject number", 1, 1, len(subjects))
    subject_tpl = subjects[choice - 1]
    template    = _load_template()

    # Apply skip-previously-contacted
    prev_contacted: set[str] = set()
    if skip_prev:
        prev_contacted = _get_prev_contacted()

    filtered = [c for c in ready if c.get("hr_email", "").lower() not in prev_contacted]
    skipped_prev = len(ready) - len(filtered)
    to_send = filtered[:daily_limit]

    # Summary
    _hr()
    print(f"  {BOLD('Ready contacts')}    : {len(ready)}")
    if skipped_prev:
        print(f"  {BOLD('Prev. contacted')}   : {YELLOW(str(skipped_prev))} (will be skipped)")
    print(f"  {BOLD('Will send today')}   : {GREEN(str(len(to_send)))}")
    print(f"  {BOLD('Mode')}              : {'🧪 DRY RUN' if dry_run else RED('📤 LIVE — real emails!')}")
    print(f"  {BOLD('Delay range')}       : {min_delay}–{max_delay}s")
    _hr()

    if not dry_run and (not smtp_cfg.get("smtp_username") or not smtp_cfg.get("smtp_password")):
        print(RED("  ❌  SMTP credentials not configured. Run option 5 (Settings) first.\n"))
        return

    if not to_send:
        print(YELLOW("  No contacts to send to after filtering.\n"))
        return

    if not _confirm(f"\n  Proceed with {'DRY RUN' if dry_run else 'LIVE'} campaign?", False):
        print("  Cancelled.\n")
        return

    # Create DB records
    init_db()
    campaign_id = create_campaign(campaign_name, daily_limit)
    insert_contacts(campaign_id, to_send)

    sent_count = failed_count = dry_count = 0
    total = len(to_send)

    print()
    for idx, contact in enumerate(to_send, 1):
        ctx  = build_context(profile, contact)
        subj = safe_render(subject_tpl, ctx)
        body = safe_render(template, ctx)
        hr_email   = contact.get("hr_email", "")
        hr_name    = contact.get("hr_name", "HR")
        company    = contact.get("company_name", "")

        bar_done  = int(30 * idx / total)
        bar       = "█" * bar_done + "░" * (30 - bar_done)
        print(f"  [{idx:>3}/{total}] {bar}  {DIM(hr_email)}", end="  ", flush=True)

        if dry_run:
            add_send_log(campaign_id, hr_name, company, hr_email, "DRY_RUN", "", None)
            dry_count += 1
            print(YELLOW("DRY_RUN"))
            time.sleep(0.04)
            continue

        # Real send with delay + retry
        delay = random.uniform(min_delay, max_delay)
        time.sleep(delay)
        attempt = 0
        sent = False
        last_err = ""
        while attempt <= 3 and not sent:
            try:
                send_email(
                    subject=subj,
                    body=body,
                    recipient_email=hr_email,
                    sender_name=profile.get("candidate_name", "HR Outreach"),
                    attachment_path=resume_path if attach_resume and resume_path else None,
                )
                sent = True
                add_send_log(campaign_id, hr_name, company, hr_email, "SENT", "", None)
                sent_count += 1
                print(GREEN("SENT"))
            except Exception as exc:
                attempt += 1
                last_err = str(exc)
                if attempt > 3:
                    add_send_log(campaign_id, hr_name, company, hr_email, "FAILED", last_err, None)
                    failed_count += 1
                    print(RED(f"FAILED — {last_err[:50]}"))
                else:
                    time.sleep(15 * attempt)

    # Update campaign status in DB
    from datetime import datetime, timezone
    conn = _connect()
    try:
        conn.execute(
            "UPDATE campaigns SET status=?, completed_at=?, sent_count=?, failed_count=?, total_records=?, valid_records=? WHERE id=?",
            ("COMPLETED", datetime.now(timezone.utc).isoformat(),
             sent_count + dry_count, failed_count, total, total, campaign_id),
        )
        conn.commit()
    finally:
        conn.close()

    _hr()
    if dry_run:
        print(GREEN(f"  🧪 Dry run complete! {dry_count} emails simulated."))
    else:
        print(GREEN(f"  ✅ Campaign complete! {sent_count} sent, {failed_count} failed."))
    print()


# ── History ───────────────────────────────────────────────────────────────────
def cmd_history() -> None:
    _banner("📜  Campaign History")
    init_db()
    conn = _connect()
    try:
        campaigns = conn.execute(
            "SELECT id, campaign_name, status, created_at, sent_count, failed_count, total_records FROM campaigns ORDER BY id DESC LIMIT 20"
        ).fetchall()
        logs = conn.execute(
            "SELECT hr_name, company_name, email, status, datetime FROM send_log ORDER BY id DESC LIMIT 30"
        ).fetchall()
    finally:
        conn.close()

    if not campaigns:
        print(YELLOW("  No campaigns yet.\n"))
        return

    print(BOLD(f"  {'ID':<5} {'NAME':<30} {'STATUS':<12} {'SENT':<6} {'FAILED':<7} CREATED"))
    _hr()
    status_col = {"COMPLETED": GREEN, "RUNNING": CYAN, "DRAFT": DIM, "FAILED": RED}
    for c in campaigns:
        col = status_col.get(c["status"], DIM)
        print(f"  {c['id']:<5} {c['campaign_name']:<30} {col(c['status']):<21} {c['sent_count'] or 0:<6} {c['failed_count'] or 0:<7} {(c['created_at'] or '')[:19]}")

    print()
    print(BOLD("  Recent Send Log (last 30):"))
    _hr()
    status_col2 = {"SENT": GREEN, "FAILED": RED, "DRY_RUN": YELLOW}
    print(f"  {'STATUS':<14} {'COMPANY':<25} {'HR NAME':<20} EMAIL")
    _hr()
    for r in logs:
        col = status_col2.get(r["status"], DIM)
        print(f"  {col(r['status']):<23} {r['company_name']:<25} {r['hr_name']:<20} {r['email']}")
    print()


# ── Main menu ─────────────────────────────────────────────────────────────────
def _print_menu(contacts: list[dict]) -> None:
    ready = sum(1 for c in contacts if c.get("_status") == "READY")
    _hr("=")
    print(BOLD(CYAN("  HR Cold Email Automation  --  Terminal")))
    _hr("=")
    print(f"  Session: {GREEN(str(ready))} ready contacts loaded")
    _hr()
    print(f"  {BOLD('1')}. Edit Candidate Profile")
    print(f"  {BOLD('2')}. View Candidate Profile")
    print(f"  {BOLD('3')}. Import Contacts from Excel")
    print(f"  {BOLD('4')}. Preview Emails")
    print(f"  {BOLD('5')}. Settings (SMTP / Sending)")
    print(f"  {BOLD('6')}. View / Edit Email Template")
    print(f"  {BOLD('7')}. Launch Campaign")
    print(f"  {BOLD('8')}. History")
    print(f"  {BOLD('0')}. Exit")
    _hr()


def main() -> None:
    # Force UTF-8 output on Windows to avoid cp1252 UnicodeEncodeError
    if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
        import io
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

    ensure_directories()
    init_db()

    import argparse
    parser = argparse.ArgumentParser(description="HR Cold Email Automation CLI")
    parser.add_argument("--dry-run", type=int, nargs="?", const=5, help="Quickly simulate campaign with N emails in dry-run mode (default 5)")
    parser.add_argument("--preview", type=int, nargs="?", const=3, help="Quickly preview N personalized emails (default 3)")
    parser.add_argument("--status", action="store_true", help="Display profile, SMTP config, and recent send history")
    args = parser.parse_args()

    if args.status:
        cmd_show_profile()
        cmd_history()
        return

    if args.preview is not None:
        contacts = _quick_load_default_contacts()
        if not contacts:
            print(YELLOW("  Could not load contacts from data/imports/hr_recruiter_outreach.xlsx"))
            return
        profile = _load_profile()
        template = _load_template()
        subjects = _load_subjects()
        subject_tpl = subjects[0] if subjects else "Fresher Application"
        ready = [c for c in contacts if c.get("_status") == "READY"][:args.preview]
        _banner(f"Previewing {len(ready)} Emails")
        for i, contact in enumerate(ready, 1):
            ctx = build_context(profile, contact)
            subj = safe_render(subject_tpl, ctx)
            body = safe_render(template, ctx)
            _hr("-", 60)
            print(BOLD(f"  [{i}] To: {contact.get('hr_email','')} ({contact.get('company_name','')})"))
            print(f"  Subject: {CYAN(subj)}")
            _hr("-", 60)
            for line in body.splitlines():
                print(f"    {line}")
        print()
        return

    if args.dry_run is not None:
        contacts = _quick_load_default_contacts()
        if not contacts:
            print(YELLOW("  Could not load contacts from data/imports/hr_recruiter_outreach.xlsx"))
            return
        ready = [c for c in contacts if c.get("_status") == "READY"]
        to_send = ready[:args.dry_run]
        profile = _load_profile()
        template = _load_template()
        subjects = _load_subjects()
        subject_tpl = subjects[0] if subjects else "Fresher Application"
        _banner(f"🧪 DRY RUN — Simulating {len(to_send)} Emails")
        init_db()
        campaign_id = create_campaign(f"CLI_DryRun_{time.strftime('%Y%m%d_%H%M')}", len(to_send))
        insert_contacts(campaign_id, to_send)
        for idx, contact in enumerate(to_send, 1):
            ctx = build_context(profile, contact)
            subj = safe_render(subject_tpl, ctx)
            hr_email = contact.get("hr_email", "")
            company = contact.get("company_name", "")
            hr_name = contact.get("hr_name", "HR")
            print(f"  [{idx}/{len(to_send)}] 🧪 DRY RUN -> {CYAN(hr_email)} ({company} | {hr_name})")
            print(f"         Subject: {subj}")
            add_send_log(campaign_id, hr_name, company, hr_email, "DRY_RUN", f"Subject: {subj}", None)
        _hr()
        print(GREEN(f"  ✅ Dry run complete! {len(to_send)} emails simulated and logged to database.\n"))
        return

    contacts: list[dict] = []

    while True:
        _print_menu(contacts)
        choice = input("  Choose option: ").strip()

        if choice == "1":
            cmd_edit_profile()
        elif choice == "2":
            cmd_show_profile()
        elif choice == "3":
            result = cmd_import_excel()
            if result["contacts"]:
                contacts = result["contacts"]
        elif choice == "4":
            cmd_preview(contacts)
        elif choice == "5":
            cmd_settings()
        elif choice == "6":
            sub = input(CYAN("  (v)iew or (e)dit template? [v]: ")).strip().lower()
            if sub == "e":
                cmd_edit_template()
            else:
                cmd_view_template()
        elif choice == "7":
            cmd_launch(contacts)
        elif choice == "8":
            cmd_history()
        elif choice == "0":
            print(CYAN("\n  Goodbye! 👋\n"))
            break
        else:
            print(YELLOW("  Invalid option. Try again.\n"))


if __name__ == "__main__":
    main()
