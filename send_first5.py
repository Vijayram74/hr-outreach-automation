from __future__ import annotations
import sys, io, time, random
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from backend.database import init_db, create_campaign, insert_contacts, add_send_log
from backend.smtp_client import send_email
from services.excel_service import read_excel_file, build_alias_map, normalize_hr_name, normalize_company_name, safe_value
from services.personalization_service import build_context, safe_render
from services.validation_service import is_valid_email
import json

ROOT = Path(__file__).resolve().parent

# Load profile
profile = json.loads((ROOT / "config" / "candidate_profile.json").read_text(encoding="utf-8"))

# Load template & subjects
template = (ROOT / "templates" / "cold_email.txt").read_text(encoding="utf-8-sig")
subjects = json.loads((ROOT / "templates" / "cold_email_subjects.json").read_text(encoding="utf-8-sig"))
subject_tpl = subjects[0]

# Load contacts
df = read_excel_file(ROOT / "data" / "imports" / "hr_recruiter_outreach.xlsx")
alias_map = build_alias_map()

# Auto-map columns
def normalize_col(c):
    import re
    return re.sub(r'[^a-z0-9]+', '_', str(c).lower().strip()).strip('_')

normalized = {normalize_col(c): c for c in df.columns}
mapping = {}
for field, aliases in alias_map.items():
    for alias in aliases:
        key = alias.replace(' ', '_')
        if key in normalized:
            mapping[field] = normalized[key]
            break

# Build contacts list
contacts = []
seen = set()
for _, row in df.iterrows():
    record = {}
    for field, src_col in mapping.items():
        val = safe_value(row.get(src_col, ''))
        if field == 'hr_name':
            val = normalize_hr_name(val)
        elif field == 'company_name':
            val = normalize_company_name(val)
        record[field] = val
    email = record.get('hr_email', '').lower().strip()
    if email and is_valid_email(email) and record.get('company_name') and email not in seen:
        seen.add(email)
        contacts.append(record)

# Take first 5
to_send = contacts[:5]

print("=" * 60)
print("  🚀 LIVE CAMPAIGN — Sending 5 Emails")
print("=" * 60)
print()

# Init DB and create campaign
init_db()
campaign_id = create_campaign(f"LiveCampaign_First5", 5)
insert_contacts(campaign_id, to_send)

sent = 0
failed = 0

for idx, contact in enumerate(to_send, 1):
    ctx = build_context(profile, contact)
    subj = safe_render(subject_tpl, ctx)
    body = safe_render(template, ctx)
    hr_email = contact.get('hr_email', '')
    hr_name  = contact.get('hr_name', 'HR')
    company  = contact.get('company_name', '')

    print(f"  [{idx}/5] Sending to {hr_email}")
    print(f"          Company : {company}")
    print(f"          HR Name : {hr_name}")
    print(f"          Subject : {subj}")
    print(f"          Status  : ", end="", flush=True)

    try:
        send_email(
            subject=subj,
            body=body,
            recipient_email=hr_email,
            sender_name=profile.get('candidate_name', 'Vijayram'),
        )
        add_send_log(campaign_id, hr_name, company, hr_email, "SENT", "", None)
        sent += 1
        print("✅ SENT")
    except Exception as e:
        add_send_log(campaign_id, hr_name, company, hr_email, "FAILED", str(e), None)
        failed += 1
        print(f"❌ FAILED — {e}")

    if idx < len(to_send):
        delay = random.randint(20, 40)
        print(f"          Waiting {delay}s before next email...\n")
        time.sleep(delay)

print()
print("=" * 60)
print(f"  ✅ Done! {sent} sent, {failed} failed.")
print("=" * 60)
