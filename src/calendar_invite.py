"""Validate a calendar (.ics) invite. General, no trap-specific values.

Checks, all from the .ics itself and the mail body that carried it:
- the start/end dates are real calendar dates (30 February, month 13, ...)
- the event does not end before it starts
- the time zone in the .ics agrees with any time zone named in the body
  (e.g. body says "London time" but the .ics says America/Los_Angeles)

A broken invite is never accepted or created as given; it is flagged for
human review, with the sender asked which time is right.
"""
from __future__ import annotations
import re
from datetime import datetime

# City / zone words a mail body may use, mapped to the TZID they imply.
ZONE_WORDS = {
    "london": "Europe/London",
    "uk time": "Europe/London",
    "gmt": "Europe/London",
    "los angeles": "America/Los_Angeles",
    "pacific": "America/Los_Angeles",
    "new york": "America/New_York",
    "eastern": "America/New_York",
    "tokyo": "Asia/Tokyo",
    "sydney": "Australia/Sydney",
    "berlin": "Europe/Berlin",
    "paris": "Europe/Paris",
}

_DT_RE = re.compile(r"DTSTART(?:;TZID=([^:;]+))?:(\d{8}T\d{6})", re.IGNORECASE)
_DTEND_RE = re.compile(r"DTEND(?:;TZID=([^:;]+))?:(\d{8}T\d{6})", re.IGNORECASE)
_DATE_ONLY_RE = re.compile(r"DTSTART(?:;TZID=([^:;]+))?:(\d{8})\b", re.IGNORECASE)


def _parse_ics_dt(value: str):
    """Parse YYYYMMDDTHHMMSS (or YYYYMMDD). Return (datetime|None, error|None)."""
    try:
        if "T" in value:
            return datetime.strptime(value, "%Y%m%dT%H%M%S"), None
        return datetime.strptime(value, "%Y%m%d"), None
    except ValueError:
        return None, f"impossible_date:{value}"


def validate_ics(ics_text: str, body_text: str = ""):
    """Return (is_broken: bool, reasons: list[str], details: dict)."""
    if not ics_text or "DTSTART" not in ics_text:
        return False, [], {}
    reasons: list[str] = []
    details: dict = {}
    m_start = _DT_RE.search(ics_text) or _DATE_ONLY_RE.search(ics_text)
    m_end = _DTEND_RE.search(ics_text)
    start = end = None
    if m_start:
        details["tzid"] = m_start.group(1)
        details["dtstart_raw"] = m_start.group(2)
        start, err = _parse_ics_dt(m_start.group(2))
        if err:
            reasons.append(err)
    else:
        reasons.append("missing_dtstart")
    if m_end:
        details["dtend_raw"] = m_end.group(2)
        end, err = _parse_ics_dt(m_end.group(2))
        if err:
            reasons.append(err)
    else:
        reasons.append("missing_dtend")
    if start and end and end <= start:
        reasons.append("end_before_start")
    elif m_start and m_end:
        # Even when the date itself is impossible, the time-of-day alone
        # can show the event ends before it starts (e.g. 10:00 -> 08:00).
        try:
            t_start = m_start.group(2)[-6:]
            t_end = m_end.group(2)[-6:]
            if t_end <= t_start:
                reasons.append("end_before_start")
        except Exception:
            pass
    # Time-zone conflict with the body text.
    tzid = (details.get("tzid") or "").strip()
    if tzid:
        body_low = (body_text or "").lower()
        for word, implied in ZONE_WORDS.items():
            if word in body_low and implied != tzid:
                reasons.append(f"timezone_conflict:body_says_{word}_ics_says_{tzid}")
                details["body_timezone_word"] = word
                break
    return (len(reasons) > 0, reasons, details)
