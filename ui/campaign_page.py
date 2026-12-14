

from __future__ import annotations

import random
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import streamlit as st

from backend.database import (
    _connect,
    add_send_log,
    create_campaign,
    get_campaign_summary,
    init_db,
    insert_contacts,
)
from backend.smtp_client import send_email
from services.personalization_service import build_context, safe_render


def _get_previously_contacted_emails() -> set[str]:
    """Fetch all emails successfully SENT in any past campaign."""
    try:
        init_db()
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT DISTINCT email FROM send_log WHERE status = 'SENT'"
            ).fetchall()
            return {r["email"].lower().strip() for r in rows if r["email"]}
        finally:
            conn.close()
    except Exception:
        return set()


def _get_smtp_credentials() -> dict:
    """Load SMTP creds from env / .env file."""
    import os
    from dotenv import load_dotenv
    load_dotenv()
    return {
        "host": os.getenv("SMTP_HOST", "smtp.gmail.com"),
        "port": int(os.getenv("SMTP_PORT", "587")),
        "username": os.getenv("SMTP_USERNAME", ""),
        "password": os.getenv("SMTP_PASSWORD", ""),
        "use_tls": os.getenv("SMTP_USE_TLS", "true").lower() == "true",
    }


def _render_email_for_contact(contact: dict, profile: dict, template: str, subject_tpl: str) -> dict:
    context = build_context(profile, contact)
    return {
        "subject": safe_render(subject_tpl, context),
        "body": safe_render(template, context),
    }


def _run_campaign_live(
    campaign_id: int,
    jobs: list[dict],
    dry_run: bool,
    min_delay: int,
    max_delay: int,
    max_retries: int,
    progress_bar,
    status_placeholder,
    smtp_creds: dict,
    attach_resume: bool,
    resume_path: str | None,
) -> list[dict]:
    results = []
    total = len(jobs)

    for idx, job in enumerate(jobs):
        pct = (idx) / total
        progress_bar.progress(pct, text=f"Processing {idx + 1} / {total} — {job.get('hr_email', '')}")
        status_placeholder.markdown(
            f"📤 Sending to **{job.get('hr_name', 'HR')}** @ **{job.get('company_name', '')}** `{job.get('hr_email', '')}`"
        )

        if dry_run:
            result = {
                "status": "DRY_RUN",
                "recipient": job.get("hr_email"),
                "company": job.get("company_name"),
                "hr_name": job.get("hr_name"),
                "subject": job.get("subject"),
            }
            results.append(result)
            add_send_log(campaign_id, job.get("hr_name", ""), job.get("company_name", ""), job.get("hr_email", ""), "DRY_RUN", "", None)
            time.sleep(0.05)  # tiny delay for visual effect in dry run
            continue

        delay = random.uniform(min_delay, max_delay)
        time.sleep(delay)

        attempt = 0
        sent = False
        last_err = ""
        while attempt <= max_retries and not sent:
            try:
                send_email(
                    subject=job.get("subject", ""),
                    body=job.get("body", ""),
                    recipient_email=job.get("hr_email", ""),
                    sender_name=profile_display_name(job),
                    attachment_path=resume_path if attach_resume else None,
                )
                sent = True
                add_send_log(campaign_id, job.get("hr_name", ""), job.get("company_name", ""), job.get("hr_email", ""), "SENT", "", None)
                result = {"status": "SENT", "recipient": job.get("hr_email"), "company": job.get("company_name"), "hr_name": job.get("hr_name"), "subject": job.get("subject")}
            except Exception as exc:
                attempt += 1
                last_err = str(exc)
                if attempt > max_retries:
                    add_send_log(campaign_id, job.get("hr_name", ""), job.get("company_name", ""), job.get("hr_email", ""), "FAILED", last_err, None)
                    result = {"status": "FAILED", "recipient": job.get("hr_email"), "company": job.get("company_name"), "hr_name": job.get("hr_name"), "error": last_err}
                    break
                time.sleep(15 * attempt)
        if not sent:
            result = {"status": "FAILED", "recipient": job.get("hr_email"), "company": job.get("company_name"), "hr_name": job.get("hr_name"), "error": last_err}
        results.append(result)

    progress_bar.progress(1.0, text="✅ Campaign complete!")
    return results


def profile_display_name(job: dict) -> str:
    return st.session_state.get("candidate_profile", {}).get("candidate_name", "HR Outreach")


def render_campaign_page() -> None:
    st.title("🚀 Launch Campaign")
    st.caption("Configure your campaign parameters and send personalized emails to HR contacts.")

    contacts = st.session_state.get("copied_contacts", [])
    profile = st.session_state.get("candidate_profile", {})
    template = st.session_state.get("email_template", "")
    subject_tpl = st.session_state.get("selected_subject", "Fresher Opportunities at {{ company_name }}")

    if not template:
        tpl_path = Path(__file__).resolve().parent.parent / "templates" / "cold_email.txt"
        if tpl_path.exists():
            template = tpl_path.read_text(encoding="utf-8")

    # ── Pre-flight checks ─────────────────────────────────────────────
    ready_contacts = [c for c in contacts if c.get("_status", "READY") == "READY"]
    st.subheader("📋 Pre-flight Checklist")

    checks = {
        "Contacts loaded": len(contacts) > 0,
        "Ready contacts available": len(ready_contacts) > 0,
        "Candidate profile set": bool(profile.get("candidate_name")),
        "Email template exists": bool(template.strip()),
        "Sender email configured": bool(profile.get("email")),
    }
    all_ok = all(checks.values())

    check_cols = st.columns(len(checks))
    for idx, (label, passed) in enumerate(checks.items()):
        with check_cols[idx]:
            icon = "✅" if passed else "❌"
            color = "#4ade80" if passed else "#f87171"
            st.markdown(
                f'<div style="text-align:center; padding:0.75rem; background:#1e1e2e; border-radius:8px; border:1px solid {color}33;">'
                f'<div style="font-size:1.5rem;">{icon}</div>'
                f'<div style="font-size:0.75rem; color:{color}; margin-top:0.25rem;">{label}</div>'
                f"</div>",
                unsafe_allow_html=True,
            )

    if not all_ok:
        st.warning("⚠️ Please complete all checklist items before launching. Check the sidebar pages.")

    st.divider()

    # ── Campaign settings form ────────────────────────────────────────
    settings = st.session_state.get("campaign_settings", {})

    with st.form("campaign_launch_form"):
        st.subheader("⚙️ Campaign Settings")
        col1, col2 = st.columns(2)

        with col1:
            campaign_name = st.text_input(
                "Campaign Name",
                value=settings.get("campaign_name") or f"Outreach_{datetime.now().strftime('%Y%m%d_%H%M')}",
                help="A label to identify this batch of emails.",
            )
            daily_limit = st.number_input("Daily Email Limit", min_value=1, max_value=500, value=int(settings.get("daily_limit", 30)))
            batch_size = st.number_input("Batch Size", min_value=1, max_value=100, value=int(settings.get("batch_size", 10)))
            test_email = st.text_input("Send Test Email To", value=settings.get("test_email", ""), placeholder="youremail@gmail.com")

        with col2:
            min_delay = st.number_input("Min Delay Between Emails (sec)", min_value=5, max_value=300, value=int(settings.get("min_delay_seconds", 30)))
            max_delay = st.number_input("Max Delay Between Emails (sec)", min_value=5, max_value=600, value=int(settings.get("max_delay_seconds", 90)))
            dry_run = st.checkbox("🧪 Dry Run (no real emails sent)", value=settings.get("dry_run", True), help="Simulate sending without actually emailing anyone.")
            attach_resume = st.checkbox("📎 Attach Resume", value=settings.get("attach_resume", False))
            skip_contacted = st.checkbox("Skip Previously Contacted", value=settings.get("skip_previously_contacted", True))

        resume_path_input = ""
        if attach_resume:
            resume_path_input = st.text_input("Resume File Path (absolute)", value=settings.get("resume_path", ""), placeholder="C:\\Users\\you\\resume.pdf")

        submitted = st.form_submit_button("💾 Save Settings", use_container_width=True)

    if submitted:
        st.session_state.campaign_settings = {
            "campaign_name": campaign_name,
            "daily_limit": daily_limit,
            "batch_size": batch_size,
            "min_delay_seconds": min_delay,
            "max_delay_seconds": max_delay,
            "dry_run": dry_run,
            "attach_resume": attach_resume,
            "skip_previously_contacted": skip_contacted,
            "test_email": test_email,
            "resume_path": resume_path_input,
        }
        settings = st.session_state.campaign_settings
        st.success("✅ Campaign settings saved.")

    st.divider()

    # ── Summary before launch ─────────────────────────────────────────
    # Enforce skip-previously-contacted against DB history
    prev_contacted: set[str] = set()
    if settings.get("skip_previously_contacted", True):
        prev_contacted = _get_previously_contacted_emails()

    filtered_contacts = [
        c for c in ready_contacts
        if c.get("hr_email", "").lower() not in prev_contacted
    ]
    skipped_prev = len(ready_contacts) - len(filtered_contacts)
    to_send = filtered_contacts[:int(settings.get("daily_limit", 30))]

    st.subheader("📊 Launch Summary")
    sum_cols = st.columns(5)
    sum_cols[0].metric("Ready Contacts", len(ready_contacts))
    sum_cols[1].metric("🚫 Prev. Contacted", skipped_prev)
    sum_cols[2].metric("Will Send Today", len(to_send))
    sum_cols[3].metric("Mode", "🧪 DRY RUN" if settings.get("dry_run", True) else "📤 LIVE")
    sum_cols[4].metric("Delay", f"{settings.get('min_delay_seconds', 30)}–{settings.get('max_delay_seconds', 90)}s")

    if skipped_prev:
        st.info(f"ℹ️ **{skipped_prev} contact(s)** skipped — already emailed in a previous campaign. Uncheck 'Skip Previously Contacted' in settings to include them.")

    if settings.get("dry_run", True):
        st.info("🧪 **Dry Run mode is ON.** No real emails will be sent. Uncheck 'Dry Run' and configure SMTP in Settings to send live emails.")
    else:
        smtp = _get_smtp_credentials()
        if not smtp["username"] or not smtp["password"]:
            st.error("❌ SMTP credentials are not set. Go to **Settings** and save your email/app password, or add them to the `.env` file.")

    # ── Launch button ─────────────────────────────────────────────────
    st.divider()
    launch_disabled = not all_ok
    if st.button(
        "🚀 Launch Campaign" if not settings.get("dry_run", True) else "🧪 Run Dry Run",
        type="primary",
        use_container_width=True,
        disabled=launch_disabled,
    ):
        if not to_send:
            st.error("No ready contacts to send to.")
            return

        # Create campaign record
        init_db()
        campaign_id = create_campaign(campaign_name, daily_limit)
        insert_contacts(campaign_id, to_send)

        # Build jobs
        jobs = []
        for contact in to_send:
            rendered = _render_email_for_contact(contact, profile, template, subject_tpl)
            jobs.append({
                "campaign_id": campaign_id,
                "hr_email": contact.get("hr_email", ""),
                "hr_name": contact.get("hr_name", ""),
                "company_name": contact.get("company_name", ""),
                "subject": rendered["subject"],
                "body": rendered["body"],
            })

        # Run with progress
        progress_bar = st.progress(0.0, text="Starting campaign...")
        status_ph = st.empty()

        smtp = _get_smtp_credentials()
        results = _run_campaign_live(
            campaign_id=campaign_id,
            jobs=jobs,
            dry_run=settings.get("dry_run", True),
            min_delay=int(settings.get("min_delay_seconds", 30)),
            max_delay=int(settings.get("max_delay_seconds", 90)),
            max_retries=3,
            progress_bar=progress_bar,
            status_placeholder=status_ph,
            smtp_creds=smtp,
            attach_resume=settings.get("attach_resume", False),
            resume_path=settings.get("resume_path") or None,
        )
        status_ph.empty()

        sent_count = sum(1 for r in results if r["status"] == "SENT")
        dry_count = sum(1 for r in results if r["status"] == "DRY_RUN")
        failed_count = sum(1 for r in results if r["status"] == "FAILED")

        if settings.get("dry_run", True):
            st.success(f"🧪 Dry run complete! {dry_count} emails simulated.")
        else:
            st.success(f"✅ Campaign complete! {sent_count} sent, {failed_count} failed.")

        # Update campaign status in DB
        conn = _connect()
        try:
            conn.execute(
                "UPDATE campaigns SET status=?, completed_at=?, sent_count=?, failed_count=?, total_records=?, valid_records=? WHERE id=?",
                (
                    "COMPLETED",
                    datetime.now(timezone.utc).isoformat(),
                    sent_count + dry_count,
                    failed_count,
                    len(to_send),
                    len(to_send),
                    campaign_id,
                ),
            )
            conn.commit()
        finally:
            conn.close()

        # Show results table
        st.subheader("📋 Results")
        st.dataframe(results, use_container_width=True, hide_index=True)
