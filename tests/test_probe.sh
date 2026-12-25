#!/usr/bin/env bash
# scripts/probe.sh with stand-ins for the machine's own programs (uname, nvidia-smi, docker, df): what it refuses and how it adds up space.
set -euo pipefail
probe=$(dirname "$(readlink -f "$0")")/../scripts/probe.sh
t=$(mktemp -d)
trap 'rm -rf "$t"' EXIT
mkdir -p "$t/bin" "$t/a/half" "$t/b"
stub() { printf '#!/bin/sh\n%s\n' "$2" > "$t/bin/$1"; chmod +x "$t/bin/$1"; }
spark() {
  stub uname 'echo aarch64'
  stub nvidia-smi 'echo "NVIDIA GB10, 580.178.04"'
  # shellcheck disable=SC2016
  stub docker 'case "$1" in info) echo /;; ps) echo server;; image) exit 0;; esac'
  # two drives of 100 GiB: everything under b is on the second
  stub df "for p; do :; done; echo Avail Mounted; case \$p in $t/b*) echo 107374182400 /b;; *) echo 107374182400 /a;; esac"
  local p
  for p in nvidia-ctk rsync ip ping gzip git curl ssh scp flock; do stub "$p" 'exit 0'; done
}
ask() { PATH=$t/bin:$PATH bash "$probe" all S first image server 0 "$@"; }
G=1073741824 failed=0
says() { # <name> <wanted text, or "" for no word about it> <unwanted text> <answer>
  if [[ $4 == *"$2"* && ( -z $3 || $4 != *"$3"* ) && $4 == *"asked everything" ]]; then echo "ok   $1"; else echo "FAIL $1: $4"; failed=1; fi
}
spark
says "60 + 60 GiB on two drives fit" "" "GiB are still" "$(ask $((60 * G)) "$t/a/x" $((60 * G)) "$t/b/y/z")"
says "60 + 60 GiB on one drive do not" "S: 120 GiB are still to be written on the drive at /a, and only 100 GiB are free there: free 20 GiB" "" "$(ask $((60 * G)) "$t/a/x" $((60 * G)) "$t/a/y")"
dd if=/dev/zero of="$t/a/half/f" bs=1M count=1024 status=none
says "what is there already is not counted" "" "GiB are still" "$(ask $((101 * G)) "$t/a/half")"
says "a complete folder needs nothing" "" "GiB are still" "$(ask $G "$t/a/half" $((100 * G)) "$t/a/x")"
stub nvidia-smi 'echo "NVIDIA GB10, 575.57.08"'; says "old driver" "driver is 575.57.08" "" "$(ask)"
stub nvidia-smi 'echo "NVIDIA GB10, 1010.10"'; says "a driver of four figures is new" "" "driver is" "$(ask)"
stub nvidia-smi 'echo "NVIDIA GeForce RTX 3090, 580.95.05"'; says "another GPU" "not the GB10" "" "$(ask)"
stub nvidia-smi 'echo "NVIDIA-SMI has failed"; exit 9'; says "driver does not answer" "does not answer" "" "$(ask)"
spark; stub docker 'exit 1'; says "Docker closed to the user" "usermod -aG docker" "" "$(ask)"
stub uname 'echo x86_64'; says "not a Spark" "it is x86_64, not a DGX Spark" "Docker" "$(ask)"
exit $failed
