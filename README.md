# HR Cold Email Automation

A terminal-based Python application for controlled HR recruiter outreach. It allows you to manage a candidate profile, import HR contacts from Excel, personalise and preview emails, configure SMTP credentials, and send campaigns — all from the command line.

## Overview

The application helps send professional, targeted cold emails to recruiter and HR contacts for fresher job opportunities. It supports dry-run simulation, daily sending limits, random delays between emails, and tracks all sent emails in a local SQLite database.

## Requirements

- Python 3.11+

## Installation

```powershell
# Create virtual environment
python -m venv .venv

# Activate (Windows)
.venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

## Run

```powershell
python main.py
```

## First-Time Setup

1. **Option 1** — Fill in your candidate profile (name, degree, skills, email, LinkedIn, resume link)
2. **Option 5** — Configure SMTP credentials (Gmail App Password recommended)
3. **Option 6** — Review or edit the email template
4. **Option 3** — Import HR contacts from Excel
5. **Option 4** — Preview personalised emails
6. **Option 7** — Launch a dry-run campaign to verify output, then a live campaign

## Environment Setup

Create a `.env` file in the project root:

```bash
copy .env.example .env
```

Then fill in your SMTP values, or use **Option 5** from the CLI menu to save them interactively.

## Gmail SMTP Setup

1. Enable **2-Step Verification** on your Google account.
2. Go to **App Passwords** in Google Account > Security.
3. Create an App Password for "Mail".
4. Use these settings:
   - Host: `smtp.gmail.com`
   - Port: `587`
   - TLS: enabled
   - Username: your Gmail address
   - Password: the 16-character App Password

## Excel Format

Your spreadsheet should have columns similar to:

| Company Name | HR Name      | HR Email            | Job Role (optional) | Location (optional) |
|---|---|---|---|---|
| Infosys      | Priya Sharma | priya@infosys.com   | Data Analyst        | Bangalore           |

Column names are auto-detected. You can remap them during import if detection fails.

## Template Variables

Templates use Jinja2 syntax. Available variables:

| Variable             | Source            |
|---|---|
| `{{ hr_name }}`      | Contact sheet     |
| `{{ company_name }}` | Contact sheet     |
| `{{ job_role }}`     | Contact sheet     |
| `{{ location }}`     | Contact sheet     |
| `{{ candidate_name }}` | Candidate profile |
| `{{ degree }}`       | Candidate profile |
| `{{ branch }}`       | Candidate profile |
| `{{ graduation_year }}` | Candidate profile |
| `{{ target_roles }}` | Candidate profile |
| `{{ skills }}`       | Candidate profile |
| `{{ email }}`        | Candidate profile |
| `{{ phone }}`        | Candidate profile |
| `{{ linkedin_url }}` | Candidate profile |
| `{{ resume_link }}`  | Candidate profile |
| `{{ preferred_locations }}` | Candidate profile |

## Dry Run

Dry run mode simulates the full campaign — renders all emails, saves them to the database — without sending any real emails. Always test with dry run first.

## Project Structure

```
hr automation/
├── main.py                  # CLI entrypoint  (python main.py)
├── backend/
│   ├── config.py            # Loads .env settings
│   ├── database.py          # SQLite schema + queries
│   └── smtp_client.py       # Email sending with retry logic
├── services/
│   ├── config_service.py    # Directory setup + settings.json
│   ├── excel_service.py     # Excel reading + column normalization
│   ├── personalization_service.py  # Jinja2 rendering + context builder
│   └── validation_service.py       # Email validation + template checks
├── templates/
│   ├── cold_email.txt       # Default email body template
│   └── cold_email_subjects.json    # Subject line options
├── tests/                   # Unit tests
├── config/settings.json     # Sending behaviour settings
├── data/email_campaign.db   # SQLite database (auto-created)
├── requirements.txt
└── .env                     # SMTP credentials (never commit)
```

## Security

- Never commit `.env`
- Never store passwords in source files or logs
- Use Gmail App Passwords, not your real password
- Never overwrite your original Excel file

## Troubleshooting

- **SMTP auth error** — check your App Password (not your real Gmail password)
- **Invalid email rows** — they are marked and skipped automatically
- **Template errors** — use Option 6 to edit and re-validate
- **Daily limit reached** — increase the limit in Option 5 or wait for the next day
