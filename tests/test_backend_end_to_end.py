from backend.config import get_settings
from backend.database import (
    add_send_log,
    create_campaign,
    get_campaign_summary,
    init_db,
    insert_contacts,
    upsert_candidate_profile,
)


def test_database_campaign_flow(tmp_path):
    db_path = tmp_path / "campaign.db"
    init_db(str(db_path))
    profile = {
        "candidate_name": "Vijayram",
        "degree": "B.E.",
        "branch": "Computer Science Engineering",
        "graduation_year": "2026",
        "target_roles": "Data Analyst",
        "skills": "SQL, Python",
        "phone": "9999999999",
        "email": "vijay@example.com",
        "linkedin_url": "https://linkedin.com/in/vijay",
        "resume_url": "https://example.com/resume.pdf",
        "preferred_locations": "Bangalore",
    }
    upsert_candidate_profile(profile, str(db_path))
    campaign_id = create_campaign("Test Campaign", 10, str(db_path))
    contacts = [
        {"company_name": "ABC Tech", "hr_name": "Priya Sharma", "hr_email": "priya@abctech.com", "job_role": "Recruiter", "location": "Bangalore", "source": "LinkedIn"},
        {"company_name": "XYZ Analytics", "hr_name": "Rahul Kumar", "hr_email": "rahul@xyz.com", "job_role": "HR", "location": "Hyderabad", "source": "Website"},
    ]
    insert_contacts(campaign_id, contacts, str(db_path))
    add_send_log(campaign_id, "Priya Sharma", "ABC Tech", contacts[0]["hr_email"], "SENT", "", str(db_path))
    summary = get_campaign_summary(campaign_id, str(db_path))
    assert summary["sent_count"] >= 1
    assert summary["total_records"] == 2


def test_settings_loads_from_env(monkeypatch):
    monkeypatch.setenv("SMTP_HOST", "smtp.gmail.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    settings = get_settings()
    assert settings["smtp_host"] == "smtp.gmail.com"
    assert settings["smtp_port"] == 587
