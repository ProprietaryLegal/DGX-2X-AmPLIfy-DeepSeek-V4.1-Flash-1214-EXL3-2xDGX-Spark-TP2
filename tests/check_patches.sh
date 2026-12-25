#!/usr/bin/env bash
# Applies the recipe's and this repository's engine patches to TensorFold the way the recipe's Dockerfile does, and compares the
# result with the source tree this build stands for. Needs git, the network and scripts/fetch.sh first; no Spark.
set -euo pipefail
# shellcheck source=scripts/lib.sh
source "$(dirname "$(readlink -f "$0")")/../scripts/lib.sh"
need_recipe
TF=83b5b7f186570f74066f31454b43f499d54a8628 WANT=bb21e5a3fd49e1353e190864cd51dc0f329865ad
t=$(mktemp -d)
trap 'rm -rf "$t"' EXIT
git init -q "$t"
git -C "$t" fetch -q --depth 1 https://github.com/ashhart/TensorFold.git "$TF"
git -C "$t" checkout -q --detach "$TF"
n=0
for p in "$RECIPE"/zig/patches-upstream/*.patch; do
  git -C "$t" apply --check "$p"
  git -C "$t" apply "$p"
  n=$((n + 1))
done
git -C "$t" add -A
got=$(git -C "$t" write-tree)
[[ $got == "$WANT" ]] || die "$n patches give tree $got, not $WANT"
echo "OK: $n patches apply, tree $got"
