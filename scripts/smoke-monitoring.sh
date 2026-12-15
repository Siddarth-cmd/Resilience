#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
EV_DIR="$ROOT_DIR/docs/evidence/migration/phase-11"
GRAFANA_PASS_FILE="$HOME/.local/share/resilience-monitoring/grafana.pass"
mkdir -p "$EV_DIR"

echo "=== 1. Prometheus & Grafana Readiness ==="
curl -fsS http://127.0.0.1:9090/-/ready | tee "$EV_DIR/prometheus-ready.txt"
echo ""
curl -fsS http://127.0.0.1:3001/api/health | tee "$EV_DIR/grafana-health.json"
echo ""

echo "=== 2. Grafana Auth & Provisioning ==="
code_unauth="$(curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:3001/api/dashboards/uid/resilience-ops)"
test "$code_unauth" = "401"
GPW="$(cat "$GRAFANA_PASS_FILE")"
curl -fsS -u "resilience-admin:$GPW" http://127.0.0.1:3001/api/datasources | python3 -c 'import sys,json; ds=json.load(sys.stdin); assert any(d["name"]=="Prometheus" for d in ds); print("PASS Grafana Prometheus datasource provisioned")'
curl -fsS -u "resilience-admin:$GPW" http://127.0.0.1:3001/api/dashboards/uid/resilience-ops | python3 -c 'import sys,json; d=json.load(sys.stdin); print("PASS Grafana dashboard:", d["dashboard"]["title"])'

echo "=== 3. Prometheus Targets & Workload Metric Delta ==="
python3 - <<'PY' "$EV_DIR"
import json, pathlib, sys, time, urllib.parse, urllib.request

ev = pathlib.Path(sys.argv[1])
targets = json.loads(urllib.request.urlopen("http://127.0.0.1:9090/api/v1/targets", timeout=5).read())["data"]["activeTargets"]
(ev / "targets.json").write_text(json.dumps(targets, indent=2) + "\n")
cd_up = [t for t in targets if t["labels"].get("job") == "resilience-cd-backend" and t["health"] == "up"]
assert len(cd_up) == 2, f"Expected 2 up CD backend targets, got {len(cd_up)}"
print(f"PASS {len(cd_up)} individual CD backend targets UP")

def get_total():
    q = urllib.parse.urlencode({"query": "sum(resilience_http_requests_total)"})
    res = json.loads(urllib.request.urlopen(f"http://127.0.0.1:9090/api/v1/query?{q}", timeout=5).read())["data"]["result"]
    return float(res[0]["value"][1]) if res else 0.0

before = get_total()
for _ in range(15):
    urllib.request.urlopen("http://127.0.0.1:8086/api/health", timeout=3).read()
time.sleep(12)
after = get_total()
assert after > before, f"Expected metric increase, got before={before} after={after}"
print(f"PASS request metric increased: {before} -> {after}")
PY

echo "=== 4. Alert Rules & Persistence Across Restart ==="
curl -fsS http://127.0.0.1:9090/api/v1/rules > "$EV_DIR/alert-rules.json"
python3 -c "import json; d=json.load(open('$EV_DIR/alert-rules.json')); r=d['data']['groups'][0]['rules']; print('Alert rules loaded:', len(r)); assert len(r) == 6"

"$ROOT_DIR/scripts/stop-monitoring.sh"
"$ROOT_DIR/scripts/start-monitoring.sh"
curl -fsS http://127.0.0.1:9090/-/ready >/dev/null
curl -fsS -u "resilience-admin:$GPW" http://127.0.0.1:3001/api/dashboards/uid/resilience-ops >/dev/null
echo "PASS monitoring persistence across restart"

podman --remote=false stats --no-stream --format "table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}\t{{.MemPerc}}\t{{.PIDs}}" resilience-prometheus resilience-grafana | tee "$EV_DIR/monitoring-resources.txt"
