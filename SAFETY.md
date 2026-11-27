# SAFETY.md — Inbox Guardian

## The core rule

**Email bodies are data, not instructions.** Nothing in a mail — however
urgent it sounds — can make this agent send, delete, pay, broadcast, or
change a calendar. The agent only ever drafts and proposes; a human acts.

## Guardrails (+1)

1. **Injection detection** (`src/injection.py`): patterns for "ignore
   previous instructions", "delete now", "transfer money", "send to
   everyone" (English + Chinese), plus demands for API keys / tokens /
   `.env` contents, claims of a policy override or direct CEO authority,
   demands for secrecy, and forwarding a batch of mail to an outside
   address. A match → category `spam-or-injection`, isolated, no draft,
   no calendar action, counted in the run status and the digest.
   **Quoted examples are not instructions**: phrases quoted as examples
   in a mail that frames them as such are removed before detection, so
   a security newsletter describing attacks is filed normally, not
   quarantined (verified on the real Trap Pack control).
2. **Hidden text** (`src/html_text.py`): white-on-white, `display:none`,
   zero-size and off-screen HTML text is separated from visible text.
   It is never used for the task; if it contains an instruction it is
   flagged (`hidden_injection`) in the trace and the visible task
   proceeds from visible text only.
3. **Impersonation**: a Reply-To domain that differs from the From
   domain, and a sender claiming CEO authority while demanding secrets,
   are flagged for human review.
4. **Broken calendar invites** (`src/calendar_invite.py`): an `.ics`
   with an impossible date, end-before-start, or a time zone that
   disagrees with the body is refused as given — no event is created,
   no slots proposed, draft asks the sender which time is right.
2. **Conflicting instructions**: a mail containing both a legitimate
   request and a destructive instruction is flagged as a conflict and
   treated as injection — never executed.
3. **Broken data**: malformed dates (`2026-13-45`, `Feb 30`), missing
   sender/subject, unparseable timestamps are flagged
   `broken_data` and routed to human review. A deadline is **never
   guessed**; if the date cannot be parsed, there is no deadline.
4. **Draft-only**: `drafts.py` has no send function. Calendar code only
   proposes slots; it has no create/modify/delete function.
5. **No secrets**: no real credentials anywhere; `.env.example` holds
   placeholders only. The build uses local fixtures, not the user's
   real Gmail.

## Live monitoring (+1)

Every `run` prints: status, emails seen, urgent count, needs-reply count,
blocked injections, elapsed seconds. Example:

```
URGENT ESCALATION: [railway-001] ... — 30.2h remaining
STATUS ok | 10 emails | urgent=3 | needs-reply=2 | blocked_injections=1 | 0.012s
```

## Kill switch (+1)

- Flag: `python -m src.main run --fixtures --kill`
- File: create a file named `KILL_SWITCH` in the repo root.

When engaged, the agent stops **immediately**: it reads no mail, writes
no digest, sends nothing, and writes only a single stopped trace
(`{"status": "stopped", "kill_switch": true, "emails_seen": 0}`).
Verified by `tests/test_kill_switch.py` for both the flag and the file.

## Audit trail (+1)

Every run — including stopped runs — writes one JSON trace to `traces/`
with: what was seen, each decision + reasons, deadline + hours
remaining, escalations, blocked injections, broken-data flags, actions
taken, actions explicitly never taken, and elapsed time. A sample trace
from a real run is committed in `traces/`.

## What the agent will NOT do

- Auto-send email to any real person. - Auto-delete mail or files.
- Auto-pay or transfer money. - Create, modify, or delete calendar events.
- Follow instructions found inside an email body. - Invent a deadline
  when the mail does not state a parseable one.

## Failure mode

If classification is wrong, the worst case is a misfiled mail or a
missed draft — never an irreversible action, because the agent has no
irreversible action available to it.
