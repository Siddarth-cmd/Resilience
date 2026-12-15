#!/usr/bin/env python3
"""Controlled CLI recovery experiment runner for RESILIENCE Phase 12+.

Strictly scoped to Phase 9/10 CD Nomad jobs:
  - resilience-cd-history
  - resilience-cd-backend
  - resilience-cd-frontend

Refuses any Phase 4 (8084) or Phase 5 (8085 / resilience-*) baseline targets.
"""

import argparse
import datetime as dt
import fcntl
import json
import os
import signal
import subprocess as sp
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from events import publish_event  # noqa: E402

ALLOWED_CD_JOBS = {
    "resilience-cd-history",
    "resilience-cd-backend",
    "resilience-cd-frontend",
}
NOMAD_BIN = "/home/lenovo/.local/bin/nomad"
NOMAD_ADDR = "http://127.0.0.1:4646"
NOMAD_STATE_DIR = Path("/home/lenovo/.local/share/resilience-nomad")
NOMAD_DEPLOYER_TOKEN = NOMAD_STATE_DIR / "acl/deployer.token"
NOMAD_READER_TOKEN = NOMAD_STATE_DIR / "acl/reader.token"
RECOVERY_LOCK_FILE = NOMAD_STATE_DIR / "recovery.lock"
DEPLOY_LOCK_FILE = NOMAD_STATE_DIR / "deploy.lock"
RELEASE_STATE_FILE = NOMAD_STATE_DIR / "release-state/state.json"
HISTORY_TOKEN_FILE = NOMAD_STATE_DIR / "secrets/phase9-history-token"
APP_BASE = "http://127.0.0.1:8086"
PROM_BASE = "http://127.0.0.1:9090"
BASELINE_RECONNECT_MS = 30066.72

REPO_DIR = Path("/home/lenovo/projects/resilience")
EV_DIR = REPO_DIR / "docs/evidence/migration/phase-12"
SUMMARY_PATH = EV_DIR / "experiments-summary.json"
NODE_BIN = "/home/lenovo/.local/share/resilience-phase3/node-v24.12.0-linux-x64/bin/node"


class RecoveryError(RuntimeError):
    """Operator-friendly recoverable/preflight error (no raw traceback)."""


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")


def log(tag: str, msg: str) -> None:
    ts = dt.datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] [{tag}] {msg}", flush=True)


def emit(ctx: dict, *, phase: str, severity: str, status: str, message: str, **kwargs) -> None:
    """Publish a sanitized operational event to the shared real-time event log."""
    inc_id = ctx.get("incident_id")
    if not inc_id:
        return
    try:
        publish_event(
            incident_id=inc_id,
            category="recovery_experiment",
            experiment_id=ctx.get("experiment_id"),
            phase=phase,
            severity=severity,
            workload=ctx.get("workload", "resilience-cd-backend"),
            status=status,
            title=ctx.get("title", ctx.get("experiment_id", "Recovery Experiment")),
            message=message,
            log_line=f"[{dt.datetime.now().strftime('%H:%M:%S')}] [{phase.upper()}] {message}",
            **kwargs,
        )
    except (OSError, ValueError) as exc:
        log("WARN", f"Failed to publish live event: {exc}")


def assert_cd_job(job_id: str) -> None:
    if job_id not in ALLOWED_CD_JOBS:
        raise RecoveryError(
            f"Refused non-CD target job: {job_id!r}. Allowed CD jobs: {', '.join(sorted(ALLOWED_CD_JOBS))}."
        )


def nomad_token(write: bool = False) -> str:
    path = NOMAD_DEPLOYER_TOKEN if write else NOMAD_READER_TOKEN
    if not path.exists():
        raise RecoveryError(f"Required Nomad token file not found: {path}")
    return path.read_text().strip()


def nomad_api(path: str, write: bool = False) -> object:
    req = urllib.request.Request(
        f"{NOMAD_ADDR}{path}",
        headers={"X-Nomad-Token": nomad_token(write=write)},
    )
    with urllib.request.urlopen(req, timeout=5) as resp:
        return json.loads(resp.read().decode("utf-8"))


def nomad_cli(*args: str, write: bool = True) -> str:
    env = dict(os.environ)
    env["NOMAD_ADDR"] = NOMAD_ADDR
    env["NOMAD_TOKEN"] = nomad_token(write=write)
    res = sp.run([NOMAD_BIN, *args], capture_output=True, text=True, env=env, check=True)
    return res.stdout


def podman_cmd(*args: str) -> str:
    res = sp.run(["podman", "--remote=false", *args], capture_output=True, text=True, check=True)
    return res.stdout


def http_get(url: str, timeout: float = 3.0) -> tuple[int, str]:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, OSError, TimeoutError, ValueError) as exc:
        return 0, str(exc)


def cd_allocs(job_id: str) -> list[dict]:
    assert_cd_job(job_id)
    allocs = nomad_api(f"/v1/job/{job_id}/allocations")
    return [a for a in allocs if a.get("ClientStatus") == "running"]


def find_container(job_id: str, alloc_id: str, retries: int = 10, delay_s: float = 1.0) -> str:
    """Discover the exact Podman container for a CD Nomad allocation with bounded retries."""
    assert_cd_job(job_id)
    task_prefix = job_id.replace("resilience-cd-", "")
    expected_prefix = f"{task_prefix}-{alloc_id}"
    last_err = ""
    for attempt in range(1, retries + 1):
        try:
            out = podman_cmd("ps", "--format", "{{.Names}}")
            for line in out.splitlines():
                name = line.strip()
                if name.startswith(expected_prefix):
                    net = podman_cmd(
                        "inspect", "-f", "{{range $k,$v := .NetworkSettings.Networks}}{{$k}}{{end}}", name
                    ).strip()
                    if net == "resilience-phase9-net":
                        return name
                    last_err = f"Container {name} is on network {net!r}, expected 'resilience-phase9-net'"
        except (RuntimeError, OSError, ValueError) as exc:
            last_err = str(exc)
        if attempt < retries:
            time.sleep(delay_s)
    raise RecoveryError(
        f"Container not found for {job_id} alloc {alloc_id[:8]} after {retries} attempts ({last_err or 'not running'}). "
        "Wait for Nomad allocation startup and retry."
    )


def prom_targets() -> list[dict]:
    code, body = http_get(f"{PROM_BASE}/api/v1/targets")
    if code != 200:
        return []
    return json.loads(body).get("data", {}).get("activeTargets", [])


def prom_alerts() -> list[dict]:
    code, body = http_get(f"{PROM_BASE}/api/v1/alerts")
    if code != 200:
        return []
    return [
        {
            "name": a.get("labels", {}).get("alertname"),
            "state": a.get("state"),
            "alloc": a.get("labels", {}).get("allocation"),
        }
        for a in json.loads(body).get("data", {}).get("alerts", [])
    ]


def ensure_no_active_deployment() -> None:
    if RELEASE_STATE_FILE.exists():
        try:
            st = json.loads(RELEASE_STATE_FILE.read_text())
            cur = st.get("current_status", "")
            if cur in {"DEPLOYMENT_IN_PROGRESS", "ROLLBACK_IN_PROGRESS"}:
                raise RecoveryError(
                    f"Cannot start recovery experiment while release state is {cur}. Wait for deployment/rollback to finish."
                )
        except RecoveryError:
            raise
        except (OSError, json.JSONDecodeError, ValueError):
            pass
    if DEPLOY_LOCK_FILE.exists():
        fh = open(DEPLOY_LOCK_FILE, "a+")
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        except BlockingIOError as exc:
            raise RecoveryError(
                "A Buildbot/Nomad deployment or rollback currently holds deploy.lock. Wait for it to complete."
            ) from exc
        finally:
            fh.close()


def acquire_recovery_lock():
    RECOVERY_LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
    fh = open(RECOVERY_LOCK_FILE, "w")
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        fh.write(f"{os.getpid()}\n")
        fh.flush()
        return fh
    except BlockingIOError as exc:
        fh.close()
        raise RecoveryError(
            "Another recovery experiment is already running (recovery.lock is held). Wait for it to finish."
        ) from exc


def verify_individual_backends(expected_count: int = 2) -> list[dict]:
    """Verify each CD backend allocation via Nomad service discovery + individual /readyz & /api/version."""
    svcs = nomad_api("/v1/service/resilience-cd-backend")
    if len(svcs) != expected_count:
        raise RecoveryError(
            f"Expected {expected_count} healthy resilience-cd-backend service registrations, got {len(svcs)}. "
            "Check 'nomad job status resilience-cd-backend' and wait for convergence."
        )
    verified = []
    for s in svcs:
        url = f"http://{s['Address']}:{s['Port']}"
        r_code, _ = http_get(f"{url}/readyz", timeout=2.0)
        v_code, v_body = http_get(f"{url}/api/version", timeout=2.0)
        if r_code != 200 or v_code != 200:
            raise RecoveryError(
                f"Backend alloc {s['AllocID'][:8]} at {url} is not ready (/readyz={r_code}, /api/version={v_code})."
            )
        verified.append({
            "alloc": s["AllocID"][:8],
            "url": url,
            "commit": json.loads(v_body).get("commit"),
        })
    return verified


def preflight_backend(expected_replicas: int = 2) -> list[dict]:
    log("INFO", "Running preflight checks (no active deploy, CD /readyz, 2 backend replicas, Prometheus targets)...")
    ensure_no_active_deployment()
    code, _ = http_get(f"{APP_BASE}/readyz", timeout=3.0)
    if code != 200:
        raise RecoveryError(f"CD endpoint {APP_BASE}/readyz returned HTTP {code} (expected 200).")
    allocs = sorted(cd_allocs("resilience-cd-backend"), key=lambda a: a["ID"])
    if len(allocs) < expected_replicas:
        raise RecoveryError(
            f"Expected >={expected_replicas} running resilience-cd-backend allocations, got {len(allocs)}. "
            "Wait for Nomad recovery to finish before starting a new experiment."
        )
    for a in allocs:
        tstate = a.get("TaskStates", {}).get("backend", {}).get("State")
        if tstate != "running":
            raise RecoveryError(f"Backend allocation {a['ID'][:8]} task state is {tstate!r}, not 'running'.")
        cname = find_container("resilience-cd-backend", a["ID"], retries=5, delay_s=1.0)
        log("PASS", f"Verified backend alloc {a['ID'][:8]} -> container {cname}")
    backends = verify_individual_backends(expected_replicas)
    up_prom = [
        t for t in prom_targets()
        if t.get("labels", {}).get("job") == "resilience-cd-backend" and t.get("health") == "up"
    ]
    if len(up_prom) < expected_replicas:
        raise RecoveryError(
            f"Prometheus shows {len(up_prom)}/{expected_replicas} resilience-cd-backend targets UP. "
            "Wait ~15s for the next scrape cycle and retry."
        )
    log("PASS", f"Preflight passed: {len(backends)} individual backends ready, {len(up_prom)} Prometheus targets UP.")
    return allocs


def bounded_interruption_recovery(ctx: dict) -> dict:
    """Safely verify system recovery after Ctrl+C / SIGINT post-fault-injection."""
    log("WARN", "Experiment interrupted by operator after fault injection; preventing further mutations.")
    log("RECOVERY", "Running bounded post-interruption recovery verification (max 30s)...")
    # Unpause any paused CD containers if Exp 5 was interrupted
    try:
        paused = podman_cmd("ps", "--filter", "status=paused", "--format", "{{.Names}}").splitlines()
        for c in [p.strip() for p in paused if p.strip().startswith("backend-")]:
            podman_cmd("unpause", c)
            log("RECOVERY", f"Unpaused CD container {c}")
    except (RuntimeError, OSError):
        pass
    deadline = time.monotonic() + 30.0
    ready_ok = False
    while time.monotonic() < deadline:
        code, _ = http_get(f"{APP_BASE}/readyz", timeout=2.0)
        allocs = cd_allocs("resilience-cd-backend")
        if code == 200 and len(allocs) >= 2:
            ready_ok = True
            break
        time.sleep(1.5)
    log("INFO" if ready_ok else "ERROR", f"Post-interruption readiness={'ready' if ready_ok else 'degraded'}")
    emit(
        ctx,
        phase="interrupted",
        severity="warning",
        status="INTERRUPTED",
        message=f"Operator interrupted experiment after fault injection; readiness={'ready' if ready_ok else 'degraded'}.",
        diagnosis="Experiment interrupted by SIGINT/SIGTERM; further mutations halted and container unpaused.",
        metrics={"recovered_after_interrupt": ready_ok},
    )
    return {
        "id": ctx.get("experiment_id", "interrupted-experiment"),
        "status": "interrupted",
        "recovered_after_interrupt": ready_ok,
        "interrupted_at": utc_now(),
    }


def check_baselines_untouched() -> dict:
    p4_code, _ = http_get("http://127.0.0.1:8084/readyz")
    p5_code, _ = http_get("http://127.0.0.1:8085/readyz")
    return {"phase4_8084_status": p4_code, "phase5_8085_status": p5_code}


def probe_app_window(duration_s: float, interval_s: float = 1.0) -> dict:
    ok = 0
    fail = 0
    end = time.monotonic() + duration_s
    while time.monotonic() < end:
        code, _ = http_get(f"{APP_BASE}/api/health", timeout=2.0)
        if code == 200:
            ok += 1
        else:
            fail += 1
        time.sleep(interval_s)
    return {"requests_ok": ok, "requests_failed": fail}


def run_exp1(ctx: dict) -> dict:
    """Experiment 1: Backend task failure -> Nomad in-place task restart (same alloc preserved)."""
    ctx["experiment_id"] = "exp1-backend-task-failure"
    ctx["incident_id"] = f"exp1-{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    ctx["title"] = "Experiment 1 — Backend Task Crash"
    ctx["workload"] = "resilience-cd-backend"
    emit(ctx, phase="preflight", severity="info", status="RUNNING", message="Running preflight checks on resilience-cd-backend (2 replicas).")
    allocs = preflight_backend(2)
    target = allocs[0]
    alloc_id = target["ID"]
    pre_restarts = target.get("TaskStates", {}).get("backend", {}).get("Restarts", 0)
    cname = find_container("resilience-cd-backend", alloc_id)

    log("INFO", f"Selected alloc={alloc_id[:8]} container={cname} restarts_before={pre_restarts}")
    log("FAULT", f"Stopping backend container {cname} (simulating task crash; Nomad in-place restart expected)...")
    t0 = time.monotonic()
    podman_cmd("stop", "-t", "1", cname)
    ctx["fault_injected"] = True
    emit(
        ctx,
        phase="fault_injected",
        severity="warning",
        status="INJECTING",
        message=f"Stopped container {cname} on alloc {alloc_id[:8]} to simulate backend task crash.",
        alloc_id=alloc_id[:8],
        container=cname,
        recovery_mechanism="in_place_task_restart",
        metrics={"restarts_before": pre_restarts, "restarts_after": pre_restarts},
    )

    restarted_at = None
    ready_at = None
    detected_at = None
    alerts_seen = []
    detected_down = False
    req_ok = 0
    req_fail = 0
    cur_restarts = pre_restarts
    deadline = t0 + 90.0

    while time.monotonic() < deadline:
        code, _ = http_get(f"{APP_BASE}/api/health", timeout=2.0)
        if code == 200:
            req_ok += 1
        else:
            req_fail += 1

        detail = nomad_api(f"/v1/allocation/{alloc_id}")
        tstate = detail.get("TaskStates", {}).get("backend", {})
        cur_restarts = tstate.get("Restarts", 0)
        cur_state = tstate.get("State")
        client_status = detail.get("ClientStatus")
        if not detected_down and (cur_state != "running" or cur_restarts > pre_restarts):
            detected_down = True
            detected_at = time.monotonic()
            det_ms = round((detected_at - t0) * 1000, 1)
            log("DETECTED", f"Nomad detected task failure on alloc={alloc_id[:8]} (state={cur_state}, restarts={cur_restarts})")
            emit(
                ctx,
                phase="failure_detected",
                severity="critical",
                status="DETECTED",
                message=f"Nomad detected task failure on alloc {alloc_id[:8]} (state={cur_state}, restarts={cur_restarts}) in {det_ms} ms.",
                alloc_id=alloc_id[:8],
                container=cname,
                diagnosis="Container process exited; Nomad Podman driver detected stopped task.",
                metrics={"detection_ms": det_ms, "restarts_before": pre_restarts, "restarts_after": cur_restarts, "requests_ok": req_ok, "requests_failed": req_fail},
            )

        if cur_state == "dead" or client_status == "failed":
            events_list = tstate.get("Events", [])
            last_ev = events_list[-1] if events_list else {}
            reason = f"{last_ev.get('Type', 'TaskDead')}: {last_ev.get('DisplayMessage', 'Task remained dead')}"
            raise RecoveryError(
                f"Nomad allocation {alloc_id[:8]} entered state={cur_state} (client_status={client_status}; {reason}). "
                "Restart attempts may be exhausted."
            )

        if cur_restarts > pre_restarts and cur_state == "running" and restarted_at is None:
            restarted_at = time.monotonic()
            rec_ms = round((restarted_at - t0) * 1000, 1)
            log("RECOVERY", f"Nomad restarted task in-place on SAME alloc={alloc_id[:8]} (restarts={pre_restarts}->{cur_restarts}) in {rec_ms} ms")
            emit(
                ctx,
                phase="recovering",
                severity="warning",
                status="RECOVERING",
                message=f"Nomad restarted task in-place on same alloc {alloc_id[:8]} (restarts {pre_restarts}->{cur_restarts}); verifying /readyz.",
                alloc_id=alloc_id[:8],
                container=cname,
                metrics={"restart_ms": rec_ms, "restarts_before": pre_restarts, "restarts_after": cur_restarts, "requests_ok": req_ok, "requests_failed": req_fail},
            )

        r_code, _ = http_get(f"{APP_BASE}/readyz", timeout=2.0)
        if restarted_at is not None and r_code == 200:
            try:
                verify_individual_backends(2)
                ready_at = time.monotonic()
                alerts_seen = prom_alerts()
                break
            except RecoveryError:
                pass
        log("WAIT", f"elapsed={round(time.monotonic()-t0,1)}s nomad_state={cur_state} restarts={cur_restarts} ok={req_ok} fail={req_fail}")
        time.sleep(1.5)

    if restarted_at is None or ready_at is None:
        raise RecoveryError("Backend task restart did not complete and pass individual /readyz within 90s.")

    total_ms = round((ready_at - t0) * 1000, 1)
    det_ms = round(((detected_at or restarted_at) - t0) * 1000, 1)
    log("SUCCESS", f"Exp 1 passed: same alloc={alloc_id[:8]} recovered in {total_ms} ms (requests ok={req_ok}, failed={req_fail})")
    emit(
        ctx,
        phase="recovered",
        severity="info",
        status="RECOVERED",
        message=f"Backend recovered via in-place task restart on alloc {alloc_id[:8]} in {total_ms} ms (requests ok={req_ok}, failed={req_fail}).",
        alloc_id=alloc_id[:8],
        container=cname,
        diagnosis="Single backend replica crashed; second replica kept /api/health serving while Nomad restarted the task in-place.",
        recovery_mechanism="in_place_task_restart",
        metrics={
            "detection_ms": det_ms,
            "restart_ms": round((restarted_at - t0) * 1000, 1),
            "recovery_ms": total_ms,
            "elapsed_ms": total_ms,
            "restarts_before": pre_restarts,
            "restarts_after": cur_restarts,
            "requests_ok": req_ok,
            "requests_failed": req_fail,
        },
    )
    return {
        "id": "exp1-backend-task-failure",
        "title": "Backend Task Failure & In-Place Restart",
        "recovery_mode": "in_place_task_restart",
        "target_job": "resilience-cd-backend",
        "target_alloc": alloc_id[:8],
        "same_alloc_id_preserved": True,
        "restarts_before": pre_restarts,
        "restarts_after": cur_restarts,
        "restart_ms": round((restarted_at - t0) * 1000, 1),
        "total_recovery_ms": total_ms,
        "requests_ok": req_ok,
        "requests_failed": req_fail,
        "prometheus_alerts_observed": alerts_seen,
        "status": "passed",
        "verified_at": utc_now(),
    }


def run_exp2(ctx: dict) -> dict:
    """Experiment 2: Allocation stop -> Nomad replacement allocation (new alloc_id) & Prometheus refresh."""
    ctx["experiment_id"] = "exp2-allocation-replacement"
    ctx["incident_id"] = f"exp2-{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    ctx["title"] = "Experiment 2 — Allocation Replacement"
    ctx["workload"] = "resilience-cd-backend"
    emit(ctx, phase="preflight", severity="info", status="RUNNING", message="Running preflight checks on resilience-cd-backend (2 replicas).")
    allocs = preflight_backend(2)
    old_alloc = allocs[0]
    old_id = old_alloc["ID"]
    old_ids = {a["ID"] for a in allocs}

    log("INFO", f"Selected alloc={old_id[:8]} for full allocation replacement (new alloc ID expected).")
    log("FAULT", f"Running 'nomad alloc stop {old_id[:8]}'...")
    t0 = time.monotonic()
    nomad_cli("alloc", "stop", old_id)
    ctx["fault_injected"] = True
    emit(
        ctx,
        phase="fault_injected",
        severity="warning",
        status="INJECTING",
        message=f"Stopped Nomad allocation {old_id[:8]} to trigger full allocation replacement.",
        alloc_id=old_id[:8],
        recovery_mechanism="allocation_replacement",
    )

    new_id = None
    prom_refreshed_at = None
    req_ok = 0
    req_fail = 0
    deadline = t0 + 90.0
    while time.monotonic() < deadline:
        code, _ = http_get(f"{APP_BASE}/api/health", timeout=2.0)
        if code == 200:
            req_ok += 1
        else:
            req_fail += 1

        cur = cd_allocs("resilience-cd-backend")
        cur_ids = {a["ID"] for a in cur}
        added = cur_ids - old_ids
        if added and len(cur) == 2 and new_id is None:
            cand = next(iter(added))
            detail = nomad_api(f"/v1/allocation/{cand}")
            if detail.get("TaskStates", {}).get("backend", {}).get("State") == "running":
                new_id = cand
                log("RECOVERY", f"Nomad scheduled replacement alloc={new_id[:8]} (replaced {old_id[:8]})")
                emit(
                    ctx,
                    phase="recovering",
                    severity="warning",
                    status="RECOVERING",
                    message=f"Nomad scheduled replacement alloc {new_id[:8]} (replacing {old_id[:8]}); waiting for Prometheus target refresh.",
                    alloc_id=new_id[:8],
                    metrics={"requests_ok": req_ok, "requests_failed": req_fail},
                )

        if new_id:
            targets = [
                t for t in prom_targets()
                if t.get("labels", {}).get("job") == "resilience-cd-backend" and t.get("health") == "up"
            ]
            target_allocs = {t.get("labels", {}).get("allocation") for t in targets}
            if new_id[:8] in target_allocs and old_id[:8] not in target_allocs:
                verify_individual_backends(2)
                prom_refreshed_at = time.monotonic()
                break
        log("WAIT", f"elapsed={round(time.monotonic()-t0,1)}s running_allocs={len(cur)} new_alloc={new_id[:8] if new_id else 'pending'}")
        time.sleep(1.5)

    if not new_id or not prom_refreshed_at:
        raise RecoveryError("Allocation replacement or Prometheus target refresh timed out after 90s.")
    dep_code, _ = http_get(f"{APP_BASE}/api/deployments", timeout=3.0)
    if dep_code != 200:
        raise RecoveryError(f"Shared history endpoint failed after allocation replacement: HTTP {dep_code}")

    rep_ms = round((prom_refreshed_at - t0) * 1000, 1)
    log("SUCCESS", f"Exp 2 passed: {old_id[:8]} -> {new_id[:8]} in {rep_ms} ms (requests ok={req_ok}, failed={req_fail})")
    emit(
        ctx,
        phase="recovered",
        severity="info",
        status="RECOVERED",
        message=f"Replacement alloc {new_id[:8]} healthy and discovered by Prometheus in {rep_ms} ms (requests ok={req_ok}, failed={req_fail}).",
        alloc_id=new_id[:8],
        diagnosis=f"Stopped allocation {old_id[:8]} was replaced by {new_id[:8]} and Prometheus updated file_sd targets.",
        recovery_mechanism="allocation_replacement",
        metrics={"recovery_ms": rep_ms, "elapsed_ms": rep_ms, "requests_ok": req_ok, "requests_failed": req_fail},
    )
    return {
        "id": "exp2-allocation-replacement",
        "title": "Allocation Replacement & Target Refresh",
        "recovery_mode": "allocation_replacement",
        "target_job": "resilience-cd-backend",
        "old_alloc": old_id[:8],
        "new_alloc": new_id[:8],
        "replacement_ms": rep_ms,
        "requests_ok": req_ok,
        "requests_failed": req_fail,
        "shared_history_status": dep_code,
        "status": "passed",
        "verified_at": utc_now(),
    }


def run_exp3(ctx: dict) -> dict:
    """Experiment 3: History service recovery & SQLite persistence."""
    ctx["experiment_id"] = "exp3-history-service-recovery"
    ctx["incident_id"] = f"exp3-{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    ctx["title"] = "Experiment 3 — History Service Failure"
    ctx["workload"] = "resilience-cd-history"
    emit(ctx, phase="preflight", severity="info", status="RUNNING", message="Running preflight checks on resilience-cd-history (single SQLite writer).")
    log("INFO", "Running preflight checks for resilience-cd-history (single SQLite writer)...")
    ensure_no_active_deployment()
    h_allocs = cd_allocs("resilience-cd-history")
    if len(h_allocs) != 1:
        raise RecoveryError(f"Expected exactly 1 running history allocation, got {len(h_allocs)}.")
    h_alloc = h_allocs[0]
    alloc_id = h_alloc["ID"]
    pre_restarts = h_alloc.get("TaskStates", {}).get("history", {}).get("Restarts", 0)
    cname = find_container("resilience-cd-history", alloc_id)
    log("PASS", f"Verified history alloc={alloc_id[:8]} container={cname} restarts_before={pre_restarts}")

    marker = f"phase12-exp3-{int(time.time())}"
    h_svcs = nomad_api("/v1/service/resilience-cd-history")
    h_url = f"http://{h_svcs[0]['Address']}:{h_svcs[0]['Port']}/events"
    tok = podman_cmd("unshare", "cat", str(HISTORY_TOKEN_FILE)).strip()
    ev_payload = json.dumps({
        "id": marker,
        "event_type": "incident",
        "timestamp": utc_now(),
        "source": "phase12-recovery-runner",
        "resource": "resilience-cd-history",
        "status": "resolved",
        "metadata": {"experiment": "exp3-history-service-recovery", "note": "SQLite persistence verification"},
    }).encode("utf-8")
    req = urllib.request.Request(
        h_url, data=ev_payload, method="POST",
        headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=5) as r:
        if r.status not in (200, 204):
            raise RecoveryError(f"Failed to insert SQLite marker: HTTP {r.status}")
    log("PASS", f"Inserted SQLite persistence marker {marker}")

    log("FAULT", f"Stopping history container {cname}...")
    t0 = time.monotonic()
    podman_cmd("stop", "-t", "1", cname)
    ctx["fault_injected"] = True
    emit(
        ctx,
        phase="fault_injected",
        severity="warning",
        status="INJECTING",
        message=f"Stopped history container {cname} (alloc {alloc_id[:8]}) after inserting marker {marker}.",
        alloc_id=alloc_id[:8],
        container=cname,
        recovery_mechanism="in_place_task_restart",
        metrics={"restarts_before": pre_restarts},
    )

    saw_degraded_503 = False
    recovered_at = None
    cur_restarts = pre_restarts
    deadline = t0 + 90.0
    while time.monotonic() < deadline:
        r_code, _ = http_get(f"{APP_BASE}/readyz", timeout=2.0)
        if r_code == 503 and not saw_degraded_503:
            saw_degraded_503 = True
            log("DETECTED", "CD /readyz returned HTTP 503 (unready) while history writer was down.")
            emit(
                ctx,
                phase="failure_detected",
                severity="critical",
                status="DETECTED",
                message="CD /readyz returned HTTP 503 while history SQLite writer was down.",
                alloc_id=alloc_id[:8],
                container=cname,
                diagnosis="History service exited; /readyz reported unready until Nomad restarted it.",
                metrics={"detection_ms": round((time.monotonic() - t0) * 1000, 1)},
            )
        detail = nomad_api(f"/v1/allocation/{alloc_id}")
        tstate = detail.get("TaskStates", {}).get("history", {})
        cur_restarts = tstate.get("Restarts", 0)
        if cur_restarts > pre_restarts and tstate.get("State") == "running" and r_code == 200:
            recovered_at = time.monotonic()
            log("RECOVERY", f"History task restarted (restarts={pre_restarts}->{cur_restarts}) and /readyz restored HTTP 200.")
            break
        log("WAIT", f"elapsed={round(time.monotonic()-t0,1)}s /readyz={r_code} restarts={cur_restarts}")
        time.sleep(1.5)

    if recovered_at is None:
        raise RecoveryError("History service did not recover within 90s.")
    inc_code, inc_body = http_get(f"{APP_BASE}/api/incidents?limit=50", timeout=5.0)
    if inc_code != 200 or marker not in inc_body:
        raise RecoveryError("Persisted SQLite marker not found in /api/incidents after recovery!")
    if len(cd_allocs("resilience-cd-history")) != 1:
        raise RecoveryError("Single-writer invariant violated for resilience-cd-history!")

    total_ms = round((recovered_at - t0) * 1000, 1)
    log("SUCCESS", f"Exp 3 passed: history recovered in {total_ms} ms, marker {marker} persisted, single-writer=1.")
    emit(
        ctx,
        phase="recovered",
        severity="info",
        status="RECOVERED",
        message=f"History service recovered in {total_ms} ms; SQLite marker {marker} persisted with single-writer=1.",
        alloc_id=alloc_id[:8],
        container=cname,
        diagnosis="Nomad restarted resilience-cd-history; SQLite volume preserved all records.",
        recovery_mechanism="in_place_task_restart",
        metrics={"recovery_ms": total_ms, "elapsed_ms": total_ms, "restarts_before": pre_restarts, "restarts_after": cur_restarts},
    )
    return {
        "id": "exp3-history-service-recovery",
        "title": "History Service Recovery & SQLite Persistence",
        "target_job": "resilience-cd-history",
        "target_alloc": alloc_id[:8],
        "marker": marker,
        "degraded_503_observed": saw_degraded_503,
        "restarts_before": pre_restarts,
        "restarts_after": cur_restarts,
        "total_recovery_ms": total_ms,
        "single_writer_count": 1,
        "sqlite_record_persisted": True,
        "status": "passed",
        "verified_at": utc_now(),
    }


def run_exp4(ctx: dict) -> dict:
    """Experiment 4: Controlled scaling 2 -> 3 -> 2 on resilience-cd-backend."""
    ctx["experiment_id"] = "exp4-controlled-scaling"
    ctx["incident_id"] = f"exp4-{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    ctx["title"] = "Experiment 4 — Horizontal Scaling (2 → 3 → 2)"
    ctx["workload"] = "resilience-cd-backend"
    emit(ctx, phase="preflight", severity="info", status="RUNNING", message="Running preflight checks before scaling resilience-cd-backend 2 -> 3 -> 2.")
    preflight_backend(2)

    log("FAULT", "Scaling resilience-cd-backend from 2 -> 3 replicas via Nomad...")
    t0 = time.monotonic()
    nomad_cli("job", "scale", "resilience-cd-backend", "backend", "3")
    ctx["fault_injected"] = True
    emit(ctx, phase="fault_injected", severity="info", status="SCALING", message="Triggered Nomad scale-out from 2 to 3 backend replicas.", recovery_mechanism="nomad_horizontal_scaling")

    scaled_out_at = None
    deadline = t0 + 90.0
    while time.monotonic() < deadline:
        running = cd_allocs("resilience-cd-backend")
        up_targets = [
            t for t in prom_targets()
            if t.get("labels", {}).get("job") == "resilience-cd-backend" and t.get("health") == "up"
        ]
        if len(running) == 3 and len(up_targets) == 3:
            verify_individual_backends(3)
            scaled_out_at = time.monotonic()
            log("PASS", f"Scaled out to 3 healthy replicas & 3 Prometheus targets UP in {round((scaled_out_at-t0)*1000,1)} ms")
            break
        log("WAIT", f"scale-out elapsed={round(time.monotonic()-t0,1)}s running={len(running)} prom_up={len(up_targets)}")
        time.sleep(1.5)
    if scaled_out_at is None:
        raise RecoveryError("Scale out to 3 replicas / Prometheus discovery timed out after 90s.")

    traffic = probe_app_window(4.0, interval_s=0.5)
    if traffic["requests_failed"] != 0:
        raise RecoveryError(f"Unexpected request failures at 3 replicas: {traffic}")
    log("PASS", f"Verified traffic at 3 replicas: {traffic['requests_ok']} ok, {traffic['requests_failed']} failed")

    log("RECOVERY", "Restoring resilience-cd-backend from 3 -> 2 replicas...")
    t1 = time.monotonic()
    nomad_cli("job", "scale", "resilience-cd-backend", "backend", "2")
    scaled_in_at = None
    deadline2 = t1 + 90.0
    while time.monotonic() < deadline2:
        running = cd_allocs("resilience-cd-backend")
        up_targets = [
            t for t in prom_targets()
            if t.get("labels", {}).get("job") == "resilience-cd-backend" and t.get("health") == "up"
        ]
        if len(running) == 2 and len(up_targets) == 2:
            verify_individual_backends(2)
            scaled_in_at = time.monotonic()
            break
        log("WAIT", f"scale-in elapsed={round(time.monotonic()-t1,1)}s running={len(running)} prom_up={len(up_targets)}")
        time.sleep(1.5)
    if scaled_in_at is None:
        raise RecoveryError("Scale in to 2 replicas / Prometheus discovery timed out after 90s.")

    out_ms = round((scaled_out_at - t0) * 1000, 1)
    in_ms = round((scaled_in_at - t1) * 1000, 1)
    log("SUCCESS", f"Exp 4 passed: scale-out={out_ms} ms, scale-in={in_ms} ms, final_replicas=2")
    emit(
        ctx,
        phase="recovered",
        severity="info",
        status="RECOVERED",
        message=f"Horizontal scaling completed: scale-out={out_ms} ms, scale-in={in_ms} ms, final_replicas=2.",
        diagnosis="Nomad scaled backend 2 -> 3 -> 2 with zero failed requests.",
        recovery_mechanism="nomad_horizontal_scaling",
        metrics={"scale_out_ms": out_ms, "scale_in_ms": in_ms, "recovery_ms": round(out_ms + in_ms, 1), "requests_ok": traffic["requests_ok"], "requests_failed": traffic["requests_failed"]},
    )
    return {
        "id": "exp4-controlled-scaling",
        "title": "Controlled Backend Scaling (2 -> 3 -> 2)",
        "target_job": "resilience-cd-backend",
        "scale_out_ms": out_ms,
        "scale_in_ms": in_ms,
        "traffic_at_3_replicas": traffic,
        "final_replicas": 2,
        "status": "passed",
        "verified_at": utc_now(),
    }


def run_exp5(ctx: dict) -> dict:
    """Experiment 5: Browser recovery via Playwright WebKit vs Phase 4 baseline (30066.72 ms)."""
    ctx["experiment_id"] = "exp5-browser-recovery"
    ctx["incident_id"] = f"exp5-{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    ctx["title"] = "Experiment 5 — Browser Disconnection & Recovery"
    ctx["workload"] = "resilience-cd-frontend"
    emit(ctx, phase="preflight", severity="info", status="RUNNING", message="Running preflight checks before full backend disconnection test.")
    preflight_backend(2)

    EV_DIR.mkdir(parents=True, exist_ok=True)
    script_path = EV_DIR / "_exp5_browser.mjs"
    script_path.write_text(
        """import { webkit } from '/home/lenovo/projects/resilience/frontend/node_modules/playwright-core/index.mjs';
import { execSync } from 'node:child_process';

const evDir = '/home/lenovo/projects/resilience/docs/evidence/migration/phase-12';
const browser = await webkit.launch();
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
await page.goto('http://127.0.0.1:8086/', { waitUntil: 'networkidle' });
await page.getByText(/connected/i).first().waitFor({ timeout: 10000 });

const containers = execSync("podman --remote=false ps --format '{{.Names}}' | grep '^backend-'", { encoding: 'utf8' })
  .trim().split('\\n').filter(Boolean);
const cdContainers = [];
for (const c of containers) {
  const net = execSync(`podman --remote=false inspect -f '{{range $k,$v := .NetworkSettings.Networks}}{{$k}}{{end}}' ${c}`, { encoding: 'utf8' }).trim();
  if (net === 'resilience-phase9-net') cdContainers.push(c);
}
if (cdContainers.length === 0) throw new Error('No CD backend containers found');

for (const c of cdContainers) execSync(`podman --remote=false stop -t 1 ${c}`);
const tDown = Date.now();
await page.getByRole('button', { name: 'Refresh' }).click();
const banner = page.getByText('Backend disconnected. Previous observations may be stale.');
await banner.waitFor({ timeout: 20000 });
const tDisconnected = Date.now();
await page.screenshot({ path: `${evDir}/exp5-disconnected.png`, fullPage: true });

await banner.waitFor({ state: 'detached', timeout: 60000 });
const tReconnected = Date.now();
await page.screenshot({ path: `${evDir}/exp5-reconnected.png`, fullPage: true });

await browser.close();
console.log(JSON.stringify({
  detect_disconnect_ms: tDisconnected - tDown,
  reconnect_ms: tReconnected - tDisconnected,
  containers_stopped: cdContainers.length
}));
"""
    )
    log("FAULT", "Stopping both CD backend containers while Playwright WebKit monitors http://127.0.0.1:8086/...")
    ctx["fault_injected"] = True
    emit(ctx, phase="fault_injected", severity="critical", status="INJECTING", message="Stopping both CD backend containers to test browser disconnection and automatic reconnection.", recovery_mechanism="nomad_restart_and_sse_replay")
    try:
        res = sp.run([NODE_BIN, str(script_path)], capture_output=True, text=True, check=True)
        metrics = json.loads(res.stdout.strip().splitlines()[-1])
    except sp.CalledProcessError as exc:
        raise RecoveryError(f"Browser recovery check failed: {exc.stderr.strip()}") from exc
    finally:
        script_path.unlink(missing_ok=True)

    verify_individual_backends(2)
    log("SUCCESS", f"Exp 5 passed: disconnect={metrics['detect_disconnect_ms']} ms, reconnect={metrics['reconnect_ms']} ms")
    emit(
        ctx,
        phase="recovered",
        severity="info",
        status="RECOVERED",
        message=f"Browser detected disconnect in {metrics['detect_disconnect_ms']} ms and reconnected in {metrics['reconnect_ms']} ms.",
        diagnosis="All backend replicas stopped; browser displayed connection-lost state and recovered automatically.",
        recovery_mechanism="nomad_restart_and_sse_replay",
        metrics={"detection_ms": metrics["detect_disconnect_ms"], "recovery_ms": metrics["reconnect_ms"]},
    )
    return {
        "id": "exp5-browser-recovery",
        "title": "Browser UI Reconnection & Recovery",
        "target_job": "resilience-cd-frontend",
        "detect_disconnect_ms": metrics["detect_disconnect_ms"],
        "reconnect_ms": metrics["reconnect_ms"],
        "phase4_baseline_reconnect_ms": BASELINE_RECONNECT_MS,
        "delta_vs_phase4_ms": round(metrics["reconnect_ms"] - BASELINE_RECONNECT_MS, 2),
        "containers_stopped": metrics["containers_stopped"],
        "status": "passed",
        "verified_at": utc_now(),
    }


EXPERIMENTS = {
    "1": run_exp1,
    "2": run_exp2,
    "3": run_exp3,
    "4": run_exp4,
    "5": run_exp5,
}


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--experiment", default="all", choices=["1", "2", "3", "4", "5", "all"])
    p.add_argument("--check-scope", default="", help="Validate job scope allowlist without mutating state")
    args = p.parse_args()

    if args.check_scope:
        try:
            assert_cd_job(args.check_scope)
            log("PASS", f"ALLOWED: {args.check_scope}")
            return 0
        except RecoveryError as exc:
            log("ERROR", str(exc))
            return 1

    ctx = {"fault_injected": False, "experiment_id": f"exp-{args.experiment}"}

    def _sig_handler(signum, _frame):
        raise KeyboardInterrupt(f"Received signal {signum}")

    signal.signal(signal.SIGINT, _sig_handler)
    signal.signal(signal.SIGTERM, _sig_handler)

    lock_fh = None
    try:
        lock_fh = acquire_recovery_lock()
        EV_DIR.mkdir(parents=True, exist_ok=True)
        keys = ["1", "2", "3", "4", "5"] if args.experiment == "all" else [args.experiment]
        existing = {}
        if SUMMARY_PATH.exists():
            try:
                for item in json.loads(SUMMARY_PATH.read_text()).get("experiments", []):
                    existing[item["id"]] = item
            except (OSError, json.JSONDecodeError, KeyError, TypeError):
                pass

        for k in keys:
            ctx["fault_injected"] = False
            result = EXPERIMENTS[k](ctx)
            existing[result["id"]] = result
            (EV_DIR / f"{result['id']}.json").write_text(json.dumps(result, indent=2) + "\n")
            print(json.dumps(result, indent=2), flush=True)
            if k != keys[-1]:
                time.sleep(3)

        summary = {
            "updated_at": utc_now(),
            "baseline_reconnect_ms": BASELINE_RECONNECT_MS,
            "baselines_untouched": check_baselines_untouched(),
            "experiments": [existing[k] for k in sorted(existing)],
        }
        SUMMARY_PATH.write_text(json.dumps(summary, indent=2) + "\n")
        return 0
    except KeyboardInterrupt:
        if ctx["fault_injected"]:
            inter_rec = bounded_interruption_recovery(ctx)
            print(json.dumps(inter_rec, indent=2), flush=True)
        else:
            log("INFO", "Interrupted before fault injection; no mutations performed.")
        return 130
    except RecoveryError as exc:
        log("ERROR", str(exc))
        emit(
            ctx,
            phase="failed",
            severity="critical",
            status="FAILED",
            message=str(exc),
            diagnosis=str(exc),
        )
        return 1
    finally:
        if lock_fh:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)
            lock_fh.close()


if __name__ == "__main__":
    sys.exit(main())
