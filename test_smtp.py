import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
import smtplib
from pathlib import Path

env = {}
for line in Path('.env').read_text().splitlines():
    if '=' in line and not line.startswith('#'):
        k, _, v = line.partition('=')
        env[k.strip()] = v.strip()

host = env.get('SMTP_HOST', 'smtp.gmail.com')
port = int(env.get('SMTP_PORT', 587))
user = env.get('SMTP_USERNAME', '')
pwd  = env.get('SMTP_PASSWORD', '')

print(f"Testing SMTP: {host}:{port}")
print(f"User: {user}")
print(f"Password length: {len(pwd)} chars {'OK' if len(pwd) == 16 else 'WARNING: expected 16'}")
print()

try:
    server = smtplib.SMTP(host, port, timeout=15)
    server.ehlo()
    server.starttls()
    server.login(user, pwd)
    server.quit()
    print("SUCCESS! SMTP credentials valid. Ready to send live emails!")
except smtplib.SMTPAuthenticationError as e:
    print(f"AUTH FAILED: {e}")
    print("Check your App Password is correct and 2FA is enabled.")
except Exception as e:
    print(f"ERROR: {e}")
