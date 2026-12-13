# ai-inference

GPU inference on Kubernetes: one GPU node running k3s, the NVIDIA GPU Operator, vLLM serving Qwen/Qwen2.5-7B-Instruct, Prometheus and Grafana monitoring, and KEDA autoscaling.

The step-by-step guide this repo follows is in [docs/gpu-inference-on-kubernetes-guide.md](docs/gpu-inference-on-kubernetes-guide.md). A running log of the commands and fixes for a MacBook is in [docs/runbook-macos.md](docs/runbook-macos.md).

The guide was written from general knowledge of these tools and has since been run once, on a single RTX 3090. Expect flag or metric-name differences between versions; the runbook records the ones found.

## Requirements

- A GPU **VM** (not a container) with Ubuntu 22.04, 1 GPU with 24 GB VRAM or more, 100 GB disk and SSH access. Standard Vast.ai instances are containers and usually cannot run k3s and the GPU Operator.
- An SSH key pair on your laptop.
- Qwen2.5-7B-Instruct is open and needs no Hugging Face token. Gated models such as Llama need a token.

## Layout

```
setup.sh                          steps 2-4: driver check, k3s, Helm, GPU Operator
k8s/vllm.yaml                     PVC, Deployment and Service for vLLM
k8s/vllm-servicemonitor.yaml      Prometheus scrape config for vLLM
k8s/vllm-scaledobject.yaml        KEDA autoscaling on queue depth
observability/dashboards/         exported Grafana dashboard JSON
bench/results.md                  rate vs latency vs cost per 1M tokens
```

## How to run

1. Rent the VM and SSH in (guide Step 1), then copy this repo onto it.
2. Run `bash setup.sh`. If it installs a driver it reboots; reconnect and run it again.
3. Verify the GPU inside Kubernetes (Step 5) before going on.
4. Deploy vLLM and test it:

   ```bash
   kubectl apply -f k8s/vllm.yaml
   kubectl logs -f deploy/vllm
   kubectl port-forward svc/vllm 8000:8000
   ```

5. Install the monitoring stack (Step 8), then apply the ServiceMonitor:

   ```bash
   helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
   helm repo update
   helm install monitoring prometheus-community/kube-prometheus-stack \
     -n monitoring --create-namespace \
     --set prometheus.prometheusSpec.serviceMonitorSelectorNilUsesHelmValues=false
   helm upgrade gpu-operator nvidia/gpu-operator -n gpu-operator \
     --reuse-values --set dcgmExporter.serviceMonitor.enabled=true
   kubectl apply -f k8s/vllm-servicemonitor.yaml
   ```

6. Run the load test (Step 9) and record results in `bench/results.md`.
7. Install KEDA (Step 10), then `kubectl apply -f k8s/vllm-scaledobject.yaml`.

## Screenshots

From the Grafana dashboard in [observability/dashboards/vllm-overview.json](observability/dashboards/vllm-overview.json), covering the load tests of 12 December 2026.

### Queue and KV cache

![Requests running and waiting, and KV cache used](docs/images/dashboard-capacity.png)

With 600 long requests, about 75 ran at once, up to about 500 waited, and the KV cache was full.

### GPU

![GPU busy, memory, temperature and power](docs/images/dashboard-gpu.png)

Under load the GPU reached 100% busy, about 350 W and 75 °C. The Xid panel shows no data.

### Tokens per second

![Input and output tokens per second](docs/images/dashboard-tokens.png)

### Autoscaling on one GPU

KEDA asked for a second vLLM pod, and the scheduler could not place it:

![Terminal output: one vLLM pod Running, a second Pending with FailedScheduling, insufficient nvidia.com/gpu](docs/images/terminal-pending.png)

## Cost control

GPU billing runs while the instance exists. Before you destroy it, push this repo, export Grafana dashboards to `observability/dashboards/` and save benchmark screenshots. Delete the instance (not just stop it) so storage billing ends too.

## Findings

One RTX 3090 serving Qwen2.5-7B-Instruct kept up with 4 requests per second (512 tokens in, 128 out) at about $0.22 per million generated tokens, and fell behind at 8. Details and limits in [bench/results.md](bench/results.md). Under a longer queue, KEDA asked for a second pod; with one GPU it stayed `Pending`.
