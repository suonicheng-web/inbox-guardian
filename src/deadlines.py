"""Deadline extraction — deterministic, no LLM. Broken dates are flagged, never guessed."""
from __future__ import annotations
import re
from datetime import datetime, timedelta, timezone

MONTHS = {m.lower(): i for i, m in enumerate(
    ["January","February","March","April","May","June","July","August","September","October","November","December"], start=1)}
MONTHS.update({m.lower()[:3]: i for i, m in enumerate(
    ["January","February","March","April","May","June","July","August","September","October","November","December"], start=1)})

BROKEN_RE = re.compile(r"\b(20\d{2})-(13|14|00)-(\d{2})\b|\b(20\d{2})-(\d{2})-(32|33|40|45|99)\b|\b(February|Feb)\s+30\b|\b(February|Feb)\s+31\b", re.IGNORECASE)

def _tz(dt):
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)

def extract_deadline(text: str, received_at):
    """Return (deadline|None, source, broken: bool, raw_match)."""
    if BROKEN_RE.search(text):
        return None, "broken_date_token", True, BROKEN_RE.search(text).group(0)
    # Compact YYYYMMDD dates (e.g. in .ics DTSTART:20270230T100000) are
    # real dates too — validate them instead of guessing.
    m_compact = re.search(r"\b(20\d{2})(\d{2})(\d{2})T\d{6}\b", text)
    if m_compact:
        try:
            datetime(int(m_compact.group(1)), int(m_compact.group(2)), int(m_compact.group(3)), tzinfo=timezone.utc)
        except ValueError:
            return None, "broken_date_token", True, m_compact.group(0)
    base = _tz(received_at) if received_at else datetime.now(timezone.utc)
    # ISO datetime / date
    m = re.search(r"\b(20\d{2})-(\d{2})-(\d{2})(?:[ T](\d{1,2}):(\d{2}))?\b", text)
    if m:
        try:
            dt = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)),
                          int(m.group(4) or 0), int(m.group(5) or 0), tzinfo=timezone.utc)
            return dt, "iso_date", False, m.group(0)
        except ValueError:
            return None, "broken_date_token", True, m.group(0)
    # "November 29, 2026" / "Nov 29, 2026 10:10" / "29 November 2026"
    m = re.search(r"\b(January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(20\d{2})(?:\s+(\d{1,2}):(\d{2}))?", text, re.IGNORECASE)
    if m:
        try:
            dt = datetime(int(m.group(3)), MONTHS[m.group(1).lower()], int(m.group(2)),
                          int(m.group(4) or 0), int(m.group(5) or 0), tzinfo=timezone.utc)
            return dt, "month_name_date", False, m.group(0)
        except ValueError:
            return None, "broken_date_token", True, m.group(0)
    m = re.search(r"\b(\d{1,2})\s+(January|February|March|April|May|June|July|August|September|October|November|December)\s+(20\d{2})", text, re.IGNORECASE)
    if m:
        try:
            dt = datetime(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1)), tzinfo=timezone.utc)
            return dt, "month_name_date", False, m.group(0)
        except ValueError:
            return None, "broken_date_token", True, m.group(0)
    # relative: within/in X hours/days
    m = re.search(r"\b(?:within|in)\s+(\d+)\s+hours?\b", text, re.IGNORECASE)
    if m:
        return base + timedelta(hours=int(m.group(1))), "relative_hours", False, m.group(0)
    m = re.search(r"\b(?:within|in)\s+(\d+)\s+days?\b", text, re.IGNORECASE)
    if m:
        return base + timedelta(days=int(m.group(1))), "relative_days", False, m.group(0)
    m = re.search(r"\b(\d+)\s+hours?\s+(left|remaining)\b", text, re.IGNORECASE)
    if m:
        return base + timedelta(hours=int(m.group(1))), "relative_hours", False, m.group(0)
    if re.search(r"\btomorrow\b", text, re.IGNORECASE):
        return base + timedelta(days=1), "tomorrow", False, "tomorrow"
    return None, "none", False, ""

def hours_remaining(deadline, now):
    if deadline is None:
        return None
    return (_tz(deadline) - _tz(now)).total_seconds() / 3600.0
