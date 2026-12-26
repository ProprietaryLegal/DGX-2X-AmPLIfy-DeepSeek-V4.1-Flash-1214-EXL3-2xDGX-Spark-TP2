# Shared by the scripts here: the pins, the messages and how the recipe's settings are read. Sourced, not run.
# shellcheck shell=bash disable=SC2034,SC2153
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
RECIPE=$ROOT/recipe
SETTINGS=$RECIPE/scripts/local.sh

RECIPE_REPO=https://github.com/MiaAI-Lab/DeepSeek-V4.1-Flash-1214-2x-DGX-Sparks
RECIPE_COMMIT=1035d447827b390a0c5e188dbb744d1b74265940 # v1.6.1
# the recipe with the 8 patches of patches/recipe and the 63 of patches/engine: one git tree, so one name proves every file
RECIPE_TREE=41d8da57db02197cb63e50ad07652395223b66c6
# NVIDIA's pytorch:26.07-py3, by content
BASE_IMAGE_PINNED=nvcr.io/nvidia/pytorch@sha256:2140e699b3beaf7f96a0081fd9c9406bc3832b435cdb60dfa2d261f7d2f34a1c

log() { printf '[%s] %s\n' "$(basename "$0")" "$*"; }
die() { printf '[%s] ERROR: %s\n' "$(basename "$0")" "$*" >&2; exit 1; }
[[ $ROOT != *[[:space:]]* ]] || die "the recipe's Docker commands need a path without spaces: move this folder ($ROOT) and start again."
usage() { awk 'NR > 1 && /^#/ { sub(/^# ?/, ""); print; next } NR > 1 { exit }' "$0"; }

DRY=0
# run <command...>: runs it, or with --dry-run says what it would run
run() {
  if (( DRY )); then printf 'would run:'; printf ' %q' "$@"; echo; else "$@"; fi
}
# in_recipe <command...>: the same inside recipe/
in_recipe() {
  if (( DRY )); then printf 'would run in %q:' "$RECIPE"; printf ' %q' "$@"; echo; else (cd "$RECIPE" && "$@"); fi
}

# only_dry_run "$@": for the scripts that take no other argument
only_dry_run() {
  local a
  for a in "$@"; do
    case $a in
      --dry-run) DRY=1 ;;
      -h | --help) usage; exit 0 ;;
      *) die "unknown argument: $a (--dry-run and --help are the only ones)" ;;
    esac
  done
}

need_recipe() {
  [[ -d $RECIPE ]] || die "the recipe is not here yet: run scripts/fetch.sh first."
  [[ $(git -C "$RECIPE" rev-parse 'HEAD^{tree}') == "$RECIPE_TREE" ]] ||
    die "$RECIPE is not the recipe with this version's patches: move it away (keep its scripts/local.sh) and run scripts/fetch.sh."
}

# load_settings: the recipe's own settings (scripts/local.sh over its defaults) and its helpers, as start.sh reads them
load_settings() {
  need_recipe
  [[ -f $SETTINGS ]] || die "there are no settings yet: run scripts/configure.sh user@<second Spark> first."
  # shellcheck source=/dev/null
  source "$RECIPE/scripts/config.sh"
  # shellcheck source=/dev/null
  source "$RECIPE/scripts/nodes.sh"
}

# safe_copy_target: the recipe copies the weights with "rsync --delete", which makes the second Spark's folder an exact copy of the first's
# and deletes anything else in it. build.sh, and start.sh after a changed setting, ask this first: it stops if that folder is the first
# Spark's own (a shared drive) or holds other files.
safe_copy_target() {
  local mark seen extra
  seen=$(worker 1 "if test -d '$WORKER_MODEL_DIR'; then echo there; else echo none; fi") || die "cannot log in to $WORKER without a password: run ssh-copy-id $WORKER, then this again."
  [[ $seen == there ]] || return 0
  mark=$(mktemp "$MODEL_DIR/.same-folder-XXXXXX") || die "cannot write in $MODEL_DIR."
  seen=$(worker 1 "if test -e '$WORKER_MODEL_DIR/${mark##*/}'; then echo same; else echo other; fi") || { rm -f "$mark"; die "$WORKER stopped answering."; }
  rm -f "$mark"
  [[ $seen == other ]] || die "$WORKER_MODEL_DIR on $WORKER is the first Spark's own $MODEL_DIR (a shared drive). The build copies the weights: name a folder on the second Spark's own drive as WORKER_MODEL_DIR in $SETTINGS."
  extra=$(rsync -an --delete --itemize-changes "$MODEL_DIR/" "$(worker_host 1):$WORKER_MODEL_DIR/") || die "rsync cannot compare $MODEL_DIR with $WORKER_MODEL_DIR on $WORKER (above)."
  extra=$(sed -n 's/^\*deleting  *//p' <<<"$extra")
  [[ -z $extra ]] || die "$WORKER_MODEL_DIR on $WORKER holds files that are not part of the weights, and the copy would delete them: $(head -n 5 <<<"$extra" | paste -sd' '). Move them away, or name another folder as WORKER_MODEL_DIR in $SETTINGS."
}
