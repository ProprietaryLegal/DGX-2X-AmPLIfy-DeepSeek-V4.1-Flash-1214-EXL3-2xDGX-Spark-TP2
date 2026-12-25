#!/usr/bin/env bash
# Downloads the weights and the Engram tables at their pinned revisions (419 GB), compares every file with the checksums in
# weights/sums/, and puts the pack together as weights/README.md says. Stopped halfway, it goes on where it was.
# Usage: scripts/download.sh [--dry-run]
set -euo pipefail
# shellcheck source=scripts/lib.sh
source "$(dirname "$(readlink -f "$0")")/lib.sh"
only_dry_run "$@"
load_settings
export HF_HUB_DISABLE_TELEMETRY=1
unset HF_HUB_OFFLINE
SUMS=$ROOT/weights/sums PARTS=$MODEL_DIR.parts VENV=$ROOT/.venv
HF=$VENV/bin/hf

sum_of() { sha256sum -- "$1" | cut -d' ' -f1; }
want_of() { awk -v f="$2" '$2 == f { print $1 }' "$SUMS/$1.sha256"; } # <list> <file>
names() { awk '{ print $2 }' "$SUMS/$1.sha256"; }
# compare <list> <folder>: every file of the list, eight at a time
compare() {
  log "Comparing the checksums of $(wc -l < "$SUMS/$1.sha256") files in $2"
  # shellcheck disable=SC2016  # $1 is the inner shell's
  (cd "$2" && xargs -d '\n' -P 8 -n 1 sh -c 'printf "%s\n" "$1" | sha256sum -c --quiet -' _ < "$SUMS/$1.sha256") ||
    die "a file in $2 is not the published one (named above): delete that file and run this again."
}

if [[ ! -x $HF ]]; then
  if (( ! DRY )); then
    python3 -c 'import ensurepip' 2>/dev/null || die "Python's venv is missing: sudo apt install python3-venv"
  fi
  run python3 -m venv "$VENV"
  run "$VENV/bin/pip" install -q --disable-pip-version-check --require-hashes --only-binary :all: -r "$ROOT/config/hf-requirements.txt"
fi

# ---------------------------------------------------------------- the weights
mine=$(cat "$SUMS/plus-ten.sha256" "$SUMS/mia-ailab.sha256" "$SUMS/put-together.sha256" | sha256sum | cut -d' ' -f1)
if [[ -f $MODEL_DIR/.checked && $(< "$MODEL_DIR/.checked") == "$mine" ]]; then
  log "The weights are here, compared and put together: $MODEL_DIR"
else
  if [[ -f $MODEL_DIR/config.json && $(sum_of "$MODEL_DIR/config.json") != "$(want_of plus-ten config.json)" ]]; then
    die "$MODEL_DIR holds other weights: name another folder for MODEL_DIR and WORKER_MODEL_DIR in $SETTINGS."
  fi
  # an index that names our extra file is from a run that was stopped at its very end: the publisher's is needed again
  index=$MODEL_DIR/model.safetensors.index.json
  if [[ -f $index && $(sum_of "$index") == "$(want_of put-together model.safetensors.index.json)" ]]; then run rm "$index"; fi
  mapfile -t files < <(names plus-ten)
  run "$HF" download Plus-Ten/DeepSeek-V4.1-Flash-1214-EXL3-2.8bpw "${files[@]}" --revision 3953ff76ef9b44de9ec3006c05ede2810848dfc4 --local-dir "$MODEL_DIR"
  mapfile -t files < <(names mia-ailab)
  run "$HF" download Mia-AiLab/DeepSeek-V4.1-Flash-1214-EXL3-v3-2.9bpw "${files[@]}" --revision d6b31baf100cc5952ca854a1111f7bbf0bf7545f --local-dir "$PARTS/mia"
  run compare plus-ten "$MODEL_DIR"
  run compare mia-ailab "$PARTS/mia"
  run rm -rf "$PARTS/out"
  run mkdir -p "$PARTS/out"
  run python3 -I "$ROOT/weights/engram_from_mia.py" "$PARTS/mia" "$index" "$PARTS/out"
  run compare put-together "$PARTS/out"
  run mv "$PARTS/out/model-engram-from-mia.safetensors" "$PARTS/out/model.safetensors.index.json" "$MODEL_DIR/"
  if (( DRY )); then echo "would write $MODEL_DIR/.checked"; else echo "$mine" > "$MODEL_DIR/.checked"; fi
  run rm -rf "$PARTS"
fi

# ---------------------------------------------------------------- DeepSeek's Engram tables, into the cache where the recipe looks for them
packed=0
if (( ! DRY )) && [[ -s $HEAD_ENGRAM_DIR/engram-l1-r0of2.bin && -s $HEAD_ENGRAM_DIR/engram-l14-r0of2.bin ]]; then
  packed=$(worker 1 "if test -s $WORKER_ENGRAM_DIR/engram-l1-r1of2.bin && test -s $WORKER_ENGRAM_DIR/engram-l14-r1of2.bin; then echo 1; else echo 0; fi") ||
    die "cannot log in to $WORKER without a password: run ssh-copy-id $WORKER, then this again."
fi
if (( packed )); then
  log "The Engram tables are packed on both Sparks already"
else
  mapfile -t files < <(names engram)
  run "$HF" download "$ENGRAM_ID" "${files[@]}" --revision "$ENGRAM_REVISION" --cache-dir "$HF_CACHE/hub"
  run compare engram "$(engram_cache_dir)/snapshots/$ENGRAM_REVISION"
fi
(( DRY )) || log "Everything is downloaded and compared"
