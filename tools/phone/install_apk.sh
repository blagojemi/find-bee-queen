#!/usr/bin/env bash
# Install a Find Queen APK on a phone connected over adb (USB or Wi-Fi) and start it.
#
# Usage: ./install_apk.sh [APK] [adb-serial]
#   APK  path of the APK, relative to the repo root (or absolute).
#        Default: app/build/outputs/apk/debug/app-debug.apk (output of ./gradlew assembleDebug)
#
# Local build: run it on the machine that built the APK, nothing to configure.
# Remote build server: set FQ_SERVER (and FQ_REPO) in .env next to this script
# (see .env.example); the APK is fetched over ssh, checksum-verified, then installed.
#
# Env / .env: FQ_SERVER, FQ_SSH_PORT (22), FQ_REPO, FQ_LOCAL_DIR,
#                  ANDROID_USER (0 = personal profile, "all" = every profile)
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Settings from .env; variables already set in the environment win.
if [[ -f "$HERE/.env" ]]; then
  _env=$(declare -p FQ_SERVER FQ_SSH_PORT FQ_REPO FQ_LOCAL_DIR FQ_LOG_ROOT FQ_REMOTE_LOG_DIR 2>/dev/null || true)
  # shellcheck source=/dev/null
  source "$HERE/.env"
  eval "$_env"
fi

FQ_SERVER="${FQ_SERVER:-}"
FQ_SSH_PORT="${FQ_SSH_PORT:-22}"
FQ_LOCAL_DIR="${FQ_LOCAL_DIR:-$HOME/Downloads/find-queen-apk}"
ANDROID_USER="${ANDROID_USER:-0}"
APK_ARG="${1:-app/build/outputs/apk/debug/app-debug.apk}"
SERIAL="${2:-${ANDROID_SERIAL:-}}"
PKG="lab.mgb.findqueen"
ACTIVITY=".MainActivity"

die() { echo "ERROR: $*" >&2; exit 1; }
command -v adb >/dev/null || die "adb not found (Debian/Ubuntu: sudo apt install adb)"

if [[ -n "$FQ_SERVER" ]]; then
  [[ -n "${FQ_REPO:-}" ]] || die "FQ_SERVER is set, so FQ_REPO (repo path on the server) is needed too"
  command -v rsync >/dev/null || die "rsync not found"
  [[ "$APK_ARG" == /* ]] && REMOTE_APK="$APK_ARG" || REMOTE_APK="$FQ_REPO/$APK_ARG"
  # Key auth only, never prompt for a password or accept an unknown host key.
  SSH=(ssh -p "$FQ_SSH_PORT" -o BatchMode=yes -o StrictHostKeyChecking=yes -o PasswordAuthentication=no -o ConnectTimeout=10)

  echo "==> $FQ_SERVER:$REMOTE_APK"
  "${SSH[@]}" "$FQ_SERVER" "test -f '$REMOTE_APK'" \
    || die "no APK there, or the server is unreachable (try: ssh -p $FQ_SSH_PORT $FQ_SERVER)"
  "${SSH[@]}" "$FQ_SERVER" "stat -c '    built: %y  size: %s bytes' '$REMOTE_APK'"
  remote_sha=$("${SSH[@]}" "$FQ_SERVER" "sha256sum '$REMOTE_APK'" | cut -d' ' -f1)

  APK="$FQ_LOCAL_DIR/$(basename "$REMOTE_APK")"
  echo "==> Downloading to $APK"
  mkdir -p "$FQ_LOCAL_DIR"
  rsync -a -e "${SSH[*]}" "$FQ_SERVER:$REMOTE_APK" "$APK"
  local_sha=$(sha256sum "$APK" | cut -d' ' -f1)
  [[ "$local_sha" == "$remote_sha" ]] || die "checksum mismatch: local $local_sha vs remote $remote_sha"
  echo "    sha256 OK: ${local_sha:0:16}"
else
  REPO="$(cd "$HERE/../.." && pwd)"
  [[ "$APK_ARG" == /* ]] && APK="$APK_ARG" || APK="$REPO/$APK_ARG"
  [[ -f "$APK" ]] || die "no APK at $APK (build it with ./gradlew assembleDebug, or set FQ_SERVER in .env)"
  echo "==> $APK"
fi

echo "==> Checking device"
if [[ -z "$SERIAL" ]]; then
  mapfile -t devices < <(adb devices | awk 'NR>1 && $2=="device" {print $1}')
  case ${#devices[@]} in
    0) die "no authorized device. Enable USB debugging, plug in the phone, accept the RSA prompt, then retry. ($(adb devices | awk 'NR>1 && NF {print $1": "$2}' | paste -sd' '))" ;;
    1) SERIAL="${devices[0]}" ;;
    *) die "several devices connected, pass one as 2nd argument: ${devices[*]}" ;;
  esac
fi
ADB=(adb -s "$SERIAL")
echo "    $SERIAL ($("${ADB[@]}" shell getprop ro.product.model | tr -d '\r'), Android $("${ADB[@]}" shell getprop ro.build.version.release | tr -d '\r'))"

echo "==> Installing (user: $ANDROID_USER)"
user_args=()
[[ "$ANDROID_USER" != "all" ]] && user_args=(--user "$ANDROID_USER")
if ! out=$("${ADB[@]}" install -r "${user_args[@]}" "$APK" 2>&1); then
  echo "$out" >&2
  if grep -q INSTALL_FAILED_UPDATE_INCOMPATIBLE <<<"$out"; then
    die "installed app has a different signing key. Uninstalling deletes its data: adb -s $SERIAL uninstall $PKG"
  fi
  die "install failed"
fi
echo "    $out" | tail -1
"${ADB[@]}" shell dumpsys package "$PKG" | grep -m2 -E 'versionName|lastUpdateTime' | sed 's/^ */    /'

echo "==> Launching"
"${ADB[@]}" shell am start ${user_args[@]+"${user_args[@]}"} -n "$PKG/$ACTIVITY" >/dev/null
echo "Done."
