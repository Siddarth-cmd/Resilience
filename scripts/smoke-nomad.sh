#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
NOMAD="${NOMAD_BIN:-$HOME/.local/bin/nomad}"
export NOMAD_ADDR="http://127.0.0.1:4646"
export NOMAD_TOKEN="$(cat "$HOME/.local/share/resilience-nomad/acl/operator.token")"
export PATH="$HOME/.local/share/resilience-phase3/node-v24.12.0-linux-x64/bin:$PATH"

EV_DIR="$ROOT_DIR/docs/evidence/migration/phase-05"
mkdir -p "$EV_DIR"

echo "=== 1. Nomad Cluster & Services ==="
"$NOMAD" server members | tee "$EV_DIR/server-members.txt"
"$NOMAD" node status | tee "$EV_DIR/node-status.txt"
"$NOMAD" service list | tee "$EV_DIR/service-list.txt"

for j in resilience-history resilience-backend resilience-frontend; do
  for _ in $(seq 1 30); do
    if "$NOMAD" job status "$j" | grep -q "^Status *= running"; then
      break
    fi
    sleep 1
  done
  "$NOMAD" job status "$j" > "$EV_DIR/job-$j.txt"
done

echo "=== 2. Allocation Health, Dual-Backend Shared History & Persistence ==="
python3 - <<'PY' "$EV_DIR"
import json, subprocess as sp, sys, time, urllib.request, uuid

ev = sys.argv[1]
nomad = "/home/lenovo/.local/bin/nomad"

def nj(*args):
    return json.loads(sp.check_output([nomad, *args], text=True))

svcs = {s: nj("service", "info", "-json", s) for s in ("resilience-history", "resilience-backend", "resilience-frontend")}
assert len(svcs["resilience-history"]) == 1, svcs["resilience-history"]
assert len(svcs["resilience-backend"]) == 2, svcs["resilience-backend"]
assert len(svcs["resilience-frontend"]) == 1, svcs["resilience-frontend"]

backend_urls = []
for idx, svc in enumerate(svcs["resilience-backend"]):
    url = f"http://{svc['Address']}:{svc['Port']}"
    backend_urls.append(url)
    r1 = json.loads(urllib.request.urlopen(f"{url}/readyz", timeout=5).read())
    r2 = json.loads(urllib.request.urlopen(f"{url}/api/version", timeout=5).read())
    assert r1["status"] == "ready"
    assert r2["commit"] == "f85d5d8045a7e7c47e9fe275fd8c0acb0d6d3ad1"
    print(f"PASS backend alloc[{idx}] {svc['AllocID'][:8]} {url} ready commit={r2['commit']}")

routes = [
    "/", "/healthz", "/readyz", "/api/health", "/api/version",
    "/api/services", "/api/deployments", "/api/incidents",
    "/api/pipelines", "/api/security/latest", "/api/monitoring/summary", "/metrics",
]
for route in routes:
    resp = urllib.request.urlopen(f"http://127.0.0.1:8085{route}", timeout=5)
    assert resp.status == 200, (route, resp.status)
    print(f"HTTP 200 {route}")

# Find Phase 5 Podman containers
ps_rows = json.loads(sp.check_output(["podman", "--remote=false", "ps", "--filter", "network=resilience-phase5-net", "--format", "json"], text=True))
back_containers = [r["Names"][0] for r in ps_rows if r["Names"][0].startswith("backend-")]
hist_containers = [r["Names"][0] for r in ps_rows if r["Names"][0].startswith("history-")]
assert len(back_containers) == 2, back_containers
assert len(hist_containers) == 1, hist_containers

probe = str(uuid.uuid4())
insert = (
    "import sys; from app.remote_store import Store; from app.models import History, now; "
    "Store(None).record(History(id=sys.argv[1], event_type='deployment', timestamp=now(), "
    "source='phase5-nomad-test', resource='persistence-probe', status='observed', metadata={}))"
)
sp.run(["podman", "--remote=false", "exec", back_containers[0], "python", "-c", insert, probe], check=True)
try:
    # Confirm BOTH backend allocations see the same shared history record
    for idx, url in enumerate(backend_urls):
        rows = json.loads(urllib.request.urlopen(f"{url}/api/deployments?limit=500", timeout=5).read())
        assert any(r["id"] == probe for r in rows), f"Probe missing on backend alloc[{idx}]"
        print(f"PASS shared history visible on backend alloc[{idx}] ({url})")

    # Restart history allocation via Nomad and verify persistence
    hist_alloc = svcs["resilience-history"][0]["AllocID"]
    sp.run([nomad, "alloc", "restart", hist_alloc], check=True)
    for _ in range(30):
        try:
            rows = json.loads(urllib.request.urlopen("http://127.0.0.1:8085/api/deployments?limit=500", timeout=3).read())
            if any(r["id"] == probe for r in rows):
                print(f"PASS persistent history record survived Nomad alloc restart ({probe})")
                break
        except Exception:
            pass
        time.sleep(1)
    else:
        raise RuntimeError("Persistent history record not found after Nomad alloc restart")
finally:
    # Re-fetch current history container name after restart
    ps_after = json.loads(sp.check_output(["podman", "--remote=false", "ps", "--filter", "network=resilience-phase5-net", "--format", "json"], text=True))
    h_after = [r["Names"][0] for r in ps_after if r["Names"][0].startswith("history-")][0]
    cleanup = "import sqlite3,sys; c=sqlite3.connect('/data/history.sqlite3'); c.execute('DELETE FROM events WHERE id=?',(sys.argv[1],)); c.commit()"
    sp.run(["podman", "--remote=false", "exec", h_after, "python", "-c", cleanup, probe], check=True)
PY

echo "=== 3. Browser 10-Page Check (Playwright WebKit) ==="
(cd "$ROOT_DIR/frontend" && node --input-type=module - "$EV_DIR" <<'JS'
import { webkit } from "playwright-core";
const dir = process.argv[1];
const browser = await webkit.launch();
try {
  const page = await browser.newPage();
  await page.goto("http://127.0.0.1:8085");
  await page.getByText("Connected", { exact: true }).waitFor();
  for (const name of ["Services", "Workloads", "Pipelines", "Deployments", "Security", "Monitoring", "Incidents", "Recovery Lab", "Settings", "Overview"]) {
    await page.getByRole("navigation").getByRole("button", { name, exact: true }).click();
    await page.getByRole("heading", { name, level: 1, exact: true }).waitFor();
  }
  await page.screenshot({ path: dir + "/overview.png", fullPage: true });
  console.log("PASS 10 dashboard pages verified in WebKit on http://127.0.0.1:8085");
} finally {
  await browser.close();
}
JS
)

echo "=== 4. Non-root UIDs, Security Controls & Resource Stats ==="
mapfile -t P5_CONTAINERS < <(podman --remote=false ps --filter "network=resilience-phase5-net" --format "{{.Names}}")
for c in "${P5_CONTAINERS[@]}"; do
  uid="$(podman --remote=false exec "$c" id -u)"
  ro="$(podman --remote=false inspect "$c" --format '{{.HostConfig.ReadonlyRootfs}}')"
  priv="$(podman --remote=false inspect "$c" --format '{{.HostConfig.Privileged}}')"
  echo "$c uid=$uid readonly_rootfs=$ro privileged=$priv"
done | tee "$EV_DIR/security.txt"
podman --remote=false stats --no-stream --format "table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}\t{{.MemPerc}}\t{{.PIDs}}" "${P5_CONTAINERS[@]}" | tee "$EV_DIR/resources.txt"
echo "PASS Phase 5 Nomad verification"
