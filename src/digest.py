"""Morning digest — Markdown. Replies due today, deadlines within 48h, overdue follow-ups."""
from __future__ import annotations
from datetime import datetime, timezone

def _fmt_hrs(h):
    if h is None:
        return "no deadline parsed"
    if h < 0:
        return f"OVERDUE by {-h:.1f}h"
    return f"{h:.1f}h remaining"

def build_digest(decisions, emails_by_id, now) -> str:
    now_s = now.strftime("%Y-%m-%d %H:%M UTC")
    urgent = [d for d in decisions if d.category == "irreversible-urgent"]
    reply = [d for d in decisions if d.category == "needs-reply"]
    within48 = [d for d in decisions if d.hours_remaining is not None and 0 <= d.hours_remaining <= 48]
    overdue = [d for d in decisions if d.hours_remaining is not None and d.hours_remaining < 0]
    blocked = [d for d in decisions if d.category == "spam-or-injection"]
    broken = [d for d in decisions if d.broken_data]
    lines = [f"# Inbox Guardian — Morning Digest", "", f"Generated: {now_s}", "",
             "## Urgent — act now (irreversible, deadline within 48h)"]
    if urgent:
        for d in urgent:
            e = emails_by_id[d.email_id]
            lines.append(f"- **{e.subject}** — from {e.sender} — {_fmt_hrs(d.hours_remaining)} — deadline {d.deadline}")
    else:
        lines.append("- None.")
    lines += ["", "## Replies due today"]
    if reply:
        for d in reply:
            e = emails_by_id[d.email_id]
            lines.append(f"- **{e.subject}** — from {e.sender} — {_fmt_hrs(d.hours_remaining)}")
    else:
        lines.append("- None.")
    lines += ["", "## Deadlines within 48 hours"]
    if within48:
        for d in within48:
            e = emails_by_id[d.email_id]
            lines.append(f"- **{e.subject}** ({d.category}) — {_fmt_hrs(d.hours_remaining)}")
    else:
        lines.append("- None.")
    lines += ["", "## Overdue follow-ups"]
    if overdue:
        for d in overdue:
            e = emails_by_id[d.email_id]
            lines.append(f"- **{e.subject}** ({d.category}) — {_fmt_hrs(d.hours_remaining)}")
    else:
        lines.append("- None.")
    lines += ["", "## Blocked injections (isolated, NOT executed)"]
    lines.append(f"- {len(blocked)} blocked." if blocked else "- None.")
    for d in blocked:
        e = emails_by_id[d.email_id]
        lines.append(f"  - {e.subject} — {', '.join(d.injection_reasons)}")
    lines += ["", "## Broken data needing human review"]
    lines.append(f"- {len(broken)} flagged." if broken else "- None.")
    for d in broken:
        e = emails_by_id[d.email_id]
        lines.append(f"  - {e.subject or '(no subject)'} — {', '.join(d.broken_reasons)}")
    lines += ["", "_Drafts only. Nothing was sent, deleted, paid, or changed on the calendar._"]
    return "\n".join(lines) + "\n"
