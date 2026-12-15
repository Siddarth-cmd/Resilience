import asyncio
import json
import logging
import os
import re
import sqlite3
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    Info,
    generate_latest,
)

from .integrations import Sources
from .models import (
    Health,
    History,
    Observation,
    Service,
    Version,
    now,
)
from .storage import Store


def create_app(db_path=None):
    store = Store(Path(db_path or os.getenv("RESILIENCE_DB_PATH") or Path(__file__).resolve().parents[2] / ".resilience/history.sqlite3"))
    sources = Sources(store)

    @asynccontextmanager
    async def lifespan(app):
        store.initialize()
        yield

    app = FastAPI(title="Resilience Operations API", version="1.0", lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"], allow_methods=["GET"])
    registry = CollectorRegistry()
    labels = ["route", "method", "status_class"]
    count = Counter("resilience_http_requests", "Completed requests", labels, registry=registry)
    latency = Histogram("resilience_http_duration_seconds", "HTTP handler duration", labels, registry=registry)
    started = time.monotonic()
    Gauge("resilience_uptime_seconds", "Process application uptime", registry=registry).set_function(lambda: time.monotonic() - started)
    version = os.getenv("APP_VERSION", "0.0.0")
    commit = os.getenv("GIT_COMMIT_SHA") or None
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:[-+][A-Za-z0-9.-]{1,64})?", version) or (commit and not re.fullmatch("[0-9a-fA-F]{7,64}", commit)):
        raise ValueError("Invalid build metadata")
    Info("resilience_build", "Application build", registry=registry).info({"version": version, "commit": commit or "unknown"})

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request, exc):
        return JSONResponse({"detail": "Invalid request parameters."}, status_code=422)

    @app.middleware("http")
    async def instrument(request: Request, call_next):
        begin = time.monotonic()
        try:
            response = await call_next(request)
        except Exception:  # noqa: BLE001 - sanitize unexpected errors at the HTTP boundary
            response = JSONResponse({"detail": "Request could not be completed."}, status_code=500)
        route = getattr(request.scope.get("route"), "path", "unmatched")
        method = request.method if request.method in {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"} else "OTHER"
        keys = (route, method, f"{response.status_code // 100}xx")
        count.labels(*keys).inc()
        latency.labels(*keys).observe(time.monotonic() - begin)
        logging.getLogger("uvicorn.error").info(json.dumps({"event": "request", "route": route, "method": method, "status": response.status_code}))
        return response

    @app.get("/healthz")
    @app.get("/api/health")
    def health() -> Health:
        return Health(status="healthy")

    @app.get("/readyz", response_model=Health, responses={503: {"model": Health}})
    def ready():
        try:
            store.ready()
        except sqlite3.Error:
            return JSONResponse(Health(status="unready").model_dump(mode="json"), status_code=503)
        return Health(status="ready")

    @app.get("/api/version")
    def build() -> Version:
        return Version(version=version, commit=commit)

    checks = {}

    def register(path, integration, setting, reader, schema):
        async def observe():
            return await sources.observe(path, integration, setting, reader)

        app.add_api_route(path, observe, methods=["GET"], response_model=Observation[schema], name=path.replace("/", "_"))
        checks[path] = observe

    register("/api/nomad/workloads", "nomad", "RESILIENCE_TELEMETRY_FILE", lambda p: sources.telemetry(p, "nomad"), dict)
    register("/api/pipelines", "buildbot", "RESILIENCE_TELEMETRY_FILE", lambda p: sources.telemetry(p, "buildbot"), dict)
    register("/api/security/latest", "grype", "RESILIENCE_TELEMETRY_FILE", lambda p: sources.telemetry(p, "security"), dict)
    register("/api/registry/latest", "registry", "RESILIENCE_TELEMETRY_FILE", lambda p: sources.telemetry(p, "registry"), dict)
    register("/api/recovery/summary", "recovery", "RESILIENCE_TELEMETRY_FILE", lambda p: sources.telemetry(p, "recovery"), dict)
    async def observe_monitoring():
        if os.getenv("PROMETHEUS_URL"):
            return await sources.observe("/api/monitoring/summary", "prometheus", "PROMETHEUS_URL", sources.prometheus)
        return await sources.observe("/api/monitoring/summary", "prometheus", "RESILIENCE_TELEMETRY_FILE", lambda p: sources.telemetry(p, "prometheus"))

    app.add_api_route("/api/monitoring/summary", observe_monitoring, methods=["GET"], response_model=Observation[dict], name="_api_monitoring_summary")
    checks["/api/monitoring/summary"] = observe_monitoring

    @app.get("/api/services")
    async def services() -> list[Service]:
        paths = ["/api/nomad/workloads", "/api/pipelines", "/api/security/latest", "/api/registry/latest", "/api/monitoring/summary"]
        observations = await asyncio.gather(*(checks[p]() for p in paths))
        return [Service(id="backend", status="available", updated_at=now(), reason="API is serving requests.")] + [
            Service(id=o.integration, status=o.availability, updated_at=o.updated_at, reason=o.reason) for o in observations
        ]

    @app.get("/api/deployments")
    def deployments(limit: int = Query(100, ge=1, le=500)) -> list[History]:
        return store.read("deployment", limit)

    @app.get("/api/incidents")
    def incidents(limit: int = Query(100, ge=1, le=500)) -> list[History]:
        return store.read("incident", limit)

    def _telemetry_dir() -> Path | None:
        tf = os.getenv("RESILIENCE_TELEMETRY_FILE")
        return Path(tf).parent if tf else None

    def _read_json_safe(path: Path | None, default):
        if not path or not path.exists():
            return default
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, ValueError):
            return default

    def _read_events_since(since_seq: int = 0, limit: int = 100) -> tuple[int, list[dict]]:
        tdir = _telemetry_dir()
        ev_env = os.getenv("RESILIENCE_EVENTS_FILE")
        epath = Path(ev_env) if ev_env else (tdir / "events.jsonl" if tdir else None)
        if not epath or not epath.exists():
            return 0, []
        latest = 0
        matched = []
        try:
            with epath.open("r", encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        item = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    seq = int(item.get("seq", 0))
                    latest = max(latest, seq)
                    if seq > since_seq:
                        matched.append(item)
        except OSError:
            return 0, []
        return latest, matched[-limit:]

    def _read_topology() -> dict:
        tf = os.getenv("RESILIENCE_TELEMETRY_FILE")
        doc = _read_json_safe(Path(tf) if tf else None, {})
        topo = doc.get("topology") if isinstance(doc, dict) else None
        if isinstance(topo, dict):
            return topo
        return {
            "updated_at": doc.get("collected_at") if isinstance(doc, dict) else None,
            "nginx": {"id": "nginx", "label": "Nginx Edge (8086)", "status": "unavailable"},
            "frontend": {"id": "frontend", "label": "Frontend (Nginx)", "status": "unavailable"},
            "backends": [],
            "history": {"id": "history", "label": "History (SQLite)", "status": "unavailable"},
            "nomad": {"id": "nomad", "label": "Nomad (4646)", "status": "unavailable"},
            "buildbot": {"id": "buildbot", "label": "Buildbot (8010)", "status": "unavailable"},
            "registry": {"id": "registry", "label": "Registry (5000)", "status": "unavailable"},
            "monitoring": {"id": "monitoring", "label": "Prometheus + Grafana", "status": "unavailable"},
        }

    def _read_live_incidents() -> dict:
        tdir = _telemetry_dir()
        inc_env = os.getenv("RESILIENCE_INCIDENTS_FILE")
        ipath = Path(inc_env) if inc_env else (tdir / "incidents.json" if tdir else None)
        doc = _read_json_safe(ipath, {"updated_at": None, "latest_seq": 0, "incidents": []})
        if not isinstance(doc, dict):
            doc = {"updated_at": None, "latest_seq": 0, "incidents": []}
        return {
            "updated_at": doc.get("updated_at"),
            "latest_seq": doc.get("latest_seq", 0),
            "incidents": doc.get("incidents", []) if isinstance(doc.get("incidents"), list) else [],
        }

    @app.get("/api/topology")
    def topology() -> dict:
        return _read_topology()

    @app.get("/api/live/incidents")
    def live_incidents() -> dict:
        return _read_live_incidents()

    @app.get("/api/events/recent")
    def recent_events(since_seq: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=500)) -> dict:
        latest, events = _read_events_since(since_seq=since_seq, limit=limit)
        return {"latest_seq": latest, "events": events}

    @app.get("/api/events/stream")
    async def events_stream(
        request: Request,
        since_seq: int = Query(0, ge=0),
        last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    ):
        cursor = since_seq
        if last_event_id and last_event_id.isdigit():
            cursor = max(cursor, int(last_event_id))

        async def generate():
            nonlocal cursor
            topo = _read_topology()
            inc_doc = _read_live_incidents()
            latest_seq, missed = _read_events_since(since_seq=cursor, limit=200)
            snap = {
                "latest_seq": max(latest_seq, int(inc_doc.get("latest_seq") or 0)),
                "topology": topo,
                "incidents": inc_doc.get("incidents", []),
            }
            yield f"event: snapshot\ndata: {json.dumps(snap)}\n\n"
            for ev in missed:
                seq = int(ev.get("seq", 0))
                cursor = max(cursor, seq)
                yield f"id: {seq}\nevent: incident_event\ndata: {json.dumps(ev)}\n\n"
            cursor = max(cursor, latest_seq)
            last_topo_json = json.dumps(topo, sort_keys=True)
            last_hb = time.monotonic()

            while True:
                if await request.is_disconnected():
                    break
                _, new_events = _read_events_since(since_seq=cursor, limit=100)
                if new_events:
                    inc_now = _read_live_incidents()
                    for ev in new_events:
                        seq = int(ev.get("seq", 0))
                        cursor = max(cursor, seq)
                        yield f"id: {seq}\nevent: incident_event\ndata: {json.dumps(ev)}\n\n"
                    yield f"event: incidents_sync\ndata: {json.dumps(inc_now)}\n\n"

                cur_topo = _read_topology()
                cur_topo_json = json.dumps(cur_topo, sort_keys=True)
                if cur_topo_json != last_topo_json:
                    last_topo_json = cur_topo_json
                    yield f"event: topology\ndata: {json.dumps(cur_topo)}\n\n"

                if time.monotonic() - last_hb >= 15.0:
                    last_hb = time.monotonic()
                    yield ": heartbeat\n\n"
                await asyncio.sleep(0.25)

        return StreamingResponse(
            generate(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    @app.get("/metrics", response_class=Response)
    def metrics():
        return Response(generate_latest(registry), headers={"Content-Type": CONTENT_TYPE_LATEST})

    return app


app = create_app()
