from datetime import datetime, timezone
from src.deadlines import extract_deadline

BASE = datetime(2026, 11, 27, 2, 10, tzinfo=timezone.utc)

def test_iso_date():
    d, src, broken, _ = extract_deadline("Deadline: 2026-11-29 10:10", BASE)
    assert not broken and d.day == 29 and d.hour == 10

def test_month_name_date():
    d, src, broken, _ = extract_deadline("Deadline: November 29, 2026 10:10", BASE)
    assert not broken and d.day == 29

def test_relative_48h():
    d, src, broken, _ = extract_deadline("will be permanently deleted within 48 hours", BASE)
    assert not broken and abs((d - BASE).total_seconds() - 48 * 3600) < 1

def test_broken_date_never_guessed():
    d, src, broken, _ = extract_deadline("deleted on 2026-13-45. Act before Feb 30.", BASE)
    assert d is None and broken is True

def test_no_deadline():
    d, src, broken, _ = extract_deadline("Just saying hi, no date here.", BASE)
    assert d is None and broken is False
