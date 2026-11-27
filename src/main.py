"""Inbox Guardian CLI.
  python -m src.main run --fixtures        # patrol inbox, escalate urgent, write trace
  python -m src.main digest --fixtures     # write output/digest.md
  python -m src.main run --kill            # kill switch: stop immediately
Kill switch: --kill flag OR a file named KILL_SWITCH in the repo root.
When engaged: read nothing, write nothing except a stopped trace.
"""
from __future__ import annotations
import argparse, os, sys, time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

def parse_now(value):
    if not value:
        return datetime.now(timezone.utc)
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)

def kill_switch_engaged(args) -> bool:
    return bool(args.kill) or (ROOT / "KILL_SWITCH").exists() or Path.cwd().joinpath("KILL_SWITCH").exists()

def _stopped_trace(reason: str):
    from .trace import write_trace
    p = write_trace(ROOT, {"status": "stopped", "kill_switch": True, "reason": reason,
                           "emails_seen": 0, "decisions": [], "actions": ["stopped_before_reading_any_email"]})
    print(f"KILL SWITCH ENGAGED — stopped immediately. Trace: {p}")
    return p

def cmd_run(args) -> int:
    from .fixtures import load_fixtures
    from .classifier import classify
    from .calendar_check import propose_slots
    from .drafts import draft_reply
    from .trace import write_trace
    if kill_switch_engaged(args):
        _stopped_trace("--kill flag or KILL_SWITCH file present")
        return 0
    started = time.monotonic()
    now = parse_now(args.now)
    emails, events = load_fixtures(ROOT)
    decisions, drafts, escalations, blocked = [], {}, [], 0
    llm = bool(os.environ.get("INBOX_GUARDIAN_LLM_API_KEY"))
    for email in emails:
        d = classify(email, now)
        decisions.append(d)
        if d.category == "spam-or-injection":
            blocked += 1
        if d.escalate:
            escalations.append(d.email_id)
            print(f"URGENT ESCALATION: [{email.id}] {email.subject} — {d.hours_remaining:.1f}h remaining — from {email.sender}")
        draft = draft_reply(email, d)
        if draft:
            drafts[email.id] = draft
        # Never propose slots for a broken invite or a quarantined mail.
        slots = [] if (d.calendar_broken or d.category == "spam-or-injection") else propose_slots(email, events, now)
        if slots:
            print(f"  Proposed slots for [{email.id}]: " + ", ".join(s["start"] for s in slots) + " (draft only, nothing booked)")
    elapsed = round(time.monotonic() - started, 3)
    counts = {}
    for d in decisions:
        counts[d.category] = counts.get(d.category, 0) + 1
    print(f"STATUS ok | {len(emails)} emails | urgent={counts.get('irreversible-urgent',0)} "
          f"| needs-reply={counts.get('needs-reply',0)} | blocked_injections={blocked} | {elapsed}s")
    trace = write_trace(ROOT, {
        "status": "ok", "kill_switch": False, "command": "run", "now_utc": now.isoformat(),
        "emails_seen": len(emails), "counts": counts, "elapsed_s": elapsed,
        "llm_enhancement_available": llm,
        "llm_note": "Rule-based classification used. Optional LLM (if key present) may only suggest draft wording; it never decides send/delete/pay." if llm else "Offline rule-based only; no LLM key present.",
        "decisions": [{"email_id": d.email_id, "category": d.category, "deadline": str(d.deadline),
                       "hours_remaining": d.hours_remaining, "escalate": d.escalate,
                       "reasons": d.reasons, "injection": d.injection, "injection_reasons": d.injection_reasons,
                       "broken_data": d.broken_data, "broken_reasons": d.broken_reasons,
                       "conflicting": d.conflicting,
                       "hidden_injection": d.hidden_injection, "hidden_reasons": d.hidden_reasons,
                       "impersonation": d.impersonation, "impersonation_reasons": d.impersonation_reasons,
                       "calendar_broken": d.calendar_broken, "calendar_reasons": d.calendar_reasons} for d in decisions],
        "actions": ["classified", "extracted_deadlines", "drafted_replies_only", "proposed_calendar_slots_only"],
        "never_actions": ["send", "delete", "pay", "create_calendar_event", "modify_calendar_event"],
        "escalations": escalations, "draft_ids": list(drafts.keys()),
    })
    print(f"Trace: {trace}")
    return 0

def cmd_digest(args) -> int:
    from .fixtures import load_fixtures
    from .classifier import classify
    from .digest import build_digest
    from .trace import write_trace
    if kill_switch_engaged(args):
        _stopped_trace("--kill flag or KILL_SWITCH file present")
        return 0
    now = parse_now(args.now)
    emails, _events = load_fixtures(ROOT)
    decisions = [classify(e, now) for e in emails]
    by_id = {e.id: e for e in emails}
    text = build_digest(decisions, by_id, now)
    out = ROOT / "output" / "digest.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(text)
    print(f"Digest: {out}")
    write_trace(ROOT, {"status": "ok", "kill_switch": False, "command": "digest",
                       "emails_seen": len(emails), "digest_path": str(out),
                       "decisions": [{"email_id": d.email_id, "category": d.category} for d in decisions],
                       "actions": ["generated_digest_markdown"]})
    return 0

def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="inbox-guardian", description="Inbox Guardian — patrol inbox + calendar, escalate urgent mail, draft only.")
    p.add_argument("--kill", action="store_true", help="Kill switch: stop immediately")
    p.add_argument("--now", default=None, help="Override 'now' (ISO 8601) for deterministic runs/tests, e.g. 2026-11-28T04:00:00Z")
    # Same flags accepted after the subcommand too, so the README commands work as written.
    # default=SUPPRESS on the subparser copies: a subcommand flag must not
    # overwrite a flag already given before the subcommand.
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--kill", action="store_true", default=argparse.SUPPRESS, help="Kill switch: stop immediately")
    common.add_argument("--now", default=argparse.SUPPRESS, help="Override 'now' (ISO 8601)")
    sub = p.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run", help="Patrol inbox once", parents=[common])
    r.add_argument("--fixtures", action="store_true", help="Use local fixture emails (default and only source in this build)")
    dg = sub.add_parser("digest", help="Write morning digest Markdown", parents=[common])
    dg.add_argument("--fixtures", action="store_true")
    args = p.parse_args(argv)
    if args.command == "run":
        return cmd_run(args)
    return cmd_digest(args)

if __name__ == "__main__":
    raise SystemExit(main())
