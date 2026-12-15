#!/usr/bin/env python3
"""Secure automated rollback to Last-Known-Good (LKG) complete release."""

import argparse
import json
import os
import subprocess as sp
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from release_state import load_state, record_event, save_state, utc_now  # noqa: E402
from validate_release import validate  # noqa: E402

NOMAD_BIN = os.environ.get("NOMAD_BIN", "/home/lenovo/.local/bin/nomad")
STATE_DIR = Path("/home/lenovo/.local/share/resilience-nomad")
LOCK_FILE = STATE_DIR / "deploy.lock"
DEPLOYER_TOKEN = STATE_DIR / "acl/deployer.token"
REGISTRY_PASS = Path("/home/lenovo/.local/share/resilience-registry/auth/registry.pass")
RENDER_SCRIPT = Path("/home/lenovo/projects/resilience/infra/deployment/render_jobs.py")
ALLOWED_CD_JOBS = ("resilience-cd-history", "resilience-cd-backend", "resilience-cd-frontend")


def nomad_cmd(*args: str) -> str:
    env = dict(os.environ)
    env["NOMAD_ADDR"] = "http://127.0.0.1:4646"
    env["NOMAD_TOKEN"] = DEPLOYER_TOKEN.read_text().strip()
    return sp.check_output([NOMAD_BIN, *args], text=True, env=env)


def verify_cd_ready(expected_rev: str, timeout_s: int = 90) -> dict:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            ready = json.loads(urllib.request.urlopen("http://127.0.0.1:8086/readyz", timeout=3).read())
            ver = json.loads(urllib.request.urlopen("http://127.0.0.1:8086/api/version", timeout=3).read())
            svcs = json.loads(nomad_cmd("service", "info", "-json", "resilience-cd-backend"))
            h_svcs = json.loads(nomad_cmd("service", "info", "-json", "resilience-cd-history"))
            f_svcs = json.loads(nomad_cmd("service", "info", "-json", "resilience-cd-frontend"))
            if (
                ready.get("status") == "ready"
                and ver.get("commit") == expected_rev
                and len(h_svcs) == 1
                and len(f_svcs) == 1
                and len(svcs) == 2
            ):
                revs = []
                for s in svcs:
                    u = f"http://{s['Address']}:{s['Port']}/api/version"
                    bv = json.loads(urllib.request.urlopen(u, timeout=3).read())
                    revs.append((s["AllocID"][:8], bv.get("commit")))
                if all(c == expected_rev for _, c in revs):
                    return {"ready": True, "backend_allocs": revs, "history_count": 1, "frontend_count": 1}
        except Exception:
            pass
        time.sleep(1.5)
    raise RuntimeError(f"Rollback readiness/revision verification timed out after {timeout_s}s for {expected_rev}")


def perform_rollback(reason: str, failed_info: dict | None = None, hold_lock: bool = True) -> dict:
    import fcntl

    LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
    lock_fh = open(LOCK_FILE, "w") if hold_lock else None
    if lock_fh:
        fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)

    t0 = time.monotonic()
    rollback_started_at = utc_now()
    state = load_state()
    lkg = state.get("last_known_good")
    try:
        if not lkg:
            raise RuntimeError("No eligible Last-Known-Good (LKG) release recorded; refusing unsafe rollback.")

        lkg_dir = Path(lkg["build_dir"])
        lkg_build = int(lkg["buildnumber"])
        lkg_rev = lkg["revision"]

        state["rollback_in_progress"] = {
            "target_build": lkg_build,
            "target_revision": lkg_rev,
            "reason": reason,
            "started_at": rollback_started_at,
        }
        state["current_status"] = "ROLLBACK_IN_PROGRESS"
        record_event(state, "ROLLBACK_STARTED", {"target_build": lkg_build, "target_revision": lkg_rev, "reason": reason})
        save_state(state)

        # Validate LKG release integrity, registry manifests, and Grype security eligibility
        val = validate(lkg_dir, lkg_rev, lkg_build, last_deployed_file=None)

        jobs_dir = lkg_dir / "deployment/rollback-jobs"
        sp.run(
            [
                "python3",
                str(RENDER_SCRIPT),
                "--release-metadata",
                str(lkg_dir / "release-metadata.json"),
                "--out-dir",
                str(jobs_dir),
            ],
            check=True,
        )

        # Ensure podman registry login
        pw = REGISTRY_PASS.read_text().strip()
        sp.run(
            ["podman", "--remote=false", "login", "-u", "resilience-ci", "--password-stdin", "127.0.0.1:5000"],
            input=pw,
            text=True,
            capture_output=True,
            check=True,
        )

        for j in ALLOWED_CD_JOBS:
            hcl = jobs_dir / f"{j}.nomad.hcl"
            nomad_cmd("job", "validate", str(hcl))
            nomad_cmd("job", "run", "-detach", str(hcl))

        verify = verify_cd_ready(lkg_rev, timeout_s=90)
        restored_at = utc_now()
        duration_ms = round((time.monotonic() - t0) * 1000, 1)

        rb_record = {
            "status": "ROLLED_BACK",
            "reason": reason,
            "failed_release": failed_info,
            "restored_build": lkg_build,
            "restored_revision": lkg_rev,
            "backend_digest": val["backend_digest"],
            "frontend_digest": val["frontend_digest"],
            "history_digest": val["backend_digest"],
            "rollback_started_at": rollback_started_at,
            "restored_at": restored_at,
            "rollback_duration_ms": duration_ms,
            "verification": verify,
        }
        state["rollback_in_progress"] = None
        state["rolled_back_release"] = rb_record
        state["rollback_failure"] = None
        state["current_status"] = "ROLLED_BACK"
        record_event(state, "ROLLED_BACK", rb_record)
        save_state(state)
        return rb_record
    except Exception as exc:
        err_rec = {"error": str(exc), "failed_at": utc_now(), "reason": reason}
        state["rollback_in_progress"] = None
        state["rollback_failure"] = err_rec
        state["current_status"] = "ROLLBACK_FAILED"
        record_event(state, "ROLLBACK_FAILED", err_rec)
        save_state(state)
        raise
    finally:
        if lock_fh:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)
            lock_fh.close()


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--reason", default="Manual authorized CLI rollback to Last-Known-Good release")
    p.add_argument("--no-lock", action="store_true", help="Caller already holds deploy.lock")
    args = p.parse_args()
    res = perform_rollback(args.reason, hold_lock=not args.no_lock)
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
