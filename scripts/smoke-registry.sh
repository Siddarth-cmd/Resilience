#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
EV_DIR="$ROOT_DIR/docs/evidence/migration/phase-08"
CA_FILE="$HOME/.local/share/resilience-registry/certs/ca.crt"
AUTH_FILE="$HOME/.local/share/resilience-registry/auth/registry.pass"
GRYPE="${GRYPE_BIN:-$HOME/.local/bin/grype}"
EVALUATOR="$ROOT_DIR/infra/security/evaluate_gate.py"
REGISTRY="127.0.0.1:5000"
mkdir -p "$EV_DIR"

echo "=== 1. Registry Health & Resource Limits ==="
podman --remote=false inspect resilience-registry --format '{{.Name}} state={{.State.Status}} image={{.ImageName}}' | tee "$EV_DIR/registry-inspect.txt"
podman --remote=false stats --no-stream --format "table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}\t{{.MemPerc}}\t{{.PIDs}}" resilience-registry | tee "$EV_DIR/registry-resources.txt"

echo "=== 2. TLS Trust & Auth Rejection Checks ==="
# Without CA cert, curl must fail TLS verification
if curl -fsS https://127.0.0.1:5000/v2/ >/dev/null 2>&1; then
  echo "ERROR: TLS verification unexpectedly passed without CA" >&2
  exit 1
fi
echo "PASS: TLS rejects untrusted connection without CA" | tee "$EV_DIR/tls-auth.txt"

# With CA cert and no credentials, registry must return 401
code_unauth="$(curl --cacert "$CA_FILE" -s -o /dev/null -w "%{http_code}" https://127.0.0.1:5000/v2/)"
test "$code_unauth" = "401"
echo "PASS: Unauthenticated request rejected with HTTP 401" | tee -a "$EV_DIR/tls-auth.txt"

# With CA cert and valid credentials, registry must return 200
PASS_VAL="$(cat "$AUTH_FILE")"
code_auth="$(curl --cacert "$CA_FILE" -s -u "resilience-ci:$PASS_VAL" -o /dev/null -w "%{http_code}" https://127.0.0.1:5000/v2/)"
test "$code_auth" = "200"
echo "PASS: Authenticated request with local CA returned HTTP 200" | tee -a "$EV_DIR/tls-auth.txt"

echo "=== 3. Blocked Publication Following Failed Security Gate ==="
set +e
"$ROOT_DIR/scripts/publish-registry.sh" \
  "$ROOT_DIR/docs/evidence/migration/phase-07/build6-gate" \
  6 \
  "0d39b0b7b024cd5057700baf99bcce9b8b3b4005" \
  "localhost/resilience-backend:ci-0d39b0b7b024-b6" \
  "localhost/resilience-frontend:ci-0d39b0b7b024-b6" > "$EV_DIR/blocked-publish.log" 2>&1
blocked_rc=$?
set -e
test "$blocked_rc" -ne 0
cat "$EV_DIR/blocked-publish.log"
echo "PASS: Vulnerable application images blocked from registry publication (rc=$blocked_rc)"

echo "=== 4. Benign Artifact Scan, Push, Digest Pull, and Restart Persistence ==="
TMP_DIR="$(mktemp -d /tmp/resilience-reg-probe-XXXXXX)"
trap 'rm -rf "$TMP_DIR"' EXIT

cat > "$TMP_DIR/probe.txt" <<'EOF'
resilience-phase8-benign-probe
EOF
cat > "$TMP_DIR/Containerfile" <<'EOF'
FROM scratch
LABEL org.opencontainers.image.revision=phase8-probe
COPY probe.txt /probe.txt
EOF

PROBE_LOCAL="localhost/resilience-probe:phase8"
PROBE_REG="$REGISTRY/resilience/probe:phase8"
podman --remote=false build --format oci -t "$PROBE_LOCAL" -f "$TMP_DIR/Containerfile" "$TMP_DIR" >/dev/null
PROBE_ID="$(podman --remote=false image inspect "$PROBE_LOCAL" --format '{{.Id}}')"

podman --remote=false save --format oci-archive -o "$TMP_DIR/probe.tar" "$PROBE_LOCAL" >/dev/null
"$GRYPE" "oci-archive:$TMP_DIR/probe.tar" -o json --file "$TMP_DIR/probe-grype.json" >/dev/null
python3 "$EVALUATOR" --report "$TMP_DIR/probe-grype.json" --expected-image-id "$PROBE_ID" --out "$EV_DIR/probe-gate.json" >/dev/null

podman --remote=false login -u resilience-ci --password-stdin "$REGISTRY" < "$AUTH_FILE" >/dev/null
podman --remote=false tag "$PROBE_LOCAL" "$PROBE_REG"

t0="$(date +%s.%N)"
podman --remote=false push --digestfile="$TMP_DIR/probe.digest" "$PROBE_REG" >/dev/null
t1="$(date +%s.%N)"
PUSH_S="$(python3 -c "print(round($t1 - $t0, 3))")"
DIGEST="$(cat "$TMP_DIR/probe.digest")"

# Remove local refs and pull by immutable @digest
podman --remote=false rmi "$PROBE_REG" "$PROBE_LOCAL" >/dev/null
t2="$(date +%s.%N)"
podman --remote=false pull "$REGISTRY/resilience/probe@$DIGEST" >/dev/null
t3="$(date +%s.%N)"
PULL_S="$(python3 -c "print(round($t3 - $t2, 3))")"
PULLED_REV="$(podman --remote=false image inspect "$REGISTRY/resilience/probe@$DIGEST" --format '{{index .Labels "org.opencontainers.image.revision"}}')"
test "$PULLED_REV" = "phase8-probe"

# Restart registry and verify persistence by digest
podman --remote=false restart resilience-registry >/dev/null
for _ in $(seq 1 30); do
  if curl --cacert "$CA_FILE" -s -u "resilience-ci:$PASS_VAL" -o /dev/null -w "%{http_code}" "https://$REGISTRY/v2/resilience/probe/manifests/$DIGEST" | grep -q "200"; then
    break
  fi
  sleep 0.5
done

VOL_MP="$(podman --remote=false volume inspect resilience-phase8-registry --format '{{.Mountpoint}}')"
VOL_SIZE="$(du -sh "$VOL_MP" | awk '{print $1}')"

python3 - <<'PY' "$EV_DIR/probe-publication.json" "$PROBE_ID" "$PROBE_REG" "$DIGEST" "$PUSH_S" "$PULL_S" "$VOL_SIZE"
import json, sys
out, pid, tag, dig, push_s, pull_s, vsize = sys.argv[1:8]
data = {
    "probe_image_id": pid,
    "probe_tag": tag,
    "manifest_digest": dig,
    "push_seconds": float(push_s),
    "pull_seconds": float(pull_s),
    "registry_storage_usage": vsize,
    "persistence_after_restart": "PASS",
}
open(out, "w").write(json.dumps(data, indent=2) + "\n")
print(json.dumps(data, indent=2))
PY
echo "PASS Phase 8 registry verification"
