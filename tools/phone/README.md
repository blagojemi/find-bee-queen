# Phone helpers

Install the app on an Android phone and collect its debug logs over `adb`.
Needs `adb` (and `rsync` + ssh key access when the APK is built on another machine).

On the phone, once: Settings → About phone → tap **Build number** 7 times, then
Developer options → **USB debugging** on. Plug it in and accept the "Allow USB debugging" prompt.

## Install

```bash
./install_apk.sh                       # app/build/outputs/apk/debug/app-debug.apk
./install_apk.sh path/to/other.apk     # any APK, relative to the repo root or absolute
```

Replaces the installed app (settings kept) and starts it.

## Logs

In the app tick **Debug** before pressing Start, then after the test:

```bash
./collect_logs.sh dump     # what is still in the phone's log buffer + the app's debug files
./collect_logs.sh live     # or: stream while testing, stop with Ctrl-C
```

The archive lands in `~/Downloads/find-queen-logs/`. Columns are described in the
project CLAUDE.md ("Debug logs from the phone").

## Settings: `.env` and `.env.local`

| File | In git | What |
|---|---|---|
| `.env` | yes | generic defaults, no machine-specific values |
| `.env.example` | yes | template for `.env.local` |
| `.env.local` | **no** (git-ignored) | this machine's values: build server, user, paths |

Environment variables already set in the shell win over both, e.g.
`FQ_SSH_PORT=2222 ./install_apk.sh`. Not needed for a local build (APK built on the same
machine the phone is plugged into).

When the APK is built on another machine, create `.env.local` from the template:

```bash
cp .env.example .env.local
chmod 600 .env.local
nano .env.local      # set FQ_SERVER, FQ_SSH_PORT, FQ_REPO
```

Then `install_apk.sh` fetches the APK over ssh (checksum-verified) before installing, and
`collect_logs.sh` also uploads the log archive to `FQ_REPO/debug/find-queen-logs/` there.
Connect once by hand (`ssh user@build-host`) so its host key is known; the scripts never
accept an unknown key or ask for a password.

Both files are read as data by `env.sh`, never executed: only `KEY=value` lines with a
known `FQ_*` key, no `$( )`, backticks or `;`, only `$HOME`/`~` at the start of a path.
Values are checked (user@host, port 1-65535, absolute paths), and a `.env.local` that
is tracked by git is refused.
