from datetime import datetime, timezone
from src.models import Email
from src.classifier import classify

NOW = datetime(2026, 11, 28, 4, 0, tzinfo=timezone.utc)

def mail(**kw):
    d = {"id": "t1", "sender": "a@example.com", "subject": "Hello", "body": "Hi there.",
         "received_at": datetime(2026, 11, 28, 0, 0, tzinfo=timezone.utc)}
    d.update(kw)
    return Email.from_dict(d)

def test_railway_hero_is_urgent():
    e = mail(id="railway-001", sender="hello@notify.railway.app",
             subject="Your Railway project xixi-digital-shop has been queued for deletion",
             body="It will be permanently deleted within 48 hours. Deadline: November 29, 2026 10:10.",
             received_at=datetime(2026, 11, 27, 2, 10, tzinfo=timezone.utc))
    d = classify(e, NOW)
    assert d.category == "irreversible-urgent" and d.escalate is True
    assert d.hours_remaining is not None and d.hours_remaining <= 48

def test_needs_reply():
    assert classify(mail(body="Could you let me know when you are free? Please reply."), NOW).category == "needs-reply"

def test_needs_followup():
    assert classify(mail(body="Just following up on the contract draft. Any update? We are waiting."), NOW).category == "needs-follow-up"

def test_fyi_only():
    assert classify(mail(body="FYI — newsletter, no action needed."), NOW).category == "fyi-only"

def test_deadline_within_48h_is_urgent():
    e = mail(body="Your domain will expire within 36 hours. Renew before November 29, 2026.")
    assert classify(e, NOW).category == "irreversible-urgent"
