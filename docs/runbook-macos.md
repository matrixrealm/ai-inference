# Runbook: GPU inference on Kubernetes, from a MacBook

A running log of every step, command and fix while building the setup in [the guide](gpu-inference-on-kubernetes-guide.md). Commands are written for a MacBook (zsh, Terminal) driving a rented Ubuntu GPU VM.

**How to read it**
- **Laptop (macOS)** commands run in Terminal on your Mac.
- **VM (Ubuntu)** commands run on the rented GPU machine over SSH. They are the same whatever laptop you use.
- Each step has a status. `Not run yet` means the commands come from the guide and have not been tried on a live machine. Statuses change to `Verified` with the date once run.
- Commands were written on macOS conventions but not all tested on a Mac. Check each tool's docs if one fails.

## Phase 1: Laptop and VM prerequisites

### Step 1. Create an SSH key (Laptop, macOS)
Status: key created on Windows (2026-12-11) after fixing the missing `.ssh` folder (see Troubleshooting). The macOS commands below are the equivalents and have not been run on a Mac.

macOS ships with the OpenSSH client. Check it, make sure the folder exists, and create a key:

```bash
ssh -V
mkdir -p ~/.ssh && chmod 700 ~/.ssh
ssh-keygen -t ed25519 -f ~/.ssh/id_ed25519
```

Print the public key, or copy it to the clipboard to paste into the provider's website:

```bash
cat ~/.ssh/id_ed25519.pub
cat ~/.ssh/id_ed25519.pub | pbcopy
```

The public key is one line starting with `ssh-ed25519`. Never share the file without `.pub`.

Optional: let macOS keep the passphrase in Keychain so you are not asked every time:

```bash
ssh-add --apple-use-keychain ~/.ssh/id_ed25519
```

### Step 2. Choose a provider and rent a GPU VM (Laptop browser)
Status: Verified 2026-12-12 on Vast.ai (the browser steps are the same on any laptop). The other providers below have not been tried.

Requirements for the whole build:
- A real **VM**, not a container. k3s and the NVIDIA GPU Operator need systemd, kernel access and privileged containers, which standard container instances do not give you.
- Ubuntu 22.04, 1 GPU with 24 GB VRAM or more, 100 GB disk, SSH access.
- On-demand billing, not interruptible or spot, so the node does not disappear mid-build.

Provider notes (third-party prices, checked December 2026, confirm live rates):

| Provider | 24 GB option | Rough price | Note |
| --- | --- | --- | --- |
| Vast.ai | RTX 4090 | $0.27–$0.36/hr, container listings | Only VM-type listings work. Hosts vary, so filter on a high reliability score. |
| Lambda | A10 | about $1.29/hr | Real VM, per-minute billing, no RTX 4090. |
| Thunder Compute | RTX 4090, A10 | about $0.48 and $0.67/hr | Unconfirmed whether the GPU Operator works there. Test first. |

Add the public key from Step 1 to the provider account, start with $15–$30 of credit, and set a low-balance alert.

#### Vast.ai specifically
From the [Vast.ai Linux VM docs](https://docs.vast.ai/linux-virtual-machines), checked December 2026:

1. Add the public key **before** renting: **Keys** > **SSH Keys** tab > **+ New**, then paste the line printed by `cat ~/.ssh/id_ed25519.pub`. A VM started with no key cannot be reached, and changing keys later means recreating the VM.
2. In **Templates**, click the **VM** tag (top right) and pick **Ubuntu 22.04 VM** (not Ubuntu Desktop). This filters the offers to VM-capable machines.
3. Keep **On-Demand**, filter by GPU (for example RTX 3090), and sort by **Price (inc.)**. The VM template asked for 130 GB of disk by default, which covers the 100 GB this setup needs.
4. Prefer 1 GPU with 24 GB, reliability of 99% or higher, and a download speed of several hundred Mbps or more (the image and model are large).
5. Hover over the hourly price to see the split between GPU and disk. Internet traffic may be billed separately.
6. Rent, wait for the instance card to show **Connect**, and copy the SSH command from it.

VMs boot more slowly than containers and fewer machines offer them. The instance card may warn that a VM can take 30 minutes or more to load.

After clicking **Rent** you may see a **Setup Jupyter Direct HTTPS** notice asking you to import a root certificate into your browser. You do not need it for this SSH-based setup: close it without installing anything. The instance is still created, so check **Instances** instead of clicking Rent again.

Rented on 12 December 2026 (prices change constantly): 1x RTX 3090 24 GB VM in Canada, 99.27% reliability, $0.378/hr. It showed $0.085/hr while starting and was ready within a few minutes. For scale, another 3090 offer the same day split into $0.361 GPU + $0.037 for 130 GB disk.

### Step 3. Connect to the VM (Laptop, macOS)
Status: VM checks verified 2026-12-12, connected from a Windows laptop. The macOS `ssh` command has not been run on a Mac. On Windows PowerShell the key path is `$HOME\.ssh\id_ed25519`.

Copy the exact SSH command from the provider's instance page. On Vast.ai, click **Connect** on the instance card and use **Direct SSH Connect**. It ends with `-L 8080:localhost:8080`, which this setup does not need. It looks like this, and the user or port may differ:

```bash
ssh -i ~/.ssh/id_ed25519 -p <PORT> root@<VM_IP>
```

The first connection asks whether to trust the host. Type `yes`.

Then, on the VM, check the GPU and the disk:

```bash
nvidia-smi
df -h /
```

Expect a GPU table and at least 80 GB free.

GPU check seen on 12 December 2026 (Vast.ai Ubuntu 22.04 VM, connected from a Windows laptop): RTX 3090 with 24576 MiB, driver 580.95.05, CUDA 13.0, no running processes. `df -h /` showed 126G total with 120G free. The driver was already installed, so `setup.sh` skips the driver install and reboot.

## Phase 2: Build the cluster (VM)

### Step 4. Run the setup script
Status: Verified 2026-12-12 on the Vast.ai VM. The script finished with k3s v1.37.3+k3s1, Helm v3.22.2 and the GPU Operator release `deployed`. Disk after the tool install: 119G free. No reboot was needed. `No resources found` right after k3s starts is normal: the node showed `Ready` a few lines later.

```bash
sudo apt update
git clone https://github.com/matrixrealm/ai-inference.git
cd ai-inference
bash setup.sh
```

What `setup.sh` does, in order:

| Part | What it does |
| --- | --- |
| Driver check | Installs a driver only if `nvidia-smi` is missing (then reboots, so run the script again afterwards) |
| Tools | Installs `curl`, `jq`, `git` and prints free disk space |
| k3s | Lightweight certified Kubernetes. The one VM is both control plane and worker |
| Helm | Kubernetes package installer |
| NVIDIA GPU Operator | Lets pods use the GPU: container toolkit, device plugin (`nvidia.com/gpu`), DCGM metrics. Keeps the existing driver and points at k3s's own `containerd` |

It does not deploy the model or monitoring. If it stops with an error, save the last lines of output before running it again.

### Step 5. Verify the GPU inside Kubernetes (VM)
Status: Verified 2026-12-12 on the Vast.ai VM (test pod log showed the RTX 3090 with 24576 MiB). This is the key checkpoint: do not continue until it passes.

```bash
kubectl describe node | grep -i "nvidia.com/gpu"
```

Then run the test pod from Step 5 of the guide. The image takes a while to download, so wait for the pod to finish before reading its log:

```bash
kubectl wait --for=jsonpath='{.status.phase}'=Succeeded pod/gpu-test --timeout=10m
kubectl logs gpu-test
kubectl delete pod gpu-test
```

The log should show the same GPU table as the host.

## Phase 3: Serve, monitor, benchmark, scale

Each step below shows its own status; anything not marked has not been run. Commands are in the guide and in `k8s/`. The Mac-specific parts are how you reach the services from your laptop.

### Step 6. Deploy vLLM (VM)
Status: Verified 2026-12-12: vLLM is up and passing its health checks (`GET /health` returns `200 OK` in the log). The test request is Step 7. Run from the cloned `ai-inference` folder.

```bash
kubectl apply -f k8s/vllm.yaml
kubectl get pods
kubectl logs -f deploy/vllm
```

The first start downloads a large image and about 15 GB of model weights. The pod is ready when `kubectl get pods` shows `1/1 Running`. Ctrl+C stops following the log without stopping the pod. The repeating `GET /health ... 200 OK` lines are Kubernetes' health checks and are normal.

### Step 7. Send a test request (VM)
Status: Verified 2026-12-12 (chat completion request). vLLM version 0.35.0; the answer used 37 prompt tokens and 53 completion tokens. Note: asked about "KV cache" with no context, the 7B model described a generic key-value cache, not the one used in LLM inference. A working endpoint does not mean a correct answer.

```bash
kubectl port-forward svc/vllm 8000:8000 > /tmp/pf.log 2>&1 &
curl -s localhost:8000/v1/models | jq
curl -s localhost:8000/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"Qwen/Qwen2.5-7B-Instruct","messages":[{"role":"user","content":"Explain KV cache in two sentences."}],"max_tokens":120}' | jq
curl -s localhost:8000/metrics | grep -E "^vllm:" | head -40
```

The `&` keeps the port-forward running in the background so one SSH session is enough. The answer's `usage` block shows the prompt and completion token counts.

### Step 8. Monitoring with Prometheus and Grafana (VM)
Status: Verified 2026-12-12: the `monitoring` pods started (Grafana showed `2/3 Running` for about the first minute, which is normal), and the Grafana login page opened through the SSH tunnel from a Windows laptop. `DCGM_FI_DEV_GPU_UTIL_RATIO` showed data in Grafana (0 while idle) after the GPU monitor was created by hand. Under load (the request loop below) the GPU graph rose. The dashboard below was then imported and its panels showed data.

```bash
export KUBECONFIG=$HOME/.kube/config
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update
helm install monitoring prometheus-community/kube-prometheus-stack \
  -n monitoring --create-namespace \
  --set prometheus.prometheusSpec.serviceMonitorSelectorNilUsesHelmValues=false
helm upgrade gpu-operator nvidia/gpu-operator -n gpu-operator \
  --reuse-values --set dcgmExporter.serviceMonitor.enabled=true
kubectl apply -f k8s/vllm-servicemonitor.yaml
kubectl get pods -n monitoring
```

The `export` line matters if your shell was opened before `setup.sh` ran; without it Helm may report that the cluster is unreachable.

**Why the `helm upgrade` is here and not in `setup.sh`:** `setup.sh` installs the GPU Operator, and its GPU exporter starts producing numbers straight away. A ServiceMonitor tells Prometheus to collect them, but that resource type only exists after the monitoring stack above is installed. So the switch is turned on afterwards. `--reuse-values` keeps the settings from the first install, such as the k3s `containerd` paths.

**If the GPU monitor still does not appear** (seen 2026-12-12 with GPU Operator v26.7.3: the upgrade succeeded, the ClusterPolicy showed `serviceMonitor.enabled: true` and state `ready`, but `kubectl get servicemonitor -n gpu-operator` returned nothing), create it yourself. This worked on 2026-12-12: the monitor was created and its label matched the exporter's Service:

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
kubectl get svc -n gpu-operator -l app=nvidia-dcgm-exporter
```

The last command should list the exporter's Service, which confirms the label the monitor matches on.

When every pod is ready (`kubectl get pods -n monitoring`), start Grafana's port-forward on the VM and read the `admin` password:

```bash
kubectl -n monitoring port-forward svc/monitoring-grafana 3000:80 > /tmp/grafana.log 2>&1 &
kubectl -n monitoring get secret monitoring-grafana -o jsonpath='{.data.admin-password}' | base64 -d; echo
```

Then open the SSH tunnel from your Mac (see **Reach Grafana or the API from your Mac** below) and sign in at `http://localhost:3000`. Do not share the password or include it in screenshots.

Check the metrics. In Grafana open **Explore**, pick the Prometheus data source, switch the query editor to **Code**, and run these one at a time:

| Query | Shows |
| --- | --- |
| `DCGM_FI_DEV_GPU_UTIL_RATIO` | How busy the GPU is, as a ratio. Older exporters call it `DCGM_FI_DEV_GPU_UTIL` (percent) |
| `DCGM_FI_DEV_FB_USED_BYTES` | GPU memory in use. High even when idle, because vLLM reserves it at startup. Older exporters call it `DCGM_FI_DEV_FB_USED` (MiB) |
| `vllm:num_requests_running` | Requests being worked on |
| `vllm:num_requests_waiting` | Requests queued. KEDA scales on this later |

GPU metric names change between exporter versions (seen 2026-12-12: `DCGM_FI_DEV_GPU_UTIL_RATIO` instead of `DCGM_FI_DEV_GPU_UTIL`). List the names your exporter really publishes:

```bash
curl -s $(kubectl get svc -n gpu-operator nvidia-dcgm-exporter -o jsonpath='{.spec.clusterIP}'):9400/metrics | grep -oE '^DCGM[A-Za-z0-9_]+' | sort -u
```

An idle server shows mostly zeros. To create some activity, send rounds of 20 requests on the VM (this needs the port-forward from Step 7). One round can finish between two readings (every 15 seconds), so this sends six rounds. The brackets make `wait` ignore the port-forward running in the background:

```bash
for r in $(seq 1 6); do
  (for i in $(seq 1 20); do
    curl -s localhost:8000/v1/chat/completions -H 'Content-Type: application/json' \
      -d '{"model":"Qwen/Qwen2.5-7B-Instruct","messages":[{"role":"user","content":"Write a short story about a robot."}],"max_tokens":400}' > /dev/null &
  done; wait)
  echo "round $r done"
done
```

**One dashboard with the main graphs** (imported on 2026-12-12; panels showed data): in Grafana open **Dashboards** > **New** > **Import**, upload `observability/dashboards/vllm-overview.json` from your laptop's copy of the repo, and click **Import**. It has five sections: user experience (latency, finish reasons, API errors), capacity (queue, KV and prefix cache, preemptions, and tokens per engine step to show continuous batching; that last panel was added on 2026-12-24 and has not yet been checked against a running server), tokens and cost (set the GPU price at the top), GPU health (busy, memory, temperature, power, Xid), and Kubernetes and machine (restarts, out-of-memory kills, CPU, memory, disk). Answer quality and per-customer usage are not in it. The GPU panels use the newer exporter names (for example `DCGM_FI_DEV_FB_USED_BYTES`). If you import it a second time, choose **Import (Overwrite)**. The P99 panels are estimates from coarse time buckets: under heavy queueing, time to first token showed about 10 minutes in a run that lasted only a few (seen 2026-12-12), so quote the benchmark report instead. vLLM has no per-user or per-session numbers; that needs a gateway in front of it that knows who is calling. If a panel stays empty under load, list the names your vLLM publishes (with the port-forward from Step 7):

```bash
curl -s localhost:8000/metrics | grep -oE '^vllm:[a-z0-9_]+' | sort -u
```

| File in `k8s/` | What it creates | Apply it |
| --- | --- | --- |
| `vllm.yaml` | 60 GB model cache, one vLLM pod serving Qwen2.5-7B-Instruct on one GPU, and a Service on port 8000 | After Step 5 passes |
| `vllm-servicemonitor.yaml` | Tells Prometheus to read vLLM's `/metrics` every 15 seconds | After installing Prometheus and Grafana |
| `vllm-scaledobject.yaml` | Asks for a second vLLM pod when requests queue up. With one GPU it stays `Pending` | After installing KEDA |

### Step 9. Benchmark (VM)
Status: Verified 2026-12-12. The server kept up at 4 requests per second (P99 time to first token 0.65 s) and fell behind at 8 (7.9 s). Full table in [bench/results.md](../bench/results.md). Run from the `ai-inference` folder. It sends 200 requests at each of four rates (requests per second) and saves each report in `bench/`.

```bash
for r in 2 4 8 16; do
  kubectl exec deploy/vllm -- vllm bench serve \
    --model Qwen/Qwen2.5-7B-Instruct \
    --dataset-name random --random-input-len 512 --random-output-len 128 \
    --num-prompts 200 --request-rate $r 2>&1 | tee bench/run-rate-$r.txt
done
```

Keep the Grafana graphs open while it runs. From each report note the output token throughput, the P99 time to first token and the mean inter-token latency. Cost per 1M generated tokens = price per hour / (tokens per second x 3600) x 1,000,000. The files stay on the VM, so copy the numbers off before destroying it.

The report shows mean, median and P99 by default. Adding `--percentiles 95,99` failed on vLLM 0.35.0 with `unrecognized arguments` (seen 2026-12-12), so it is left out.

### Step 10. Autoscale with KEDA (VM)
Status: Verified 2026-12-12: under the load below, KEDA added a second vLLM pod, which stayed `Pending` next to the running one. KEDA watches the number of waiting requests and asks for a second vLLM pod when it goes above 5. Install it and apply the rule:

```bash
export KUBECONFIG=$HOME/.kube/config
helm repo add kedacore https://kedacore.github.io/charts
helm repo update
helm install keda kedacore/keda -n keda --create-namespace
kubectl get pods -n keda
kubectl apply -f k8s/vllm-scaledobject.yaml
kubectl get scaledobject,hpa
```

Wait for the KEDA pods to be ready before applying the rule. `READY` should be `True` on the ScaledObject. `ACTIVE False` means there is no queue, and the HPA shows `<unknown>/5` for the first few seconds. Both are normal.

The short request loop from Step 8 does not build a queue, because vLLM handles 20 requests together. To create one, send many long requests (this takes several minutes) and watch in a second SSH session with `watch -n 5 kubectl get hpa,pods`:

```bash
kubectl exec deploy/vllm -- vllm bench serve \
  --model Qwen/Qwen2.5-7B-Instruct \
  --dataset-name random --random-input-len 1024 --random-output-len 256 \
  --num-prompts 600 --request-rate 20
```

With one GPU, a second `vllm` pod appears and stays `Pending`. To see why, run `kubectl describe pod <new-pod-name>` and read the events at the bottom; seen 2026-12-12: `0/1 nodes are available: 1 Insufficient nvidia.com/gpu`. After the queue empties, KEDA removes the extra pod after about five minutes.

### Step 11. Burst test: what a queue limit changes (VM)
Status: Script written, not yet run on a GPU.

A reader asked what happens to queued requests when autoscaling cannot add a GPU. This test sends a rush of 600 requests and counts how many are answered within 30 seconds.

Finish Steps 4 to 6 first (Step 10 is optional). Then:

```bash
cd ~/ai-inference && git pull
bash bench/burst-test.sh
```

It runs four times and restarts vLLM before each one:

| Run | Model | Queue limit |
| --- | --- | --- |
| 1 | Qwen2.5-7B-Instruct | none |
| 2 | Qwen2.5-7B-Instruct | worked out from run 1 |
| 3 | Qwen2.5-7B-Instruct-AWQ (compressed, about 5.6 GB) | none |
| 4 | Qwen2.5-7B-Instruct-AWQ | worked out from run 3 |

The queue limit is vLLM's `--max-num-queued-reqs`. It counts requests running and waiting together, and refuses extra ones with HTTP 503. By default the script sets it to 90 percent of what the server answered in time without a limit.

While it runs, the script turns KEDA autoscaling off if it is on, and pins the vLLM image to `v0.35.0`. At the end it puts the normal model and autoscaling back.

Other settings:

```bash
DEADLINE=60 bash bench/burst-test.sh          # allow 60 seconds
LIMIT=120 bash bench/burst-test.sh            # choose the queue limit yourself
MODELS=awq bash bench/burst-test.sh           # compressed model only
```

The results table prints at the end and is saved as `summary.md` in a new folder under `bench/burst-results/`. Copy it to your Mac before destroying the VM.

What to compare:

- **Answered within 30 s:** the number that matters to a user.
- **Turned away:** what the limit costs.
- **Failed:** should be 0. If not, read the matching `.txt` file.
- **Time to last answer:** how long the server takes to recover.

The answers are forced to the full 256 tokens (`--ignore-eos`) so both models do the same work. These numbers are therefore not directly comparable with the Step 10 run. The test also does not check answer quality, so the compressed model being faster does not show it is as good.

### Step 12. Answer quality: original against AWQ (VM)
Status: Script written and tried against a stand-in server on a laptop (2026-12-25), not yet run with a model.

`bench/quality-test.py` sends your own prompts to whichever model is running and puts two models' answers side by side. Edit `bench/quality-prompts.jsonl` first: the prompts in it are only examples. `must_contain` is a rough automatic check, so read the answers too.

With the original model running and the port-forward from Step 7:

```bash
python3 bench/quality-test.py ask
```

Switch to AWQ, wait for the pod to show `1/1 Running`, restart the port-forward and ask again:

```bash
sed -e 's|vllm-openai:latest|vllm-openai:v0.35.0|' -e 's|Qwen2.5-7B-Instruct|Qwen2.5-7B-Instruct-AWQ|' k8s/vllm.yaml | kubectl apply -f -
kubectl rollout status deploy/vllm --timeout=30m
pkill -f "port-forward svc/vllm"
kubectl port-forward svc/vllm 8000:8000 > /tmp/pf.log 2>&1 &
sleep 3
python3 bench/quality-test.py ask
python3 bench/quality-test.py report
```

Mark the answers in `bench/quality-results/review.md`, then open `key.json` to see which model wrote which. Copy the folder off the VM before destroying it. To go back to the original model, run `kubectl apply -f k8s/vllm.yaml`.

### Step 13. Routing test: AWQ overflow through LiteLLM (VM with 2 GPUs)
Status: Written 2026-12-25, not yet run on a GPU. The load script was tried against a stand-in server on a laptop; the manifests and `routing-test.sh` were only syntax-checked.

Rent a VM with **two** 24 GB GPUs and do Steps 4 and 5 (Step 5 should show 2 GPUs). `k8s/litellm.yaml` runs a LiteLLM proxy: requests go to the original model, and when that one refuses (queue full, HTTP 503) they are resent to the AWQ copy in `k8s/vllm-awq.yaml`.

First check that a full queue really reaches AWQ, using a very low limit. "Answered by AWQ" in the table must be above 0%:

```bash
LIMIT=5 REQUESTS=50 RATES=20 bash bench/routing-test.sh routing
```

Then run the setups. Use the queue limit found in Step 11:

```bash
export LIMIT=100
for s in original routing two-original two-awq; do bash bench/routing-test.sh $s; done
```

Each run sends 600 requests at 8, 16, 32 and 64 per second and saves `summary.md` under `bench/routing-results/`. A setup passes a rate when at least 95% were answered within 30 seconds. "Short answers" should be 0; otherwise the answers were not all 256 tokens and the runs are not comparable. These prompts differ from the Step 11 ones, so compare the routing setups only with each other.

LiteLLM also falls back on other errors, such as a crashed server, so check `kubectl get pods` for restarts before reading the AWQ share as overflow. The proxy has no password: do not expose it outside the cluster.

### Reach Grafana or the API from your Mac (Laptop, macOS)
Services run inside the VM. Open an SSH tunnel from your Mac, then use a local address:

```bash
ssh -i ~/.ssh/id_ed25519 -p <PORT> -L 3000:localhost:3000 -L 8000:localhost:8000 root@<VM_IP>
```

Keep that session open. On the VM, start the port-forwards from the guide (`kubectl port-forward ...`), then on your Mac:

```bash
open http://localhost:3000
curl -s localhost:8000/v1/models
```

### Optional: use kubectl and Helm from the Mac itself
```bash
brew install kubectl helm
```

Copy the VM's kubeconfig (`/etc/rancher/k3s/k3s.yaml`) to your Mac and replace `127.0.0.1` with `localhost`, then use the SSH tunnel on port 6443. Most steps are simpler to run on the VM, so treat this as optional.

## How autoscaling maps to EKS and OKE
For background only: these managed services have not been tested in this runbook.

| Layer | EKS | OKE | Your k3s VM |
| --- | --- | --- | --- |
| Pod scaling | KEDA or HPA | KEDA or HPA | KEDA |
| Machine scaling | Karpenter or Cluster Autoscaler | Cluster Autoscaler | None, only one machine |
| Metrics | Your own Prometheus or Amazon Managed Prometheus | Your own Prometheus or OCI Monitoring | Your own Prometheus |
| Traffic spread across pods | Load balancer or inference-aware gateway | Load balancer or inference-aware gateway | k3s Service |

### Options for scaling pods
This runbook uses KEDA. The others are alternatives and have not been tested here.

| Approach | When people use it |
| --- | --- |
| HPA with Prometheus Adapter | Scaling on custom numbers without adding KEDA |
| KEDA | Scaling on queues and events, and down to zero |
| Serving platforms (KServe, Ray Serve) | Teams running many models, which bring autoscaling with them |

## Cost safety
- Billing runs while the instance exists, whether or not it gets traffic. Left running, a $1.29/hr GPU costs about $31 a day.
- Work in short sessions and **destroy** the instance at the end. Stopping can still bill for disk, and on some providers GPU shapes keep billing while stopped.
- Before destroying: push the repo, export Grafana dashboards as JSON, and save benchmark results.
- Check the provider console for running instances before you close your laptop.

## Troubleshooting

| Where | Symptom | Cause | Fix |
| --- | --- | --- | --- |
| Laptop | `Saving key ... failed: No such file or directory` | The `.ssh` folder does not exist, and `ssh-keygen -f` will not create it | macOS: `mkdir -p ~/.ssh && chmod 700 ~/.ssh`. Windows PowerShell: `New-Item -ItemType Directory -Force $HOME\.ssh`. Then run `ssh-keygen` again. |
| Laptop | `Permissions ... are too open` on the private key | Key file readable by others | `chmod 600 ~/.ssh/id_ed25519` |
| Laptop | `Permission denied (publickey)` | Public key not added to the provider, or wrong user or port | Re-add the public key, copy the exact SSH command from the instance page, try `root` or `ubuntu` |
| Laptop | `REMOTE HOST IDENTIFICATION HAS CHANGED` | A new VM reused an old IP | `ssh-keygen -R <VM_IP>`, then connect again |
| Laptop | Connection times out | Instance still starting, wrong IP or port | Wait a minute, recheck the instance page, confirm the port |
| Browser | **Setup Jupyter Direct HTTPS** notice after clicking Rent | Vast.ai offering browser access to Jupyter | Close it, do not import the certificate, and check **Instances** |
| Browser | The offer you picked is gone | Offers are taken or withdrawn all the time | Take the next one that meets the same criteria |
| Browser | Instance stays on **Starting** | VMs can be slow to load | Wait. If it is still starting after about 45 minutes, destroy it and pick another machine |
| VM | `nvidia-smi` not found | No driver installed | `sudo ubuntu-drivers install`, then `sudo reboot` |
| VM | Node shows no `nvidia.com/gpu` | Device plugin or toolkit not ready | `kubectl get pods -n gpu-operator`, check pod logs, confirm the `CONTAINERD_*` values |
| VM | Test pod fails with a runtime error | `nvidia` runtime class missing | Confirm `CONTAINERD_RUNTIME_CLASS=nvidia`, then `sudo systemctl restart k3s` |
| VM | vLLM pod stays `Pending` | GPU already used by another pod | `kubectl describe pod`, delete the old pod |
| VM | vLLM out of memory | Model plus context too large | Lower `--max-model-len` or `--gpu-memory-utilization`, or use a smaller model |
| VM | vLLM crashes with `VLLM_PORT 'tcp://...:8000' appears to be a URI` (seen 2026-12-12) | The Service is named `vllm`, so Kubernetes injects a `VLLM_PORT` variable that vLLM reads as its own setting | Add `enableServiceLinks: false` to the pod spec (already in `k8s/vllm.yaml`) and apply again. The downloaded model is reused |
| VM | vLLM restarts on first start | Probes too strict while downloading | Raise `startupProbe.failureThreshold` |
| VM | No vLLM metrics in Prometheus | ServiceMonitor not matched | Check the Service label `app: vllm` and the port named `http` |
| Browser | Grafana shows `No data` for `DCGM_FI_DEV_GPU_UTIL` although the `dcgm-exporter` pod is `Running` (seen 2026-12-12) | No ServiceMonitor for the GPU exporter, so Prometheus never collects from it | Check with `kubectl get servicemonitor -A \| grep -E "vllm\|dcgm"`. If there is no `dcgm` line, run the `helm upgrade gpu-operator` command from Step 8, wait 2 minutes and query again. If the monitor still does not appear, create it by hand (Step 8). If the monitor exists and there is still no data, check the metric name: newer exporters publish `DCGM_FI_DEV_GPU_UTIL_RATIO` |

### When a pod is failing (VM)
Look in this order:

```bash
kubectl get pods
kubectl describe pod -l app=vllm
kubectl logs deploy/vllm
kubectl logs deploy/vllm --previous
```

`get pods` shows the status and restart count, `describe` shows Kubernetes events (scheduling, image pull, probes), and `logs` shows what the app said. `--previous` shows the run that crashed. In a long Python traceback, search for the first `ERROR` and the last line of the inner error, not the final `RuntimeError`.

### Worked example: `VLLM_PORT ... appears to be a URI`
Seen 2026-12-12. The error and cause are from a real run, and after the fix vLLM started and passed its health checks.

**Symptom:** the model loads and the KV cache is created, then the engine stops with `ValueError: VLLM_PORT 'tcp://10.43.x.x:8000' appears to be a URI`, followed by `RuntimeError: Engine core initialization failed`.

**Cause:** Kubernetes adds environment variables to pods for each Service in the namespace. Our Service is named `vllm`, so the pod got `VLLM_PORT=tcp://<service-ip>:8000`. vLLM uses `VLLM_PORT` for its own setting and cannot read that value.

**Fix:** from the `ai-inference` folder, if your copy of `k8s/vllm.yaml` does not already contain `enableServiceLinks`, add it once, then apply:

```bash
grep -q enableServiceLinks k8s/vllm.yaml || sed -i 's/^      runtimeClassName: nvidia/      enableServiceLinks: false\n&/' k8s/vllm.yaml
kubectl apply -f k8s/vllm.yaml
kubectl get pods
kubectl logs -f deploy/vllm
```

`enableServiceLinks: false` only stops those variables being added to this pod. The Service still exists and other pods still reach it by DNS at `http://vllm:8000`. Renaming the Service would also work, but then every place that uses the name has to change.

**Check it worked:** the log shows `Application startup complete` and `kubectl get pods` shows `1/1 Running`.

## Session log
Add one line per working session: date, provider, GPU, hourly price, what was done, what failed, total cost.

| Date | Provider and GPU | Price/hr | What we did | Result | Cost |
| --- | --- | --- | --- | --- | --- |
| 2026-12-12 | Vast.ai, 1x RTX 3090 VM (Ubuntu 22.04, 130 GB) | $0.378 quoted | Rented the VM, connected over SSH, checked GPU and disk, ran `setup.sh`, deployed vLLM, sent a test request | k3s, Helm and GPU Operator installed; GPU test pod passed; vLLM crashed on `VLLM_PORT`, fixed with `enableServiceLinks: false`; first chat request answered; monitoring working; benchmark: keeps up at 4 requests/s, falls behind at 8; KEDA asked for a second pod, which stayed `Pending`. VM destroyed at the end | |
