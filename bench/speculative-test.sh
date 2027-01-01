#!/usr/bin/env bash
# Test 8: at how many users does speculative decoding stop helping?
# Run on the VM:  bash bench/speculative-test.sh
#
#   none     no guessing
#   ngram    copies from the prompt and the answer so far
#   suffix   the same, and from earlier answers too
#   eagle3   a small extra model guesses (not in the default list)
#
# Settings:          USERS="1 8" bash bench/speculative-test.sh
# Add to a past run: OUT=bench/speculative-results/<run> MODES=eagle3 bash bench/speculative-test.sh
set -euo pipefail
cd "$(dirname "$0")/.."
. bench/one-gpu.sh

MODES=${MODES:-"none ngram suffix"}
USERS=${USERS:-"1 8 32 64"}        # people using the server at once
WORKLOADS=${WORKLOADS:-"chat edit"}
OUT=${OUT:-bench/speculative-results/$(date +%Y%m%d-%H%M%S)}

spec_config() {  # mode
  case $1 in
    none)   ;;
    ngram)  echo '{"method":"ngram","num_speculative_tokens":5,"prompt_lookup_max":4}' ;;
    suffix) echo '{"method":"suffix","num_speculative_tokens":8}' ;;
    eagle3) echo '{"method":"eagle3","model":"thoughtworks/Qwen2.5-7B-Instruct-Eagle3","revision":"ff17dda64a036cf5bd7bc56c0ab728325f1c0d0b","num_speculative_tokens":3}' ;;
    *)      echo "Unknown mode: $1 (use none, ngram, suffix or eagle3)" >&2; return 1 ;;
  esac
}

for mode in $MODES; do spec_config "$mode" >/dev/null; done   # stop early on a typing mistake
prepare
mkdir -p "$OUT"

for mode in $MODES; do
  echo "== Starting with guessing: $mode"
  if ! start_server on "$(spec_config "$mode")"; then
    echo "== '$mode' did not start: skipped"
    continue
  fi
  for workload in $WORKLOADS; do
    skip=0                                     # each level gets prompts not used before
    for users in $USERS; do
      requests=$((users * 4 > 16 ? users * 4 : 16))
      echo "== $mode, $workload, $users at once, $requests requests"
      python3 bench/stream-load.py --url "$(server_url)" --model "$MODEL" --workload "$workload" \
        --users "$users" --requests "$requests" --skip "$skip" --max-tokens 512 \
        --label "$mode" --out "$OUT/$mode-$workload-users-$users.json"
      skip=$((skip + requests))
      sleep 3
    done
  done
done

echo
python3 bench/stream-summary.py speculative "$OUT" | tee "$OUT/summary.md"
echo "Saved in $OUT"
