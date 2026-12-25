#!/usr/bin/env bash
# safe_copy_target in scripts/lib.sh, with real rsync and two folders of this machine; "ssh" runs its command here.
set -euo pipefail
# shellcheck source=scripts/lib.sh
source "$(dirname "$(readlink -f "$0")")/../scripts/lib.sh"
command -v rsync >/dev/null || die "rsync is missing: sudo apt install rsync"
t=$(mktemp -d)
trap 'rm -rf "$t"' EXIT
mkdir -p "$t/bin" "$t/first" "$t/copy" "$t/other" "$t/half"
# shellcheck disable=SC2016
printf '#!/bin/bash\nwhile [[ $1 == -* ]]; do [[ $1 == -[ol] ]] && shift; shift; done\nshift\nexec bash -c "$*"\n' > "$t/bin/ssh"
chmod +x "$t/bin/ssh"
export PATH=$t/bin:$PATH
WORKER=user@second MODEL_DIR=$t/first
worker_host() { echo "$WORKER"; }
worker() { ssh -o BatchMode=yes "$(worker_host 1)" "bash -c $(printf '%q' "$2")"; }
echo a > "$t/first/a"; echo b > "$t/first/b"
cp -a "$t/first/." "$t/copy/"; cp -a "$t/first/a" "$t/half/"; echo mine > "$t/other/thesis.txt"; ln -s "$t/first" "$t/shared"
failed=0
says() { # <name> <folder> <wanted words, or "" for a yes>
  local answer code=0
  answer=$(WORKER_MODEL_DIR=$2; safe_copy_target 2>&1) || code=$?
  if [[ -z $3 && $code == 0 && -z $answer ]] || [[ -n $3 && $code == 1 && $answer == *"$3"* ]]; then echo "ok   $1"; else echo "FAIL $1: $code $answer"; failed=1; fi
}
says "no folder yet" "$t/none" ""
says "a finished copy" "$t/copy" ""
says "a copy that was stopped" "$t/half" ""
says "the first Spark's own folder" "$t/shared" "own $t/first (a shared drive)"
says "a folder with other files" "$t/other" "would delete them: thesis.txt"
if [[ -f $t/other/thesis.txt && $(ls -A "$t/first") == $'a\nb' ]]; then echo "ok   nothing was changed"; else echo "FAIL something was changed"; failed=1; fi
exit $failed
