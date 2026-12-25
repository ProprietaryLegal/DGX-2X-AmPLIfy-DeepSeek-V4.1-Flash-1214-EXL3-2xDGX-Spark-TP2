#!/usr/bin/env bash
# Stops the server on both Sparks by the recipe's own stop.sh; the logs are kept.
# Usage: scripts/stop.sh [--dry-run]
set -euo pipefail
# shellcheck source=scripts/lib.sh
source "$(dirname "$(readlink -f "$0")")/lib.sh"
only_dry_run "$@"
load_settings
log "$CONTAINER_NAME here and on $WORKER"
run in_recipe ./stop.sh
