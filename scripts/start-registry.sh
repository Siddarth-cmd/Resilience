#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
STATE_DIR="$HOME/.local/share/resilience-registry"
CERTS_DIR="$STATE_DIR/certs"
AUTH_DIR="$STATE_DIR/auth"
PODMAN_CERTS_DIR="$HOME/.config/containers/certs.d/127.0.0.1:5000"
NAME="resilience-registry"
NET="resilience-phase8-net"
VOL="resilience-phase8-registry"
IMAGE="docker.io/library/registry:2"
VENV_PY="$HOME/.local/share/resilience-buildbot/venv/bin/python"

mkdir -p "$CERTS_DIR" "$AUTH_DIR" "$PODMAN_CERTS_DIR"
chmod 700 "$STATE_DIR" "$CERTS_DIR" "$AUTH_DIR"

if [[ ! -f "$CERTS_DIR/ca.crt" || ! -f "$CERTS_DIR/registry.crt" ]]; then
  openssl genrsa -out "$CERTS_DIR/ca.key" 2048 2>/dev/null
  openssl req -x509 -new -nodes -key "$CERTS_DIR/ca.key" -sha256 -days 365 \
    -subj "/CN=RESILIENCE Local Registry CA" -out "$CERTS_DIR/ca.crt" 2>/dev/null

  cat > "$CERTS_DIR/san.ext" <<'EOF'
subjectAltName=IP:127.0.0.1,DNS:localhost
extendedKeyUsage=serverAuth
EOF
  openssl genrsa -out "$CERTS_DIR/registry.key" 2048 2>/dev/null
  openssl req -new -key "$CERTS_DIR/registry.key" -subj "/CN=127.0.0.1" -out "$CERTS_DIR/registry.csr" 2>/dev/null
  openssl x509 -req -in "$CERTS_DIR/registry.csr" -CA "$CERTS_DIR/ca.crt" -CAkey "$CERTS_DIR/ca.key" \
    -CAcreateserial -out "$CERTS_DIR/registry.crt" -days 365 -sha256 -extfile "$CERTS_DIR/san.ext" 2>/dev/null
  chmod 600 "$CERTS_DIR/ca.key" "$CERTS_DIR/registry.key"
  chmod 644 "$CERTS_DIR/ca.crt" "$CERTS_DIR/registry.crt"
fi

cp -f "$CERTS_DIR/ca.crt" "$PODMAN_CERTS_DIR/ca.crt"
chmod 644 "$PODMAN_CERTS_DIR/ca.crt"

if [[ ! -f "$AUTH_DIR/registry.pass" || ! -f "$AUTH_DIR/htpasswd" ]]; then
  python3 -c 'import secrets; print(secrets.token_hex(24), end="")' > "$AUTH_DIR/registry.pass"
  chmod 600 "$AUTH_DIR/registry.pass"
  "$VENV_PY" - <<'PY' "$AUTH_DIR/registry.pass" "$AUTH_DIR/htpasswd"
import bcrypt, sys
pw = open(sys.argv[1], "rb").read().strip()
hashed = bcrypt.hashpw(pw, bcrypt.gensalt(rounds=10)).decode()
open(sys.argv[2], "w").write(f"resilience-ci:{hashed}\n")
PY
  chmod 600 "$AUTH_DIR/htpasswd"
fi

if ! podman --remote=false network exists "$NET"; then
  podman --remote=false network create --label org.resilience.lab=resilience-phase8 "$NET" >/dev/null
fi
if ! podman --remote=false volume exists "$VOL"; then
  podman --remote=false volume create --label org.resilience.lab=resilience-phase8 "$VOL" >/dev/null
fi

if podman --remote=false container exists "$NAME"; then
  podman --remote=false start "$NAME" >/dev/null
else
  podman --remote=false run -d \
    --name "$NAME" \
    --label org.resilience.lab=resilience-phase8 \
    --network "$NET" \
    -p 127.0.0.1:5000:5000 \
    --cap-drop=all \
    --security-opt=no-new-privileges \
    --memory 256m \
    --cpus 1 \
    --pids-limit 128 \
    --restart on-failure:3 \
    -v "$VOL:/var/lib/registry:rw" \
    -v "$ROOT_DIR/infra/registry/config.yml:/etc/docker/registry/config.yml:ro" \
    -v "$CERTS_DIR:/certs:ro" \
    -v "$AUTH_DIR:/auth:ro" \
    --health-cmd "sh -c 'SSL_CERT_FILE=/certs/ca.crt wget -S -O /dev/null https://127.0.0.1:5000/v2/ 2>&1 | grep -q \"401 Unauthorized\"'" \
    --health-interval 10s \
    --health-timeout 4s \
    "$IMAGE" >/dev/null
fi

for _ in $(seq 1 30); do
  if curl --cacert "$CERTS_DIR/ca.crt" -s -o /dev/null -w "%{http_code}" https://127.0.0.1:5000/v2/ | grep -q "401"; then
    break
  fi
  sleep 0.5
done

echo "Private OCI registry running at https://127.0.0.1:5000"
