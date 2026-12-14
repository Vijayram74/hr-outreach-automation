import sys, json, time, random, io
from pathlib import Path
from datetime import datetime, timezone

# Force UTF-8 output on Windows terminal
if hasattr(sys.stdout, 'buffer'):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
if hasattr(sys.stderr, 'buffer'):
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

sys.path.insert(0, '.')

from backend.config import get_settings
from backend.database import init_db, create_campaign, insert_contacts, add_send_log, _connect
from backend.smtp_client import send_email
from services.excel_service import read_excel_file
from services.personalization_service import build_context, safe_render
from services.validation_service import is_valid_email

# ── Configuration ─────────────────────────────────────────────────────────────
BATCH_LIMIT = 435          # Max safe quota for today (Gmail free account limit: 500/day)
MIN_DELAY   = 5.0          # Seconds between emails (as requested)
MAX_DELAY   = 8.0          # Seconds between emails

EXCEL_FILE = Path('data/imports/hr_recruiter_outreach.xlsx')
PROFILE_FILE = Path('config/candidate_profile.json')
TEMPLATE_FILE = Path('templates/cold_email.txt')
SUBJECTS_FILE = Path('templates/cold_email_subjects.json')

def main():
    print("=" * 65)
    print("      COLD EMAIL OUTREACH CAMPAIGN (VERIFIED CONTACTS)")
    print("=" * 65)

    if not EXCEL_FILE.exists():
        print(f"[ERROR] Excel file not found at {EXCEL_FILE}")
        sys.exit(1)

    # 1. Load verified contacts
    df = read_excel_file(EXCEL_FILE)
    contacts = []
    seen = set()
    for _, row in df.iterrows():
        email = str(row.get('HR Email', '')).strip()
        company = str(row.get('Company Name', '')).strip()
        name = str(row.get('HR Name', '')).strip()
        if not email or not is_valid_email(email):
            continue
        key = email.lower()
        if key in seen:
            continue
        seen.add(key)
        contacts.append({
            'hr_email': email,
            'company_name': company,
            'hr_name': name if name and name.lower() != 'nan' else 'Hiring Team',
            '_status': 'READY'
        })

    # 2. Skip previously contacted recipients
    init_db()
    conn = _connect()
    try:
        rows = conn.execute("SELECT DISTINCT email FROM send_log WHERE status='SENT'").fetchall()
        prev_sent = {r['email'].lower().strip() for r in rows if r['email']}
    finally:
        conn.close()

    uncontacted = [c for c in contacts if c['hr_email'].lower() not in prev_sent]
    to_send = uncontacted[:BATCH_LIMIT]

    avg_delay = (MIN_DELAY + MAX_DELAY) / 2.0
    est_minutes = int(len(to_send) * avg_delay / 60.0)

    print(f"Total verified contacts in file : {len(contacts)}")
    print(f"Previously sent & skipped       : {len(prev_sent)}")
    print(f"Remaining uncontacted           : {len(uncontacted)}")
    print(f"Scheduled for this run          : {len(to_send)} emails")
    print(f"Delay between each email        : {MIN_DELAY}s – {MAX_DELAY}s (sequential)")
    print(f"Estimated run time              : ~{est_minutes} minutes")
    print("=" * 65)

    if not to_send:
        print("All contacts have already been emailed! Nothing to send.")
        return

    # 3. Load candidate profile and template
    profile = json.loads(PROFILE_FILE.read_text(encoding='utf-8'))
    template = TEMPLATE_FILE.read_text(encoding='utf-8-sig')
    subjects = json.loads(SUBJECTS_FILE.read_text(encoding='utf-8-sig'))
    subject_tpl = subjects[0]

    campaign_name = f"Campaign_{datetime.now().strftime('%Y%m%d_%H%M')}_{len(to_send)}"
    campaign_id = create_campaign(campaign_name, len(to_send))
    insert_contacts(campaign_id, to_send)

    sent_count = 0
    failed_count = 0
    total = len(to_send)
    start_time = time.time()

    print(f"\nLaunching campaign: {campaign_name}\n")

    for idx, contact in enumerate(to_send, 1):
        ctx = build_context(profile, contact)
        subj = safe_render(subject_tpl, ctx)
        body = safe_render(template, ctx)
        hr_email = contact['hr_email']
        hr_name = contact['hr_name']
        company = contact.get('company_name', '')

        # Sequential delay (except first email)
        if idx > 1:
            delay = round(random.uniform(MIN_DELAY, MAX_DELAY), 2)
            time.sleep(delay)

        pct = int(25 * idx / total)
        bar = '#' * pct + '-' * (25 - pct)
        print(f"[{idx:>3}/{total}] [{bar}] {hr_email:<38} ({company[:20]})", end=" ... ", flush=True)

        attempt = 0
        sent = False
        last_err = ''

        while attempt <= 2 and not sent:
            try:
                send_email(
                    subject=subj,
                    body=body,
                    recipient_email=hr_email,
                    sender_name=profile.get('candidate_name', 'Vijayram'),
                    attachment_path=None
                )
                sent = True
                sent_count += 1
                add_send_log(campaign_id, hr_name, company, hr_email, 'SENT', '', None)
                print("SENT")
            except Exception as exc:
                attempt += 1
                last_err = str(exc)
                
                # Check for Gmail quota exhaustion
                if '5.4.5' in last_err or 'quota' in last_err.lower():
                    print("\n" + "!" * 65)
                    print(f"[QUOTA REACHED] Gmail daily sending limit reached: {last_err}")
                    print("Stopping campaign safely to protect your account.")
                    print("You can resume tomorrow for the next batch.")
                    print("!" * 65)
                    add_send_log(campaign_id, hr_name, company, hr_email, 'FAILED', last_err, None)
                    failed_count += 1
                    break

                if attempt > 2:
                    failed_count += 1
                    add_send_log(campaign_id, hr_name, company, hr_email, 'FAILED', last_err, None)
                    print(f"FAILED ({last_err[:40]})")
                else:
                    print(f"Retry {attempt}...", end=" ", flush=True)
                    time.sleep(10 * attempt)

        # If quota was exceeded, break out of loop
        if '5.4.5' in last_err or 'quota' in last_err.lower():
            break

    # 4. Finalize campaign record in DB
    elapsed = round((time.time() - start_time) / 60.0, 1)
    conn = _connect()
    try:
        conn.execute(
            """UPDATE campaigns 
               SET status=?, completed_at=?, sent_count=?, failed_count=?, total_records=?, valid_records=? 
               WHERE id=?""",
            ("COMPLETED", datetime.now(timezone.utc).isoformat(),
             sent_count, failed_count, total, total, campaign_id)
        )
        conn.commit()
    finally:
        conn.close()

    print("\n" + "=" * 65)
    print(f"CAMPAIGN FINISHED in {elapsed} minutes")
    print(f"Successfully Sent : {sent_count}")
    print(f"Failed / Skipped  : {failed_count}")
    print(f"Total Attempted   : {idx}")
    print("=" * 65)

if __name__ == '__main__':
    main()
