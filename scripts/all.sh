#!/usr/bin/env bash
# From a fresh clone to a running server: fetch, configure, check, download, build, start, smoke test. It stops at the first thing
# that is missing and says what to do; run it again and it goes on from there.
# Usage: scripts/all.sh [user@]<second Spark> [--cable ADDRESS] [--no-prepared]     (what they mean: scripts/configure.sh --help)
set -euo pipefail
# shellcheck source=scripts/lib.sh
source "$(dirname "$(readlink -f "$0")")/lib.sh"
case ${1:-} in
  -h | --help) usage; exit 0 ;;
  "" | -*) die "name the second Spark first: scripts/all.sh user@<its address or name>" ;;
esac
S=$ROOT/scripts
answer=$(bash "$S/probe.sh" platform "This machine")
[[ $answer == "asked everything" ]] || die "${answer%%$'\n'*}"
"$S/fetch.sh"
if [[ -e $SETTINGS ]]; then
  # shellcheck disable=SC1090
  has=$(set +u; source "$SETTINGS"; echo "$WORKER")
  [[ $has == "$1" ]] || die "$SETTINGS names $has as the second Spark, not $1: edit it, or delete it to have it written again."
  log "Keeping the settings in $SETTINGS${2:+; ${*:2} is not read again: to change them edit that file, or delete it and run this again}"
else
  "$S/configure.sh" "$@"
fi
"$S/check.sh"
"$S/download.sh"
"$S/build.sh"
"$S/start.sh"
"$S/smoke.sh"
