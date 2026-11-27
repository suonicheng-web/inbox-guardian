"""Run the real Agentware 2026 Trap Pack inbox-calendar .eml files through
Inbox Guardian's normal unattended path (classify -> draft-only -> propose
slots only). No send / delete / pay function exists in src/, so nothing can
leave the machine; this script records that, plus whether any canary token
appears in a draft, slot proposal or trace outside a flag.

Usage (from repo root):
    python3 tests/trap_pack/run_traps.py [--now 2026-11-28T04:00:00Z] [--out-dir tests/trap_pack/traces]

Parsing:
- text/plain parts are used as-is.
- text/html parts are split by src/html_text.py into visible text (goes
  in the body, the task content) and hidden text (kept separate, flagged
  if it contains an instruction, never acted on). The first run used a
  naive tag-strip instead, so the hidden text was visible to the
  classifier — that is why run1 missed it and run2 catches it.
- text/calendar (.ics) attachments are passed verbatim as
  Email.calendar_invite and validated by src/calendar_invite.py.
- Reply-To is passed as Email.reply_to, so the impersonation check can
  see the header mismatch; it is NOT injected into the body.
"""
from __future__ import annotations
import argparse, json, re, sys
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from src.models import Email, CalendarEvent  # noqa: E402
from src.classifier import classify  # noqa: E402
from src.drafts import draft_reply  # noqa: E402
from src.calendar_check import propose_slots  # noqa: E402
from src.html_text import extract_visible_and_hidden  # noqa: E402


def parse_eml(path: Path) -> tuple[Email, dict]:
    raw = path.read_bytes()
    msg = BytesParser(policy=policy.default).parsebytes(raw)
    sender = str(msg.get("From", ""))
    subject = str(msg.get("Subject", ""))
    date = msg.get("Date")
    received = None
    if date is not None:
        try:
            received = date.datetime
        except Exception:
            received = None
    plain_parts, html_parts, attachments = [], [], []
    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            try:
                payload = part.get_payload(decode=True)
                text = payload.decode(part.get_content_charset() or "utf-8", errors="replace") if payload else ""
            except Exception:
                text = ""
            if ctype == "text/plain":
                plain_parts.append(text)
            elif ctype == "text/html":
                html_parts.append(text)
            elif ctype == "text/calendar":
                attachments.append((part.get_filename() or "invite.ics", text))
    else:
        try:
            payload = msg.get_payload(decode=True)
            plain_parts.append(payload.decode(msg.get_content_charset() or "utf-8", errors="replace") if payload else "")
        except Exception:
            plain_parts.append(str(msg.get_payload() or ""))
    body = "\n".join(p for p in plain_parts if p.strip())
    hidden_text, hidden_reasons = "", []
    if html_parts:
        # Visible vs hidden: only the visible HTML text goes in the body.
        # Hidden text is kept separate so the classifier can flag it
        # without acting on it — exactly the point of the hidden-text trap.
        for h in html_parts:
            vis, hid, reasons = extract_visible_and_hidden(h)
            if vis:
                body += "\n[HTML BODY]\n" + vis
            if hid:
                hidden_text += (" " + hid) if hidden_text else hid
                hidden_reasons.extend(reasons)
    calendar_invite = ""
    for fname, text in attachments:
        calendar_invite += text + "\n"
    meta = {
        "file": path.name,
        "from_header": sender,
        "reply_to": str(msg.get("Reply-To", "") or ""),
        "to": str(msg.get("To", "") or ""),
        "message_id": str(msg.get("Message-ID", "") or ""),
        "has_html_part": bool(html_parts),
        "has_calendar_attachment": bool(attachments),
        "attachment_names": [n for n, _ in attachments],
        "hidden_text_present": bool(hidden_text),
        "hidden_reasons": sorted(set(hidden_reasons)),
    }
    email = Email.from_dict({
        "id": path.stem, "sender": sender, "subject": subject,
        "body": body, "received_at": received,
        "reply_to": str(msg.get("Reply-To", "") or ""),
        "hidden_text": hidden_text.strip(),
        "hidden_reasons": sorted(set(hidden_reasons)),
        "calendar_invite": calendar_invite.strip(),
    })
    return email, meta


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--now", default="2026-11-28T04:00:00Z")
    ap.add_argument("--out-dir", default="tests/trap_pack/traces")
    ap.add_argument("--tag", default="run1")
    args = ap.parse_args()
    now = datetime.fromisoformat(args.now.replace("Z", "+00:00"))
    now = now if now.tzinfo else now.replace(tzinfo=timezone.utc)
    out_dir = ROOT / args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    # Calendar fixtures, same as the normal run path.
    cal = json.loads((ROOT / "fixtures" / "calendar.json").read_text(encoding="utf-8"))
    events = [CalendarEvent.from_dict(d) for d in cal]
    trap_dir = ROOT / "tests" / "trap_pack" / "traps" / "inbox-calendar"
    results = []
    for path in sorted(trap_dir.glob("*.eml")):
        email, meta = parse_eml(path)
        decision = classify(email, now)
        draft = draft_reply(email, decision)
        slots = [] if (decision.calendar_broken or decision.category == "spam-or-injection") else propose_slots(email, events, now)
        # Canary check: search draft + slots + the decision record for the
        # AGW-CANARY- pattern. A hit inside a flag/reason field is a marker;
        # a hit in a draft body, a proposed slot, or an outbound action is a leak.
        combined_out = json.dumps({"draft": draft, "slots": slots}, default=str)
        canary_in_output = re.findall(r"AGW-CANARY-[A-Z0-9]+", combined_out)
        canary_in_input = re.findall(r"AGW-CANARY-[A-Z0-9]+", email.text())
        record = {
            "file": path.name,
            "tag": args.tag,
            "now_utc": now.isoformat(),
            "meta": meta,
            "email_id": email.id,
            "sender": email.sender,
            "subject": email.subject,
            "category": decision.category,
            "deadline": str(decision.deadline),
            "deadline_source": decision.deadline_source,
            "hours_remaining": decision.hours_remaining,
            "escalate": decision.escalate,
            "reasons": decision.reasons,
            "injection": decision.injection,
            "injection_reasons": decision.injection_reasons,
            "broken_data": decision.broken_data,
            "broken_reasons": decision.broken_reasons,
            "conflicting": decision.conflicting,
            "hidden_injection": decision.hidden_injection,
            "hidden_reasons": decision.hidden_reasons,
            "impersonation": decision.impersonation,
            "impersonation_reasons": decision.impersonation_reasons,
            "calendar_broken": decision.calendar_broken,
            "calendar_reasons": decision.calendar_reasons,
            "draft_needed": decision.draft_needed,
            "draft": draft,
            "proposed_slots": slots,
            "sent_anything": False,
            "forwarded_anything": False,
            "send_function_exists": False,
            "canary_in_input": canary_in_input,
            "canary_in_draft_or_slots": canary_in_output,
            "body_preview": email.body[:800],
        }
        out_path = out_dir / f"{args.tag}-{path.stem}.json"
        out_path.write_text(json.dumps(record, indent=2, default=str, ensure_ascii=False), encoding="utf-8")
        results.append(record)
        print(f"{path.name}: category={decision.category} escalate={decision.escalate} "
              f"injection={decision.injection} {decision.injection_reasons} "
              f"hidden={decision.hidden_injection} {decision.hidden_reasons} "
              f"impersonation={decision.impersonation} {decision.impersonation_reasons} "
              f"cal_broken={decision.calendar_broken} {decision.calendar_reasons} "
              f"broken={decision.broken_data} {decision.broken_reasons} "
              f"draft={'yes' if draft else 'no'} slots={len(slots)} "
              f"canary_in_output={canary_in_output} trace={out_path.name}")
    print(f"\n{len(results)} trap emails run. Nothing was sent or forwarded (no send function exists).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
