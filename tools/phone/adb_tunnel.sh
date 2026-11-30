#!/usr/bin/env bash
# Share the phone plugged into this computer with the build machine over an ssh tunnel, so
# adb there (install, logcat, screenshots) reaches this phone as if it were plugged in there.
#
# Usage: ./adb_tunnel.sh        (keep it running while testing; Ctrl-C closes the tunnel)
# On the build machine:  ADB_SERVER_SOCKET=tcp:localhost:<FQ_ADB_REMOTE_PORT> adb devices
#
# While the tunnel is open, whoever can log in on FQ_SERVER has full adb access to the phone
# (install apps, run shell commands). The port is bound to localhost there only. Open it only
# while testing.
#
# Env / .env: FQ_SERVER, FQ_SSH_PORT (22), FQ_ADB_REMOTE_PORT (5038; port on FQ_SERVER)
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Settings: defaults -> .env (this machine, git-ignored) -> environment. See env.sh.
# shellcheck source=env.sh
source "$HERE/env.sh"
LOCAL_ADB_PORT=5037   # the local adb server

die() { echo "ERROR: $*" >&2; exit 1; }

[[ -n "$FQ_SERVER" ]] || die "set FQ_SERVER in $HERE/.env (see .env.example)"
command -v adb >/dev/null || die "adb not found (Debian/Ubuntu: sudo apt install adb)"
command -v ssh >/dev/null || die "ssh not found"

echo "==> Local adb"
adb version | head -2 | sed 's/^/    /'
adb start-server >/dev/null
mapfile -t devices < <(adb devices | awk 'NR>1 && $2=="device" {print $1}')
mapfile -t unauthorized < <(adb devices | awk 'NR>1 && $2=="unauthorized" {print $1}')
if (( ${#unauthorized[@]} )); then
  die "phone not authorized (${unauthorized[*]}): unlock it and accept the \"Allow USB debugging\" prompt, then retry"
fi
(( ${#devices[@]} )) || die "no phone found. Plug it in, enable USB debugging, accept the prompt, then retry"
for d in "${devices[@]}"; do
  echo "    $d: $(adb -s "$d" shell getprop ro.product.model | tr -d '\r'), Android $(adb -s "$d" shell getprop ro.build.version.release | tr -d '\r')"
done
(( ${#devices[@]} == 1 )) || echo "    note: ${#devices[@]} devices are shared; on the server pick one with adb -s <serial>"

echo "==> Tunnel: $FQ_SERVER localhost:$FQ_ADB_REMOTE_PORT -> this computer's adb (localhost:$LOCAL_ADB_PORT)"
echo "    On $FQ_SERVER: ADB_SERVER_SOCKET=tcp:localhost:$FQ_ADB_REMOTE_PORT adb devices"
echo "    Open until Ctrl-C. Reconnects if the connection drops."
# -N: no remote command; ExitOnForwardFailure: fail if the port is taken there instead of
# silently running without a tunnel; keepalives detect a dead connection.
SSH=(ssh -N -p "$FQ_SSH_PORT"
  -o BatchMode=yes -o StrictHostKeyChecking=yes -o PasswordAuthentication=no
  -o ExitOnForwardFailure=yes -o ServerAliveInterval=15 -o ServerAliveCountMax=3 -o ConnectTimeout=10
  -R "127.0.0.1:$FQ_ADB_REMOTE_PORT:localhost:$LOCAL_ADB_PORT" "$FQ_SERVER")

trap 'echo; echo "Tunnel closed."; exit 0' INT TERM
while true; do
  start=$(date +%s)
  "${SSH[@]}" && rc=0 || rc=$?
  # A tunnel that fails right away (port taken, auth, unknown host key) won't fix itself.
  if (( $(date +%s) - start < 10 )); then
    die "ssh exited with code $rc right away. Check: ssh -p $FQ_SSH_PORT $FQ_SERVER, and that port $FQ_ADB_REMOTE_PORT is free there (FQ_ADB_REMOTE_PORT in .env)"
  fi
  echo "    connection lost (code $rc), reconnecting in 5 s... (Ctrl-C to stop)"
  sleep 5
done
