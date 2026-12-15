#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
EV_DIR="$ROOT_DIR/docs/evidence/migration/phase-07"
EVALUATOR="$ROOT_DIR/infra/security/evaluate_gate.py"
GRYPE="${GRYPE_BIN:-$HOME/.local/bin/grype}"
mkdir -p "$EV_DIR"

echo "=== 1. Grype & DB Check ==="
"$GRYPE" version
"$GRYPE" db status

echo "=== 2. Real Application Image Gate (Build #6) ==="
set +e
"$ROOT_DIR/scripts/scan-images.sh" "$EV_DIR/build6-gate" \
  "localhost/resilience-backend:ci-0d39b0b7b024-b6" \
  "localhost/resilience-frontend:ci-0d39b0b7b024-b6"
real_rc=$?
set -e
echo "Real Build #6 scan-images.sh exit code: $real_rc (expected 10 = policy blocked)"
test "$real_rc" -eq 10
test -f "$EV_DIR/build6-gate/backend-gate.json"
test -f "$EV_DIR/build6-gate/frontend-gate.json"
test -f "$EV_DIR/build6-gate/aggregate-gate.json"
echo "PASS: Both backend and frontend reports + aggregate-gate.json archived despite failure"

echo "=== 3. Controlled Security Gate Unit/Fixture Tests ==="
python3 - <<'PY' "$EVALUATOR" "$EV_DIR"
import datetime as dt, json, os, subprocess as sp, sys, tempfile
from pathlib import Path

evaluator = Path(sys.argv[1])
ev = Path(sys.argv[2])

def run_eval(*args):
    p = sp.run([sys.executable, str(evaluator), *args], capture_output=True, text=True)
    return p.returncode, p.stdout

with tempfile.TemporaryDirectory(prefix="grype-gate-test-") as td:
    tmp = Path(td)

    # Case A: Missing report -> exit 20
    rc, _ = run_eval("--report", str(tmp / "missing.json"))
    assert rc == 20, rc
    print("PASS gate test A: missing report blocked (rc=20)")

    # Case B: Malformed JSON -> exit 20
    bad = tmp / "bad.json"
    bad.write_text("{not-json")
    rc, _ = run_eval("--report", str(bad))
    assert rc == 20, rc
    print("PASS gate test B: invalid JSON report blocked (rc=20)")

    # Case C: Stale DB (>168h) -> exit 20
    stale_db = tmp / "stale-db.txt"
    stale_db.write_text("Schema: v6.1.10\nBuilt: 2020-01-01T00:00:00Z\nStatus: valid\n")
    clean = tmp / "clean.json"
    clean.write_text(json.dumps({
        "descriptor": {"version": "0.122.1"},
        "source": {"target": {"imageID": "sha256:" + "a"*64}},
        "distro": {"name": "alpine", "version": "3.24"},
        "matches": [],
    }))
    rc, _ = run_eval("--report", str(clean), "--db-status-file", str(stale_db), "--max-db-age-hours", "168")
    assert rc == 20, rc
    print("PASS gate test C: stale DB blocked (rc=20)")

    # Case D: Image identity mismatch -> exit 20
    rc, _ = run_eval("--report", str(clean), "--expected-image-id", "b"*64)
    assert rc == 20, rc
    print("PASS gate test D: image identity mismatch blocked (rc=20)")

    # Case E: High/Critical finding -> exit 10
    high_rep = tmp / "high.json"
    high_rep.write_text(json.dumps({
        "descriptor": {"version": "0.122.1"},
        "source": {"target": {"imageID": "sha256:" + "a"*64}},
        "distro": {"name": "alpine", "version": "3.24"},
        "matches": [{"vulnerability": {"id": "CVE-2026-0001", "severity": "High", "fix": {"versions": ["1.0.1"], "state": "fixed"}}, "artifact": {"name": "openssl", "version": "1.0.0"}}],
    }))
    rc, _ = run_eval("--report", str(high_rep), "--expected-image-id", "a"*64)
    assert rc == 10, rc
    print("PASS gate test E: High vulnerability blocked (rc=10)")

    # Case F: Clean report (Medium/Low only, valid DB, matching ID) -> exit 0
    fresh_db = tmp / "fresh-db.txt"
    now_iso = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    fresh_db.write_text(f"Schema: v6.1.10\nBuilt: {now_iso}\nStatus: valid\n")
    med_rep = tmp / "med.json"
    med_rep.write_text(json.dumps({
        "descriptor": {"version": "0.122.1"},
        "source": {"target": {"imageID": "sha256:" + "a"*64}},
        "distro": {"name": "alpine", "version": "3.24"},
        "matches": [{"vulnerability": {"id": "CVE-2026-0002", "severity": "Medium", "fix": {"versions": [], "state": "wont-fix"}}, "artifact": {"name": "busybox", "version": "1.37"}}],
    }))
    rc, _ = run_eval("--report", str(med_rep), "--expected-image-id", "a"*64, "--db-status-file", str(fresh_db))
    assert rc == 0, rc
    print("PASS gate test F: clean/medium-only report approved (rc=0)")

# Case G: Genuine scanner execution failure on nonexistent archive -> exit 20
p = sp.run([os.environ.get("GRYPE_BIN", "/home/lenovo/.local/bin/grype"), "oci-archive:/tmp/does-not-exist-resilience.tar", "-o", "json"], capture_output=True, text=True)
assert p.returncode != 0, p.returncode
print("PASS gate test G: genuine scanner failure returned non-zero (rc=" + str(p.returncode) + ")")
PY
echo "PASS Phase 7 Grype security gate verification"
