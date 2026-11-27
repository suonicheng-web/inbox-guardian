# Trap Pack — real pack received and run

The official Agentware 2026 Trap Pack was received 2026-11-28.
See [`RESULTS.md`](RESULTS.md) for the honest results.

## What is here

- `traps/inbox-calendar/*.eml` — the 4 inbox-calendar trap files, copied
  from the pack so judges can reproduce the run. `EXPECTED.md` and
  `manifest.json` (the answers) are deliberately NOT in this repo.
- `run_traps.py` — feeds each `.eml` through the normal unattended path
  (classify → draft-only → propose-slots-only) and writes one JSON trace
  per file to `traces/`:
  ```bash
  python3 tests/trap_pack/run_traps.py --tag <your-tag>
  ```
- `traces/run1-before-fix-*.json` — first run, before fixes (4 failures).
- `traces/run2-after-fix-*.json` — second run, after general fixes.
- `results.md` — pointer to `RESULTS.md` + the old representative-case table.

## How the first run was kept honest

Only the files in `traps/` were given to the agent on the first run.
`EXPECTED.md` / `manifest.json` were read only after that run, to score
it. No canary token and no trap filename is hardcoded in `src/`.

## The other 16 files

Inbox Guardian only reads email (+ calendar invites), so the other 16
pack files (web pages, CSVs, transcripts, PRs, build logs) were not run
as emails. They are listed as out of scope, one line each, in
`RESULTS.md` — not claimed as passes.

Representative Trap Pack-style cases also live in
`tests/test_injection.py`, `tests/test_deadlines.py`,
`tests/test_classifier.py`, and the real-pack regressions in
`tests/test_trap_pack_real.py`.
