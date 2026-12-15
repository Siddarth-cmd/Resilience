#!/usr/bin/env python3
"""Least-privilege read-only host telemetry collector and Prometheus exporter for RESILIENCE.

1. Writes sanitized JSON snapshot to ~/.local/share/resilience-collector/snapshot.json
2. Writes Prometheus file_sd targets to ~/.local/share/resilience-collector/cd-targets.json
3. Serves low-cardinality Prometheus metrics on http://127.0.0.1:9105/metrics
"""

import base64
import datetime as dt
import http.server
import json
import os
import re
import signal
import ssl
import subprocess as sp
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "recovery"))
from events import publish_event  # noqa: E402

STATE_DIR = Path("/home/lenovo/.local/share/resilience-collector")
SNAPSHOT_PATH = STATE_DIR / "snapshot.json"
TARGETS_PATH = STATE_DIR / "cd-targets.json"
NOMAD_READER_TOKEN = Path("/home/lenovo/.local/share/resilience-nomad/acl/reader.token")
REGISTRY_CA = Path("/home/lenovo/.local/share/resilience-registry/certs/ca.crt")
REGISTRY_PASS = Path("/home/lenovo/.local/share/resilience-registry/auth/registry.pass")
ARTIFACTS_DIR = Path("/home/lenovo/.local/share/resilience-buildbot/artifacts")
LAST_DEPLOYED = Path("/home/lenovo/.local/share/resilience-nomad/last-deployed-build.json")
REPO_DIR = Path("/home/lenovo/projects/resilience")

RUNNING = True
METRICS_LOCK = threading.Lock()
METRICS_TEXT = "# HELP resilience_collector_up Collector status\n# TYPE resilience_collector_up gauge\nresilience_collector_up 1\n"
PREV_STATE: dict = {"initialized": False, "cd_allocs": {}, "build_id": None, "release_status": None}


def _stop(_sig, _frame):
    global RUNNING
    RUNNING = False


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def http_json(url: str, headers: dict | None = None, ctx: ssl.SSLContext | None = None) -> object:
    req = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(req, context=ctx, timeout=4) as resp:
        return json.loads(resp.read().decode("utf-8"))


def parse_mem_bytes(raw: str) -> float:
    m = re.match(r"^\s*([0-9.]+)\s*([kKmMgG]?i?[bB])", raw.split("/")[0])
    if not m:
        return 0.0
    val = float(m.group(1))
    unit = m.group(2).lower()
    mult = {
        "b": 1,
        "kb": 1000,
        "kib": 1024,
        "mb": 1000**2,
        "mib": 1024**2,
        "gb": 1000**3,
        "gib": 1024**3,
    }.get(unit, 1)
    return val * mult


def write_atomic(path: Path, text: str, mode: int = 0o644) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as tmp:
        tmp.write(text)
        tmp_path = Path(tmp.name)
    os.chmod(tmp_path, mode)
    os.replace(tmp_path, path)


def collect_nomad() -> dict:
    try:
        token = NOMAD_READER_TOKEN.read_text().strip()
        hdr = {"X-Nomad-Token": token}
        nodes = http_json("http://127.0.0.1:4646/v1/nodes", headers=hdr)
        jobs = http_json("http://127.0.0.1:4646/v1/jobs", headers=hdr)
        allocs = http_json("http://127.0.0.1:4646/v1/allocations", headers=hdr)
        services = http_json("http://127.0.0.1:4646/v1/services", headers=hdr)

        node_summary = [
            {
                "id": n["ID"][:8],
                "name": n["Name"],
                "datacenter": n["Datacenter"],
                "status": n["Status"],
                "eligibility": n["SchedulingEligibility"],
            }
            for n in nodes
        ]
        job_summary = [
            {
                "id": j["ID"],
                "type": j["Type"],
                "status": j["Status"],
                "summary": j.get("JobSummary", {}).get("Summary", {}),
            }
            for j in jobs
        ]
        alloc_summary = [
            {
                "id": a["ID"][:8],
                "job_id": a["JobID"],
                "environment": "cd" if a["JobID"].startswith("resilience-cd-") else "baseline",
                "task_group": a["TaskGroup"],
                "client_status": a["ClientStatus"],
                "desired_status": a["DesiredStatus"],
                "node_name": a.get("NodeName", ""),
                "tasks": {
                    tname: {
                        "state": tinfo.get("State"),
                        "restarts": tinfo.get("Restarts", 0),
                    }
                    for tname, tinfo in (a.get("TaskStates") or {}).items()
                },
                "create_time": a.get("CreateTime"),
            }
            for a in allocs
            if a.get("DesiredStatus") == "run" or a.get("ClientStatus") == "running"
        ]
        cd_running = [a for a in alloc_summary if a["environment"] == "cd" and a["client_status"] == "running"]
        cd_backends = [a for a in cd_running if a["job_id"] == "resilience-cd-backend"]
        baseline_running = [a for a in alloc_summary if a["environment"] == "baseline" and a["client_status"] == "running"]

        # Update Prometheus file_sd targets for active CD backend allocations
        sd_targets = []
        try:
            cd_svcs = http_json("http://127.0.0.1:4646/v1/service/resilience-cd-backend", headers=hdr)
            for s in cd_svcs:
                sd_targets.append({
                    "targets": [f"{s['Address']}:{s['Port']}"],
                    "labels": {
                        "environment": "cd",
                        "service": "resilience-backend",
                        "job_id": "resilience-cd-backend",
                        "allocation": s["AllocID"][:8],
                    },
                })
        except Exception:
            pass
        write_atomic(TARGETS_PATH, json.dumps(sd_targets, indent=2) + "\n")

        # Check CD history service health
        history_healthy = 0
        try:
            h_svcs = http_json("http://127.0.0.1:4646/v1/service/resilience-cd-history", headers=hdr)
            if h_svcs:
                h_url = f"http://{h_svcs[0]['Address']}:{h_svcs[0]['Port']}/readyz"
                with urllib.request.urlopen(h_url, timeout=2) as r:
                    if r.status == 200:
                        history_healthy = 1
        except Exception:
            history_healthy = 0

        svc_names = []
        for ns_entry in services:
            for s in ns_entry.get("Services", []):
                svc_names.append(s["ServiceName"])

        return {
            "availability": "available",
            "updated_at": utc_now(),
            "reason": "Nomad read-only API reachable.",
            "data": {
                "nodes": node_summary,
                "jobs": job_summary,
                "allocations": alloc_summary,
                "cd_running_count": len(cd_running),
                "cd_backend_replicas": len(cd_backends),
                "baseline_running_count": len(baseline_running),
                "cd_history_healthy": history_healthy,
                "services": sorted(set(svc_names)),
            },
        }
    except Exception as exc:
        return {
            "availability": "unavailable",
            "updated_at": utc_now(),
            "reason": f"Nomad API unavailable ({type(exc).__name__}).",
            "data": None,
        }


def collect_buildbot() -> dict:
    try:
        builds_raw = http_json("http://127.0.0.1:8010/api/v2/builds?order=-number&limit=12")["builds"]
        builds = []
        for b in builds_raw:
            bid = b["buildid"]
            steps_raw = http_json(f"http://127.0.0.1:8010/api/v2/builds/{bid}/steps")["steps"]
            meta_file = ARTIFACTS_DIR / f"build-{b['number']}" / "build-metadata.json"
            rev = None
            if meta_file.exists():
                rev = json.loads(meta_file.read_text()).get("revision")
            started = b.get("started_at")
            complete_at = b.get("complete_at")
            dur_s = round(complete_at - started, 1) if (started and complete_at) else None
            builds.append({
                "buildid": bid,
                "number": b["number"],
                "results": b["results"],
                "status": "SUCCESS" if b["results"] == 0 else ("RUNNING" if not b["complete"] else "FAILURE"),
                "state_string": b["state_string"],
                "revision": rev,
                "started_at": dt.datetime.fromtimestamp(started, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if started else None,
                "complete_at": dt.datetime.fromtimestamp(complete_at, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if complete_at else None,
                "duration_seconds": dur_s,
                "steps": [
                    {
                        "number": s["number"],
                        "name": s["name"],
                        "status": "SUCCESS" if s["results"] == 0 else ("FAILURE" if s["results"] == 2 else "SKIPPED"),
                    }
                    for s in steps_raw
                ],
            })
        return {
            "availability": "available",
            "updated_at": utc_now(),
            "reason": "Buildbot REST API reachable.",
            "data": {"builds": builds, "latest": builds[0] if builds else None},
        }
    except Exception as exc:
        return {
            "availability": "unavailable",
            "updated_at": utc_now(),
            "reason": f"Buildbot API unavailable ({type(exc).__name__}).",
            "data": None,
        }


def collect_security() -> dict:
    try:
        def load_gate(path: Path) -> dict | None:
            return json.loads(path.read_text()) if path.exists() else None

        b6_dir = REPO_DIR / "docs/evidence/migration/phase-07/build6-gate"
        b6_back = load_gate(b6_dir / "backend-gate.json")
        b6_front = load_gate(b6_dir / "frontend-gate.json")

        latest_build_dir = None
        if ARTIFACTS_DIR.exists():
            candidates = sorted(
                [d for d in ARTIFACTS_DIR.iterdir() if d.is_dir() and (d / "security/aggregate-gate.json").exists()],
                key=lambda p: int(p.name.split("-")[1]) if p.name.startswith("build-") and p.name.split("-")[1].isdigit() else 0,
                reverse=True,
            )
            if candidates:
                latest_build_dir = candidates[0]

        latest_sec = None
        if latest_build_dir:
            sec = latest_build_dir / "security"
            agg = load_gate(sec / "aggregate-gate.json")
            back = load_gate(sec / "backend-gate.json")
            front = load_gate(sec / "frontend-gate.json")
            findings = []
            for role in ("backend", "frontend"):
                raw_path = sec / f"{role}-grype.json"
                if raw_path.exists():
                    raw = json.loads(raw_path.read_text())
                    for m in raw.get("matches", [])[:25]:
                        v = m.get("vulnerability", {})
                        a = m.get("artifact", {})
                        findings.append({
                            "image": role,
                            "vulnerability_id": v.get("id"),
                            "severity": v.get("severity"),
                            "package": a.get("name"),
                            "version": a.get("version"),
                            "fixed_versions": v.get("fix", {}).get("versions", []),
                        })
            latest_sec = {
                "build": latest_build_dir.name,
                "aggregate": agg,
                "backend": back,
                "frontend": front,
                "findings": findings,
            }

        return {
            "availability": "available",
            "updated_at": utc_now(),
            "reason": "Archived Grype reports loaded.",
            "data": {"latest": latest_sec, "baseline_build6": {"backend": b6_back, "frontend": b6_front}},
        }
    except Exception as exc:
        return {
            "availability": "unavailable",
            "updated_at": utc_now(),
            "reason": f"Security telemetry unavailable ({type(exc).__name__}).",
            "data": None,
        }


def collect_registry() -> dict:
    try:
        pw = REGISTRY_PASS.read_text().strip()
        tok = base64.b64encode(f"resilience-ci:{pw}".encode()).decode()
        ctx = ssl.create_default_context(cafile=str(REGISTRY_CA))
        hdr = {"Authorization": f"Basic {tok}"}
        catalog = http_json("https://127.0.0.1:5000/v2/_catalog", headers=hdr, ctx=ctx)
        repos = {}
        for r in catalog.get("repositories", []):
            tags = http_json(f"https://127.0.0.1:5000/v2/{r}/tags/list", headers=hdr, ctx=ctx)
            repos[r] = tags.get("tags", [])

        approved_releases = []
        if ARTIFACTS_DIR.exists():
            for d in sorted(ARTIFACTS_DIR.iterdir(), reverse=True):
                rm = d / "release-metadata.json"
                if rm.exists():
                    approved_releases.append(json.loads(rm.read_text()))
        deployed = json.loads(LAST_DEPLOYED.read_text()) if LAST_DEPLOYED.exists() else None
        rel_state_file = Path("/home/lenovo/.local/share/resilience-nomad/release-state/state.json")
        rel_state = json.loads(rel_state_file.read_text()) if rel_state_file.exists() else None
        return {
            "availability": "available",
            "updated_at": utc_now(),
            "reason": "Private OCI registry reachable over TLS.",
            "data": {
                "endpoint": "https://127.0.0.1:5000",
                "repositories": repos,
                "approved_releases": approved_releases[:10],
                "latest_deployed": deployed,
                "release_state": rel_state,
            },
        }
    except Exception as exc:
        return {
            "availability": "unavailable",
            "updated_at": utc_now(),
            "reason": f"Registry unavailable ({type(exc).__name__}).",
            "data": None,
        }


def collect_prometheus() -> dict:
    try:
        def qval(expr: str) -> tuple[float | None, str | None]:
            q = urllib.parse.urlencode({"query": expr})
            body = http_json(f"http://127.0.0.1:9090/api/v1/query?{q}")
            if body.get("status") != "success":
                return None, None
            res = body.get("data", {}).get("result", [])
            if not res:
                return None, None
            ts, val = res[0]["value"]
            num = float(val)
            iso = dt.datetime.fromtimestamp(float(ts), dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            return (num if num == num else None), iso

        req_rate, req_ts = qval('sum(rate(resilience_http_requests_total[2m]))')
        err_rate, err_ts = qval('sum(rate(resilience_http_requests_total{status_class="5xx"}[2m])) or vector(0)')
        p95_lat, lat_ts = qval('histogram_quantile(0.95, sum by (le) (rate(resilience_http_duration_seconds_bucket[2m])))')
        targets_raw = http_json("http://127.0.0.1:9090/api/v1/targets")
        active_targets = [
            {
                "job": t.get("labels", {}).get("job"),
                "instance": t.get("labels", {}).get("instance"),
                "allocation": t.get("labels", {}).get("allocation"),
                "health": t.get("health"),
                "lastScrape": t.get("lastScrape"),
            }
            for t in targets_raw.get("data", {}).get("activeTargets", [])
        ]
        alerts_raw = http_json("http://127.0.0.1:9090/api/v1/alerts")
        alerts = [
            {
                "name": a.get("labels", {}).get("alertname"),
                "severity": a.get("labels", {}).get("severity"),
                "state": a.get("state"),
                "summary": a.get("annotations", {}).get("summary"),
            }
            for a in alerts_raw.get("data", {}).get("alerts", [])
        ]

        return {
            "availability": "available",
            "updated_at": utc_now(),
            "reason": "Prometheus query API reachable.",
            "data": {
                "request_rate": {"value": req_rate, "unit": "requests/second", "sampled_at": req_ts},
                "error_rate": {"value": err_rate, "unit": "requests/second", "sampled_at": err_ts},
                "p95_latency": {"value": p95_lat, "unit": "seconds", "sampled_at": lat_ts},
                "targets": active_targets,
                "alerts": alerts,
            },
        }
    except Exception as exc:
        return {
            "availability": "unavailable",
            "updated_at": utc_now(),
            "reason": f"Prometheus unavailable ({type(exc).__name__}).",
            "data": None,
        }


def update_exporter_metrics(nomad_res: dict) -> None:
    global METRICS_TEXT
    lines = [
        "# HELP resilience_collector_last_success_timestamp_seconds Unix timestamp of last collector run",
        "# TYPE resilience_collector_last_success_timestamp_seconds gauge",
        f"resilience_collector_last_success_timestamp_seconds {time.time():.3f}",
    ]
    ndata = nomad_res.get("data") or {}
    lines += [
        "# HELP resilience_cd_backend_replicas_running Number of running CD backend allocations",
        "# TYPE resilience_cd_backend_replicas_running gauge",
        f"resilience_cd_backend_replicas_running {ndata.get('cd_backend_replicas', 0)}",
        "# HELP resilience_cd_history_healthy Health of CD history service (1=healthy, 0=unhealthy)",
        "# TYPE resilience_cd_history_healthy gauge",
        f"resilience_cd_history_healthy {ndata.get('cd_history_healthy', 0)}",
        "# HELP resilience_cd_task_restarts_total Task restarts per CD allocation",
        "# TYPE resilience_cd_task_restarts_total gauge",
    ]
    for a in ndata.get("allocations", []):
        if a.get("environment") == "cd":
            for tname, tinfo in a.get("tasks", {}).items():
                lines.append(
                    f'resilience_cd_task_restarts_total{{job_id="{a["job_id"]}",alloc_id="{a["id"]}",task="{tname}"}} {tinfo.get("restarts", 0)}'
                )

    # Podman container CPU & memory for active CD network
    try:
        names = sp.check_output(
            ["podman", "--remote=false", "ps", "--filter", "network=resilience-phase9-net", "--format", "{{.Names}}"],
            text=True,
            timeout=4,
        ).splitlines()
        if names:
            stats = json.loads(
                sp.check_output(
                    ["podman", "--remote=false", "stats", "--no-stream", "--format", "json", *names],
                    text=True,
                    timeout=6,
                )
            )
            lines += [
                "# HELP resilience_cd_container_cpu_percent Container CPU percent",
                "# TYPE resilience_cd_container_cpu_percent gauge",
                "# HELP resilience_cd_container_memory_bytes Container memory usage in bytes",
                "# TYPE resilience_cd_container_memory_bytes gauge",
            ]
            for row in stats:
                cname = row.get("name") or row.get("Name", "unknown")
                job_id = "resilience-cd-" + cname.split("-")[0]
                cpu_str = str(row.get("cpu_percent") or row.get("CPU") or "0").rstrip("%")
                mem_str = str(row.get("mem_usage") or row.get("MemUsage") or "0B")
                try:
                    cpu_val = float(cpu_str)
                except ValueError:
                    cpu_val = 0.0
                mem_val = parse_mem_bytes(mem_str)
                lines.append(f'resilience_cd_container_cpu_percent{{container="{cname}",job_id="{job_id}"}} {cpu_val}')
                lines.append(f'resilience_cd_container_memory_bytes{{container="{cname}",job_id="{job_id}"}} {mem_val}')
    except Exception:
        pass

    with METRICS_LOCK:
        METRICS_TEXT = "\n".join(lines) + "\n"


class MetricsHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/metrics":
            self.send_response(404)
            self.end_headers()
            return
        with METRICS_LOCK:
            body = METRICS_TEXT.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        return


def collect_recovery() -> dict:
    summary_file = REPO_DIR / "docs/evidence/migration/phase-12/experiments-summary.json"
    if not summary_file.exists():
        return {
            "availability": "unavailable",
            "updated_at": utc_now(),
            "reason": "Phase 12 recovery summary not generated yet.",
            "data": None,
        }
    try:
        data = json.loads(summary_file.read_text())
        return {
            "availability": "available",
            "updated_at": utc_now(),
            "reason": "Phase 12 recovery experiment evidence loaded.",
            "data": data,
        }
    except Exception as exc:
        return {
            "availability": "unavailable",
            "updated_at": utc_now(),
            "reason": f"Failed to parse recovery summary ({type(exc).__name__}).",
            "data": None,
        }


def _podman_cd_containers() -> dict[str, dict]:
    """Return {container_name: {state, status}} for CD containers without failing."""
    out: dict[str, dict] = {}
    try:
        res = sp.run(
            ["podman", "--remote=false", "ps", "-a", "--format", "{{.Names}}\t{{.State}}\t{{.Status}}"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        for line in res.stdout.splitlines():
            parts = line.split("\t")
            if len(parts) >= 3:
                out[parts[0].strip()] = {"state": parts[1].strip(), "status": parts[2].strip()}
    except (OSError, sp.SubprocessError):
        pass
    return out


def _map_alloc_state(alloc: dict, release_status: str | None) -> str:
    if release_status in {"DEPLOYMENT_IN_PROGRESS", "ROLLBACK_IN_PROGRESS"}:
        return "deploying"
    cs = alloc.get("client_status")
    tasks = alloc.get("tasks") or {}
    tstates = [t.get("state") for t in tasks.values()]
    if cs == "failed" or "dead" in tstates:
        return "failed"
    if cs == "pending" or "pending" in tstates:
        return "restarting"
    if cs == "running" and all(s == "running" for s in tstates if s):
        return "healthy"
    return "unavailable"


def build_topology(nomad_res: dict, buildbot_res: dict, security_res: dict, registry_res: dict, prom_res: dict) -> dict:
    ndata = nomad_res.get("data") or {}
    allocs = [a for a in ndata.get("allocations", []) if a.get("environment") == "cd"]
    containers = _podman_cd_containers()
    rel_state = ((registry_res.get("data") or {}).get("release_state") or {}).get("current_status")

    def match_container(prefix: str) -> tuple[str | None, str | None]:
        for cname, info in containers.items():
            if cname.startswith(prefix):
                return cname, info["state"]
        return None, None

    backends = []
    frontend_node = None
    history_node = None
    for a in sorted(allocs, key=lambda x: (x.get("job_id", ""), x.get("create_time") or 0)):
        aid = a.get("id", "")
        jid = a.get("job_id", "")
        state = _map_alloc_state(a, rel_state)
        tasks = a.get("tasks") or {}
        restarts = sum(int(t.get("restarts", 0)) for t in tasks.values())
        if jid == "resilience-cd-backend":
            cname, cstate = match_container(f"backend-{aid}")
            if cstate in {"exited", "stopped", "dead"} and state == "healthy":
                state = "restarting"
            elif cstate == "paused":
                state = "failed"
            backends.append({
                "id": f"backend-{aid}",
                "label": f"Backend ({aid})",
                "job_id": jid,
                "alloc_id": aid,
                "container": cname or f"backend-{aid}",
                "container_state": cstate or "unknown",
                "status": state,
                "restarts": restarts,
            })
        elif jid == "resilience-cd-frontend":
            cname, cstate = match_container(f"frontend-{aid}")
            frontend_node = {
                "id": "frontend",
                "label": "Frontend (Nginx)",
                "job_id": jid,
                "alloc_id": aid,
                "container": cname or f"frontend-{aid}",
                "container_state": cstate or "unknown",
                "status": state,
                "restarts": restarts,
            }
        elif jid == "resilience-cd-history":
            cname, cstate = match_container(f"history-{aid}")
            if ndata.get("cd_history_healthy", 0) == 0 and state == "healthy":
                state = "restarting"
            history_node = {
                "id": "history",
                "label": "History (SQLite)",
                "job_id": jid,
                "alloc_id": aid,
                "container": cname or f"history-{aid}",
                "container_state": cstate or "unknown",
                "status": state,
                "restarts": restarts,
            }

    b_latest = (buildbot_res.get("data") or {}).get("latest") or {}
    b_status = "healthy" if buildbot_res.get("availability") == "available" else "unavailable"
    if b_latest.get("status") in {"building", "running"}:
        b_status = "deploying"
    elif b_latest.get("status") == "failure":
        b_status = "failed"

    reg_status = "healthy" if registry_res.get("availability") == "available" else "unavailable"
    reg_container = containers.get("resilience-registry", {}).get("state")
    if reg_container and reg_container != "running":
        reg_status = "failed"

    mon_status = "healthy" if prom_res.get("availability") == "available" else "unavailable"
    firing = [al for al in ((prom_res.get("data") or {}).get("alerts") or []) if al.get("state") == "firing"]
    if firing and mon_status == "healthy":
        mon_status = "restarting"

    return {
        "updated_at": utc_now(),
        "release_status": rel_state,
        "nginx": {
            "id": "nginx",
            "label": "Nginx Edge (8086)",
            "status": frontend_node["status"] if frontend_node else "unavailable",
        },
        "frontend": frontend_node or {"id": "frontend", "label": "Frontend (Nginx)", "status": "unavailable"},
        "backends": backends,
        "history": history_node or {"id": "history", "label": "History (SQLite)", "status": "unavailable"},
        "nomad": {"id": "nomad", "label": "Nomad (4646)", "status": "healthy" if nomad_res.get("availability") == "available" else "unavailable"},
        "buildbot": {"id": "buildbot", "label": "Buildbot (8010)", "status": b_status, "latest_build": b_latest.get("number")},
        "registry": {"id": "registry", "label": "Registry (5000)", "status": reg_status},
        "monitoring": {"id": "monitoring", "label": "Prometheus + Grafana", "status": mon_status, "firing_alerts": len(firing)},
    }


def detect_and_emit_transitions(nomad_res: dict, buildbot_res: dict, security_res: dict, registry_res: dict) -> None:
    """Detect infrastructure state transitions outside runner.py and emit live events."""
    ndata = nomad_res.get("data") or {}
    cur_allocs = {
        a["id"]: {
            "job_id": a["job_id"],
            "client_status": a["client_status"],
            "tasks": a.get("tasks", {}),
        }
        for a in ndata.get("allocations", [])
        if a.get("environment") == "cd"
    }
    b_latest = (buildbot_res.get("data") or {}).get("latest") or {}
    b_key = (b_latest.get("number"), b_latest.get("status")) if b_latest else None
    rel_status = ((registry_res.get("data") or {}).get("release_state") or {}).get("current_status")

    if not PREV_STATE["initialized"]:
        PREV_STATE["initialized"] = True
        PREV_STATE["cd_allocs"] = cur_allocs
        PREV_STATE["build_id"] = b_key
        PREV_STATE["release_status"] = rel_status
        return

    recovery_active = False
    lock_file = Path("/home/lenovo/.local/share/resilience-nomad/recovery.lock")
    if lock_file.exists():
        import fcntl
        try:
            with lock_file.open("r+") as lfh:
                fcntl.flock(lfh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                fcntl.flock(lfh.fileno(), fcntl.LOCK_UN)
        except BlockingIOError:
            recovery_active = True
        except OSError:
            pass

    prev_allocs = PREV_STATE["cd_allocs"]
    for aid, info in cur_allocs.items():
        if recovery_active:
            continue
        prev = prev_allocs.get(aid)
        if not prev:
            continue
        for tname, tinfo in info["tasks"].items():
            pt = (prev.get("tasks") or {}).get(tname) or {}
            if tinfo.get("state") != pt.get("state") and tinfo.get("state") in {"pending", "dead"}:
                publish_event(
                    incident_id=f"nomad-{aid}",
                    category="nomad_task_event",
                    phase="failure_detected",
                    severity="critical",
                    workload=info["job_id"],
                    alloc_id=aid,
                    status="DETECTED" if tinfo.get("state") == "pending" else "FAILED",
                    title=f"{info['job_id']} task {tname} state -> {tinfo.get('state')}",
                    message=f"Nomad reported task {tname} on alloc {aid} transitioned {pt.get('state')} -> {tinfo.get('state')}.",
                    diagnosis=f"Task {tname} stopped or failed health check on allocation {aid}.",
                )
            elif tinfo.get("state") == "running" and pt.get("state") in {"pending", "dead"}:
                publish_event(
                    incident_id=f"nomad-{aid}",
                    category="nomad_task_event",
                    phase="recovered",
                    severity="info",
                    workload=info["job_id"],
                    alloc_id=aid,
                    status="RECOVERED",
                    title=f"{info['job_id']} task {tname} recovered",
                    message=f"Nomad restored task {tname} on alloc {aid} to running (restarts={tinfo.get('restarts', 0)}).",
                    metrics={"restarts_after": tinfo.get('restarts', 0)},
                )
            elif int(tinfo.get("restarts", 0)) > int(pt.get("restarts", 0)):
                publish_event(
                    incident_id=f"nomad-{aid}",
                    category="nomad_task_event",
                    phase="recovering",
                    severity="warning",
                    workload=info["job_id"],
                    alloc_id=aid,
                    status="RECOVERING",
                    title=f"{info['job_id']} task {tname} restarted ({pt.get('restarts', 0)} -> {tinfo.get('restarts', 0)})",
                    message=f"Nomad incremented restart count on alloc {aid} ({pt.get('restarts', 0)} -> {tinfo.get('restarts', 0)}).",
                    metrics={"restarts_before": pt.get("restarts", 0), "restarts_after": tinfo.get("restarts", 0)},
                )

    if b_key and b_key != PREV_STATE["build_id"] and b_latest.get("status") == "failure":
        bnum = b_latest.get("number")
        gate = ((security_res.get("data") or {}).get("latest") or {}).get("aggregate") or {}
        is_grype = gate.get("build") == str(bnum) and gate.get("approved") is False
        publish_event(
            incident_id=f"buildbot-{bnum}",
            category="security_gate" if is_grype else "ci_pipeline",
            phase="failed",
            severity="critical",
            workload="resilience-security-gate" if is_grype else "resilience-buildbot",
            status="REJECTED" if is_grype else "FAILED",
            title=f"Build #{bnum} {'Grype Security Gate Rejected' if is_grype else 'CI Pipeline Failed'}",
            message=f"Buildbot build #{bnum} failed ({b_latest.get('state_string', 'failure')}).",
            diagnosis="Grype policy gate blocked deployment." if is_grype else "CI test or build stage failed; deployment blocked.",
        )

    if rel_status and rel_status != PREV_STATE["release_status"] and rel_status in {"ROLLBACK_IN_PROGRESS", "ROLLED_BACK", "FAILED"}:
        publish_event(
            incident_id=f"release-{int(time.time())}",
            category="deployment_rollback",
            phase="recovering" if rel_status == "ROLLBACK_IN_PROGRESS" else "recovered",
            severity="warning" if rel_status == "ROLLBACK_IN_PROGRESS" else "critical",
            workload="resilience-cd-deployment",
            status=rel_status,
            title=f"Release state -> {rel_status}",
            message=f"Automated release controller entered state {rel_status}.",
            recovery_mechanism="automatic_rollback",
        )

    PREV_STATE["cd_allocs"] = cur_allocs
    PREV_STATE["build_id"] = b_key
    PREV_STATE["release_status"] = rel_status


def collect_once() -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(STATE_DIR, 0o755)
    nomad_res = collect_nomad()
    update_exporter_metrics(nomad_res)
    buildbot_res = collect_buildbot()
    security_res = collect_security()
    registry_res = collect_registry()
    prom_res = collect_prometheus()
    detect_and_emit_transitions(nomad_res, buildbot_res, security_res, registry_res)
    payload = {
        "collected_at": utc_now(),
        "nomad": nomad_res,
        "buildbot": buildbot_res,
        "security": security_res,
        "registry": registry_res,
        "prometheus": prom_res,
        "recovery": collect_recovery(),
        "topology": build_topology(nomad_res, buildbot_res, security_res, registry_res, prom_res),
    }
    write_atomic(SNAPSHOT_PATH, json.dumps(payload, indent=2) + "\n")


def main() -> None:
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    once_only = "--once" in sys.argv
    if not once_only:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 9105), MetricsHandler)
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
    while RUNNING:
        collect_once()
        if once_only:
            break
        time.sleep(1.5)


if __name__ == "__main__":
    main()
