#!/usr/bin/env bash
# Downloads the weights and the Engram tables at their pinned revisions (407 GB) and compares every file with the checksums in
# weights/sums/. Stopped halfway, it goes on where it was, inside a file too.
# Usage: scripts/download.sh [--dry-run]
set -euo pipefail
# shellcheck source=scripts/lib.sh
source "$(dirname "$(readlink -f "$0")")/lib.sh"
only_dry_run "$@"
load_settings
export HF_HUB_DISABLE_TELEMETRY=1
unset HF_HUB_OFFLINE
SUMS=$ROOT/weights/sums VENV=$ROOT/.venv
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

# get <repository> <revision> <folder> <file...>: with curl, which goes on where a broken-off file stopped; hf would start it again
get() {
  local from="https://huggingface.co/$1/resolve/$2" to=$3 f
  shift 3
  mkdir -p "$to"
  for f in "$@"; do
    [[ ! -e $to/$f ]] || continue
    log "$f"
    curl -fL --connect-timeout 60 --speed-limit 1000 --speed-time 120 -C - -o "$to/$f.part" "$from/$f" ||
      die "$f did not come through (curl's reason is above): run this again, it goes on where it stopped."
    mv "$to/$f.part" "$to/$f"
  done
}

if [[ ! -x $HF ]]; then
  if (( ! DRY )); then
    python3 -c 'import ensurepip' 2>/dev/null || die "Python's venv is missing: sudo apt install python3-venv"
  fi
  run python3 -m venv "$VENV"
  run "$VENV/bin/pip" install -q --disable-pip-version-check --require-hashes --only-binary :all: -r "$ROOT/config/hf-requirements.txt"
fi

# ---------------------------------------------------------------- the weights
mine=$(sum_of "$SUMS/pack.sha256")
if [[ -f $MODEL_DIR/.checked && $(< "$MODEL_DIR/.checked") == "$mine" ]]; then
  log "The weights are here and compared: $MODEL_DIR"
else
  if [[ -f $MODEL_DIR/config.json && $(sum_of "$MODEL_DIR/config.json") != "$(want_of pack config.json)" ]]; then
    die "$MODEL_DIR holds other weights: name another folder for MODEL_DIR and WORKER_MODEL_DIR in $SETTINGS."
  fi
  mapfile -t files < <(names pack)
  log "The weights: ${#files[@]} files, 203.8 GB, from our Hugging Face repository to $MODEL_DIR"
  run get ProprietaryLegal/DGX-2X-AmPLIfy-DeepSeek-V4.1-Flash-1214-EXL3-2xDGX-Spark-TP2 e751ff56179ad611d26e9e248b50361c697474ca "$MODEL_DIR" "${files[@]}"
  run compare pack "$MODEL_DIR"
  if (( DRY )); then echo "would write $MODEL_DIR/.checked"; else echo "$mine" > "$MODEL_DIR/.checked"; fi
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
  log "The Engram tables: ${#files[@]} files, 203.1 GB, from $ENGRAM_ID to $HF_CACHE/hub"
  tables=$(engram_cache_dir)/snapshots/$ENGRAM_REVISION
  run get "$ENGRAM_ID" "$ENGRAM_REVISION" "$tables" "${files[@]}"
  run compare engram "$tables"
fi
(( DRY )) || log "Everything is downloaded and compared"
