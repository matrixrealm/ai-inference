#!/usr/bin/env bash
# Test 6: what does prefix caching save, and what breaks it?
# Run on the VM:  bash bench/prefix-test.sh
#
# Settings:  RATES="2 4" REQUESTS=100 bash bench/prefix-test.sh
set -euo pipefail
cd "$(dirname "$0")/.."
. bench/one-gpu.sh

RATES=${RATES:-"2 4 8"}            # requests sent per second
REQUESTS=${REQUESTS:-200}          # per run
SHARED=${SHARED:-2000}             # words in the shared start (about one token each)
OUT=bench/prefix-results/$(date +%Y%m%d-%H%M%S)

run() {  # cache prompts
  local rate
  for rate in $RATES; do
    echo "== cache $1, prompts '$2', $rate per second"
    python3 bench/stream-load.py --url "$(server_url)" --model "$MODEL" --workload "$2" \
      --shared-words "$SHARED" --rate "$rate" --requests "$REQUESTS" --max-tokens 128 \
      --label "cache-$1" --out "$OUT/cache-$1-$2-rate-$rate.json"
    sleep 5
  done
}

prepare
mkdir -p "$OUT"

echo "== Starting with prefix caching OFF"
start_server off ""
run off shared

echo "== Starting with prefix caching ON"
start_server on ""
for prompts in unique shared date-first date-last; do run on "$prompts"; done

echo
python3 bench/stream-summary.py prefix "$OUT" | tee "$OUT/summary.md"
echo "Saved in $OUT"
