<div align="center">

<img src="docs/images/logo.svg" alt="ai-inference logo: a GPU chip with a lightning bolt" width="120">

# ai-inference

**Serve an LLM on Kubernetes with one GPU. Monitor it, benchmark it, autoscale it, and know what it costs.**

[![Last commit](https://img.shields.io/github/last-commit/matrixrealm/ai-inference?style=flat)](https://github.com/matrixrealm/ai-inference/commits/main)
[![Stars](https://img.shields.io/github/stars/matrixrealm/ai-inference?style=flat)](https://github.com/matrixrealm/ai-inference/stargazers)
[![Issues](https://img.shields.io/github/issues/matrixrealm/ai-inference?style=flat)](https://github.com/matrixrealm/ai-inference/issues)
![Kubernetes](https://img.shields.io/badge/Kubernetes-k3s-326CE5?style=flat&logo=kubernetes&logoColor=white)
![vLLM](https://img.shields.io/badge/serving-vLLM-0D9488?style=flat)
![GPU](https://img.shields.io/badge/GPU-RTX%203090-76B900?style=flat&logo=nvidia&logoColor=white)
![Monitoring](https://img.shields.io/badge/monitoring-Prometheus%20%2B%20Grafana-E6522C?style=flat&logo=prometheus&logoColor=white)

[Quick start](#quick-start) · [Architecture](#architecture) · [Results](#results) · [Test plan](#test-plan) · [Screenshots](#screenshots) · [Docs](#documentation) · [Contributing](#contributing)

<img src="docs/images/banner.png" alt="ai-inference: k3s, vLLM, NVIDIA GPU Operator, Prometheus and Grafana, and KEDA" width="900">

</div>

---

## What is this?

A working, tested recipe for running an open LLM (Qwen2.5-7B-Instruct) on a rented GPU. You get a single-node Kubernetes cluster, the model behind an OpenAI-compatible API, a dashboard that shows what the server and the GPU are doing, a load test that turns into a cost per million tokens, and an autoscaler that reacts to the request queue.

It started from a step-by-step guide and was then run end to end on one RTX 3090. Every command, fix and surprise from that run is written down, so you can repeat it without the dead ends.

> [!NOTE]
> Versions move quickly. The [runbook](docs/runbook-macos.md) lists the flag and metric-name differences found on the run date (12 December 2026).

## Highlights

- **One script for the base.** `setup.sh` checks the driver, installs k3s, Helm and the NVIDIA GPU Operator.
- **A real model server.** vLLM with prefix caching, health probes and a persistent model cache.
- **A dashboard you can import.** 25 panels in five sections: user experience, capacity, tokens and cost, GPU health, Kubernetes and machine.
- **Numbers, not guesses.** Rate versus latency versus cost per million tokens, measured with `vllm bench serve`.
- **Autoscaling on the right signal.** KEDA scales on queue depth, not CPU.
- **Honest limits.** One GPU means a second pod stays `Pending`. That is shown, not hidden.
- **Written for beginners.** The manifests are commented line by line.

## Architecture

![Client to Service to vLLM pod to GPU; Prometheus collects vLLM and GPU metrics; Grafana shows them; KEDA reads queue depth and adds pods](docs/images/architecture.png)

## Results

Measured on one RTX 3090 (24 GB) at $0.378 per hour, 200 requests per run, 512 tokens in and 128 out.

| Request rate | Generated tokens/s | First token P99 | Inter-token latency | Cost per 1M tokens |
| --- | --- | --- | --- | --- |
| 2 per s | 248 | 0.41 s | 26 ms | $0.42 |
| **4 per s** | **483** | **0.65 s** | **38 ms** | **$0.22** |
| 8 per s | 706 | 7.91 s | 144 ms | $0.15 |
| 16 per s | 752 | 18.34 s | 142 ms | $0.14 |

**Safe capacity is about 4 requests per second.** At 8 the server falls behind and the wait for a first token jumps. Details and limits: [bench/results.md](bench/results.md).

## Test plan

**6 of 15 tests are done.** They fall into six categories:

| Category | Question | Progress | Status |
| --- | --- | --- | --- |
| 📊 **Capacity** | How much can one GPU take? | 2 of 2 | ✅ Done |
| 🔀 **Scaling out** | Do more copies help, and who gets which request? | 3 of 5 | 🔄 In progress |
| 🧩 **Splitting** | Can several GPUs share one model? | 0 of 2 | 📝 One ready to run |
| 💾 **Caching** | Can the server avoid doing work twice? | 0 of 2 | 📝 One ready to run |
| 🎯 **Quality** | Are the answers still good? | 1 of 1 | ✅ Done |
| ⚙️ **Engine and output** | Is there a better way to produce tokens? | 0 of 3 | 📝 One ready to run |

Test status: ✅ done, 📝 written but not run, 💡 planned, not written yet.

| Category | Test | GPUs | Status | Result or question |
| --- | --- | --- | --- | --- |
| 📊 Capacity | [Baseline](bench/results.md) | 1 | ✅ Done | Safe at about 4 requests per second, behind at 8 |
| 📊 Capacity | 1. [Burst](tests/01-burst/README.md) | 1 | ✅ Done | A queue limit of 80 raised answers in time from 23 to 87 of 600; with AWQ, 110 |
| 🔀 Scaling out | [Autoscaling check](docs/runbook-macos.md) (step 10) | 1 | ✅ Done | KEDA asked for a second copy; with one GPU it stayed `Pending` |
| 🔀 Scaling out | 3. [One GPU against two](tests/03-two-gpu/README.md) | 2 | ✅ Done | In a rush, answers in time rose from 3.7% to 8.8% |
| 🔀 Scaling out | 4. [AWQ overflow routing](tests/04-routing/README.md) | 2 | ✅ Done | 99.8% in time against 88.0% at 4 requests per second, mostly from the retry |
| 🔀 Scaling out | 7. Cache-aware routing | 2 | 💡 Planned | Does it beat round robin? |
| 🔀 Scaling out | 13. Autoscaling with a free GPU | 2 | 💡 Planned | How long until the second copy helps? |
| 🧩 Splitting | 5. [Qwen4 on two GPUs](tests/05-qwen4-two-gpu/README.md) | 2 | 📝 Ready | Can one larger model beat two copies of a small one? |
| 🧩 Splitting | 12. Three ways to use two GPUs | 2 | 💡 Planned | Copies, tensor parallel or pipeline parallel? |
| 💾 Caching | 6. [Prefix caching](tests/06-prefix-caching/README.md) | 1 | 📝 Ready | What does a shared prompt start save? |
| 💾 Caching | 9. KV cache offload | 1 | 💡 Planned | Does CPU memory help returning users? |
| 🎯 Quality | 2. [Original against AWQ](tests/02-quality/README.md) | 1 | ✅ Done | GSM8K maths score: 84.9% original, 83.4% AWQ |
| ⚙️ Engine and output | 8. [Speculative decoding](tests/08-speculative-decoding/README.md) | 1 | 📝 Ready | At how many users does it stop helping? |
| ⚙️ Engine and output | 10. vLLM or SGLang | 1 | 💡 Planned | Which suits this workload? |
| ⚙️ Engine and output | 11. JSON output | 1 | 💡 Planned | What does a guaranteed format cost? |

Next: tests 6 and 8 on one GPU, then 5, 12, 7 and 13 on two, then 9, 10 and 11. Settings and reasons: [tests/README.md](tests/README.md).

## Requirements

- A GPU **VM** (not a container) with Ubuntu 22.04, 1 GPU with 24 GB VRAM or more, 100 GB disk and SSH access. Standard Vast.ai instances are containers and usually cannot run k3s and the GPU Operator.
- An SSH key pair on your laptop.
- Qwen2.5-7B-Instruct is open and needs no Hugging Face token. Gated models such as Llama need a token.

## Quick start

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

6. Import `observability/dashboards/vllm-overview.json` into Grafana.
7. Run the load test (Step 9) and record results in `bench/results.md`.
8. Install KEDA (Step 10), then `kubectl apply -f k8s/vllm-scaledobject.yaml`.

## Layout

```
setup.sh                          steps 2-4: driver check, k3s, Helm, GPU Operator
k8s/vllm.yaml                     PVC, Deployment and Service for vLLM
k8s/vllm-servicemonitor.yaml      Prometheus scrape config for vLLM
k8s/vllm-scaledobject.yaml        KEDA autoscaling on queue depth
observability/dashboards/         exported Grafana dashboard JSON
bench/results.md                  rate vs latency vs cost per 1M tokens
docs/                             the guide, the runbook and images
```

## Screenshots

From the Grafana dashboard, covering the load tests of 12 December 2026.

<details open>
<summary><b>Queue and KV cache</b></summary>

![Requests running and waiting, and KV cache used](docs/images/dashboard-capacity.png)

With 600 long requests, about 75 ran at once, up to about 500 waited, and the KV cache was full.

</details>

<details>
<summary><b>GPU</b></summary>

![GPU busy, memory, temperature and power](docs/images/dashboard-gpu.png)

Under load the GPU reached 100% busy, about 350 W and 75 °C. The Xid panel shows no data.

</details>

<details>
<summary><b>Tokens per second</b></summary>

![Input and output tokens per second](docs/images/dashboard-tokens.png)

</details>

<details>
<summary><b>Autoscaling on one GPU</b></summary>

KEDA asked for a second vLLM pod, and the scheduler could not place it:

![Terminal output: one vLLM pod Running, a second Pending with FailedScheduling, insufficient nvidia.com/gpu](docs/images/terminal-pending.png)

</details>

## Documentation

- [Step-by-step guide](docs/gpu-inference-on-kubernetes-guide.md): the original plan, from renting the VM to shutting it down.
- [macOS runbook](docs/runbook-macos.md): the commands you type on a MacBook, with the problems hit and how each was fixed.
- [When one GPU is not enough](docs/blog-when-one-gpu-is-not-enough.md): queue limits, AWQ and a second GPU under a rush of requests.
- [Distributed inference learning plan](docs/distributed-inference-learning-plan.md): how GPUs share one model, with five labs that run on a laptop.
- [Inference engineering learning plan](docs/inference-engineering-learning-plan.md): batching, caching, speculative decoding, engines, cost and interview practice, with five more labs.
- [Benchmark results](bench/results.md): the table above, with limits.
- [GPU test records](tests/README.md): commands, reasons, outputs and results. Overview: [test plan](#test-plan).

## Cost control

GPU billing runs while the instance exists. Before you destroy it, push this repo, export Grafana dashboards to `observability/dashboards/` and save benchmark screenshots. Delete the instance (not just stop it) so storage billing ends too.

## Findings

One RTX 3090 serving Qwen2.5-7B-Instruct kept up with 4 requests per second (512 tokens in, 128 out) at about $0.22 per million generated tokens, and fell behind at 8. Under a longer queue, KEDA asked for a second pod; with one GPU it stayed `Pending`.

Known limits: one short run per rate, the load tester ran inside the server's pod (no network delay), and the vLLM image was not pinned to a version.

A later round of tests with two RTX 3090s: under a rush of requests, a queue limit helped most, AWQ answered more in time for a small quality cost, and sending refused requests to the second GPU helped at light overload. See [When one GPU is not enough](docs/blog-when-one-gpu-is-not-enough.md).

## Contributing

Corrections and improvements are welcome, especially for Linux and Windows laptops, other GPUs, and newer tool versions. Open an issue describing what you tried, or send a pull request with the commands and the fix.

## Acknowledgements

Built on [k3s](https://k3s.io), [vLLM](https://github.com/vllm-project/vllm), the [NVIDIA GPU Operator](https://github.com/NVIDIA/gpu-operator), [Prometheus](https://prometheus.io), [Grafana](https://grafana.com) and [KEDA](https://keda.sh), with the model [Qwen2.5-7B-Instruct](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct).
