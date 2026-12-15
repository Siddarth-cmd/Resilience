#!/usr/bin/env python3
"""Durable release state & Last-Known-Good (LKG) tracking for RESILIENCE Phase 13."""

import datetime as dt
import json
import os
import tempfile
from pathlib import Path

STATE_DIR = Path("/home/lenovo/.local/share/resilience-nomad/release-state")
STATE_FILE = STATE_DIR / "state.json"
LAST_DEPLOYED_FILE = Path("/home/lenovo/.local/share/resilience-nomad/last-deployed-build.json")
ARTIFACTS_DIR = Path("/home/lenovo/.local/share/resilience-buildbot/artifacts")


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")


def _atomic_write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def load_state() -> dict:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    state = {
        "updated_at": utc_now(),
        "current_status": "UNINITIALIZED",
        "candidate_release": None,
        "deployment_in_progress": None,
        "last_known_good": None,
        "failed_deployment": None,
        "rollback_in_progress": None,
        "rolled_back_release": None,
        "rollback_failure": None,
        "history": [],
    }
    if LAST_DEPLOYED_FILE.exists():
        last = json.loads(LAST_DEPLOYED_FILE.read_text(encoding="utf-8"))
        bnum = int(last["buildnumber"])
        bdir = ARTIFACTS_DIR / f"build-{bnum}"
        lkg = {
            "buildnumber": bnum,
            "revision": last["revision"],
            "build_dir": str(bdir),
            "backend_digest": last["backend_digest"],
            "frontend_digest": last["frontend_digest"],
            "history_digest": last["backend_digest"],
            "endpoint": last.get("endpoint", "http://127.0.0.1:8086"),
            "verified_at": utc_now(),
        }
        state["last_known_good"] = lkg
        state["current_status"] = "LAST_KNOWN_GOOD"
        state["history"].append({
            "event": "LKG_INITIALIZED",
            "timestamp": utc_now(),
            **lkg,
        })
        _atomic_write(STATE_FILE, state)
    return state


def save_state(state: dict) -> None:
    state["updated_at"] = utc_now()
    _atomic_write(STATE_FILE, state)


def record_event(state: dict, event: str, payload: dict) -> None:
    entry = {"event": event, "timestamp": utc_now(), **payload}
    hist = state.setdefault("history", [])
    hist.append(entry)
    if len(hist) > 100:
        state["history"] = hist[-100:]
