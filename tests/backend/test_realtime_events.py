import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from backend.app.main import create_app

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "infra/recovery"))
import events as ev_mod  # noqa: E402


def test_publish_event_sanitizes_secrets_and_persists(tmp_path, monkeypatch):
    monkeypatch.setattr(ev_mod, "STATE_DIR", tmp_path)
    monkeypatch.setattr(ev_mod, "EVENTS_PATH", tmp_path / "events.jsonl")
    monkeypatch.setattr(ev_mod, "INCIDENTS_PATH", tmp_path / "incidents.json")
    monkeypatch.setattr(ev_mod, "EVENTS_LOCK_PATH", tmp_path / "events.lock")

    e1 = ev_mod.publish_event(
        incident_id="inc-1",
        category="recovery_experiment",
        phase="fault_injected",
        severity="warning",
        workload="resilience-cd-backend",
        status="INJECTING",
        title="Exp 1",
        message="Stopped container; token=supersecret123 should be redacted",
        log_line="Authorization=Bearer abcdef",
    )
    e2 = ev_mod.publish_event(
        incident_id="inc-1",
        category="recovery_experiment",
        phase="recovered",
        severity="info",
        workload="resilience-cd-backend",
        status="RECOVERED",
        title="Exp 1",
        message="Recovered cleanly",
        metrics={"recovery_ms": 1234.5},
    )
    assert e1["seq"] == 1
    assert e2["seq"] == 2
    assert "supersecret123" not in e1["message"]
    assert "[REDACTED]" in e1["message"]
    assert "abcdef" not in (e1["log_line"] or "")

    inc_doc = json.loads((tmp_path / "incidents.json").read_text())
    assert inc_doc["latest_seq"] == 2
    assert inc_doc["incidents"][0]["status"] == "RECOVERED"
    assert len(inc_doc["incidents"][0]["timeline"]) == 2


def test_realtime_endpoints_and_sse_replay(tmp_path, monkeypatch):
    snap = tmp_path / "snapshot.json"
    snap.write_text(
        json.dumps(
            {
                "collected_at": "2026-12-07T00:00:00Z",
                "topology": {
                    "nginx": {"id": "nginx", "label": "Nginx", "status": "healthy"},
                    "frontend": {"id": "frontend", "label": "Frontend", "status": "healthy"},
                    "backends": [{"id": "backend-1", "label": "Backend 1", "status": "healthy"}],
                    "history": {"id": "history", "label": "History", "status": "healthy"},
                    "nomad": {"id": "nomad", "label": "Nomad", "status": "healthy"},
                    "buildbot": {"id": "buildbot", "label": "Buildbot", "status": "healthy"},
                    "registry": {"id": "registry", "label": "Registry", "status": "healthy"},
                    "monitoring": {"id": "monitoring", "label": "Monitoring", "status": "healthy"},
                },
            }
        )
    )
    ev_file = tmp_path / "events.jsonl"
    ev_file.write_text(
        "\n".join(
            [
                json.dumps({"seq": 1, "incident_id": "i1", "phase": "fault_injected", "status": "INJECTING", "message": "m1"}),
                json.dumps({"seq": 2, "incident_id": "i1", "phase": "recovered", "status": "RECOVERED", "message": "m2"}),
            ]
        )
        + "\n"
    )
    inc_file = tmp_path / "incidents.json"
    inc_file.write_text(json.dumps({"latest_seq": 2, "incidents": [{"incident_id": "i1", "status": "RECOVERED"}]}))

    monkeypatch.setenv("RESILIENCE_TELEMETRY_FILE", str(snap))
    monkeypatch.setenv("RESILIENCE_EVENTS_FILE", str(ev_file))
    monkeypatch.setenv("RESILIENCE_INCIDENTS_FILE", str(inc_file))

    app = create_app(tmp_path / "test.sqlite3")
    with TestClient(app) as client:
        topo = client.get("/api/topology")
        assert topo.status_code == 200
        assert topo.json()["nginx"]["status"] == "healthy"

        inc = client.get("/api/live/incidents")
        assert inc.status_code == 200
        assert inc.json()["incidents"][0]["incident_id"] == "i1"

        rec = client.get("/api/events/recent?since_seq=1")
        assert rec.status_code == 200
        assert len(rec.json()["events"]) == 1
        assert rec.json()["events"][0]["seq"] == 2
