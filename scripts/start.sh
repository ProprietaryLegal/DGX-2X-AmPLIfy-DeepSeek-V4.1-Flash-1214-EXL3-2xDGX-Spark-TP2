#!/usr/bin/env bash
# Starts the server on both Sparks by the recipe's own start.sh, waits until it answers and asks it one question.
# Usage: scripts/start.sh [restart] [--dry-run]
set -euo pipefail
# shellcheck source=scripts/lib.sh
source "$(dirname "$(readlink -f "$0")")/lib.sh"
words=()
if [[ ${1:-} == restart ]]; then words=(restart); shift; fi
only_dry_run "$@"
load_settings
export PATH=$ROOT/.venv/bin:$PATH # the recipe calls hf
if (( ! DRY )); then
  [[ -f $PREPARED_MARKER ]] || die "nothing is built yet: run scripts/build.sh first."
  # after a changed setting the recipe prepares again, and that copies the weights with --delete
  [[ ${PREPARE:-auto} != 1 && $(prepared_state) == "$(< "$PREPARED_MARKER")" ]] || safe_copy_target
fi
log "$SERVED_NAME from $MODEL_DIR, $PARALLEL at once, port $PORT, with $WORKER"
[[ ${GRAPH_FLOOR_GIB:-} != 3.0 ]] || log "the warning that GRAPH_FLOOR_GIB=3.0 is below the derived floor is expected: this build sets it so (scripts/local.sh of the recipe)."
in_recipe ./start.sh "${words[@]}"
log "the recipe's ./start.sh and ./stop.sh are scripts/start.sh and scripts/stop.sh here."
