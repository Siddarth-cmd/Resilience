#!/usr/bin/env bash
set -euo pipefail

# Usage: deploy-release.sh <build_dir> <build_number> <revision>
if [[ $# -lt 3 ]]; then
  echo "Usage: $0 <build_dir> <build_number> <revision>" >&2
  exit 1
fi

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BUILD_DIR="$1"
BUILD_NUM="$2"
REV="$3"
NOMAD="${NOMAD_BIN:-$HOME/.local/bin/nomad}"
STATE_DIR="$HOME/.local/share/resilience-nomad"
LOCK_FILE="$STATE_DIR/deploy.lock"
LAST_DEPLOYED="$STATE_DIR/last-deployed-build.json"
DEPLOY_DIR="$BUILD_DIR/deployment"
JOBS_DIR="$DEPLOY_DIR/jobs"

export NOMAD_ADDR="http://127.0.0.1:4646"
export NOMAD_TOKEN="$(cat "$STATE_DIR/acl/deployer.token")"

mkdir -p "$DEPLOY_DIR" "$JOBS_DIR"

exec 9>"$LOCK_FILE"
flock 9

t_start="$(date +%s.%N)"

echo "=== Stage 15: Validate complete approved release ==="
python3 "$ROOT_DIR/infra/deployment/validate_release.py" \
  --build-dir "$BUILD_DIR" \
  --expected-rev "$REV" \
  --expected-build "$BUILD_NUM" \
  --last-deployed "$LAST_DEPLOYED" | tee "$DEPLOY_DIR/release-validation.json"

python3 - <<'PY' "$ROOT_DIR" "$BUILD_DIR" "$BUILD_NUM" "$REV"
import json, pathlib, sys
root, bdir, bnum, rev = sys.argv[1:5]
sys.path.insert(0, str(pathlib.Path(root) / "infra/deployment"))
from release_state import load_state, save_state, record_event, utc_now

rel = json.loads((pathlib.Path(bdir) / "release-metadata.json").read_text())
cand = {
    "buildnumber": int(bnum),
    "revision": rev,
    "build_dir": bdir,
    "backend_digest": rel["backend"]["manifest_digest"],
    "frontend_digest": rel["frontend"]["manifest_digest"],
    "history_digest": rel["backend"]["manifest_digest"],
    "started_at": utc_now(),
}
st = load_state()
st["candidate_release"] = cand
st["deployment_in_progress"] = cand
st["current_status"] = "DEPLOYMENT_IN_PROGRESS"
record_event(st, "DEPLOYMENT_STARTED", cand)
save_state(st)
PY

echo "=== Stage 16: Render and validate Nomad jobspecs ==="
RENDER_ARGS=(--release-metadata "$BUILD_DIR/release-metadata.json" --out-dir "$JOBS_DIR")
if [[ "${RESILIENCE_LAB_FAIL_READINESS:-0}" == "1" ]]; then
  echo "LAB MODE: rendering candidate with deliberately failing backend readiness path"
  RENDER_ARGS+=(--lab-fail-readiness)
fi
python3 "$ROOT_DIR/infra/deployment/render_jobs.py" "${RENDER_ARGS[@]}"

for j in resilience-cd-history resilience-cd-backend resilience-cd-frontend; do
  "$NOMAD" job validate "$JOBS_DIR/$j.nomad.hcl"
done

echo "=== Stage 17: Nomad deployment planning ==="
for j in resilience-cd-history resilience-cd-backend resilience-cd-frontend; do
  "$NOMAD" job plan "$JOBS_DIR/$j.nomad.hcl" > "$DEPLOY_DIR/plan-$j.txt" || true
done

echo "=== Stage 18: Authorized deployment submission ==="
podman --remote=false login -u resilience-ci --password-stdin 127.0.0.1:5000 < "$HOME/.local/share/resilience-registry/auth/registry.pass" >/dev/null
ALLOWED_CD_JOBS=("resilience-cd-history" "resilience-cd-backend" "resilience-cd-frontend")

deploy_rc=0
(
  set -euo pipefail
  for j in "${ALLOWED_CD_JOBS[@]}"; do
    grep -q "^job \"$j\"" "$JOBS_DIR/$j.nomad.hcl" || { echo "ERROR: Job allowlist mismatch for $j" >&2; exit 1; }
    "$NOMAD" job run -detach "$JOBS_DIR/$j.nomad.hcl"
  done

  echo "=== Stage 19: Allocation health & application smoke verification ==="
  HEALTH_TIMEOUT="${RESILIENCE_DEPLOY_HEALTH_TIMEOUT:-120}"
  python3 - <<'PY' "$NOMAD" "$REV" "$DEPLOY_DIR" "$HEALTH_TIMEOUT"
import json, subprocess as sp, sys, time, urllib.request

nomad, expected_rev, deploy_dir, timeout_s = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])

def nj(*args):
    return json.loads(sp.check_output([nomad, *args], text=True))

# Wait for Nomad deployments on all 3 CD jobs to reach "successful"
for job in ("resilience-cd-history", "resilience-cd-backend", "resilience-cd-frontend"):
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        deps = nj("job", "deployments", "-json", job)
        if deps:
            latest = deps[0]
            st = latest.get("Status")
            if st == "successful":
                print(f"PASS Nomad deployment {latest['ID'][:8]} for {job}: successful")
                break
            if st in ("failed", "cancelled"):
                raise RuntimeError(f"Nomad deployment {latest['ID'][:8]} for {job} {st}: {latest.get('StatusDescription')}")
        time.sleep(1.5)
    else:
        raise RuntimeError(f"Nomad deployment for {job} did not complete within {timeout_s}s")

for job, expected_count in (("resilience-cd-history", 1), ("resilience-cd-backend", 2), ("resilience-cd-frontend", 1)):
    for _ in range(timeout_s):
        try:
            svcs = nj("service", "info", "-json", job)
            if len(svcs) == expected_count:
                break
        except sp.CalledProcessError:
            pass
        time.sleep(1)
    else:
        raise RuntimeError(f"Service {job} did not reach {expected_count} healthy registrations")

for _ in range(min(30, timeout_s)):
    try:
        r = json.loads(urllib.request.urlopen("http://127.0.0.1:8086/readyz", timeout=3).read())
        v = json.loads(urllib.request.urlopen("http://127.0.0.1:8086/api/version", timeout=3).read())
        if r.get("status") == "ready" and v.get("commit") == expected_rev:
            print(f"PASS CD endpoint http://127.0.0.1:8086 ready commit={v['commit']}")
            break
    except Exception:
        pass
    time.sleep(1)
else:
    raise RuntimeError("Phase 9 CD endpoint http://127.0.0.1:8086 failed readiness/revision check")

for _ in range(timeout_s):
    try:
        back_svcs = nj("service", "info", "-json", "resilience-cd-backend")
        if len(back_svcs) == 2:
            revs = []
            for svc in back_svcs:
                url = f"http://{svc['Address']}:{svc['Port']}"
                v = json.loads(urllib.request.urlopen(f"{url}/api/version", timeout=3).read())
                revs.append((svc["AllocID"][:8], url, v.get("commit")))
            if all(c == expected_rev for _, _, c in revs):
                for idx, (aid, url, c) in enumerate(revs):
                    print(f"PASS CD backend alloc[{idx}] {aid} {url} commit={c}")
                break
    except Exception:
        pass
    time.sleep(1)
else:
    raise RuntimeError(f"CD backend allocations did not converge on {expected_rev}")
PY
) || deploy_rc=$?

if [[ "$deploy_rc" -ne 0 ]]; then
  echo "ERROR: Deployment verification failed (rc=$deploy_rc). Triggering automatic rollback to Last-Known-Good..." >&2
  python3 - <<'PY' "$ROOT_DIR" "$BUILD_DIR" "$BUILD_NUM" "$REV"
import json, pathlib, sys
root, bdir, bnum, rev = sys.argv[1:5]
sys.path.insert(0, str(pathlib.Path(root) / "infra/deployment"))
from release_state import load_state, save_state, record_event, utc_now
from rollback import perform_rollback

rel = json.loads((pathlib.Path(bdir) / "release-metadata.json").read_text())
failed_info = {
    "buildnumber": int(bnum),
    "revision": rev,
    "backend_digest": rel["backend"]["manifest_digest"],
    "frontend_digest": rel["frontend"]["manifest_digest"],
    "history_digest": rel["backend"]["manifest_digest"],
    "failed_at": utc_now(),
    "reason": "Health/readiness verification failed after submission",
}
st = load_state()
st["deployment_in_progress"] = None
st["failed_deployment"] = failed_info
st["current_status"] = "FAILED_DEPLOYMENT"
record_event(st, "FAILED_DEPLOYMENT", failed_info)
save_state(st)

rb = perform_rollback("Automatic rollback after failed candidate deployment", failed_info=failed_info, hold_lock=False)
(pathlib.Path(bdir) / "deployment/rollback-metadata.json").write_text(json.dumps(rb, indent=2) + "\n")
print("AUTOMATIC ROLLBACK COMPLETED:")
print(json.dumps(rb, indent=2))
PY
  exit 1
fi

echo "=== Stage 20: Deployment metadata archival & LKG promotion ==="
t_end="$(date +%s.%N)"
python3 - <<'PY' "$ROOT_DIR" "$BUILD_DIR" "$BUILD_DIR/release-metadata.json" "$DEPLOY_DIR/deployment-metadata.json" "$LAST_DEPLOYED" "$t_start" "$t_end"
import json, pathlib, sys
root, bdir, rel_path, out_path, last_path, t0, t1 = sys.argv[1:8]
sys.path.insert(0, str(pathlib.Path(root) / "infra/deployment"))
from release_state import load_state, save_state, record_event, utc_now

rel = json.loads(pathlib.Path(rel_path).read_text())
meta = {
    "deployment_status": "DEPLOYED",
    "buildnumber": rel["buildnumber"],
    "revision": rel["revision"],
    "endpoint": "http://127.0.0.1:8086",
    "backend_digest": rel["backend"]["manifest_digest"],
    "frontend_digest": rel["frontend"]["manifest_digest"],
    "history_digest": rel["backend"]["manifest_digest"],
    "deploy_seconds": round(float(t1) - float(t0), 3),
}
pathlib.Path(out_path).write_text(json.dumps(meta, indent=2) + "\n")
pathlib.Path(last_path).write_text(json.dumps(meta, indent=2) + "\n")

lkg = {
    "buildnumber": rel["buildnumber"],
    "revision": rel["revision"],
    "build_dir": bdir,
    "backend_digest": rel["backend"]["manifest_digest"],
    "frontend_digest": rel["frontend"]["manifest_digest"],
    "history_digest": rel["backend"]["manifest_digest"],
    "endpoint": "http://127.0.0.1:8086",
    "verified_at": utc_now(),
}
st = load_state()
st["deployment_in_progress"] = None
st["last_known_good"] = lkg
st["current_status"] = "LAST_KNOWN_GOOD"
record_event(st, "PROMOTED_LKG", {**lkg, "deploy_seconds": meta["deploy_seconds"]})
save_state(st)
print(json.dumps(meta, indent=2))
PY
