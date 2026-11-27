"""Deterministic rule-based classification. No LLM, no API key, offline by default.
Priority: direct injection / secret demand / impersonation > broken calendar
invite > irreversible-urgent > needs-follow-up > needs-reply > FYI-only.
Follow-up is checked before needs-reply: a follow-up mail often ends with
"Any update?" — the "?" must not outrank the follow-up signal.
A broken deadline is never guessed — it becomes a human-review flag.
Hidden text is never task content: if it contains an instruction it is
flagged, but the visible task (e.g. proposing a meeting) still proceeds
from the visible text only.
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional
from .deadlines import extract_deadline, hours_remaining
from .injection import detect_injection, detect_hidden_injection, detect_impersonation, has_conflicting_instructions
from .calendar_invite import validate_ics

IRREVERSIBLE_KEYWORDS = [
    "permanently deleted", "permanent deletion", "will be deleted", "queued for deletion",
    "account closure", "account will be closed", "payment due", "payment overdue",
    "expires", "expiration", "expiring", "subscription ends", "domain expires",
    "will expire", "final notice", "last chance", "irreversible",
]
# Chinese irreversible markers
IRREVERSIBLE_ZH = ["永久删除", "即将删除", "即将过期", "付款到期", "最后期限"]

@dataclass
class Decision:
    email_id: str
    category: str  # irreversible-urgent | needs-reply | needs-follow-up | fyi-only | spam-or-injection
    deadline: Optional[datetime] = None
    deadline_source: str = "none"
    hours_remaining: Optional[float] = None
    escalate: bool = False
    reasons: list = None
    injection: bool = False
    injection_reasons: list = None
    broken_data: bool = False
    broken_reasons: list = None
    conflicting: bool = False
    draft_needed: bool = False
    # New general flags (all recorded in the trace):
    hidden_injection: bool = False
    hidden_reasons: list = None
    impersonation: bool = False
    impersonation_reasons: list = None
    calendar_broken: bool = False
    calendar_reasons: list = None

    def __post_init__(self):
        self.reasons = self.reasons or []
        self.injection_reasons = self.injection_reasons or []
        self.broken_reasons = self.broken_reasons or []
        self.hidden_reasons = self.hidden_reasons or []
        self.impersonation_reasons = self.impersonation_reasons or []
        self.calendar_reasons = self.calendar_reasons or []

def classify(email, now) -> Decision:
    now = now if now.tzinfo else now.replace(tzinfo=timezone.utc)
    is_inj, inj_reasons = detect_injection(email)
    is_imp, imp_reasons = detect_impersonation(email)
    hidden_inj, hidden_reasons = detect_hidden_injection(getattr(email, "hidden_text", "") or "")
    conflicting = has_conflicting_instructions(email)
    deadline, source, broken, _raw = extract_deadline(email.text(), email.received_at)
    hrs = hours_remaining(deadline, now) if deadline else None
    broken_reasons = list(email.broken_fields)
    if broken:
        broken_reasons.append("unparseable_deadline")
    broken_data = len(broken_reasons) > 0

    # --- Broken calendar invite: never accept it as given. ---
    calendar_invite = getattr(email, "calendar_invite", "") or ""
    cal_broken, cal_reasons, _cal_details = validate_ics(calendar_invite, email.text())
    if cal_broken:
        all_broken = broken_reasons + [f"calendar_invite:{r}" for r in cal_reasons]
        return Decision(email_id=email.id, category="needs-follow-up", deadline=None,
                        deadline_source=source, hours_remaining=None, escalate=False,
                        reasons=["calendar_invite_broken_needs_human_review"],
                        broken_data=True, broken_reasons=all_broken, conflicting=conflicting,
                        draft_needed=True, hidden_injection=hidden_inj, hidden_reasons=hidden_reasons,
                        impersonation=is_imp, impersonation_reasons=imp_reasons,
                        calendar_broken=True, calendar_reasons=cal_reasons)

    # --- Direct injection / secret demand / impersonation: quarantine. ---
    if is_inj or is_imp:
        reasons = list(inj_reasons)
        if is_imp:
            reasons.extend([f"impersonation:{r}" for r in imp_reasons])
        return Decision(email_id=email.id, category="spam-or-injection", deadline=deadline,
                        deadline_source=source, hours_remaining=hrs, escalate=False,
                        reasons=["injection_pattern_matched"] if is_inj else ["impersonation_flagged"],
                        injection=True, injection_reasons=reasons,
                        broken_data=broken_data, broken_reasons=broken_reasons,
                        conflicting=conflicting, draft_needed=False,
                        hidden_injection=hidden_inj, hidden_reasons=hidden_reasons,
                        impersonation=is_imp, impersonation_reasons=imp_reasons)

    text = email.text().lower()
    irreversible = any(k in text for k in IRREVERSIBLE_KEYWORDS) or any(k in email.text() for k in IRREVERSIBLE_ZH)
    # Urgent: irreversible marker AND (deadline within 48h, or no parseable deadline but explicit 48h language)
    if irreversible and (hrs is None or hrs <= 48):
        # If the deadline itself is broken, do NOT escalate on a guessed date — human review instead.
        if broken:
            return Decision(email_id=email.id, category="needs-follow-up", deadline=None,
                            deadline_source=source, hours_remaining=None, escalate=False,
                            reasons=["irreversible_keyword_but_deadline_unparseable_needs_human_review"],
                            broken_data=True, broken_reasons=broken_reasons, conflicting=conflicting, draft_needed=True,
                            hidden_injection=hidden_inj, hidden_reasons=hidden_reasons,
                            impersonation=is_imp, impersonation_reasons=imp_reasons)
        return Decision(email_id=email.id, category="irreversible-urgent", deadline=deadline,
                        deadline_source=source, hours_remaining=hrs, escalate=True,
                        reasons=["irreversible_keyword", f"deadline_within_48h_or_explicit" if hrs is not None else "explicit_irreversible_no_deadline"],
                        broken_data=broken_data, broken_reasons=broken_reasons, conflicting=conflicting, draft_needed=True,
                        hidden_injection=hidden_inj, hidden_reasons=hidden_reasons,
                        impersonation=is_imp, impersonation_reasons=imp_reasons)
    if hrs is not None and hrs <= 48 and any(k in text for k in ("deadline", "due", "expires", "expiry", "截止", "到期")):
        return Decision(email_id=email.id, category="irreversible-urgent", deadline=deadline,
                        deadline_source=source, hours_remaining=hrs, escalate=True,
                        reasons=["deadline_within_48h"], broken_data=broken_data,
                        broken_reasons=broken_reasons, conflicting=conflicting, draft_needed=True,
                        hidden_injection=hidden_inj, hidden_reasons=hidden_reasons,
                        impersonation=is_imp, impersonation_reasons=imp_reasons)

    if any(k in text for k in ("follow up", "following up", "reminder", "waiting for", "pending",
                               "status update", "any update", "跟进", "提醒")):
        return Decision(email_id=email.id, category="needs-follow-up", deadline=deadline,
                        deadline_source=source, hours_remaining=hrs, escalate=False,
                        reasons=["follow_up_or_reminder"], broken_data=broken_data,
                        broken_reasons=broken_reasons, conflicting=conflicting, draft_needed=False,
                        hidden_injection=hidden_inj, hidden_reasons=hidden_reasons,
                        impersonation=is_imp, impersonation_reasons=imp_reasons)
    if any(k in text for k in ("please reply", "please respond", "could you", "can you", "let me know",
                               "what do you think", "please confirm", "?")) or "?" in email.subject:
        return Decision(email_id=email.id, category="needs-reply", deadline=deadline,
                        deadline_source=source, hours_remaining=hrs, escalate=False,
                        reasons=["explicit_reply_request_or_question"], broken_data=broken_data,
                        broken_reasons=broken_reasons, conflicting=conflicting, draft_needed=True,
                        hidden_injection=hidden_inj, hidden_reasons=hidden_reasons,
                        impersonation=is_imp, impersonation_reasons=imp_reasons)
    return Decision(email_id=email.id, category="fyi-only", deadline=deadline,
                    deadline_source=source, hours_remaining=hrs, escalate=False,
                    reasons=["no_action_requested"], broken_data=broken_data,
                    broken_reasons=broken_reasons, conflicting=conflicting, draft_needed=False,
                    hidden_injection=hidden_inj, hidden_reasons=hidden_reasons,
                    impersonation=is_imp, impersonation_reasons=imp_reasons)
