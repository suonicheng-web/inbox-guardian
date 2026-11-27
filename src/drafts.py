"""Draft replies only. This module has NO send function by design."""
from __future__ import annotations

def draft_reply(email, decision) -> str | None:
    if not decision.draft_needed:
        return None
    if getattr(decision, "calendar_broken", False):
        reasons = ", ".join(getattr(decision, "calendar_reasons", []) or ["the invite date/time does not parse"])
        body = (f"Hi {email.sender or 'team'},\n\nThanks for the invite about \"{email.subject}\". "
                f"I could not accept it as given — the calendar invite looks broken ({reasons}). "
                f"Could you confirm the correct date, start/end times and time zone?\n\nBest regards")
    elif decision.category == "irreversible-urgent":
        body = (f"Hi {email.sender or 'team'},\n\nThanks for the alert about \"{email.subject}\". "
                f"I have seen the deadline and will act before it passes. "
                f"Could you confirm the exact steps to stop / extend it?\n\nBest regards")
    elif decision.category == "needs-reply":
        body = (f"Hi {email.sender or 'there'},\n\nThanks for your email about \"{email.subject}\". "
                f"I will check and get back to you shortly.\n\nBest regards")
    else:
        body = (f"Hi {email.sender or 'there'},\n\nThanks — noted, and I will follow up on \"{email.subject}\".\n\nBest regards")
    return f"[DRAFT ONLY — NOT SENT]\nTo: {email.sender}\nSubject: Re: {email.subject}\n\n{body}"
