# GPU tests

One folder per test, each with its commands and results. Tests keep their numbers, so the categories below are not in number order.

**Status:** ✅ Done = run and recorded. 📝 Ready = written, not run. 💡 Planned = commands and files not written yet.

## Tests by category

### 📊 A. Capacity: how much can one GPU take?

| Test | Question | GPUs | Status | Result |
| --- | --- | --- | --- | --- |
| [Baseline](../bench/results.md) | At what rate does the server fall behind? | 1 | ✅ Done | Safe at about 4 requests/s; behind at 8 |
| 1. [Burst](01-burst/README.md) | What helps in a rush: a queue limit, or a smaller model? | 1 | ✅ Done | A limit of 80 raised answers in time from 23 to 87 of 600; AWQ reached 110 |

### 🔀 B. Scaling out: more copies, and who gets which request

| Test | Question | GPUs | Status | Result |
| --- | --- | --- | --- | --- |
| [Autoscaling check](../docs/runbook-macos.md) (step 10) | Does a queue trigger a second copy? | 1 | ✅ Done | Yes, but it stayed `Pending`: no second GPU |
| 3. [One GPU against two](03-two-gpu/README.md) | Does a second GPU double what is answered in time? | 2 | ✅ Done | 3.7% to 8.8% in a rush, still far too few |
| 4. [AWQ routing](04-routing/README.md) | Does overflow to AWQ help, and up to what load? | 2 | ✅ Done | Yes: 99.8% against 88.0% at 4 requests/s, mostly from the retry |
| 7. Cache-aware routing | Does it beat round robin on two copies? | 2 | 💡 Planned | |
| 13. Autoscaling with a free GPU | How long until the second copy takes requests, and what happens meanwhile? | 2 | 💡 Planned | |

### 🧩 C. Splitting: one model across several GPUs

| Test | Question | GPUs | Status | Result |
| --- | --- | --- | --- | --- |
| 5. [Qwen4 on two GPUs](05-qwen4-two-gpu/README.md) | Can one larger model, split across two GPUs, beat two copies of a small one? | 2 | 📝 Ready | |
| 12. Three ways to use two GPUs | Same small model: copies, tensor parallel or pipeline parallel? | 2 | 💡 Planned | |

### 💾 D. Caching: not doing the same work twice

| Test | Question | GPUs | Status | Result |
| --- | --- | --- | --- | --- |
| 6. Prefix caching | How much time does a shared prompt start save, and what breaks it? | 1 | 💡 Planned | |
| 9. KV cache offload | Does CPU memory help users who come back to a long conversation? | 1 | 💡 Planned | |

### 🎯 E. Quality: are the answers still good?

| Test | Question | GPUs | Status | Result |
| --- | --- | --- | --- | --- |
| 2. [Quality](02-quality/README.md) | How much worse are AWQ answers? | 1 | ✅ Done | GSM8K 84.9% original, 83.4% AWQ |

Test 5 also measures GSM8K. Tests 8, 10 and 11 should check their answers too: faster but worse is not a gain.

### ⚙️ F. Engine and output: a different way to produce tokens

| Test | Question | GPUs | Status | Result |
| --- | --- | --- | --- | --- |
| 8. Speculative decoding | At how many users does it stop helping? | 1 | 💡 Planned | |
| 10. vLLM or SGLang | Which suits this workload, with equal cache memory? | 1 | 💡 Planned | |
| 11. JSON output | What does a guaranteed format cost? | 1 | 💡 Planned | |

## Order for the remaining tests

Grouped by rental, so a two-GPU machine is not paid for while one GPU sits idle. Last prices paid: $0.378/hr for one RTX 3090, $0.638/hr for two.

| Rental | GPUs | Tests, in order | Why |
| --- | --- | --- | --- |
| 1 | One | 6, 8 | Simple settings on the model already in use. Test 7 needs what 6 teaches |
| 2 | Two | 5, 12, 7, 13 | Everything that needs two GPUs. Test 5 is already written |
| 3 | One | 9, 10, 11 | Useful, less urgent |

Before each rental: finish the matching module in the [distributed](../docs/distributed-inference-learning-plan.md) or [inference engineering](../docs/inference-engineering-learning-plan.md) plan, write the commands and files, and push them so the VM can fetch them.

## How the planned tests would be run

Options are from the current vLLM documentation; check them with `vllm serve --help`.

| # | How | Measure |
| --- | --- | --- |
| 6 | Same 2,000-token start for all (`vllm bench serve --random-prefix-len 2000`), with `--enable-prefix-caching` and `--disable-prefix-caching`; then a date at the top | First token, hit rate |
| 7 | Conversations of several turns, both routers | First token P99, hit rate per copy |
| 8 | `--speculative-config '{"method":"ngram","num_speculative_tokens":5,"prompt_lookup_max":4}'`, chat and code editing, 1 to 64 people | Tokens/s per person and in total |
| 9 | `--kv-offloading-size`, fill the cache, then return to old conversations | First token on return |
| 10 | Same model, prompts and KV cache size in both engines | First token, tokens/s at 1, 8, 32 and 64 people |
| 11 | Same questions with and without a schema | Valid answers, tokens/s |
| 12 | Qwen2.5-7B as two copies, `--tensor-parallel-size=2`, `--pipeline-parallel-size=2` | One person's speed, then 4, 8, 12 and 16 requests/s |
| 13 | KEDA with a second GPU free; model already downloaded, then not | Time to ready, requests late or lost meanwhile |

`<VM_IP>` and `<PORT>` come from the provider's **Connect** button.

## Machine

Rented 2026-12-26 on Vast.ai: Ubuntu 22.04 VM, 2x RTX 3090 (24 GB each), Japan, $0.638/hr.

## Why this machine and setup

- **A VM, not a container:** k3s and the NVIDIA GPU Operator need systemd and kernel access.
- **Two GPUs:** Tests 3 and 4 need them; Tests 1 and 2 use one, so one machine covers all four.
- **k3s:** a small but real Kubernetes, enough for one machine.
- **GPU Operator:** installs what lets pods use the GPUs, so nothing is set up by hand.
- **tmux:** long commands keep running if SSH drops.
- **Grafana:** shows queue, cache and GPU use live, which explains the numbers in the result tables.

## Setup (once, before any test)

On the laptop (PowerShell):

```powershell
ssh -p <PORT> root@<VM_IP> -L 3000:localhost:3000
```

On the VM, check the GPUs and disk:

```bash
nvidia-smi
df -h /
```

Result (2026-12-26): two RTX 3090, 24576 MiB each, driver 580.95.05, CUDA 13.0, no running processes. Disk 126G, 119G free.

Start a session that survives a dropped connection (reattach with `tmux attach -t burst`):

```bash
tmux new -s burst
```

Result: done.

Install k3s, Helm and the GPU Operator:

```bash
sudo apt update && git clone https://github.com/matrixrealm/ai-inference.git && cd ai-inference && bash setup.sh
export KUBECONFIG=$HOME/.kube/config
```

Result (2026-12-26): finished. k3s v1.37.4+k3s1, Helm v3.22.2, GPU Operator `deployed`. No reboot was needed.

Check that Kubernetes sees both GPUs (`Capacity` and `Allocatable` should show 2):

```bash
kubectl get pods -n gpu-operator
kubectl describe node | grep -i "nvidia.com/gpu"
```

Result (2026-12-26): passed about 2 minutes after install. All pods `Running` (the CUDA validator `Completed`; the operator restarted once while starting). `nvidia.com/gpu`: Capacity 2, Allocatable 2, in use 0.

## Monitoring with Grafana (optional)

Installed on 2026-12-26 while Test 1 was running, so the graphs miss the start of that test.

On the VM, in a second SSH session:

```bash
cd ~/ai-inference && export KUBECONFIG=$HOME/.kube/config
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts && helm repo update
helm install monitoring prometheus-community/kube-prometheus-stack -n monitoring --create-namespace --set prometheus.prometheusSpec.serviceMonitorSelectorNilUsesHelmValues=false
kubectl apply -f k8s/vllm-servicemonitor.yaml
```

GPU metrics:

```bash
kubectl apply -f - <<'EOF'
apiVersion: monitoring.coreos.com/v1
kind: ServiceMonitor
metadata:
  name: nvidia-dcgm-exporter
  namespace: gpu-operator
spec:
  selector:
    matchLabels: {app: nvidia-dcgm-exporter}
  endpoints:
  - targetPort: 9400
    interval: 15s
EOF
```

Wait until every pod is ready, then forward the port and read the `admin` password (do not paste or record it):

```bash
kubectl get pods -n monitoring
kubectl -n monitoring port-forward svc/monitoring-grafana 3000:80 > /tmp/grafana.log 2>&1 &
kubectl -n monitoring get secret monitoring-grafana -o jsonpath='{.data.admin-password}' | base64 -d; echo
curl -sI localhost:3000/login | head -1
```

Open `http://localhost:3000` on the laptop (needs the SSH session with `-L 3000:localhost:3000`).

Result: login worked. The first port-forward failed (`unable to forward port because pod is not running. Current status=Pending`) and the browser showed "connection reset"; starting it again once the pods were ready fixed it.

Dashboard: **Dashboards → New → Import**, upload [vllm-overview.json](../observability/dashboards/vllm-overview.json), set the price to 0.638. Imported on 2026-12-26; panels showed data during Test 1.

## After the tests

The results exist only on the VM until copied, and billing runs until the VM is destroyed (stopping it is not enough). On the laptop, from the repo folder, copy them, check they arrived, then destroy the VM:

```powershell
scp -r -P <PORT> "root@<VM_IP>:ai-inference/bench/burst-results" bench
scp -r -P <PORT> "root@<VM_IP>:ai-inference/bench/quality-results" bench
```

Copied on 2026-12-26: all burst and quality results.

## Save the Grafana history

Grafana's data is lost when the VM is destroyed. [export-metrics.py](../bench/export-metrics.py) reads it from Prometheus into one file (a download from the Browser pane could not be found afterwards).

1. Laptop (PowerShell, in the repo folder): copy the script to the VM.

```powershell
scp -P <PORT> bench\export-metrics.py root@<VM_IP>:ai-inference/bench/
```

2. VM: run it against the Prometheus Service.

```bash
cd ~/ai-inference && export KUBECONFIG=$HOME/.kube/config
python3 bench/export-metrics.py http://$(kubectl -n monitoring get svc monitoring-kube-prometheus-prometheus -o jsonpath='{.spec.clusterIP}'):9090
```

3. Laptop: copy the file back.

```powershell
scp -P <PORT> "root@<VM_IP>:ai-inference/grafana-history.json" tests
```

Output of step 2 (shortened), 2026-12-27: saved.

```text
running: 1772 readings
...
gpu_power_w: 3696 readings
Saved grafana-history.json
```

4. Laptop: copy the routing results (Tests 3 and 4).

```powershell
scp -r -P <PORT> "root@<VM_IP>:ai-inference/bench/routing-results" bench
```

## Command output (2026-12-26)

Copied from the terminal and shortened where marked. Outputs not listed here were not captured.

`nvidia-smi` and `df -h /`:

```text
NVIDIA-SMI 580.95.05    Driver Version: 580.95.05    CUDA Version: 13.0
  0  NVIDIA GeForce RTX 3090   27C  102W / 350W   0MiB / 24576MiB   2%
  1  NVIDIA GeForce RTX 3090   36C  107W / 350W   0MiB / 24576MiB   0%
No running processes found
Filesystem      Size  Used Avail Use% Mounted on
/dev/root       126G  7.0G  119G   6% /
```

`bash setup.sh` (last lines):

```text
NAME     STATUS   ROLES           AGE   VERSION
ubuntu   Ready    control-plane   2s    v1.37.4+k3s1
...
NAME: gpu-operator
NAMESPACE: gpu-operator
STATUS: deployed
REVISION: 1
```

`kubectl get pods -n gpu-operator`:

```text
NAME                                                          READY   STATUS      RESTARTS
gpu-feature-discovery-5bd88                                   1/1     Running     0
gpu-operator-6b6bb9fffb-nkgrt                                 1/1     Running     1
gpu-operator-node-feature-discovery-gc-64874ccd8d-fvnq2       1/1     Running     0
gpu-operator-node-feature-discovery-master-665cfd6b65-498dt   1/1     Running     0
gpu-operator-node-feature-discovery-worker-z84p5              1/1     Running     0
nvidia-container-toolkit-daemonset-tb6jr                      1/1     Running     0
nvidia-cuda-validator-tcgx6                                   0/1     Completed   0
nvidia-dcgm-exporter-5kw8j                                    1/1     Running     0
nvidia-device-plugin-daemonset-j9h8k                          1/1     Running     0
nvidia-operator-validator-7jmfk                               1/1     Running     0
```

`kubectl describe node | grep -i "nvidia.com/gpu"` (labels omitted; the lines are Capacity, Allocatable, in use):

```text
  nvidia.com/gpu:     2
  nvidia.com/gpu:     2
  nvidia.com/gpu     0
```

Grafana, `kubectl get pods -n monitoring`:

```text
alertmanager-monitoring-kube-prometheus-alertmanager-0   2/2   Running
monitoring-grafana-7f6b47b8f9-nl8vf                      3/3   Running
monitoring-kube-prometheus-operator-664d7698b8-hdq7b     1/1   Running
monitoring-kube-state-metrics-ff7ff689b-mjxpn            1/1   Running
monitoring-prometheus-node-exporter-rrjst                1/1   Running
prometheus-monitoring-kube-prometheus-prometheus-0       2/2   Running
```
