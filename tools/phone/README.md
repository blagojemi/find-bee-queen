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

## APK built on another machine

Settings go in `.env` next to the scripts. It is git-ignored, so hosts, users and paths
never end up in the repo:

```bash
cp .env.example .env
nano .env            # set FQ_SERVER (user@host) and FQ_REPO (repo path on that machine)
```

The scripts load `.env` themselves. You can also `source .env` (or `export FQ_SERVER=...`)
in your shell: variables already set in the environment win over the file.

With `FQ_SERVER` set, `install_apk.sh` fetches the APK over ssh (checksum-verified) before
installing, and `collect_logs.sh` also uploads the log archive to `FQ_REPO/debug/find-queen-logs/`
there. Connect once by hand (`ssh user@host`) so its host key is known; the scripts never
accept an unknown key or ask for a password.
