# Shared by prefix-test.sh and speculative-test.sh. Not run on its own.
# Starts the normal model with one setting changed, and puts it back at the end.

IMAGE=vllm/vllm-openai:v0.35.0          # pinned, the same as in the earlier tests
MODEL=Qwen/Qwen2.5-7B-Instruct
HAD_KEDA=0

# Print k8s/vllm.yaml with the pinned image and the chosen settings.
manifest() {  # cache(on|off) speculative-config
  local cache=--enable-prefix-caching
  [ "$1" = off ] && cache=--disable-prefix-caching
  sed -e "s|image: vllm/vllm-openai:[^ ]*|image: $IMAGE|" \
      -e "s|--enable-prefix-caching|$cache|" k8s/vllm.yaml |
    SPEC="$2" awk '
      { print }
      /able-prefix-caching/ {
        found = 1
        if (ENVIRON["SPEC"] != "") {
          match($0, /^ */)
          printf "%s- '\''--speculative-config=%s'\''\n", substr($0, 1, RLENGTH), ENVIRON["SPEC"]
        }
      }
      END { if (!found) { print "No prefix caching line in k8s/vllm.yaml" > "/dev/stderr"; exit 1 } }'
}

# Start a fresh server and wait for it. Returns 1 at once if vLLM crashes.
start_server() {  # cache(on|off) speculative-config
  local pod ready restarts
  kubectl scale deploy/vllm --replicas=0 >/dev/null 2>&1 || true
  kubectl wait --for=delete pod -l app=vllm --timeout=5m >/dev/null 2>&1 || true
  manifest "$1" "$2" | kubectl apply -f - >/dev/null || return 1
  echo "Waiting for the server (a first start also downloads the model)..."
  for _ in $(seq 360); do               # up to 30 minutes
    pod=$(kubectl get pod -l app=vllm -o name | head -1)
    if [ -n "$pod" ]; then
      ready=$(kubectl get "$pod" -o jsonpath='{.status.containerStatuses[0].ready}' 2>/dev/null || true)
      restarts=$(kubectl get "$pod" -o jsonpath='{.status.containerStatuses[0].restartCount}' 2>/dev/null || true)
      [ "$ready" = true ] && return 0
      if [ "${restarts:-0}" -gt 0 ]; then
        echo "The server crashed while starting. Its last lines:"
        kubectl logs "$pod" --previous --tail=25 || true
        return 1
      fi
    fi
    sleep 5
  done
  echo "The server was not ready after 30 minutes. Look at: kubectl describe pod -l app=vllm"
  return 1
}

restore() {
  echo
  echo "== Putting the normal model back"
  manifest on "" | kubectl apply -f - >/dev/null || true
  if [ "$HAD_KEDA" = 1 ]; then
    kubectl apply -f k8s/vllm-scaledobject.yaml >/dev/null || true
    echo "Autoscaling (KEDA) is back on."
  fi
}

prepare() {
  local other
  other=$(kubectl get deploy vllm-awq vllm-qwen4 --ignore-not-found -o name)
  if [ -n "$other" ]; then
    echo "Another model may be using the GPU. Remove it first: kubectl delete $other" >&2
    exit 1
  fi
  # Autoscaling off, so a second pod cannot change the result.
  if kubectl get scaledobject vllm >/dev/null 2>&1; then
    HAD_KEDA=1
    kubectl delete scaledobject vllm >/dev/null
  fi
  trap restore EXIT
}

server_url() { echo "http://$(kubectl get svc vllm -o jsonpath='{.spec.clusterIP}'):8000"; }
