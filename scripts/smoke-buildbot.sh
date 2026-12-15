#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
EV_DIR="$ROOT_DIR/docs/evidence/migration/phase-06"
mkdir -p "$EV_DIR"

echo "=== Buildbot Versions & Status ==="
"$HOME/.local/share/resilience-buildbot/venv/bin/buildbot" --version | tee "$EV_DIR/versions.txt"
"$HOME/.local/share/resilience-buildbot/venv/bin/buildbot-worker" --version | tee -a "$EV_DIR/versions.txt"

python3 - <<'PY' "$EV_DIR"
import json, sys, urllib.request

ev = sys.argv[1]
base = "http://127.0.0.1:8010/api/v2"

workers = json.loads(urllib.request.urlopen(f"{base}/workers", timeout=5).read())["workers"]
assert any(w["name"] == "resilience-worker-1" and w["connected_to"] for w in workers), workers
print("PASS worker resilience-worker-1 connected")

builds = json.loads(urllib.request.urlopen(f"{base}/builds?order=-buildid", timeout=5).read())["builds"]
summary = []
for b in builds:
    bid = b["buildid"]
    steps = json.loads(urllib.request.urlopen(f"{base}/builds/{bid}/steps", timeout=5).read())["steps"]
    summary.append({
        "buildid": bid,
        "number": b["number"],
        "results": b["results"],
        "state_string": b["state_string"],
        "started_at": b["started_at"],
        "complete_at": b["complete_at"],
        "steps": [
            {
                "number": s["number"],
                "name": s["name"],
                "results": s["results"],
                "state_string": s["state_string"],
                "started_at": s["started_at"],
                "complete_at": s["complete_at"],
            }
            for s in steps
        ],
    })

with open(f"{ev}/builds-summary.json", "w") as f:
    json.dump(summary, f, indent=2)
    f.write("\n")

print(f"Recorded {len(summary)} builds to {ev}/builds-summary.json")
PY
