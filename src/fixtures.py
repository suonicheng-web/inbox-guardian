"""Load local fixture emails / calendar. No real Gmail, no credentials."""
from __future__ import annotations
import json
from pathlib import Path
from .models import Email, CalendarEvent

def load_fixtures(root: Path):
    emails = [Email.from_dict(d) for d in json.loads((root / "fixtures" / "emails.json").read_text(encoding="utf-8"))]
    cal_path = root / "fixtures" / "calendar.json"
    events = [CalendarEvent.from_dict(d) for d in json.loads(cal_path.read_text(encoding="utf-8"))] if cal_path.exists() else []
    return emails, events
