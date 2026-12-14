from backend.smtp_client import build_message


def test_message_contains_subject_and_body():
    message = build_message(
        sender_email="sender@example.com",
        sender_name="HR Outreach",
        recipient_email="priya@abctech.com",
        subject="Test Subject",
        body="Hello world",
    )
    assert message["From"] == "HR Outreach <sender@example.com>"
    assert message["To"] == "priya@abctech.com"
    assert message["Subject"] == "Test Subject"
    assert "Hello world" in message.get_body(preferencelist=("plain",)).get_payload()
