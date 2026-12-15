#!/usr/bin/env bash
set -euo pipefail

# Usage: scan-images.sh <out_dir> <backend_tag> <frontend_tag>
if [[ $# -lt 3 ]]; then
  echo "Usage: $0 <out_dir> <backend_tag> <frontend_tag>" >&2
  exit 20
fi

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT_DIR="$1"
BACKEND_TAG="$2"
FRONTEND_TAG="$3"
GRYPE="${GRYPE_BIN:-$HOME/.local/bin/grype}"
EVALUATOR="$ROOT_DIR/infra/security/evaluate_gate.py"
EXCEPTIONS="$ROOT_DIR/infra/security/exceptions.json"
MAX_DB_AGE_HOURS="${MAX_DB_AGE_HOURS:-168}"

mkdir -p "$OUT_DIR"

# 1. Verify Grype & DB readiness (fail-closed)
"$GRYPE" version > "$OUT_DIR/grype-version.txt"
"$GRYPE" db status > "$OUT_DIR/grype-db-status.txt"

TMP_DIR="$(mktemp -d /tmp/resilience-scan-XXXXXX)"
trap 'rm -rf "$TMP_DIR"' EXIT

overall_rc=0

scan_one() {
  local name="$1"
  local tag="$2"

  local img_id
  if ! img_id="$(podman --remote=false image inspect "$tag" --format '{{.Id}}' 2>/dev/null | sed 's/^sha256://')"; then
    echo "ERROR: Cannot inspect image $tag" >&2
    return 20
  fi

  local archive="$TMP_DIR/$name.tar"
  podman --remote=false save --format oci-archive -o "$archive" "$tag" >/dev/null

  local json_out="$OUT_DIR/$name-grype.json"
  local txt_out="$OUT_DIR/$name-grype.txt"
  local gate_out="$OUT_DIR/$name-gate.json"

  # Run Grype; distinguish scanner execution error from policy findings
  if ! "$GRYPE" "oci-archive:$archive" -o json --file "$json_out" >/dev/null 2>"$OUT_DIR/$name-grype.err"; then
    echo "ERROR: Grype scanner execution failed for $tag" >&2
    return 20
  fi
  "$GRYPE" "oci-archive:$archive" -o table --file "$txt_out" >/dev/null 2>&1 || true

  # Re-verify image ID didn't drift during scan
  local after_id
  after_id="$(podman --remote=false image inspect "$tag" --format '{{.Id}}' | sed 's/^sha256://')"
  if [[ "$after_id" != "$img_id" ]]; then
    echo "ERROR: Image ID drifted during scan for $tag" >&2
    return 20
  fi

  python3 "$EVALUATOR" \
    --report "$json_out" \
    --expected-image-id "$img_id" \
    --exceptions "$EXCEPTIONS" \
    --db-status-file "$OUT_DIR/grype-db-status.txt" \
    --max-db-age-hours "$MAX_DB_AGE_HOURS" \
    --out "$gate_out"
  return $?
}

set +e
scan_one "backend" "$BACKEND_TAG"
rc_b=$?
scan_one "frontend" "$FRONTEND_TAG"
rc_f=$?
set -e

if [[ $rc_b -eq 20 || $rc_f -eq 20 ]]; then
  overall_rc=20
elif [[ $rc_b -ne 0 || $rc_f -ne 0 ]]; then
  overall_rc=10
fi

python3 - <<'PY' "$OUT_DIR/aggregate-gate.json" "$rc_b" "$rc_f" "$overall_rc"
import json, sys
out, rcb, rcf, rco = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
decision = "APPROVED" if rco == 0 else ("ERROR" if rco == 20 else "BLOCKED")
open(out, "w").write(json.dumps({
    "backend_rc": rcb,
    "frontend_rc": rcf,
    "overall_rc": rco,
    "decision": decision,
}, indent=2) + "\n")
PY

exit $overall_rc
