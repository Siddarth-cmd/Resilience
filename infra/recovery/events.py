#!/usr/bin/env python3
"""Shared atomic event & incident publisher for RESILIENCE real-time command center.

Writes sanitized, read-only operational events to:
  - /home/lenovo/.local/share/resilience-collector/events.jsonl
  - /home/lenovo/.local/share/resilience-collector/incidents.json

Both files live in the host directory mounted read-only as /telemetry inside
resilience-cd-backend replicas, so every backend replica streams the exact same
persisted events and survives single-replica crashes.
"""

from __future__ import annotations

import datetime as dt
import fcntl
import json
import os
import re
import tempfile
from pathlib import Path

STATE_DIR = Path(os.getenv("RESILIENCE_TELEMETRY_DIR", "/home/lenovo/.local/share/resilience-collector"))
EVENTS_PATH = STATE_DIR / "events.jsonl"
INCIDENTS_PATH = STATE_DIR / "incidents.json"
EVENTS_LOCK_PATH = STATE_DIR / "events.lock"
MAX_INCIDENTS = 100
MAX_EVENTS_BYTES = 4 * 1024 * 1024

_SECRET_RE = re.compile(r"(?i)(?:(token|password|secret|authorization)\s*[:=]\s*(?:bearer\s+)?\S+|(bearer)\s+\S+)")


def utc_now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")


def sanitize_text(text: str) -> str:
    def _repl(m: re.Match) -> str:
        key = m.group(1) or m.group(2) or "secret"
        return f"{key}=[REDACTED]"

    return _SECRET_RE.sub(_repl, str(text))


def _write_atomic(path: Path, text: str, mode: int = 0o644) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8") as tmp:
        tmp.write(text)
        tmp_path = Path(tmp.name)
    os.chmod(tmp_path, mode)
    os.replace(tmp_path, path)


def _next_seq_unlocked() -> int:
    if not EVENTS_PATH.exists():
        return 1
    last_seq = 0
    try:
        with EVENTS_PATH.open("r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    last_seq = max(last_seq, int(json.loads(line).get("seq", 0)))
                except (ValueError, TypeError, json.JSONDecodeError):
                    continue
    except OSError:
        return 1
    return last_seq + 1


def _load_incidents_unlocked() -> list[dict]:
    if not INCIDENTS_PATH.exists():
        return []
    try:
        doc = json.loads(INCIDENTS_PATH.read_text(encoding="utf-8"))
        items = doc.get("incidents", []) if isinstance(doc, dict) else []
        return items if isinstance(items, list) else []
    except (OSError, json.JSONDecodeError, ValueError):
        return []


def publish_event(
    *,
    incident_id: str,
    category: str,
    phase: str,
    severity: str,
    workload: str,
    status: str,
    title: str,
    message: str,
    experiment_id: str | None = None,
    alloc_id: str | None = None,
    container: str | None = None,
    diagnosis: str | None = None,
    recovery_mechanism: str | None = None,
    metrics: dict | None = None,
    log_line: str | None = None,
) -> dict:
    """Atomically append a sanitized operational event and update incidents.json."""
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(STATE_DIR, 0o755)
    except OSError:
        pass

    ts = utc_now_iso()
    clean_msg = sanitize_text(message)
    clean_diag = sanitize_text(diagnosis) if diagnosis else None
    clean_log = sanitize_text(log_line) if log_line else None

    with EVENTS_LOCK_PATH.open("a+", encoding="utf-8") as lock_fh:
        fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)
        try:
            seq = _next_seq_unlocked()
            event = {
                "seq": seq,
                "timestamp": ts,
                "incident_id": incident_id,
                "category": category,
                "experiment_id": experiment_id,
                "phase": phase,
                "severity": severity,
                "workload": workload,
                "alloc_id": alloc_id,
                "container": container,
                "status": status,
                "title": sanitize_text(title),
                "message": clean_msg,
                "diagnosis": clean_diag,
                "recovery_mechanism": recovery_mechanism,
                "metrics": metrics or {},
                "log_line": clean_log,
            }

            # Rotate events.jsonl if it grows beyond MAX_EVENTS_BYTES
            if EVENTS_PATH.exists() and EVENTS_PATH.stat().st_size > MAX_EVENTS_BYTES:
                lines = EVENTS_PATH.read_text(encoding="utf-8", errors="replace").splitlines()[-500:]
                _write_atomic(EVENTS_PATH, "\n".join(lines) + ("\n" if lines else ""))

            with EVENTS_PATH.open("a", encoding="utf-8") as efh:
                efh.write(json.dumps(event) + "\n")
            try:
                os.chmod(EVENTS_PATH, 0o644)
            except OSError:
                pass

            incidents = _load_incidents_unlocked()
            inc = next((i for i in incidents if i.get("incident_id") == incident_id), None)
            if inc is None:
                inc = {
                    "incident_id": incident_id,
                    "experiment_id": experiment_id,
                    "category": category,
                    "title": sanitize_text(title),
                    "workload": workload,
                    "alloc_id": alloc_id,
                    "container": container,
                    "severity": severity,
                    "status": status,
                    "started_at": ts,
                    "detected_at": None,
                    "resolved_at": None,
                    "updated_at": ts,
                    "diagnosis": clean_diag,
                    "recovery_mechanism": recovery_mechanism,
                    "metrics": {},
                    "timeline": [],
                    "logs": [],
                }
                incidents.insert(0, inc)
            else:
                # Move updated incident to top
                incidents = [inc] + [i for i in incidents if i.get("incident_id") != incident_id]

            inc["updated_at"] = ts
            inc["status"] = status
            inc["severity"] = severity
            if alloc_id:
                inc["alloc_id"] = alloc_id
            if container:
                inc["container"] = container
            if clean_diag:
                inc["diagnosis"] = clean_diag
            if recovery_mechanism:
                inc["recovery_mechanism"] = recovery_mechanism
            if metrics:
                merged = dict(inc.get("metrics") or {})
                merged.update(metrics)
                inc["metrics"] = merged
            if phase == "failure_detected" and not inc.get("detected_at"):
                inc["detected_at"] = ts
            if status in {"RECOVERED", "FAILED", "INTERRUPTED", "ROLLED_BACK", "REJECTED"}:
                inc["resolved_at"] = ts

            inc.setdefault("timeline", []).append(
                {
                    "seq": seq,
                    "timestamp": ts,
                    "phase": phase,
                    "status": status,
                    "message": clean_msg,
                }
            )
            if clean_log:
                logs = inc.setdefault("logs", [])
                logs.append(clean_log)
                if len(logs) > 80:
                    inc["logs"] = logs[-80:]

            incidents = incidents[:MAX_INCIDENTS]
            _write_atomic(
                INCIDENTS_PATH,
                json.dumps({"updated_at": ts, "latest_seq": seq, "incidents": incidents}, indent=2) + "\n",
            )
            return event
        finally:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)
