# Loads settings for the phone helper scripts. Sourced by install_apk.sh and collect_logs.sh.
#
# Order, later wins:  defaults below -> .env (git-ignored, this machine's values; template
#                     .env.example) -> variables already set in the shell environment
#
# .env is read as data, never executed: only KEY=value lines with a known key are
# accepted, values must not contain $( ), backticks or ;, and every value is checked below.
# shellcheck shell=bash

FQ_KEYS=(FQ_SERVER FQ_SSH_PORT FQ_REPO FQ_LOCAL_DIR FQ_LOG_ROOT FQ_REMOTE_LOG_DIR FQ_ADB_REMOTE_PORT)

_fq_die() { echo "ERROR: $*" >&2; exit 1; }
_fq_warn() { echo "WARNING: $*" >&2; }

# _fq_load FILE: sets FQ_* from FILE unless already set in the environment.
_fq_load() {
  local file="$1" n=0 line key value
  [[ -f "$file" ]] || return 0
  [[ -r "$file" ]] || _fq_die "$file is not readable"
  while IFS= read -r line || [[ -n "$line" ]]; do
    n=$((n + 1))
    line="${line%$'\r'}"                                   # tolerate CRLF files
    [[ "$line" =~ ^[[:space:]]*(#|$) ]] && continue        # blank or comment
    line="${line#"${line%%[![:space:]]*}"}"                # trim leading space
    line="${line#export }"
    [[ "$line" =~ ^([A-Z_][A-Z0-9_]*)=(.*)$ ]] \
      || _fq_die "$file:$n: expected KEY=value, got: $line"
    key="${BASH_REMATCH[1]}"
    value="${BASH_REMATCH[2]}"
    value="${value%"${value##*[![:space:]]}"}"             # trim trailing space
    if [[ "$value" =~ ^\"(.*)\"$ || "$value" =~ ^\'(.*)\'$ ]]; then
      value="${BASH_REMATCH[1]}"
    fi
    if [[ " ${FQ_KEYS[*]} " != *" $key "* ]]; then
      _fq_warn "$file:$n: unknown key $key ignored (known: ${FQ_KEYS[*]})"
      continue
    fi
    [[ "$value" == *'$('* || "$value" == *'`'* || "$value" == *';'* ]] \
      && _fq_die "$file:$n: $key contains \$( ), \` or ; which is not allowed"
    # Only $HOME / ~ at the start are expanded, nothing else.
    case "$value" in
      '~'|'~/'*) value="$HOME${value:1}" ;;
      '$HOME'*) value="$HOME${value:5}" ;;
      '${HOME}'*) value="$HOME${value:7}" ;;
    esac
    [[ "$value" == *'$'* ]] && _fq_die "$file:$n: $key: only \$HOME or ~ at the start may be used, got: $value"
    [[ -n "${!key+x}" && -n "${_FQ_FROM_ENV[$key]:-}" ]] && continue   # environment wins
    printf -v "$key" '%s' "$value"
  done < "$file"
}

_fq_check() {
  if [[ -n "${FQ_SERVER:-}" ]]; then
    [[ "$FQ_SERVER" =~ ^([A-Za-z0-9._-]+@)?[A-Za-z0-9.:_-]+$ ]] \
      || _fq_die "FQ_SERVER must look like user@host or host, got: '$FQ_SERVER'"
    [[ "$FQ_SERVER" == -* ]] && _fq_die "FQ_SERVER must not start with '-'"
    [[ -n "${FQ_REPO:-}" ]] || _fq_die "FQ_SERVER is set, so FQ_REPO (repo path on that machine) is needed too"
  fi
  local p
  for p in FQ_SSH_PORT FQ_ADB_REMOTE_PORT; do
    [[ "${!p}" =~ ^[0-9]+$ ]] && (( 10#${!p} >= 1 && 10#${!p} <= 65535 )) \
      || _fq_die "$p must be a number 1-65535, got: '${!p}'"
  done
  local k
  for k in FQ_REPO FQ_LOCAL_DIR FQ_LOG_ROOT FQ_REMOTE_LOG_DIR; do
    [[ -z "${!k:-}" || "${!k}" == /* ]] || _fq_die "$k must be an absolute path, got: '${!k}'"
    [[ "${!k:-}" == *"'"* ]] && _fq_die "$k must not contain a single quote"
  done
  return 0
}

# Remember which keys came from the environment, so the files never override them.
declare -A _FQ_FROM_ENV=()
for _k in "${FQ_KEYS[@]}"; do [[ -n "${!_k+x}" ]] && _FQ_FROM_ENV[$_k]=1; done

if [[ -f "$HERE/.env" ]]; then
  # Personal values must never be committed: refuse a tracked .env.
  if command -v git >/dev/null && git -C "$HERE" ls-files --error-unmatch .env >/dev/null 2>&1; then
    _fq_die "$HERE/.env is tracked by git; run: git rm --cached tools/phone/.env"
  fi
  _fq_load "$HERE/.env"
fi

FQ_SERVER="${FQ_SERVER:-}"
FQ_SSH_PORT="${FQ_SSH_PORT:-22}"
FQ_ADB_REMOTE_PORT="${FQ_ADB_REMOTE_PORT:-5038}"
FQ_LOCAL_DIR="${FQ_LOCAL_DIR:-$HOME/Downloads/find-queen-apk}"
FQ_LOG_ROOT="${FQ_LOG_ROOT:-$HOME/Downloads/find-queen-logs}"
_fq_check
