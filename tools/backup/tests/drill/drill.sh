#!/usr/bin/env bash
# The restore drill (plan section 11) on Linux, with made-up data and a throwaway key.
#   drill.sh [WINDOWS_COPY]
# WINDOWS_COPY is the `copy/` folder windows_half.py made, for step 5. Everything happens in
# ~/m5/backup-drill. It never reads ~/Signal and never talks to Proton.
set -euo pipefail

code="$(cd "$(dirname "$0")/../.." && pwd)"     # tools/backup
here="$code/tests/drill"
drill="$HOME/m5/backup-drill"
windows="${1:-}"
pc="$drill/pc"
signal="$pc/code/Signal"
state="$signal/tools/backup/.state"
python="$code/.venv/bin/python"
export SIGNAL_BACKUP_REPO_ROOT="$signal" SIGNAL_BACKUP_HOME="$pc/home"

backup() { "$python" -m signal_backup "$@"; }
step() { printf '\n== %s\n' "$*"; }
fail() { echo "DRILL FAILED: $*" >&2; exit 1; }

writer=""
unit="signal-backup-drill"
units="$HOME/.config/systemd/user"
clean_up() {
  [ -z "$writer" ] || kill "$writer" 2>/dev/null || true
  if [ -f "$units/$unit.timer" ]; then
    systemctl --user stop "$unit.timer" "$unit.service" 2>/dev/null || true
    rm -f "$units/$unit.timer" "$units/$unit.service"
    systemctl --user daemon-reload
  fi
}
trap clean_up EXIT

# Only ever delete a folder an earlier drill marked as its own.
if [ -e "$drill" ]; then
  [ -f "$drill/.drill" ] || fail "$drill exists and isn't the drill's"
  chmod -R u+w "$drill"
  rm -rf "$drill"
fi
mkdir -p "$drill" && touch "$drill/.drill"

step "1. a throwaway checkout and home"
(cd "$code" && uv sync --frozen --quiet)
"$python" "$here/fixture.py" build "$pc"
"$python" "$here/fixture.py" writer "$signal/life/trades.db" >"$drill/writer.log" &
writer=$!
until grep -q writing "$drill/writer.log"; do kill -0 "$writer" || fail "the writer died"; sleep 0.2; done

step "2. init, target set folder, run; change things; run again"
backup init >/dev/null
mkdir "$drill/target"
backup target set folder "$drill/target"
backup run
echo "added later" >"$signal/life/areas/later.md"
echo "changed since" >>"$pc/code/alpha/readme.txt"
backup run
cp "$state/key.txt" "$drill/key-copy"
chmod 600 "$drill/key-copy"

# $1: a name. Delete the local repo, staging and key, restore from the target and compare.
restore_and_verify() {
  "$python" "$here/fixture.py" expect "$pc" "$drill/expect-$1.json"
  rm -rf "$state/repo" "$state/staging" "$state/key.txt" "$state/restored"
  backup restore --from target --key-file "$drill/key-copy" >"$drill/restore-$1.log"
  local out
  out="$(find "$state/restored" -mindepth 1 -maxdepth 1)"
  "$python" "$here/verify.py" "$out" "$drill/expect-$1.json" "$pc/remotes" || fail "$1"
}

step "3. the local repo, staging and key deleted; restore from the folder target"
restore_and_verify folder

step "3b. the same through the Proton path, with the fake CLI"
# The repo and key were deleted: bring them back from the folder, as a user would.
backup adopt --key-file "$drill/key-copy"
export FAKE_PROTON_HOME="$drill/proton"
mkdir -p "$FAKE_PROTON_HOME/drive/my-files" "$FAKE_PROTON_HOME/drive/trash"
printf '#!/bin/sh\nexec "%s" "%s" "$@"\n' "$python" "$code/tests/support/fake_proton.py" \
  >"$state/bin/proton-drive"
chmod 755 "$state/bin/proton-drive"
# Marked as the pinned version, so nothing is downloaded over the fake.
"$python" -c 'from signal_backup.engine.pins import PINS; print(PINS["proton-drive"].digest, end="")' \
  >"$state/bin/proton-drive.sha"
backup target set proton /my-files
backup run
restore_and_verify proton
backup adopt --key-file "$drill/key-copy"

step "3c. the whole state folder lost: only the target and the key's copy are left"
backup target set folder "$drill/target"
backup run
"$python" "$here/fixture.py" expect "$pc" "$drill/expect-lost.json"
rm -rf "$state"
if backup init >"$drill/init-lost.log" 2>&1; then fail "init started a new repo beside the backup"; fi
grep "backup adopt" "$drill/init-lost.log"
backup adopt --key-file "$drill/key-copy"
backup restore >"$drill/restore-lost.log"
"$python" "$here/verify.py" "$(find "$state/restored" -mindepth 1 -maxdepth 1)" \
  "$drill/expect-lost.json" "$pc/remotes" || fail "state lost"

step "4. the same target from a PC with another machine id"
backup target set folder "$drill/target"
backup run
"$python" "$here/fixture.py" expect "$pc" "$drill/expect-other.json"
printf '0123456789abcdef0123456789abcdef\n' >"$drill/machine-id"
rm -rf "$state/restored"
unshare --user --map-current-user --keep-caps --mount sh -c \
  'mount --bind "$1" /etc/machine-id && shift && exec "$@"' sh "$drill/machine-id" \
  "$python" -m signal_backup restore --from target --key-file "$drill/key-copy" \
  >"$drill/restore-other.log"
grep -q "another PC" "$drill/restore-other.log" || fail "another PC wasn't said"
grep "another PC" "$drill/restore-other.log"
"$python" "$here/verify.py" "$(find "$state/restored" -mindepth 1 -maxdepth 1)" \
  "$drill/expect-other.json" "$pc/remotes" --other-pc || fail "other PC"

step "5. Windows to Arch"
if [ -n "$windows" ]; then
  mkdir -p "$drill/from-windows"
  cp -r "$windows/target" "$drill/from-windows/target"
  backup target set folder "$drill/from-windows/target"
  rm -rf "$state/restored"
  other="$(find "$drill/from-windows/target/signal-backup" -mindepth 1 -maxdepth 1 -printf '%f\n' |
    while read -r id; do if [ -f "$drill/from-windows/target/signal-backup/$id/config" ]; then echo "$id"; fi; done)"
  backup restore --from target --pc "$other" --key-file "$windows/key.txt" >"$drill/restore-windows.log"
  "$python" "$here/verify.py" "$(find "$state/restored" -mindepth 1 -maxdepth 1)" \
    "$windows/expect.json" "$windows/remotes" --other-pc || fail "windows"
  backup target set folder "$drill/target"
else
  echo "SKIPPED: no Windows copy given"
fi

step "6. run killed at five random moments, then run again and step 3"
backup target set folder "$drill/target"
for number in 1 2 3 4 5; do
  head -c 60000000 /dev/urandom >"$signal/life/big-$number.bin"
  wait_s="$(awk -v seed="$RANDOM" 'BEGIN { srand(seed); printf "%.2f", 0.3 + rand() * 3 }')"
  code_seen=0
  timeout -s KILL "$wait_s" "$python" -m signal_backup run >/dev/null 2>&1 || code_seen=$?
  echo "kill $number after ${wait_s} s: exit $code_seen"
done
backup run
restore_and_verify killed
backup adopt --key-file "$drill/key-copy"

step "7. the systemd timer, under a test name"
backup target set folder "$drill/target"    # nothing is proven on it, so a run is due
mkdir -p "$units"
cat >"$units/$unit.service" <<UNIT
[Unit]
Description=Signal backup drill
[Service]
Type=oneshot
Environment=SIGNAL_BACKUP_REPO_ROOT=$signal SIGNAL_BACKUP_HOME=$pc/home
ExecStart=$python -m signal_backup run --if-due
UNIT
cat >"$units/$unit.timer" <<UNIT
[Unit]
Description=Signal backup drill
[Timer]
OnActiveSec=3s
OnUnitActiveSec=60min
AccuracySec=1s
UNIT
systemctl --user daemon-reload
systemctl --user start "$unit.timer"
fired=""
for _ in $(seq 90); do
  if grep -q '"last_good_at": "2' "$state/status.json"; then fired=yes; break; fi
  sleep 1
done
[ -n "$fired" ] || fail "the timer didn't make a backup"
systemctl --user show "$unit.service" -p Result -p ExecMainStatus
clean_up
[ ! -e "$units/$unit.timer" ] || fail "the test timer is still installed"

kill "$writer" 2>/dev/null || true
writer=""
step "DRILL PASSED"
