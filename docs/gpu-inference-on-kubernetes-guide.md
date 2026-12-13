# GPU inference on Kubernetes: step-by-step setup guide

Dec 11, 2026 · @Monika Taneja

## Before you start

This guide builds one GPU node running k3s (lightweight Kubernetes), the NVIDIA GPU Operator, vLLM serving an open model, Prometheus and Grafana monitoring, and KEDA autoscaling. Budget about $30–$60 and a weekend.

**Important Vast.ai caveat.** Standard Vast.ai instances are Docker containers, not full virtual machines. k3s and the GPU Operator need a real VM (systemd, kernel access, privileged containers), so they usually won't run inside a standard instance. Use one of these instead:

- A Vast.ai instance explicitly listed as a **VM** (limited hosts; check the filters).
- A GPU **VM** from another provider, such as Lambda, Thunder Compute or an OCI GPU shape (use your Oracle credits first).
- Fallback: on a standard Vast.ai container, run vLLM with plain Docker and skip Kubernetes. Do the Kubernetes steps on a VM later.

**What you need**

- A laptop with a terminal and an SSH key pair (`ssh-keygen -t ed25519`).
- A GPU VM with Ubuntu 22.04, 1 GPU with 24 GB VRAM (RTX 4090, L40S, A10 or L4), 100 GB disk, and a public IP with SSH.
- A free Hugging Face account. The model used here, Qwen/Qwen2.5-7B-Instruct, is open and needs no token. Llama models need an accepted license and a token.
- Basic comfort with the Linux shell. Commands below run on the GPU VM unless marked *laptop*.

Flags and versions change often. Commands here are written from memory of current practice, so check each tool's docs (listed at the end) if a command fails.

## Step 1: Rent a GPU VM

1. Create an account with your chosen provider and add credit (start with $20–$30).
2. Add your SSH **public** key (`cat ~/.ssh/id_ed25519.pub` on your laptop) to the account.
3. Filter for: VM (not container), Ubuntu 22.04, 1 GPU, 24 GB VRAM or more, 100 GB disk, good reliability score, and a CUDA-ready image if offered.
4. Prefer on-demand over interruptible for this build, because a preempted node loses your k3s setup.
5. Launch it, copy the IP address, and connect from your laptop:

```bash
ssh -i ~/.ssh/id_ed25519 ubuntu@<VM_IP>
```

The login user may be `root` or `ubuntu` depending on the provider.

## Step 2: Prepare the server and check the NVIDIA driver

```bash
nvidia-smi
```

If you see your GPU, the driver is installed. Keep it and tell the GPU Operator not to install one later. If the command is not found, install a driver and reboot:

```bash
sudo apt update && sudo apt -y upgrade
sudo apt -y install ubuntu-drivers-common curl jq git
sudo ubuntu-drivers install
sudo reboot
```

Reconnect and run `nvidia-smi` again. Do not continue until it prints the GPU name, driver version and memory.

Two small hygiene steps:

```bash
sudo apt -y install curl jq git
df -h /
```

Confirm at least 80 GB of free disk. Model weights and container images are large.

## Step 3: Install k3s and Helm

k3s is a single-binary Kubernetes that is ideal for one node.

```bash
curl -sfL https://get.k3s.io | sh -s - --write-kubeconfig-mode 644
sudo k3s kubectl get nodes
```

The node should show `Ready` within a minute. Make `kubectl` and Helm work for your user:

```bash
mkdir -p ~/.kube
cp /etc/rancher/k3s/k3s.yaml ~/.kube/config
echo 'export KUBECONFIG=$HOME/.kube/config' >> ~/.bashrc
export KUBECONFIG=$HOME/.kube/config
sudo ln -sf /usr/local/bin/k3s /usr/local/bin/kubectl
curl https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3 | bash
kubectl get nodes
helm version
```

If `kubectl` already exists on the box, skip the symlink line. k3s ships Traefik and a local-path storage class by default, and both are useful later.

## Step 4: Install the NVIDIA GPU Operator

The GPU Operator installs the container toolkit, device plugin (which exposes `nvidia.com/gpu` to Kubernetes), GPU feature discovery and the DCGM metrics exporter. The `CONTAINERD_*` settings point it at k3s's own containerd. The driver is already on the host, so it is switched off.

```bash
helm repo add nvidia https://helm.ngc.nvidia.com/nvidia
helm repo update

helm install gpu-operator nvidia/gpu-operator \
  -n gpu-operator --create-namespace \
  --set driver.enabled=false \
  --set toolkit.env[0].name=CONTAINERD_CONFIG \
  --set toolkit.env[0].value=/var/lib/rancher/k3s/agent/etc/containerd/config.toml \
  --set toolkit.env[1].name=CONTAINERD_SOCKET \
  --set toolkit.env[1].value=/run/k3s/containerd/containerd.sock \
  --set toolkit.env[2].name=CONTAINERD_RUNTIME_CLASS \
  --set toolkit.env[2].value=nvidia \
  --set-string toolkit.env[3].name=CONTAINERD_SET_AS_DEFAULT \
  --set-string toolkit.env[3].value=true
```

Watch the pods start. This takes 3–10 minutes while images download:

```bash
kubectl get pods -n gpu-operator -w
```

Wait until every pod is `Running` or `Completed`. If you were given a VM with no driver installed, remove the `driver.enabled=false` line and let the Operator install it instead.

## Step 5: Verify the GPU inside Kubernetes

First check that the node advertises the GPU:

```bash
kubectl describe node | grep -i "nvidia.com/gpu"
```

You should see `nvidia.com/gpu: 1` under both Capacity and Allocatable. Then run a test pod that calls `nvidia-smi` from inside a container:

```bash
cat <<'EOF' | kubectl apply -f -
apiVersion: v1
kind: Pod
metadata:
  name: gpu-test
spec:
  restartPolicy: Never
  runtimeClassName: nvidia
  containers:
  - name: cuda
    image: nvcr.io/nvidia/cuda:12.4.1-base-ubuntu22.04
    command: ["nvidia-smi"]
    resources:
      limits:
        nvidia.com/gpu: 1
EOF

kubectl logs gpu-test
kubectl delete pod gpu-test
```

If the log shows the same GPU table as the host, Kubernetes can schedule GPU workloads. This is the key checkpoint, so do not move on until it passes.

## Step 6: Deploy vLLM

Save this as `vllm.yaml`. It creates a cache volume for model weights, a Deployment with one GPU, and a Service. Pin the vLLM image to a specific release tag from the vLLM releases page instead of `latest` once it works, so your benchmarks stay reproducible.

```yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: hf-cache
spec:
  accessModes: [ReadWriteOnce]
  resources:
    requests:
      storage: 60Gi
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: vllm
  labels: {app: vllm}
spec:
  replicas: 1
  strategy: {type: Recreate}
  selector:
    matchLabels: {app: vllm}
  template:
    metadata:
      labels: {app: vllm}
    spec:
      # A Service named "vllm" would otherwise inject VLLM_PORT and crash vLLM.
      enableServiceLinks: false
      runtimeClassName: nvidia
      containers:
      - name: vllm
        image: vllm/vllm-openai:latest
        args:
        - --model=Qwen/Qwen2.5-7B-Instruct
        - --max-model-len=8192
        - --gpu-memory-utilization=0.90
        - --enable-prefix-caching
        ports:
        - {name: http, containerPort: 8000}
        resources:
          limits:
            nvidia.com/gpu: 1
        volumeMounts:
        - {name: cache, mountPath: /root/.cache/huggingface}
        - {name: shm, mountPath: /dev/shm}
        startupProbe:
          httpGet: {path: /health, port: 8000}
          periodSeconds: 10
          failureThreshold: 90
        readinessProbe:
          httpGet: {path: /health, port: 8000}
          periodSeconds: 10
      volumes:
      - name: cache
        persistentVolumeClaim: {claimName: hf-cache}
      - name: shm
        emptyDir: {medium: Memory, sizeLimit: 2Gi}
---
apiVersion: v1
kind: Service
metadata:
  name: vllm
  labels: {app: vllm}
spec:
  selector: {app: vllm}
  ports:
  - {name: http, port: 8000, targetPort: 8000}
```

Apply it and watch the first start. Downloading about 15 GB of weights takes several minutes:

```bash
kubectl apply -f vllm.yaml
kubectl logs -f deploy/vllm
```

The pod is ready when the log says the server is running and `kubectl get pods` shows `1/1 Running`.

For a gated model such as Llama, create a secret and add `env: HF_TOKEN` from it:

```bash
kubectl create secret generic hf-token --from-literal=token=<YOUR_HF_TOKEN>
```

## Step 7: Test the endpoint

vLLM exposes an OpenAI-compatible API. Forward the port and send a request (run the first command in one terminal, the others in a second):

```bash
kubectl port-forward svc/vllm 8000:8000

curl -s localhost:8000/v1/models | jq

curl -s localhost:8000/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"Qwen/Qwen2.5-7B-Instruct","messages":[{"role":"user","content":"Explain KV cache in two sentences."}],"max_tokens":120}' | jq
```

The response includes a `usage` block with `prompt_tokens` and `completion_tokens`. Those are the numbers your token dashboards will track. Confirm that metrics exist too:

```bash
curl -s localhost:8000/metrics | grep -E "^vllm:" | head -40
```

Note the exact metric names this prints. They differ slightly between vLLM versions, and your dashboards must match them.

## Step 8: Observability with Prometheus, Grafana and DCGM

Install the monitoring stack. The `serviceMonitorSelectorNilUsesHelmValues=false` setting makes Prometheus pick up ServiceMonitors from every namespace:

```bash
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update
helm install monitoring prometheus-community/kube-prometheus-stack \
  -n monitoring --create-namespace \
  --set prometheus.prometheusSpec.serviceMonitorSelectorNilUsesHelmValues=false

helm upgrade gpu-operator nvidia/gpu-operator -n gpu-operator \
  --reuse-values --set dcgmExporter.serviceMonitor.enabled=true
```

Tell Prometheus to scrape vLLM. Save as `vllm-servicemonitor.yaml` and apply:

```yaml
apiVersion: monitoring.coreos.com/v1
kind: ServiceMonitor
metadata:
  name: vllm
spec:
  selector:
    matchLabels: {app: vllm}
  endpoints:
  - port: http
    path: /metrics
    interval: 15s
```

Open Grafana (login `admin`; get the password with the second command):

```bash
kubectl port-forward -n monitoring svc/monitoring-grafana 3000:80
kubectl get secret -n monitoring monitoring-grafana -o jsonpath='{.data.admin-password}' | base64 -d
```

DCGM GPU dashboards come with the kube-prometheus-stack ecosystem (import NVIDIA's DCGM Exporter dashboard, ID 12239, from grafana.com). For vLLM, import the sample dashboard JSON from the vLLM repo's Prometheus and Grafana example folder.

**What to put on your dashboard**

| Panel | What it shows | Metric to look for (check exact name in `/metrics`) |
| --- | --- | --- |
| Prompt tokens/s | Input load | `vllm:prompt_tokens_total`, rate over 1m |
| Generated tokens/s | Output throughput | `vllm:generation_tokens_total`, rate over 1m |
| Time to first token | Responsiveness, p50/p95/p99 | `vllm:time_to_first_token_seconds` histogram |
| Inter-token latency | Streaming smoothness | `vllm:inter_token_latency_seconds` (older: `time_per_output_token_seconds`) |
| End-to-end latency | Full request time | `vllm:e2e_request_latency_seconds` histogram |
| Queue depth | Overload signal | `vllm:num_requests_waiting` and `vllm:num_requests_running` |
| KV cache usage | Memory pressure | `vllm:kv_cache_usage_perc` (older: `gpu_cache_usage_perc`) |
| Prefix cache hit rate | Caching effectiveness | `vllm:prefix_cache_hits_total` divided by `vllm:prefix_cache_queries_total` |
| GPU utilization, memory, power | Hardware health | `DCGM_FI_DEV_GPU_UTIL`, `DCGM_FI_DEV_FB_USED`, `DCGM_FI_DEV_POWER_USAGE` |
| Cost per 1M tokens | Business metric | GPU $/hour divided by tokens per hour, times 1,000,000 |

Example queries:

```text
# generated tokens per second
sum(rate(vllm:generation_tokens_total[1m]))

# prefix cache hit rate over 5 minutes
sum(rate(vllm:prefix_cache_hits_total[5m])) / sum(rate(vllm:prefix_cache_queries_total[5m]))

# p95 time to first token
histogram_quantile(0.95, sum(rate(vllm:time_to_first_token_seconds_bucket[5m])) by (le))
```

**Alerts to add (PrometheusRule or Grafana alerting)**

- p95 time to first token above your target (for example 2 s) for 5 minutes.
- `vllm:num_requests_waiting` above 10 for 2 minutes.
- KV cache usage above 90% for 5 minutes.
- Any DCGM Xid error, or GPU temperature above 85 C.
- vLLM pod restarts, or the scrape target being down.

For per-tenant token accounting in production, put a gateway (for example an API gateway or LiteLLM) in front of vLLM. It reads the `usage` field from each response and records prompt and completion tokens by API key. Log metadata only, never prompt text.

## Step 9: Load test and compute cost per million tokens

Run vLLM's built-in benchmark from inside the pod, so no extra install is needed. Watch the Grafana panels while it runs.

```bash
kubectl exec -it deploy/vllm -- vllm bench serve \
  --model Qwen/Qwen2.5-7B-Instruct \
  --dataset-name random --random-input-len 512 --random-output-len 128 \
  --num-prompts 200 --request-rate 4
```

Repeat with `--request-rate` at 2, 8 and 16 and record throughput, TTFT and inter-token latency each time. Plot where latency begins to climb. That knee is your safe capacity.

**Test caching on purpose.** Send many requests that share one long system prompt (2,000+ tokens) and different short questions. The prefix cache hit rate panel should rise and TTFT should drop compared with unique prompts. Screenshot both runs for your write-up.

**Cost per million tokens**

```text
cost per 1M generated tokens = (GPU price per hour / (generated tokens per second x 3600)) x 1,000,000
```

Illustration only: at $0.80 per hour and 1,500 generated tokens per second, that is 5.4 million tokens per hour, or about $0.15 per million tokens. Use your own measured throughput and your own hourly price.

Save the results in a `bench/` folder with the command, vLLM version, GPU, model, and a table of rate versus latency and cost. Hiring managers look for this.

## Step 10: Autoscale with KEDA

Scale on queue depth, not CPU. KEDA reads a Prometheus query and adjusts replicas.

```bash
helm repo add kedacore https://kedacore.github.io/charts
helm repo update
helm install keda kedacore/keda -n keda --create-namespace
```

Save as `vllm-scaledobject.yaml` and apply:

```yaml
apiVersion: keda.sh/v1alpha1
kind: ScaledObject
metadata:
  name: vllm
spec:
  scaleTargetRef:
    name: vllm
  minReplicaCount: 1
  maxReplicaCount: 2
  cooldownPeriod: 300
  triggers:
  - type: prometheus
    metadata:
      serverAddress: http://monitoring-kube-prometheus-prometheus.monitoring.svc:9090
      query: sum(vllm:num_requests_waiting)
      threshold: "5"
```

Run the Step 9 benchmark at a high request rate and watch `kubectl get pods -w`.

**One honest limit on a single GPU node:** the second replica needs a second GPU, so it will stay `Pending`. That still proves the scaling signal works. In a real cluster, a node autoscaler (Cluster Autoscaler or Karpenter on a cloud) adds a GPU node when a replica is Pending. Note that a new vLLM replica takes minutes to download or load weights, so keep a warm minimum replica and cache weights on a shared volume or in an image.

## Step 11: Shut down and control cost

GPU billing runs while the instance exists, so destroy it when you finish a session, and keep everything in a git repo so rebuilding takes minutes.

**Before you destroy the instance**

1. Copy your manifests, Helm commands and benchmark results into a git repo (suggested layout below) and push it.
2. Export Grafana dashboards as JSON and take screenshots of the benchmark runs.
3. Delete the instance (destroy, not just stop) so storage billing ends too.

```text
inference-lab/
  setup.sh            # steps 2-4 as one script
  k8s/vllm.yaml
  k8s/vllm-servicemonitor.yaml
  k8s/vllm-scaledobject.yaml
  observability/dashboards/*.json
  bench/results.md    # rate vs latency vs cost per 1M tokens
  README.md           # architecture, how to run, findings
```

**Cost habits**

- Set the provider's low-balance alert, and only top up small amounts.
- Check the provider console for running instances before you close your laptop.
- Do the long setup and debugging on a cheap GPU, and rent A100 or H100 only for the multi-GPU experiments.
- Idle disks and volumes still bill on many providers, so delete them too.

## Troubleshooting and next steps

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `nvidia-smi` not found on the host | No driver installed | Install with `ubuntu-drivers install`, reboot |
| Node shows no `nvidia.com/gpu` | Device plugin or toolkit not ready | `kubectl get pods -n gpu-operator`; check pod logs; confirm the `CONTAINERD_*` values |
| Test pod fails with runtime error | `nvidia` runtime class missing | Confirm `CONTAINERD_RUNTIME_CLASS=nvidia`; restart k3s with `sudo systemctl restart k3s` |
| vLLM pod `Pending` | GPU already used by another pod | `kubectl describe pod`; delete the old pod; `strategy: Recreate` avoids overlap |
| vLLM crashes with out of memory | Model plus context too large | Lower `--max-model-len` or `--gpu-memory-utilization`, or use a smaller or quantized model |
| vLLM restarts during first start | Probes too strict while downloading | Raise `startupProbe.failureThreshold` |
| No vLLM metrics in Prometheus | ServiceMonitor not matched | Check Service labels match (`app: vllm`) and the port is named `http` |
| Gated model returns 401 | Missing Hugging Face token | Create the `hf-token` secret and pass it as `HF_TOKEN` |

**Next steps for your portfolio**

1. Compare quantization (FP8 or AWQ) against the base model for throughput, quality and cost per million tokens.
2. Run the same benchmark on SGLang or TensorRT-LLM and compare.
3. Rent 2–4 GPUs for a few hours to try tensor parallelism and, if you want to go further, disaggregated serving with NVIDIA Dynamo or llm-d.
4. Put an API gateway in front, with per-key token accounting and rate limits.
5. Write up the results in the repo README and publish an article.

**Reference docs (check these when a flag or version changes)**

- [NVIDIA GPU Operator documentation](https://docs.nvidia.com/datacenter/cloud-native/gpu-operator/latest/)
- [vLLM documentation](https://docs.vllm.ai)
- [k3s documentation](https://docs.k3s.io)
- [KEDA documentation](https://keda.sh/docs/)
- [kube-prometheus-stack chart](https://github.com/prometheus-community/helm-charts/tree/main/charts/kube-prometheus-stack)

This guide was written from general knowledge of these tools, not tested against a live cluster today, so expect small flag or metric-name differences.
