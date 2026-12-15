#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
EV_DIR="$ROOT_DIR/docs/evidence/migration/phase-09"
NOMAD="${NOMAD_BIN:-$HOME/.local/bin/nomad}"
VALIDATOR="$ROOT_DIR/infra/deployment/validate_release.py"
mkdir -p "$EV_DIR"

echo "=== 1. Least-Privilege Deployer ACL Check ==="
export NOMAD_ADDR="http://127.0.0.1:4646"
export NOMAD_TOKEN="$(cat "$HOME/.local/share/resilience-nomad/acl/deployer.token")"
if "$NOMAD" acl token list >/dev/null 2>&1; then
  echo "ERROR: deployer.token unexpectedly allowed acl token list" >&2
  exit 1
fi
echo "PASS: deployer.token rejected for acl token list (least-privilege enforced)" | tee "$EV_DIR/failure-gates.txt"

echo "=== 2. Deployment Failure-Gate Fixtures ==="
python3 - <<'PY' "$VALIDATOR" "$EV_DIR/failure-gates.txt"
import json, shutil, subprocess as sp, sys, tempfile
from pathlib import Path

validator = Path(sys.argv[1])
log_file = Path(sys.argv[2])
b10 = Path("/home/lenovo/.local/share/resilience-buildbot/artifacts/build-10")
rev10 = "4ffba65a22912b963883e2610c18a0dc6b8c5f21"

def run_val(bdir, rev=rev10, bnum=10, last=None):
    cmd = [sys.executable, str(validator), "--build-dir", str(bdir), "--expected-rev", rev, "--expected-build", str(bnum)]
    if last:
        cmd += ["--last-deployed", str(last)]
    return sp.run(cmd, capture_output=True, text=True)

with tempfile.TemporaryDirectory(prefix="phase9-gate-") as td:
    tmp = Path(td)

    # Case 1: Rejected security release
    d1 = tmp / "case1"
    shutil.copytree(b10, d1)
    agg = json.loads((d1 / "security/aggregate-gate.json").read_text())
    agg["decision"] = "BLOCKED"
    (d1 / "security/aggregate-gate.json").write_text(json.dumps(agg))
    assert run_val(d1).returncode != 0
    print("PASS gate 1: rejected security release blocked")

    # Case 2: Incomplete registry publication
    d2 = tmp / "case2"
    shutil.copytree(b10, d2)
    rel = json.loads((d2 / "release-metadata.json").read_text())
    rel["release_status"] = "INCOMPLETE"
    (d2 / "release-metadata.json").write_text(json.dumps(rel))
    assert run_val(d2).returncode != 0
    print("PASS gate 2: incomplete registry publication blocked")

    # Case 3: Invalid manifest digest
    d3 = tmp / "case3"
    shutil.copytree(b10, d3)
    rel = json.loads((d3 / "release-metadata.json").read_text())
    rel["backend"]["manifest_digest"] = "sha256:" + "0"*64
    (d3 / "release-metadata.json").write_text(json.dumps(rel))
    assert run_val(d3).returncode != 0
    print("PASS gate 3: invalid manifest digest blocked")

    # Case 4: Older queued build cannot overwrite newer approved release
    last = tmp / "last.json"
    last.write_text(json.dumps({"buildnumber": 11}))
    assert run_val(b10, last=last).returncode != 0
    print("PASS gate 4: stale/older queued build blocked")

with open(log_file, "a") as f:
    for i in range(1, 5):
        f.write(f"PASS gate {i}\n")
PY

echo "=== 3. Invalid Jobspec Check ==="
BAD_JOB="$(mktemp /tmp/bad-job-XXXXXX.hcl)"
echo 'job "bad" { invalid_field = true }' > "$BAD_JOB"
if "$NOMAD" job validate "$BAD_JOB" >/dev/null 2>&1; then
  rm -f "$BAD_JOB"
  echo "ERROR: invalid jobspec unexpectedly validated" >&2
  exit 1
fi
rm -f "$BAD_JOB"
echo "PASS: invalid jobspec rejected before deployment" | tee -a "$EV_DIR/failure-gates.txt"
