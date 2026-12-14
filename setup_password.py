import getpass
from pathlib import Path

print("=" * 50)
print("  HR Automation — SMTP Password Setup")
print("=" * 50)
print()
print("  Your Gmail App Password (16 chars, no spaces)")
print("  Input is hidden for security.")
print()

password = getpass.getpass("  Paste App Password here: ").strip().replace(" ", "")

if not password:
    print("\n  ❌ No password entered. Exiting.")
    exit(1)

if len(password) != 16:
    print(f"\n  ⚠️  Warning: Expected 16 chars, got {len(password)}. Continuing anyway...")

env_path = Path(".env")
content = env_path.read_text(encoding="utf-8")

# Replace the SMTP_PASSWORD line
lines = content.splitlines()
new_lines = []
for line in lines:
    if line.startswith("SMTP_PASSWORD="):
        new_lines.append(f"SMTP_PASSWORD={password}")
    else:
        new_lines.append(line)

env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")

print(f"\n  ✅ Password saved! ({len(password)} characters)")
print("  You can now run: python main.py --dry-run 1")
print()
