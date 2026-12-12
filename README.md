# ai-inference

GPU inference on Kubernetes: one GPU node running k3s, the NVIDIA GPU Operator, vLLM serving Qwen/Qwen2.5-7B-Instruct, Prometheus and Grafana monitoring, and KEDA autoscaling.

The step-by-step guide this repo follows is in [docs/gpu-inference-on-kubernetes-guide.md](docs/gpu-inference-on-kubernetes-guide.md).

The guide was written from general knowledge of these tools and not tested against a live cluster, so expect small flag or metric-name differences. Check each tool's docs if a command fails.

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

## Cost control

GPU billing runs while the instance exists. Before you destroy it, push this repo, export Grafana dashboards to `observability/dashboards/` and save benchmark screenshots. Delete the instance (not just stop it) so storage billing ends too.

## Findings

Add architecture notes and benchmark conclusions here once you have results.
