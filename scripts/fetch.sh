#!/usr/bin/env bash
# Fetches MiaAI-Lab's recipe at its pinned commit into recipe/ and puts both patch sets of this repository in.
# Can be run again: a recipe that is already right is left alone, with its settings.
# Usage: scripts/fetch.sh [--dry-run]
set -euo pipefail
# shellcheck source=scripts/lib.sh
source "$(dirname "$(readlink -f "$0")")/lib.sh"
only_dry_run "$@"
command -v git >/dev/null || die "git is missing: sudo apt install git"

# shellcheck disable=SC2153
if [[ -d $RECIPE ]]; then
  need_recipe
  log "The recipe is already here with every patch: $RECIPE"
  exit 0
fi

engine=("$ROOT"/patches/engine/*.patch)
recipe=("$ROOT"/patches/recipe/*.patch)
if (( DRY )); then
  log "would fetch $RECIPE_REPO at $RECIPE_COMMIT into $RECIPE"
  log "would put in ${#recipe[@]} recipe patches and ${#engine[@]} engine patches, and compare the result with tree $RECIPE_TREE"
  exit 0
fi

# built beside its place and moved there only when it is right
new=$RECIPE.new
rm -rf "$new"
git init -q "$new"
log "Fetching the recipe v1.6.1 (${RECIPE_COMMIT:0:8})"
git -C "$new" fetch -q --depth 1 "$RECIPE_REPO" "$RECIPE_COMMIT"
git -C "$new" checkout -q --detach "$RECIPE_COMMIT"
as=(-c user.name=local -c user.email=local@localhost -c commit.gpgsign=false -c core.autocrlf=false)
log "Putting in ${#recipe[@]} recipe patches"
git -C "$new" "${as[@]}" am -q --whitespace=nowarn "${recipe[@]}"
log "Putting in ${#engine[@]} engine patches (the image build applies them after the recipe's own)"
cp "${engine[@]}" "$new/zig/patches-upstream/"
git -C "$new" add zig/patches-upstream
git -C "$new" "${as[@]}" commit -q -m "engine patches 0201 to 0263"
got=$(git -C "$new" rev-parse 'HEAD^{tree}')
[[ $got == "$RECIPE_TREE" ]] || die "the patched recipe is tree $got, not $RECIPE_TREE: this clone's patch files were changed; clone the repository again."
mv "$new" "$RECIPE"
log "Ready: $RECIPE"
