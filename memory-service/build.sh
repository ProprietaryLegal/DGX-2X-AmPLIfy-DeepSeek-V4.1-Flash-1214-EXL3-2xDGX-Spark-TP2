#!/bin/bash
# build.sh: builds engram-memory (the service) and engram-probe (a client that checks and times it) into this folder.
# Needs g++ with C++20, libibverbs with its headers (rdma-core), libcrypto.so.3. SYSROOT=<dir> if the RDMA headers lie elsewhere. MARCH: default native.
set -euo pipefail
cd "$(dirname "$0")"; inc=${SYSROOT:-}/usr/include
[[ -e $inc/infiniband/verbs.h ]] || { echo "no RDMA headers in $inc (package libibverbs-dev, or SYSROOT=)"; exit 1; }
from=(); [[ -z ${SYSROOT:-} ]] || from=(-isystem "$inc") # never /usr/include itself: g++ then loses its own stdlib.h
for x in service:engram-memory probe:engram-probe; do
  g++ -std=c++20 -O2 -march="${MARCH:-native}" -Wall -Wextra -Werror "${from[@]}" -o "${x#*:}.new" "src/${x%:*}.cpp" -l:libibverbs.so.1 -l:libcrypto.so.3 -lpthread
  mv "${x#*:}.new" "${x#*:}"
done
sha256sum engram-memory engram-probe
