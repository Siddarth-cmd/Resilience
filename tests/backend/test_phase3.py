from fastapi.testclient import TestClient

from backend.app.main import create_app
from backend.app.models import History, now
from backend.app.storage import Store


def test_readiness_and_liveness(tmp_path):
    path = tmp_path / "test.db"
    with TestClient(create_app(path)) as client:
        assert client.get("/readyz").status_code == 200
        path.unlink()
        assert client.get("/readyz").status_code == 503
        assert client.get("/healthz").status_code == 200

def test_history(tmp_path):
    store = Store(tmp_path / "test.db")
    store.initialize()
    event = History(id="fixture",event_type="incident",timestamp=now(),source="fixture",resource="fixture",status="test",metadata={})
    store.record(event)
    store.record(event)
    assert Store(store.path).read("incident",10) == [event]

def test_unavailable_and_metric_labels(tmp_path, monkeypatch):
    monkeypatch.delenv("RESILIENCE_TELEMETRY_FILE", raising=False)
    with TestClient(create_app(tmp_path / "test.db")) as client:
        before = client.get("/api/pipelines").json()
        assert before["availability"] == "not_configured" and before["data"] is None
        monkeypatch.setenv("RESILIENCE_TELEMETRY_FILE", str(tmp_path / "private-missing.json"))
        after = client.get("/api/pipelines")
        assert after.json()["availability"] == "unavailable" and "private-missing" not in after.text
        client.get("/untrusted-value")
        assert "untrusted-value" not in client.get("/metrics").text
