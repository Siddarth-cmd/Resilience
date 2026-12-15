"""Start an isolated Uvicorn listener and verify real HTTP on the native loopback."""
import threading
import time
import httpx
import uvicorn
from prometheus_client.parser import text_string_to_metric_families

def main():
    server = uvicorn.Server(uvicorn.Config("backend.app.main:app", host="127.0.0.1",port=8000,access_log=False))
    thread = threading.Thread(target=server.run,daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if server.started:
                break
            if not thread.is_alive():
                raise RuntimeError("Listener failed to start")
            time.sleep(.05)
        assert server.started
        with httpx.Client(base_url="http://127.0.0.1:8000",trust_env=False,timeout=3) as client:
            def counter():
                return sum(s.value for f in text_string_to_metric_families(client.get("/metrics").text) for s in f.samples if s.name=="resilience_http_requests_total" and s.labels["route"]=="/healthz")
            before = counter()
            for path in ("/healthz","/readyz","/api/health","/api/version","/api/services","/api/kubernetes/pods","/api/kubernetes/deployments","/api/kubernetes/events","/api/pipelines","/api/deployments","/api/incidents","/api/security/latest","/api/monitoring/summary","/metrics","/docs","/openapi.json"):
                response = client.get(path)
                response.raise_for_status()
                print(path,response.status_code)
                if path.startswith(("/api/kubernetes","/api/pipelines","/api/security","/api/monitoring")):
                    data = response.json()
                    assert data["availability"]=="not_configured" and data["data"] is None
            after = counter()
            print("healthz counter",before,after)
            assert after == before+1
    finally:
        server.should_exit = True
        thread.join(timeout=10)

if __name__ == "__main__":
    main()
