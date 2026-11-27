import json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

def test_kill_flag_stops_immediately(tmp_path, monkeypatch):
    # Run with --kill: must print KILL SWITCH, write a stopped trace, read no mail.
    before = {p.name for p in (ROOT / "traces").glob("*.json")}
    r = subprocess.run([sys.executable, "-m", "src.main", "--kill", "run", "--fixtures"],
                       cwd=ROOT, capture_output=True, text=True, timeout=30)
    assert r.returncode == 0
    assert "KILL SWITCH" in r.stdout
    assert "URGENT" not in r.stdout
    after = {p.name for p in (ROOT / "traces").glob("*.json")}
    new = after - before
    assert len(new) == 1
    data = json.loads((ROOT / "traces" / next(iter(new))).read_text())
    assert data["status"] == "stopped" and data["kill_switch"] is True and data["emails_seen"] == 0

def test_kill_switch_file_stops_immediately():
    ks = ROOT / "KILL_SWITCH"
    try:
        ks.write_text("stop\n")
        r = subprocess.run([sys.executable, "-m", "src.main", "run", "--fixtures"],
                           cwd=ROOT, capture_output=True, text=True, timeout=30)
        assert r.returncode == 0 and "KILL SWITCH" in r.stdout
    finally:
        if ks.exists():
            ks.unlink()
