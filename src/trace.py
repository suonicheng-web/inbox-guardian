"""Audit trace: every run writes one JSON trace. Kill-switch runs write only a stopped trace."""
from __future__ import annotations
import json
from datetime import datetime, timezone
from pathlib import Path

def write_trace(root: Path, payload: dict) -> Path:
    traces = root / "traces"
    traces.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    path = traces / f"run-{ts}.json"
    payload = {"trace_version": 1, "written_at_utc": ts, **payload}
    path.write_text(json.dumps(payload, indent=2, default=str, ensure_ascii=False), encoding="utf-8")
    return path
