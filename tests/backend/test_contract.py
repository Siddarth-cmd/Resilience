import json
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi.testclient import TestClient
from prometheus_client.parser import text_string_to_metric_families

from backend.app.integrations import Sources
from backend.app.main import create_app

TARGETS = [
    ("/api/nomad/workloads", "RESILIENCE_TELEMETRY_FILE"),
    ("/api/pipelines", "RESILIENCE_TELEMETRY_FILE"),
    ("/api/security/latest", "RESILIENCE_TELEMETRY_FILE"),
    ("/api/registry/latest", "RESILIENCE_TELEMETRY_FILE"),
    ("/api/monitoring/summary", "PROMETHEUS_URL"),
]


@pytest.fixture
def client(tmp_path, monkeypatch):
    for _, key in TARGETS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("APP_VERSION", "2.3.4")
    monkeypatch.setenv("GIT_COMMIT_SHA", "abcdef0")
    with TestClient(create_app(tmp_path / "history.db")) as api:
        yield api


@pytest.mark.parametrize("path,key", TARGETS)
def test_unconfigured(client, path, key):
    data = client.get(path).json()
    assert data["configured"] is False and data["availability"] == "not_configured"
    assert data["data"] is None and data["last_success_at"] is None


@pytest.mark.parametrize("failure", ["timeout", "connection", "unauthorized", "malformed"])
def test_prometheus_upstream_failure(client, monkeypatch, failure):
    monkeypatch.setenv("PROMETHEUS_URL", "https://fixture.invalid")
    request = httpx.Request("GET", "https://fixture.invalid")
    errors = {
        "timeout": httpx.ReadTimeout("private-marker"),
        "connection": httpx.ConnectError("private-marker"),
        "unauthorized": httpx.HTTPStatusError("private-marker", request=request, response=httpx.Response(401)),
    }
    monkeypatch.setattr(Sources, "http", AsyncMock(side_effect=errors.get(failure), return_value={"private-marker": True}))
    response = client.get("/api/monitoring/summary")
    assert response.status_code == 200 and "private-marker" not in response.text
    assert response.json()["availability"] == "unavailable" and response.json()["data"] is None


def test_identity_metrics_and_methods(client):
    version = client.get("/api/version").json()
    assert (version["version"], version["commit"]) == ("2.3.4", "abcdef0")
    assert client.get("/healthz").json()["status"] == "healthy"
    for i in range(4):
        assert client.get(f"/missing-{i}").status_code == 404
    response = client.get("/metrics")
    assert "text/plain" in response.headers["content-type"] and "/missing-" not in response.text
    samples = [s for f in text_string_to_metric_families(response.text) for s in f.samples]
    assert any(s.name.endswith("requests_total") and s.labels.get("status_class") == "4xx" and s.value == 4 for s in samples)
    assert any(s.name.endswith("duration_seconds_count") and s.value == 4 for s in samples)
    assert all(set(methods) == {"get"} for methods in client.get("/openapi.json").json()["paths"].values())


def test_cors_and_validation(client, monkeypatch, tmp_path):
    for origin, permitted in [("http://localhost:5173", True), ("https://other.invalid", False)]:
        r = client.get("/readyz", headers={"Origin": origin})
        assert (r.headers.get("access-control-allow-origin") == origin) is permitted
    assert client.get("/api/incidents?limit=501").status_code == 422
    monkeypatch.setenv("APP_VERSION", "invalid")
    with pytest.raises(ValueError, match="Invalid build metadata"):
        create_app(tmp_path / "unused")


def test_telemetry_snapshot_adapters(client, monkeypatch, tmp_path):
    snap = tmp_path / "snapshot.json"
    monkeypatch.setenv("RESILIENCE_TELEMETRY_FILE", str(snap))
    assert client.get("/api/nomad/workloads").json()["availability"] == "unavailable"

    payload = {
        "nomad": {"availability": "available", "data": {"nodes": [{"name": "lab", "status": "ready"}], "jobs": [], "allocations": [], "services": ["resilience-cd-backend"]}},
        "buildbot": {"availability": "available", "data": {"builds": [{"number": 15, "status": "SUCCESS"}], "latest": {"number": 15, "status": "SUCCESS"}}},
        "security": {"availability": "available", "data": {"latest": {"build": "build-15", "aggregate": {"decision": "APPROVED"}}, "baseline_build6": {}}},
        "registry": {"availability": "available", "data": {"endpoint": "https://127.0.0.1:5000", "repositories": {"resilience/resilience-backend": ["ci-b15"]}}},
    }
    snap.write_text(json.dumps(payload))

    assert client.get("/api/nomad/workloads").json()["data"]["nodes"][0]["status"] == "ready"
    assert client.get("/api/pipelines").json()["data"]["latest"]["number"] == 15
    assert client.get("/api/security/latest").json()["data"]["latest"]["aggregate"]["decision"] == "APPROVED"
    assert client.get("/api/registry/latest").json()["data"]["endpoint"] == "https://127.0.0.1:5000"

    snap.write_text("{corrupt")
    bad = client.get("/api/nomad/workloads").json()
    assert bad["availability"] == "unavailable" and bad["data"] is None


def test_prometheus_query(client, monkeypatch):
    monkeypatch.setenv("PROMETHEUS_URL", "https://fixture.invalid")
    monkeypatch.setattr(Sources, "http", AsyncMock(side_effect=[{"status": "success", "data": {"result": rows}} for rows in ([{"value": [100, "0"]}], [])]))
    values = client.get("/api/monitoring/summary").json()["data"]
    assert values["request_rate"]["value"] == 0 and values["error_rate"]["value"] is None


def test_http_url_and_tls_validation():
    import asyncio

    sources = Sources(None)
    async def check():
        for bad_url in ("ftp://example.invalid", "http://user:pass@127.0.0.1:8000", "http://127.0.0.1:8000?x=1"):
            with pytest.raises(ValueError, match="Invalid base URL"):
                await sources.http(bad_url, "/health")
        with pytest.raises(ValueError, match="TLS required"):
            await sources.http("http://remote.invalid", "/health", token="secret-token")

    asyncio.run(check())


def test_snapshot_edge_cases_and_services(client, monkeypatch, tmp_path):
    snap = tmp_path / "snapshot.json"
    monkeypatch.setenv("RESILIENCE_TELEMETRY_FILE", str(snap))

    # Oversized snapshot (>16 MiB)
    snap.write_bytes(b"x" * (16 * 1024 * 1024 + 10))
    assert client.get("/api/nomad/workloads").json()["availability"] == "unavailable"

    # Missing section / unavailable section
    snap.write_text(json.dumps({"nomad": {"availability": "unavailable", "reason": "down"}}))
    assert client.get("/api/nomad/workloads").json()["availability"] == "unavailable"
    assert client.get("/api/pipelines").json()["availability"] == "unavailable"

    # Services aggregation reports backend available and others unavailable
    svcs = {s["id"]: s["status"] for s in client.get("/api/services").json()}
    assert svcs["backend"] == "available"
    assert svcs["nomad"] == "unavailable"
    assert svcs["prometheus"] == "unavailable"


def test_recovery_summary_endpoint(client, monkeypatch, tmp_path):
    snap = tmp_path / "snapshot.json"
    snap.write_text(
        json.dumps(
            {
                "recovery": {
                    "availability": "available",
                    "updated_at": "2026-12-06T09:38:41Z",
                    "reason": "Phase 12 recovery experiment evidence loaded.",
                    "data": {
                        "baseline_reconnect_ms": 30066.72,
                        "experiments": [{"id": "exp1-backend-task-failure", "status": "passed"}],
                    },
                }
            }
        )
    )
    monkeypatch.setenv("RESILIENCE_TELEMETRY_FILE", str(snap))
    res = client.get("/api/recovery/summary")
    assert res.status_code == 200
    body = res.json()
    assert body["availability"] == "available"
    assert body["data"]["experiments"][0]["id"] == "exp1-backend-task-failure"


def test_deployments_and_incidents_endpoints(client):
    assert client.get("/api/deployments?limit=10").json() == []
    assert client.get("/api/incidents?limit=10").json() == []
    assert client.get("/api/deployments?limit=0").status_code == 422
