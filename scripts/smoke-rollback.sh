#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
EV_DIR="$ROOT_DIR/docs/evidence/migration/phase-13"
mkdir -p "$EV_DIR"

echo "=== Phase 13.6 Controlled Failed Deployment & Automatic Rollback Experiment ==="

python3 - <<'PY' "$ROOT_DIR" "$EV_DIR"
import json, pathlib, shutil, subprocess as sp, sys, tempfile, threading, time, urllib.request

root = pathlib.Path(sys.argv[1])
ev_dir = pathlib.Path(sys.argv[2])
state_file = pathlib.Path("/home/lenovo/.local/share/resilience-nomad/release-state/state.json")
state = json.loads(state_file.read_text())
lkg = state["last_known_good"]
assert lkg, "LKG must exist before running controlled rollback experiment"

lkg_dir = pathlib.Path(lkg["build_dir"])
lkg_build = int(lkg["buildnumber"])
lkg_rev = lkg["revision"]
lab_build = lkg_build + 1000

# Verify SQLite persistence marker before experiment
pre_inc = json.loads(urllib.request.urlopen("http://127.0.0.1:8086/api/incidents?limit=20", timeout=5).read())
pre_dep = json.loads(urllib.request.urlopen("http://127.0.0.1:8086/api/deployments?limit=20", timeout=5).read())
assert len(pre_inc) > 0, "Expected persisted SQLite incident history before rollback experiment"

lab_dir = pathlib.Path(tempfile.mkdtemp(prefix="resilience-lab-failed-"))
try:
    for item in ("security", "release-metadata.json"):
        src = lkg_dir / item
        dst = lab_dir / item
        if src.is_dir():
            shutil.copytree(src, dst)
        else:
            shutil.copy2(src, dst)

    rel = json.loads((lab_dir / "release-metadata.json").read_text())
    rel["buildnumber"] = lab_build
    (lab_dir / "release-metadata.json").write_text(json.dumps(rel, indent=2) + "\n")

    # Background HTTP availability probe during failed deploy + automatic rollback
    stop_ev = threading.Event()
    counts = {"ok": 0, "fail": 0}

    def probe():
        while not stop_ev.is_set():
            try:
                with urllib.request.urlopen("http://127.0.0.1:8086/api/health", timeout=2) as r:
                    if r.status == 200:
                        counts["ok"] += 1
                    else:
                        counts["fail"] += 1
            except Exception:
                counts["fail"] += 1
            time.sleep(1.0)

    t = threading.Thread(target=probe, daemon=True)
    t.start()

    env = dict(**__import__("os").environ)
    env["RESILIENCE_LAB_FAIL_READINESS"] = "1"
    env["RESILIENCE_DEPLOY_HEALTH_TIMEOUT"] = "25"
    proc = sp.run(
        [str(root / "scripts/deploy-release.sh"), str(lab_dir), str(lab_build), lkg_rev],
        env=env,
        capture_output=True,
        text=True,
    )
    stop_ev.set()
    t.join(timeout=3)

    (ev_dir / "failed-deploy-and-rollback.log").write_text(proc.stdout + "\n--- STDERR ---\n" + proc.stderr)
    assert proc.returncode != 0, "Expected controlled failed deployment to exit non-zero!"

    post_state = json.loads(state_file.read_text())
    assert post_state["current_status"] == "ROLLED_BACK", f"Expected ROLLED_BACK, got {post_state['current_status']}"
    assert post_state["failed_deployment"]["buildnumber"] == lab_build
    assert post_state["rolled_back_release"]["restored_build"] == lkg_build
    assert post_state["rolled_back_release"]["restored_revision"] == lkg_rev

    # Verify application readiness, version, and SQLite persistence post-rollback
    ready = json.loads(urllib.request.urlopen("http://127.0.0.1:8086/readyz", timeout=3).read())
    ver = json.loads(urllib.request.urlopen("http://127.0.0.1:8086/api/version", timeout=3).read())
    assert ready["status"] == "ready"
    assert ver["commit"] == lkg_rev
    post_inc = json.loads(urllib.request.urlopen("http://127.0.0.1:8086/api/incidents?limit=20", timeout=5).read())
    post_dep = json.loads(urllib.request.urlopen("http://127.0.0.1:8086/api/deployments?limit=20", timeout=5).read())
    assert len(post_inc) >= len(pre_inc)
    assert len(post_dep) >= len(pre_dep)

    summary = {
        "environment": "Phase 9/10 CD stack (http://127.0.0.1:8086)",
        "failed_candidate_build": lab_build,
        "failed_candidate_revision": lkg_rev,
        "failed_deployment": post_state["failed_deployment"],
        "last_known_good": lkg,
        "rolled_back_release": post_state["rolled_back_release"],
        "requests_ok": counts["ok"],
        "requests_failed": counts["fail"],
        "sqlite_persisted_incidents": len(post_inc),
        "sqlite_persisted_deployments": len(post_dep),
        "final_ready": ready,
        "final_version": ver,
        "status": "passed",
    }
    (ev_dir / "rollback-experiment.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
finally:
    shutil.rmtree(lab_dir, ignore_errors=True)
PY
