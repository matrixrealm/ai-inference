#!/usr/bin/env bash
# Burst-and-recovery test. Run on the VM:  bash bench/burst-test.sh
#
# Sends a sudden rush of requests four times:
#   normal model, no queue limit      compressed (AWQ) model, no queue limit
#   normal model, with a queue limit  compressed (AWQ) model, with a queue limit
# and counts how many were answered within a deadline.
#
# Change a setting like this:  DEADLINE=60 LIMIT=120 bash bench/burst-test.sh
set -euo pipefail
cd "$(dirname "$0")/.."

IMAGE=vllm/vllm-openai:v0.35.0          # pinned, so runs stay comparable
REQUESTS=${REQUESTS:-600}               # size of the burst
RATE=${RATE:-20}                        # requests sent per second
DEADLINE=${DEADLINE:-30}                # seconds; a later answer counts as too late
LIMIT=${LIMIT:-}                        # empty: worked out from the run without a limit
MODELS=${MODELS:-"normal awq"}
OUT=bench/burst-results/$(date +%Y%m%d-%H%M%S)
WATCHER=""
HAD_KEDA=0

model_id() {
  case $1 in
    normal) echo "Qwen/Qwen2.5-7B-Instruct" ;;
    awq)    echo "Qwen/Qwen2.5-7B-Instruct-AWQ" ;;
    *)      echo "Unknown model name: $1 (use normal or awq)" >&2; return 1 ;;
  esac
}

# Print k8s/vllm.yaml with the pinned image, the chosen model and, if given, a queue limit.
manifest() {  # model-id limit
  sed -e "s|image: vllm/vllm-openai:[^ ]*|image: $IMAGE|" \
      -e "s|--model=Qwen/Qwen2.5-7B-Instruct|--model=$1|" k8s/vllm.yaml |
    awk -v limit="$2" '
      { print }
      /- --enable-prefix-caching/ && limit != "" {
        match($0, /^ */)
        print substr($0, 1, RLENGTH) "- --max-num-queued-reqs=" limit
      }'
}

# Start a fresh vLLM pod with these settings and wait until it can take requests.
start_server() {  # model-id limit
  echo
  echo "== Starting $1, queue limit: ${2:-none}"
  kubectl scale deploy/vllm --replicas=0 >/dev/null 2>&1 || true
  kubectl wait --for=delete pod -l app=vllm --timeout=5m >/dev/null 2>&1 || true
  manifest "$1" "$2" | kubectl apply -f - >/dev/null
  echo "Waiting for the server (the first start of a model also downloads it)..."
  for _ in $(seq 60); do
    [ -n "$(kubectl get pod -l app=vllm -o name)" ] && break
    sleep 2
  done
  kubectl wait --for=condition=Ready pod -l app=vllm --timeout=30m >/dev/null
}

# Every 2 seconds, note how many requests are waiting and running.
watch_queue() {  # output-file
  while true; do
    kubectl get --raw /api/v1/namespaces/default/services/vllm:8000/proxy/metrics 2>/dev/null |
      awk '/^vllm:num_requests_waiting[{ ]/ { w += $NF }
           /^vllm:num_requests_running[{ ]/ { r += $NF }
           END { if (NR) print w + 0, r + 0 }' >> "$1" || true
    sleep 2
  done
}

run_burst() {  # run-name model-id
  echo "Sending $REQUESTS requests at $RATE per second..."
  : > "$OUT/$1.queue"
  watch_queue "$OUT/$1.queue" &
  WATCHER=$!
  kubectl exec deploy/vllm -- vllm bench serve --model "$2" \
    --dataset-name random --random-input-len 1024 --random-output-len 256 --ignore-eos \
    --num-prompts "$REQUESTS" --request-rate "$RATE" \
    --save-result --save-detailed --result-dir /tmp --result-filename burst.json \
    > "$OUT/$1.txt" 2>&1
  kill "$WATCHER" 2>/dev/null || true
  wait "$WATCHER" 2>/dev/null || true
  WATCHER=""
  kubectl exec deploy/vllm -- cat /tmp/burst.json > "$OUT/$1.json"
}

# Put the normal model and the autoscaler back, even if a run fails.
cleanup() {
  [ -n "$WATCHER" ] && kill "$WATCHER" 2>/dev/null
  echo
  echo "== Putting the normal model back"
  manifest "$(model_id normal)" "" | kubectl apply -f - >/dev/null || true
  if [ "$HAD_KEDA" = 1 ]; then
    kubectl apply -f k8s/vllm-scaledobject.yaml >/dev/null || true
    echo "Autoscaling (KEDA) is back on."
  fi
}

for m in $MODELS; do model_id "$m" >/dev/null; done   # stop early on a typing mistake
mkdir -p "$OUT"

# Autoscaling off during the test, so a second pod cannot change the result.
if kubectl get scaledobject vllm >/dev/null 2>&1; then
  HAD_KEDA=1
  kubectl delete scaledobject vllm >/dev/null
fi
trap cleanup EXIT

for m in $MODELS; do
  id=$(model_id "$m")

  start_server "$id" ""
  run_burst "$m-no-limit" "$id"

  limit=$LIMIT
  if [ -z "$limit" ]; then
    limit=$(python3 bench/burst-summary.py limit "$OUT/$m-no-limit.json" "$DEADLINE")
  fi

  start_server "$id" "$limit"
  run_burst "$m-limit-$limit" "$id"
done

echo
python3 bench/burst-summary.py table "$OUT" "$DEADLINE" | tee "$OUT/summary.md"
echo
echo "Saved in $OUT"
