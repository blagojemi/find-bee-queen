#!/usr/bin/env bash
# Start Label Studio on node1 for labelling queens, listening only on the WireGuard address.
# Open it from the laptop over WireGuard: http://node1.local:8080 (LS_HOST=127.0.0.1 to use an SSH tunnel instead:
#   ssh -p 2211 -N -L 8080:localhost:8080 root@node1.mbg-lab.com
#   then http://localhost:8080)
# Login is in ~/.config/find-queen/label_studio.env (created on first run).
set -euo pipefail
cd "$(dirname "$0")"

CREDS=~/.config/find-queen/label_studio.env
if [ ! -f "$CREDS" ]; then
  mkdir -p "$(dirname "$CREDS")" && chmod 700 "$(dirname "$CREDS")"
  umask 077
  cat > "$CREDS" <<EOF
LS_USER=queen@node1.local
LS_PASSWORD=$(head -c 18 /dev/urandom | base64 | tr -d '/+=')
LS_TOKEN=$(head -c 30 /dev/urandom | od -An -tx1 | tr -d ' \n' | head -c 40)
EOF
fi
# shellcheck disable=SC1090
. "$CREDS"

export LABEL_STUDIO_BASE_DATA_DIR="$PWD/queen_data/label_studio"
export LABEL_STUDIO_LOCAL_FILES_SERVING_ENABLED=true
export LABEL_STUDIO_LOCAL_FILES_DOCUMENT_ROOT="$PWD/queen_data"
export COLLECT_ANALYTICS=false   # keep everything on this server
# Reached from the laptop over WireGuard: http://node1.local:8080 (= 10.8.0.1)
export CSRF_TRUSTED_ORIGINS="${CSRF_TRUSTED_ORIGINS:-http://node1.local:8080,http://10.8.0.1:8080}"
mkdir -p "$LABEL_STUDIO_BASE_DATA_DIR"

exec .venv-label/bin/label-studio start --internal-host "${LS_HOST:-10.8.0.1}" --port 8080 --no-browser \
  --username "$LS_USER" --password "$LS_PASSWORD" --user-token "$LS_TOKEN"
