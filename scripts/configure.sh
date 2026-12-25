#!/usr/bin/env bash
# Writes the settings of this build to recipe/scripts/local.sh: your second Spark, then config/local.sh.example.
# Asks the second Spark for its home folder over ssh. An existing file is never overwritten.
# Usage: scripts/configure.sh [user@]<second Spark> [--cable ADDRESS] [--no-prepared] [--dry-run]
#   --cable ADDRESS   the second Spark's address on the cable, if the recipe does not find it from its other address
#   --no-prepared     do not keep prepared weights: 107 GB less on each Spark, a start takes about 7 minutes instead of 2
set -euo pipefail
# shellcheck source=scripts/lib.sh
source "$(dirname "$(readlink -f "$0")")/lib.sh"
second="" cable="" prepared=1
while (( $# )); do
  case $1 in
    --cable) (( $# > 1 )) || die "--cable needs an IPv4 address after it."; cable=$2; shift ;;
    --no-prepared) prepared=0 ;;
    --dry-run) DRY=1 ;;
    -h | --help) usage; exit 0 ;;
    -*) die "unknown argument: $1 (see --help)" ;;
    *) [[ -z $second ]] || die "only one second Spark can be named, not both $second and $1."; second=$1 ;;
  esac
  shift
done
[[ -n $second ]] || die "name the second Spark: scripts/configure.sh user@<its address or name>"
[[ $second =~ ^([A-Za-z0-9_][A-Za-z0-9_.-]*@)?[A-Za-z0-9][A-Za-z0-9.-]*$ ]] || die "'$second' is not user@host."
[[ -z $cable || $cable =~ ^[0-9]{1,3}(\.[0-9]{1,3}){3}$ ]] || die "--cable takes an IPv4 address, not '$cable'."
if (( ! DRY )); then
  need_recipe
  [[ ! -e $SETTINGS ]] || die "$SETTINGS exists already: edit it, or delete it to have it written again."
  command -v ssh >/dev/null || die "ssh is missing: sudo apt install openssh-client"
  # shellcheck disable=SC2016  # the second Spark's own HOME
  home=$(ssh -o BatchMode=yes -o ConnectTimeout=10 "$second" 'printf %s "$HOME"') ||
    die "cannot log in to $second without a password: run ssh-copy-id $second, then this again."
  [[ $home == /* ]] || die "$second did not name its home folder (it said '$home')."
else
  home="<home on $second>"
fi

# the same folder as MODEL_DIR, in the second Spark's home
# shellcheck disable=SC1091
worker_model=$(HOME=$home; source "$ROOT/config/local.sh.example"; echo "$MODEL_DIR")
text=$(
  echo "# Written by scripts/configure.sh. Yours to edit; scripts/start.sh reads it at the next start."
  printf 'WORKER=%q\n' "$second"
  [[ -z $cable ]] || printf 'FABRIC_PEER=%q\n' "$cable"
  printf 'WORKER_MODEL_DIR=%q\n' "$worker_model"
  echo "# NVIDIA's pytorch:26.07-py3, by content"
  echo "BASE_IMAGE=$BASE_IMAGE_PINNED"
  echo
  cat "$ROOT/config/local.sh.example"
  (( prepared )) || printf '%s\n' "# no prepared weights on the drives:" 'EXTRA_ENV+=" TF_DSV41_PREPARED_WRITE=0"'
)
if (( DRY )); then
  log "would write $SETTINGS:"
  printf '%s\n' "$text"
  exit 0
fi
printf '%s\n' "$text" > "$SETTINGS"
log "Written: $SETTINGS"
