#!/usr/bin/env bash
# Asks the running server for its model and for one sum, and compares the answer.
# Usage: scripts/smoke.sh [--dry-run]
set -euo pipefail
# shellcheck source=scripts/lib.sh
source "$(dirname "$(readlink -f "$0")")/lib.sh"
only_dry_run "$@"
load_settings
# shellcheck disable=SC2153  # from the recipe's settings
host=$HOST
[[ $host != 0.0.0.0 ]] || host=127.0.0.1
url=http://$host:$PORT
body='{"model": "'$SERVED_NAME'", "max_tokens": 400, "messages": [{"role": "user", "content": "What is 17 times 23? Answer with the number only."}]}'
if (( DRY )); then
  run curl -sS -m 120 "$url/v1/chat/completions" -H 'Content-Type: application/json' -d "$body"
  echo "would look for 391 in the answer"
  exit 0
fi
auth=()
[[ $API_KEY != 1 ]] || auth=(-H "@$(api_header_file)")
models=$(curl -sS -f -m 10 "${auth[@]}" "$url/v1/models") || die "no server answers at $url: run scripts/start.sh (its log: docker logs $CONTAINER_NAME)."
[[ $models == *"\"$SERVED_NAME\""* ]] || die "the server at $url serves another model than $SERVED_NAME: $models"
reply=$(curl -sS -f -m 120 "${auth[@]}" "$url/v1/chat/completions" -H 'Content-Type: application/json' -d "$body") || die "the server at $url did not answer a question: docker logs $CONTAINER_NAME"
text=$(python3 -c 'import json, sys; print(json.load(sys.stdin)["choices"][0]["message"].get("content") or "")' <<<"$reply")
[[ $text == *391* ]] || die "17 times 23 is 391, and the server said '$text': do not use it (docker logs $CONTAINER_NAME)."
log "OK: $SERVED_NAME answers at $url/v1, and 17 times 23 is 391"
