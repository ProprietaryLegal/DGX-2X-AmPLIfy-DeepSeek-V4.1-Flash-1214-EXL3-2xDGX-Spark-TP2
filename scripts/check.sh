#!/usr/bin/env bash
# Says what is missing on the two Sparks before anything large is downloaded: the machines, driver, Docker, ssh, cable, memory
# and drive space. It changes nothing. Exit 0: everything is there. Run it on the first Spark, after fetch.sh and configure.sh.
# Usage: scripts/check.sh
set -euo pipefail
# shellcheck source=scripts/lib.sh
source "$(dirname "$(readlink -f "$0")")/lib.sh"
case ${1:-} in -h | --help) usage; exit 0 ;; "") ;; *) die "check.sh takes no argument; it changes nothing." ;; esac

problems=0
# show <text of probe.sh>: prints what is missing and counts it; a probe that did not come to its end is an error, not a yes
show() {
  local line
  [[ $1 == *"asked everything" ]] || die "the check stopped before its end: ${1:-no answer}"
  while IFS= read -r line; do
    [[ $line == "asked everything" ]] || { echo "MISSING  $line"; problems=$((problems + 1)); }
  done <<<"$1"
}
stop_if_missing() { (( problems == 0 )) || { echo "Not ready: $problems missing (above)."; exit 1; }; }

first="This machine"
show "$(bash "$ROOT/scripts/probe.sh" platform "$first")"
stop_if_missing
load_settings
first="First Spark" second="Second Spark ($WORKER)"
# shellcheck disable=SC2016  # the second Spark's own HOME
whome=$(worker 1 'printf %s "$HOME"') || die "cannot log in to $WORKER without a password: run ssh-copy-id $WORKER, then this again."

# Bytes, from the publishers' file lists; prepared weights 100 GiB as the recipe's first start wrote them; Docker's share is an estimate
# (NVIDIA's image is 11 GB packed, ours came to 28 GB unpacked, and the first Spark also keeps what the build needed).
WEIGHTS=203900000000 TWO_FILES=12500000000 SHARDS=203100000000 PACKED=101600000000 PREPARED=107400000000
DOCKER_FIRST=60000000000 DOCKER_SECOND=45000000000
expand() { echo "${1/#\$HOME/$whome}"; }
w_engram=$(expand "$WORKER_ENGRAM_DIR") w_prepared=$(expand "$WORKER_PREPARED_DIR")
[[ " ${EXTRA_ENV:-} " != *" TF_DSV41_PREPARED_WRITE=0 "* ]] || PREPARED=0
packed0=0 packed1=0
[[ ! -s $HEAD_ENGRAM_DIR/engram-l1-r0of2.bin || ! -s $HEAD_ENGRAM_DIR/engram-l14-r0of2.bin ]] || packed0=1
packed1=$(worker 1 "if test -s $w_engram/engram-l1-r1of2.bin && test -s $w_engram/engram-l14-r1of2.bin; then echo 1; else echo 0; fi")

here=("$WEIGHTS" "$MODEL_DIR" "$PACKED" "$HEAD_ENGRAM_DIR" "$PREPARED" "$PREPARED_DIR")
[[ -e $MODEL_DIR/.checked ]] || here+=("$TWO_FILES" "$MODEL_DIR.parts")
(( packed0 && packed1 )) || here+=("$SHARDS" "$(engram_cache_dir)/snapshots/$ENGRAM_REVISION")
(( packed1 )) || here+=("$PACKED" "$CACHE_ROOT/engram-r1-stage")
there=("$WEIGHTS" "$WORKER_MODEL_DIR" "$PACKED" "$w_engram" "$PREPARED" "$w_prepared")

show "$(bash "$ROOT/scripts/probe.sh" all "$first" first "$IMAGE" "$CONTAINER_NAME" "$DOCKER_FIRST" "${here[@]}")"
# shellcheck disable=SC2029  # the words are quoted here on purpose
show "$(ssh -o BatchMode=yes -o ConnectTimeout=10 "$WORKER" "bash -s -- $(printf '%q ' all "$second" second "$IMAGE" "$CONTAINER_NAME" "$DOCKER_SECOND" "${there[@]}")" < "$ROOT/scripts/probe.sh")"
stop_if_missing

# the cable: the recipe's own search for the link, and its test of both halves of the port
if ! link=$( (detect_links; echo "LINK $HEAD_DEV ($HEAD_HCAS) <-> $WORKER_DEV ($WORKER_HCAS)") 2>&1); then
  printf '%s\n' "$link" >&2
  die "the cable between the Sparks was not found (above): connect the two QSFP ports, give both ends an IPv4 address in one subnet, and name the second Spark's end with FABRIC_PEER in $SETTINGS."
fi
printf '%s\n' "$link"
echo "Ready: both Sparks have what this build needs."
