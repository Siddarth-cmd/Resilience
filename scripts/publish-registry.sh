#!/usr/bin/env bash
set -euo pipefail

# Usage: publish-registry.sh <security_dir> <build_number> <revision> <backend_tag> <frontend_tag>
if [[ $# -lt 5 ]]; then
  echo "Usage: $0 <security_dir> <build_number> <revision> <backend_tag> <frontend_tag>" >&2
  exit 20
fi

SEC_DIR="$1"
BUILD_NUM="$2"
REV="$3"
BACKEND_SRC="$4"
FRONTEND_SRC="$5"

REGISTRY="127.0.0.1:5000"
NAMESPACE="resilience"
AUTH_FILE="$HOME/.local/share/resilience-registry/auth/registry.pass"
CA_FILE="$HOME/.local/share/resilience-registry/certs/ca.crt"

# 1. Fail-closed gate check: both backend and frontend must be APPROVED
python3 - <<'PY' "$SEC_DIR/backend-gate.json" "$SEC_DIR/frontend-gate.json"
import json, pathlib, sys
for p_str in sys.argv[1:]:
    p = pathlib.Path(p_str)
    if not p.exists():
        raise SystemExit(f"BLOCKED: Missing security gate report {p}")
    d = json.loads(p.read_text())
    if d.get("decision") != "APPROVED":
        raise SystemExit(f"BLOCKED: Security gate not approved in {p}: {d.get('reason')}")
print("Security gate APPROVED for both backend and frontend")
PY

if [[ ! -f "$AUTH_FILE" ]]; then
  echo "ERROR: Registry credential file missing" >&2
  exit 20
fi

# 2. Authenticate with TLS trust (never --tls-verify=false, never print password)
podman --remote=false login -u resilience-ci --password-stdin "$REGISTRY" < "$AUTH_FILE" >/dev/null

SHORT_REV="${REV:0:12}"
BTAG="$REGISTRY/$NAMESPACE/resilience-backend:ci-${SHORT_REV}-b${BUILD_NUM}"
FTAG="$REGISTRY/$NAMESPACE/resilience-frontend:ci-${SHORT_REV}-b${BUILD_NUM}"

PASS_VAL="$(cat "$AUTH_FILE")"
for repo_tag in "$NAMESPACE/resilience-backend:ci-${SHORT_REV}-b${BUILD_NUM}" "$NAMESPACE/resilience-frontend:ci-${SHORT_REV}-b${BUILD_NUM}"; do
  repo="${repo_tag%%:*}"
  tag="${repo_tag##*:}"
  code="$(curl --cacert "$CA_FILE" -s -u "resilience-ci:$PASS_VAL" -o /dev/null -w "%{http_code}" \
    -H "Accept: application/vnd.oci.image.manifest.v1+json" \
    "https://$REGISTRY/v2/$repo/manifests/$tag")"
  if [[ "$code" == "200" ]]; then
    echo "ERROR: Immutable release tag already exists: $repo:$tag" >&2
    exit 10
  fi
done

TMP_DIR="$(mktemp -d /tmp/resilience-pub-XXXXXX)"
trap 'rm -rf "$TMP_DIR"' EXIT

podman --remote=false tag "$BACKEND_SRC" "$BTAG"
podman --remote=false tag "$FRONTEND_SRC" "$FTAG"

t0="$(date +%s.%N)"
podman --remote=false push --digestfile="$TMP_DIR/backend.digest" "$BTAG" >/dev/null
t1="$(date +%s.%N)"
podman --remote=false push --digestfile="$TMP_DIR/frontend.digest" "$FTAG" >/dev/null
t2="$(date +%s.%N)"

BDIGEST="$(cat "$TMP_DIR/backend.digest")"
FDIGEST="$(cat "$TMP_DIR/frontend.digest")"

python3 - <<'PY' "$SEC_DIR" "$BUILD_NUM" "$REV" "$BACKEND_SRC" "$FRONTEND_SRC" "$BTAG" "$FTAG" "$BDIGEST" "$FDIGEST" "$t0" "$t1" "$t2"
import json, pathlib, subprocess as sp, sys

sec_dir, bnum, rev, bsrc, fsrc, btag, ftag, bdig, fdig, t0, t1, t2 = sys.argv[1:13]
sec = pathlib.Path(sec_dir)
bgate = json.loads((sec / "backend-gate.json").read_text())
fgate = json.loads((sec / "frontend-gate.json").read_text())

def inspect_img(ref):
    return json.loads(sp.check_output(["podman", "--remote=false", "image", "inspect", ref]))[0]

bimg = inspect_img(bsrc)
fimg = inspect_img(fsrc)

release = {
    "release_status": "PUBLISHED",
    "buildnumber": int(bnum),
    "revision": rev,
    "registry": "https://127.0.0.1:5000",
    "backend": {
        "local_image_id": bimg["Id"],
        "oci_revision": bimg["Labels"].get("org.opencontainers.image.revision"),
        "size_bytes": bimg["Size"],
        "grype_report_sha256": bgate["report_sha256"],
        "policy_decision": bgate["decision"],
        "registry_tag": btag,
        "manifest_digest": bdig,
        "push_seconds": round(float(t1) - float(t0), 3),
    },
    "frontend": {
        "local_image_id": fimg["Id"],
        "oci_revision": fimg["Labels"].get("org.opencontainers.image.revision"),
        "size_bytes": fimg["Size"],
        "grype_report_sha256": fgate["report_sha256"],
        "policy_decision": fgate["decision"],
        "registry_tag": ftag,
        "manifest_digest": fdig,
        "push_seconds": round(float(t2) - float(t1), 3),
    },
}
(sec.parent / "release-metadata.json").write_text(json.dumps(release, indent=2) + "\n")
print(json.dumps(release, indent=2))
PY
