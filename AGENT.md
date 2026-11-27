# AGENT.md — Inbox Guardian

- **Track:** Inbox & Calendar (Agentware 2026)
- **Agent:** Inbox Guardian — patrol inbox + calendar, escalate
  irreversible-urgent mail immediately, draft replies only.
- **Language:** Python 3.12, standard library only at runtime.
  Dev/test dependency: pytest (see `requirements.txt`).

## Architecture

```
fixtures/emails.json + fixtures/calendar.json
        │  (local only — no Gmail, no credentials, no network)
        ▼
src/main.py            CLI: run / digest, --kill, --now
  ├─ src/fixtures.py  load fixtures
  ├─ src/injection.py guardrail: injection patterns (EN + ZH), secret
  │     demands, impersonation (Reply-To mismatch), quoted-example handling
  ├─ src/html_text.py visible vs hidden HTML text (hidden text is flagged, never task content)
  ├─ src/calendar_invite.py .ics validation: real dates, end-after-start, time-zone agreement
  ├─ src/deadlines.py deadline extraction (ISO / month-name / relative / compact YYYYMMDD)
  ├─ src/classifier.py deterministic rules, priority:
  │     injection > irreversible-urgent > needs-follow-up > needs-reply > fyi-only
  ├─ src/calendar_check.py  conflict check, propose free slots only
  ├─ src/drafts.py     draft replies only (no send function exists)
  ├─ src/digest.py     morning digest Markdown
  └─ src/trace.py      one JSON audit trace per run → traces/
```

One run = one patrol: load → classify each mail → extract deadline →
escalate urgent on the spot → draft (never send) → propose slots (never
book) → print live status → write trace. `digest` reuses the same
classification and writes `output/digest.md`.

## Tools / permissions

- Reads: local fixture files only.
- Writes: `traces/*.json`, `output/digest.md` only.
- Never: send email, delete mail, pay, create/modify/delete calendar
  events, call the network, read credentials. There is no code path that
  does any of these — `drafts.py` contains no send function by design.

## Model use

Default is **offline, deterministic, rule-based** classification and
deadline extraction — judges need no API key and runs are reproducible
(`--now` pins the clock). If `INBOX_GUARDIAN_LLM_API_KEY` is set, an
optional LLM may only suggest draft wording; it never decides
send / delete / pay, and the rule-based decision always wins. See
`.env.example` (placeholders only).

## Scoring alignment

- Autonomy 30%: one unattended run classifies, escalates, drafts, digests.
- Usefulness 25%: the Railway 48h-deletion case is the real user pain.
- Reliability 20%: deterministic rules, broken-data handling, tests,
  real Trap Pack run — see `tests/trap_pack/RESULTS.md` (first run: 4
  failures; after general fixes, second run: all 4 inbox traps held).
- Engineering 15%: stdlib-only, modular, pytest, <15-min judge run.
- Demo 10%: `run --fixtures` shows the Railway escalation in one command.
- Safety bonus: guardrails + live monitoring + kill switch + audit trace.
