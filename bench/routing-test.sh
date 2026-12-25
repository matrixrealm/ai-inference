#!/usr/bin/env bash
# Routing test. Run on the VM:  bash bench/routing-test.sh <setup>
#
#   original      one GPU:  original model
#   routing       two GPUs: original, with AWQ overflow through LiteLLM
#   two-original  two GPUs: two copies of the original
#   two-awq       two GPUs: two copies of AWQ
#
# Sends a burst at each rate in RATES and notes what was answered in time.
# Settings:  LIMIT=150 RATES="8 16" bash bench/routing-test.sh routing
set -euo pipefail
cd "$(dirname "$0")/.."

SETUP=${1:-}
IMAGE=vllm/vllm-openai:v0.35.0
LIMIT=${LIMIT:-100}                 # queue limit per vLLM pod (take it from the burst test)
RATES=${RATES:-"8 16 32 64"}        # requests sent per second
REQUESTS=${REQUESTS:-600}
DEADLINE=${DEADLINE:-30}
ORIGINAL=Qwen/Qwen2.5-7B-Instruct
AWQ=Qwen/Qwen2.5-7B-Instruct-AWQ
HAD_KEDA=0

case $SETUP in
  original)     GPUS=1; N_ORIGINAL=1; N_AWQ=0; SERVICE=vllm;     PORT=8000; MODEL=$ORIGINAL ;;
  routing)      GPUS=2; N_ORIGINAL=1; N_AWQ=1; SERVICE=litellm;  PORT=4000; MODEL=qwen ;;
  two-original) GPUS=2; N_ORIGINAL=2; N_AWQ=0; SERVICE=vllm;     PORT=8000; MODEL=$ORIGINAL ;;
  two-awq)      GPUS=2; N_ORIGINAL=0; N_AWQ=2; SERVICE=vllm-awq; PORT=8000; MODEL=$AWQ ;;
  *) echo "Usage: bash bench/routing-test.sh original|routing|two-original|two-awq" >&2; exit 1 ;;
esac

have=$(kubectl get nodes -o jsonpath='{.items[0].status.allocatable.nvidia\.com/gpu}')
if [ "${have:-0}" -lt "$GPUS" ]; then
  echo "'$SETUP' needs $GPUS GPUs; this machine offers ${have:-0}." >&2
  exit 1
fi

# Print a manifest with the pinned image and the queue limit added.
manifest() {  # file
  sed -e "s|image: vllm/vllm-openai:[^ ]*|image: $IMAGE|" "$1" |
    awk -v limit="$LIMIT" '
      { print }
      /- --enable-prefix-caching/ {
        match($0, /^ */)
        print substr($0, 1, RLENGTH) "- --max-num-queued-reqs=" limit
        added = 1
      }
      END { if (!added) { print "No --enable-prefix-caching line: queue limit not set" > "/dev/stderr"; exit 1 } }'
}

cleanup() {
  echo
  echo "== Putting the normal setup back"
  kubectl delete -f k8s/litellm.yaml -f k8s/vllm-awq.yaml --ignore-not-found >/dev/null || true
  sed "s|image: vllm/vllm-openai:[^ ]*|image: $IMAGE|" k8s/vllm.yaml | kubectl apply -f - >/dev/null || true
  if [ "$HAD_KEDA" = 1 ]; then
    kubectl apply -f k8s/vllm-scaledobject.yaml >/dev/null || true
  fi
}

# Autoscaling off, so extra pods cannot change the result.
if kubectl get scaledobject vllm >/dev/null 2>&1; then
  HAD_KEDA=1
  kubectl delete scaledobject vllm >/dev/null
fi
trap cleanup EXIT

echo "== Starting setup '$SETUP', queue limit $LIMIT per pod"
kubectl scale deploy/vllm --replicas=0 >/dev/null 2>&1 || true
kubectl delete -f k8s/litellm.yaml -f k8s/vllm-awq.yaml --ignore-not-found >/dev/null
kubectl wait --for=delete pod -l 'app in (vllm,vllm-awq,litellm)' --timeout=5m >/dev/null 2>&1 || true

# vllm.yaml also creates the model disk, so it is applied in every setup.
manifest k8s/vllm.yaml | kubectl apply -f - >/dev/null
kubectl scale deploy/vllm --replicas=$N_ORIGINAL >/dev/null
if [ "$N_AWQ" -gt 0 ]; then
  manifest k8s/vllm-awq.yaml | kubectl apply -f - >/dev/null
  kubectl scale deploy/vllm-awq --replicas=$N_AWQ >/dev/null
fi

echo "Waiting for the model servers (a first start also downloads the model)..."
[ "$N_ORIGINAL" -gt 0 ] && kubectl rollout status deploy/vllm --timeout=30m >/dev/null
[ "$N_AWQ" -gt 0 ] && kubectl rollout status deploy/vllm-awq --timeout=30m >/dev/null
if [ "$SETUP" = routing ]; then
  kubectl apply -f k8s/litellm.yaml >/dev/null
  kubectl rollout status deploy/litellm --timeout=10m >/dev/null
fi

URL=http://$(kubectl get svc "$SERVICE" -o jsonpath='{.spec.clusterIP}'):$PORT
OUT=bench/routing-results/$(date +%Y%m%d-%H%M%S)-$SETUP
mkdir -p "$OUT"

for rate in $RATES; do
  echo "== $REQUESTS requests at $rate per second"
  python3 bench/routing-load.py --url "$URL" --model "$MODEL" --requests "$REQUESTS" \
    --rate "$rate" --deadline "$DEADLINE" --seed "${rate%.*}" --out "$OUT/rate-$rate.json"
  sleep 10
done

python3 - "$OUT" "$SETUP" "$LIMIT" "$DEADLINE" <<'EOF' | tee "$OUT/summary.md"
import json, pathlib, sys
out, setup, limit, deadline = sys.argv[1:]
print(f"Setup: {setup}, queue limit {limit}, deadline {deadline} s\n")
print("| Rate/s | In time | Late | Rejected | Failed | Answered by AWQ | Last answer (s) | Short answers |")
print("| --- | --- | --- | --- | --- | --- | --- | --- |")
for f in sorted(pathlib.Path(out).glob("rate-*.json"), key=lambda p: float(p.stem[5:])):
    s = json.loads(f.read_text())["summary"]
    print(f"| {f.stem[5:]} | {s['in_time_percent']}% | {s['late']} | {s['rejected']} | {s['failed']} "
          f"| {s['awq_percent']}% | {s['last_answer_seconds']} | {s['short_answers']} |")
EOF
echo "Saved in $OUT"
