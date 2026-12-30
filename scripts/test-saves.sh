#!/usr/bin/env bash
# Tests the save tool against a fake play folder laid out the way the pinned runtime writes
# saves (saves/title/00010000/524d4b45/data/saveA.bin, saves/shared2/sys/SYSCONF): the
# Python tool used on Linux and the PowerShell tool Launch.ps1 loads on Windows both list,
# back up, restore, reset fresh (always after a verified backup), prepare a launch, and
# read each other's backups.
set -uo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$HERE"

fails=0
ok() { echo "PASS $1"; }
bad() { echo "FAIL $1"; fails=$((fails + 1)); }
check() { if eval "$2"; then ok "$1"; else bad "$1"; fi; }

make_play() {  # make_play <dir>
  local play=$1
  rm -rf "$play"
  mkdir -p "$play/saves/title/00010000/524d4b45/data" "$play/saves/shared2/sys"
  printf 'SAVEA-V1' > "$play/saves/title/00010000/524d4b45/data/saveA.bin"
  printf 'SAVEB-V1' > "$play/saves/title/00010000/524d4b45/data/saveB.bin"
  printf 'SYSCONF-V1' > "$play/saves/shared2/sys/SYSCONF"
}

SAVE_A='title/00010000/524d4b45/data/saveA.bin'
SAVE_B='title/00010000/524d4b45/data/saveB.bin'

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

echo "== python scripts/saves.py =="
P1="$WORK/play1"
make_play "$P1"
python3 scripts/saves.py --play "$P1" list | tee "$WORK/list1.txt"
check "python list shows saveA.bin" "grep -q 'saveA.bin' '$WORK/list1.txt'"
check "python list shows shared2 SYSCONF" "grep -q 'shared2/sys/SYSCONF' '$WORK/list1.txt'"

ID=$(python3 scripts/saves.py --play "$P1" backup manual | awk '/^BACKUP /{print $2}')
echo "python backup: $ID"
check "python backup created the files" "[ -n '$ID' ] && [ -f '$P1/save-backups/$ID/saves/$SAVE_A' ]"
check "python backup manifest" "grep -q 'reason: manual' '$P1/save-backups/$ID/backup.txt'"

printf 'SAVEA-V2' > "$P1/saves/$SAVE_A"
rm -f "$P1/saves/$SAVE_B"
printf 'NEW' > "$P1/saves/title/00010000/524d4b45/data/saveC.bin"
python3 scripts/saves.py --play "$P1" restore "$ID" | tee "$WORK/restore1.txt"
check "python restore brought V1 back" "grep -q 'SAVEA-V1' '$P1/saves/$SAVE_A'"
check "python restore brought saveB back" "[ -f '$P1/saves/$SAVE_B' ]"
check "python restore removed saveC" "[ ! -f '$P1/saves/title/00010000/524d4b45/data/saveC.bin' ]"
SAFETY=$(ls "$P1/save-backups" | grep 'before-restore' | head -1)
check "python restore safety backup holds V2" "grep -q 'SAVEA-V2' '$P1/save-backups/$SAFETY/saves/$SAVE_A'"

python3 scripts/saves.py --play "$P1" fresh | tee "$WORK/fresh1.txt"
check "python fresh leaves an empty saves folder" "[ -d '$P1/saves' ] && [ -z \"\$(ls -A '$P1/saves')\" ]"
FS=$(ls "$P1/save-backups" | grep 'before-fresh' | head -1)
check "python fresh safety backup holds V1" "grep -q 'SAVEA-V1' '$P1/save-backups/$FS/saves/$SAVE_A'"

python3 scripts/saves.py --play "$P1" prepare "backup:$ID" | tee "$WORK/prepare1.txt"
check "python prepare backup restores it" "grep -q 'SAVEA-V1' '$P1/saves/$SAVE_A'"
python3 scripts/saves.py --play "$P1" prepare fresh >/dev/null
check "python prepare fresh empties saves" "[ -z \"\$(ls -A '$P1/saves')\" ]"

if ! command -v pwsh >/dev/null 2>&1; then
  bad "pwsh is missing, so the PowerShell save tool wasn't tested"
else
  echo "== PowerShell Saves.ps1 / saves-cli.ps1 =="
  P2="$WORK/play2"
  make_play "$P2"
  pwsh -NoProfile -File scripts/saves-cli.ps1 -Play "$P2" -List | tee "$WORK/list2.txt"
  check "powershell list shows saveA.bin" "grep -q 'saveA.bin' '$WORK/list2.txt'"
  check "powershell list shows shared2 SYSCONF" "grep -q 'shared2/sys/SYSCONF' '$WORK/list2.txt'"

  PID=$(pwsh -NoProfile -File scripts/saves-cli.ps1 -Play "$P2" -BackupNow -Label manual | awk '/^BACKUP /{print $2}')
  echo "powershell backup: $PID"
  check "powershell backup created the files" "[ -n '$PID' ] && [ -f '$P2/save-backups/$PID/saves/$SAVE_A' ]"
  check "powershell backup manifest" "grep -q 'reason: manual' '$P2/save-backups/$PID/backup.txt'"
  check "python lists the powershell backup" "python3 scripts/saves.py --play '$P2' list | grep -q '$PID'"

  printf 'SAVEA-V2' > "$P2/saves/$SAVE_A"
  rm -f "$P2/saves/$SAVE_B"
  pwsh -NoProfile -File scripts/saves-cli.ps1 -Play "$P2" -Restore "$PID" | tee "$WORK/restore2.txt"
  check "powershell restore brought V1 back" "grep -q 'SAVEA-V1' '$P2/saves/$SAVE_A'"
  check "powershell restore brought saveB back" "[ -f '$P2/saves/$SAVE_B' ]"
  PSAFETY=$(ls "$P2/save-backups" | grep 'before-restore' | head -1)
  check "powershell restore safety backup holds V2" "grep -q 'SAVEA-V2' '$P2/save-backups/$PSAFETY/saves/$SAVE_A'"

  pwsh -NoProfile -File scripts/saves-cli.ps1 -Play "$P2" -Fresh | tee "$WORK/fresh2.txt"
  check "powershell fresh leaves an empty saves folder" "[ -d '$P2/saves' ] && [ -z \"\$(ls -A '$P2/saves')\" ]"
  PFS=$(ls "$P2/save-backups" | grep 'before-fresh' | head -1)
  check "powershell fresh safety backup holds V1" "grep -q 'SAVEA-V1' '$P2/save-backups/$PFS/saves/$SAVE_A'"

  pwsh -NoProfile -File scripts/saves-cli.ps1 -Play "$P2" -Prepare "backup:$PID" | tee "$WORK/prepare2.txt"
  check "powershell prepare backup restores it" "grep -q 'SAVEA-V1' '$P2/saves/$SAVE_A'"
  pwsh -NoProfile -File scripts/saves-cli.ps1 -Play "$P2" -Prepare fresh >/dev/null
  check "powershell prepare fresh empties saves" "[ -z \"\$(ls -A '$P2/saves')\" ]"

  # A backup made by the Python tool (in play1) is restored by the PowerShell one.
  cp -r "$P1/save-backups/$ID" "$P2/save-backups/"
  pwsh -NoProfile -File scripts/saves-cli.ps1 -Play "$P2" -Restore "$ID" >/dev/null
  check "powershell restores a python-made backup" "grep -q 'SAVEA-V1' '$P2/saves/$SAVE_A'"
fi

echo
if [ "$fails" -eq 0 ]; then
  echo "ALL SAVE TOOL TESTS PASSED"
else
  echo "$fails SAVE TOOL TEST(S) FAILED"
fi
exit "$fails"
