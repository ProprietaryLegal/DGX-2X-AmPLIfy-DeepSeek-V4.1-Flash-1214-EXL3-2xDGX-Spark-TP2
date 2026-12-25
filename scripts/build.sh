#!/usr/bin/env bash
# Builds everything on the first Spark and gives the second its share, by the recipe's own scripts/prepare.sh: the engine image from
# source with every patch, the weights copied over the cable, the Engram tables packed for each Spark, the kernels compiled.
# The second Spark's weights folder becomes an exact copy; it stops first if that folder is shared or holds other files.
# Can be run again: what is done is skipped.
# Usage: scripts/build.sh [--dry-run]
set -euo pipefail
# shellcheck source=scripts/lib.sh
source "$(dirname "$(readlink -f "$0")")/lib.sh"
only_dry_run "$@"
load_settings
export PATH=$ROOT/.venv/bin:$PATH # the recipe calls hf
(( DRY )) || [[ -f $MODEL_DIR/.checked ]] || die "the weights are not in $MODEL_DIR yet: run scripts/download.sh first."
(( DRY )) || safe_copy_target
log "Image $IMAGE from $BASE_IMAGE and TensorFold ${TF_REF:0:8}; weights to $WORKER:$WORKER_MODEL_DIR"
in_recipe ./scripts/prepare.sh
