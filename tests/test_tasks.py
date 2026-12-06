import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from tasklib import load, validate  # noqa: E402


def test_tasks_yaml_valid():
    assert validate(load()) == []


def test_tasks_md_up_to_date():
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "gen_tasks_md.py"), "--check"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_validator_catches_problems():
    data = load()
    data["tasks"].append({"id": "X-1", "title": "t", "milestone": "M0", "size": "S",
                          "labels": ["nope"], "status": "todo", "deps": ["REL-01", "MISSING"],
                          "desc": "", "accept": []})
    errs = validate(data)
    assert any("unknown label" in e for e in errs)
    assert any("unknown dependency" in e for e in errs)
    assert any("later milestone" in e for e in errs)
    assert any("acceptance" in e for e in errs)
