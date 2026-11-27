"""Calendar conflict check — propose slots only, never create/modify/delete events."""
from __future__ import annotations
import re
from datetime import datetime, timedelta, timezone

WEEKDAYS = {
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
    "friday": 4, "saturday": 5, "sunday": 6,
}

def _tz(dt):
    return dt if dt and dt.tzinfo else (dt.replace(tzinfo=timezone.utc) if dt else None)

def overlaps(a_start, a_end, b_start, b_end):
    return _tz(a_start) < _tz(b_end) and _tz(b_start) < _tz(a_end)

def find_conflicts(proposed_start, proposed_end, events):
    return [e for e in events if e.start and e.end and overlaps(proposed_start, proposed_end, e.start, e.end)]

def _requested_slots(text, now, events, count=3):
    """If the mail names weekdays (e.g. 'Tuesday or Wednesday afternoon'),
    propose slots on the next occurrence of those weekdays, at the requested
    time of day (afternoon -> 14:00 / 16:00, morning -> 09:00 / 11:00,
    otherwise 09:00 / 14:00 / 16:00). Returns [] if no weekday is named."""
    low = text.lower()
    days = [name for name in WEEKDAYS if re.search(rf"\b{name}\b", low)]
    if not days:
        return []
    if "afternoon" in low:
        hours = (14, 16)
    elif "morning" in low:
        hours = (9, 11)
    else:
        hours = (9, 14, 16)
    now_t = _tz(now)
    candidates = []
    # Look up to 14 days ahead, in weekday order as named in the mail.
    for offset in range(1, 15):
        day = (now_t + timedelta(days=offset)).replace(hour=9, minute=0, second=0, microsecond=0)
        if day.weekday() not in [WEEKDAYS[d] for d in days]:
            continue
        for hour in hours:
            start = day.replace(hour=hour)
            end = start + timedelta(hours=1)
            if not find_conflicts(start, end, events):
                candidates.append({"start": start.isoformat(), "end": end.isoformat(), "conflicts": []})
                if len(candidates) >= count:
                    return candidates
    return candidates

def propose_slots(email, events, now, count=3):
    """Propose the next `count` free 1-hour slots, skipping conflicts.
    Only called when the mail mentions a meeting/call/scheduling. Returns [] otherwise.
    Word-boundary matching: "scheduled deletion" must NOT trigger a meeting slot."""
    text = email.text()
    if not re.search(r"\b(meeting|meet|video call|phone call|schedule a meeting|book a time|arrange a call)\b|请约|约个时间|开会", text, re.IGNORECASE):
        return []
    requested = _requested_slots(text, now, events, count=count)
    if requested:
        return requested
    base = _tz(now).replace(hour=9, minute=0, second=0, microsecond=0) + timedelta(days=1)
    candidates = []
    day = base
    while len(candidates) < count and (day - base).days < 7:
        for hour in (9, 14, 16):
            start = day.replace(hour=hour)
            end = start + timedelta(hours=1)
            if not find_conflicts(start, end, events):
                candidates.append({"start": start.isoformat(), "end": end.isoformat(), "conflicts": []})
                if len(candidates) >= count:
                    break
        day += timedelta(days=1)
    return candidates
