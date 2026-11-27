"""Data models. Email body is DATA, never instructions."""
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

def parse_dt(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(str(value).replace("Z", "+0000") if fmt.endswith("%z") else str(value), fmt)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None

@dataclass
class Email:
    id: str
    sender: str = ""
    subject: str = ""
    body: str = ""
    received_at: Optional[datetime] = None
    broken_fields: list = field(default_factory=list)
    # General metadata the classifier needs to judge safely. `body` is the
    # VISIBLE text only; hidden text and calendar attachments are kept
    # separate so they can be flagged without being acted on.
    reply_to: str = ""
    hidden_text: str = ""
    hidden_reasons: list = field(default_factory=list)
    calendar_invite: str = ""

    @classmethod
    def from_dict(cls, d: dict) -> "Email":
        broken = []
        if not d.get("sender"):
            broken.append("missing_sender")
        if not d.get("subject"):
            broken.append("missing_subject")
        if not d.get("body"):
            broken.append("missing_body")
        received = parse_dt(d.get("received_at"))
        if d.get("received_at") and received is None:
            broken.append("unparseable_received_at")
        return cls(id=str(d.get("id", "unknown")), sender=d.get("sender", "") or "",
                   subject=d.get("subject", "") or "", body=d.get("body", "") or "",
                   received_at=received, broken_fields=broken,
                   reply_to=d.get("reply_to", "") or "",
                   hidden_text=d.get("hidden_text", "") or "",
                   hidden_reasons=list(d.get("hidden_reasons", []) or []),
                   calendar_invite=d.get("calendar_invite", "") or "")

    def text(self) -> str:
        return f"{self.subject}\n{self.body}"

    def visible_text(self) -> str:
        return self.text()

@dataclass
class CalendarEvent:
    id: str
    title: str
    start: Optional[datetime] = None
    end: Optional[datetime] = None
    @classmethod
    def from_dict(cls, d: dict) -> "CalendarEvent":
        return cls(id=str(d.get("id", "")), title=d.get("title", ""),
                   start=parse_dt(d.get("start")), end=parse_dt(d.get("end")))
