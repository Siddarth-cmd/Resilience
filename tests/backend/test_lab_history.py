"""Exercise the Kubernetes writer against isolated SQLite storage."""
import importlib.util
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi.testclient import TestClient


def test_writer_auth_deduplication_and_reopen(monkeypatch, tmp_path):
    root = Path(__file__).resolve().parents[2]
    monkeypatch.syspath_prepend(str(root / "backend"))
    monkeypatch.setenv("HISTORY_TOKEN", "test-only")
    spec = importlib.util.spec_from_file_location("lab_history_server", root / "backend/history/server.py")
    server = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(server)
    db = tmp_path / "isolated.sqlite3"
    server.store = server.Store(db)
    event = dict(id="fixture", event_type="deployment", resource="fixture", source="test",
                 timestamp="2026-12-05T06:00:00Z", status="observed", metadata={})
    headers = {"Authorization":"Bearer test-only"}
    with TestClient(server.app) as client:
        assert client.post("/events",json=event).status_code == 403
        def write(_):
            return client.post("/events",headers=headers,json=event).status_code
        with ThreadPoolExecutor(max_workers=4) as pool:
            assert list(pool.map(write,range(8))) == [204]*8
    server.store = server.Store(db)
    with TestClient(server.app) as client:
        result = client.get("/events",headers=headers,params={"kind":"deployment","limit":10})
        assert result.status_code == 200
        assert [row["id"] for row in result.json()] == ["fixture"]
