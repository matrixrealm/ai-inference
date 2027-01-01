# Learning plan: distributed inference

How several GPUs serve one model, what they exchange, and what has to stay in sync. Each module has something to read, something to run and questions to answer.

It also prepares for parts of two NVIDIA exams: **NCP-GENL** (Generative AI LLMs) and **NCP-AIO** (AI Operations). See [Exam coverage](#exam-coverage) for what it leaves out.

**Part 2:** [inference engineering](inference-engineering-learning-plan.md) continues with modules 9 to 16: batching, caching, faster decoding, engines, cost and interview practice.

## The most important idea first

**In inference, the GPUs do not keep parameters in sync, because parameters never change.** The weights are loaded once and only read.

| | Inference, split model | Inference, copies | Training |
| --- | --- | --- | --- |
| What each GPU holds | A different part of the weights | The same full weights | The same full weights (DDP) |
| Do weights change? | No | No | Yes, every step |
| What GPUs exchange | Partial results, at every layer | Nothing | Gradients, every step |
| What must match | Same model version, same requests in the same order | Same model version | Starting weights and every update |
| What goes wrong otherwise | Wrong answers or a hang | Different answers from different copies | The copies become different models |

So there are two separate subjects: **exchanging results** (modules 1 to 4) and **syncing parameters** (module 5). The exam asks about both.

## Progress

| # | Module | Where | GPU cost | Done |
| --- | --- | --- | --- | --- |
| 1 | How GPUs exchange data | Laptop | None | |
| 2 | Tensor parallelism | Laptop | None | |
| 3 | Attention heads and the KV cache | Laptop | None | |
| 4 | Pipeline parallelism, and choosing a method | Laptop | None | |
| 5 | Keeping parameters in sync (training) | Laptop | None | |
| 6 | The same ideas on two real GPUs | VM | 2x RTX 3090 | |
| 7 | Finding bottlenecks and failures | VM | Same session as 6 | |
| 8 | Beyond one machine | Reading | None | |

Finish 1 to 5 before renting anything. Do 6 and 7 in the same rental as [Test 5](../tests/05-qwen4-two-gpu/README.md).

## Setup for modules 1 to 5

The labs start **two processes on the laptop that act as two GPUs**. They need Python and PyTorch (`pip install torch`), no GPU. Checked on Windows with Python 3.11 and PyTorch 2.11 (CPU).

```powershell
cd labs/distributed
python lab1_collectives.py
```

For every lab: read the file, **write down what you expect**, run it, then explain any difference.

---

## Module 1: How GPUs exchange data

**Learn**

- **Rank:** the number of one process (0, 1, ...). **World size:** how many there are.
- **Collective:** an exchange that every rank takes part in. If one rank does not call it, the others wait forever.
- **NCCL:** NVIDIA's library for these exchanges between GPUs. The labs use `gloo`, which does the same through normal memory.

| Operation | Result | Used for |
| --- | --- | --- |
| broadcast | Everyone gets rank 0's data | Sharing starting weights |
| all_reduce | Everyone gets the sum | Tensor parallelism, averaging gradients |
| all_gather | Everyone gets all the pieces | Joining split outputs |
| send / recv | One rank to one other | Pipeline parallelism, moving a KV cache |

**Do:** run `lab1_collectives.py`. Then put `if rank == 0:` in front of `dist.all_reduce(x)`, so that only GPU 0 calls it, and watch it hang (Ctrl+C to stop). This is what a stuck multi-GPU server looks like.

**Read:** [PyTorch distributed communication](https://docs.pytorch.org/docs/stable/distributed.html), collective functions only.

**Check yourself**

1. Two GPUs hold `[1, 2]` and `[3, 4]`. What does each have after all_reduce? After all_gather?
2. Why does one missing call stop every GPU?

<details><summary>Answers</summary>

1. all_reduce: both have `[4, 6]`. all_gather: both have `[1, 2, 3, 4]`.
2. A collective finishes only when every rank has contributed its part.

</details>

---

## Module 2: Tensor parallelism

**Learn**

- Each layer is cut, so **every GPU works on every layer** and holds part of its weights.
- **Column split**, then **row split**: the first matrix is cut by columns, the second by rows. Only one all_reduce is needed after the pair.
- A standard transformer layer needs about two all_reduces: one after attention, one after the feed-forward part.
- vLLM: `--tensor-parallel-size=2`.

**Do:** run `lab2_tensor_parallel.py`. Look for three things:

1. Before the all_reduce the answer is wrong; after it, it matches one GPU (tiny rounding differences are normal).
2. `weights changed: False`. Nothing needed syncing.
3. 2,048 bytes were sent, against 4.2 MB of weights held. Results travel, weights do not.

Then change `SIZE` to 1024. What happens to the bytes sent and to the weights held? Predict first.

**Work it out:** Qwen2.5-7B has 28 layers and 3,584 numbers per token (2 bytes each). With two all_reduces per layer, how much data does each token add?

<details><summary>Answer</summary>

28 x 2 x 3,584 x 2 = 401,408 bytes, about 0.4 MB per token. Reading prompts at 8,000 tokens per second, that is about 3.2 GB/s. This is why the link between GPUs matters most for long prompts.

</details>

**Read:** [vLLM parallelism and scaling](https://docs.vllm.ai/en/latest/serving/parallelism_scaling.html); [Megatron-LM paper](https://arxiv.org/abs/1909.08053), section 3.

---

## Module 3: Attention heads and the KV cache

**Learn**

- Attention is cut by **whole heads**. Heads must divide evenly: 16 heads work on 2 or 4 GPUs, not on 3.
- **Each GPU keeps the KV cache of its own heads.** The caches are different and are never synced.
- That is why a second GPU gives more room for users: weights and cache are both shared out.
- Every GPU must process the same requests in the same order, so one scheduler decides and tells all of them.

**Do:** run `lab3_attention_kv_cache.py`. Each GPU's cache has 2 heads instead of 4, and the answers still match. Then set `GPUS = 3` in `common.py`, find the line `4 heads cannot be shared equally by 3 GPUs` in the output, and set it back.

**Work it out:** Qwen2.5-7B has 28 layers, 4 key/value heads and 128 numbers per head. How large is the KV cache per token at 2 bytes per number? And per GPU when split across two?

<details><summary>Answer</summary>

28 x 2 (key and value) x 4 x 128 x 2 bytes = 57,344 bytes, about 57 KB per token. Split across two GPUs: about 29 KB each. An 8,192-token conversation needs about 470 MB in total.

</details>

**Connect it to your results:** in the first load test, about 75 requests ran at once and the KV cache was full. Explain why in two sentences.

**Read:** [vLLM paper (PagedAttention)](https://arxiv.org/abs/2309.06180), sections 1 to 4.

---

## Module 4: Pipeline parallelism, and choosing a method

**Learn**

- The model is cut **between layers**: GPU 0 runs the first half, GPU 1 the second.
- Far less traffic: one send per boundary instead of two exchanges per layer.
- One request is not faster, because the GPUs take turns. Throughput comes from keeping several batches in flight.
- vLLM: `--pipeline-parallel-size=2`.

**Do:** run `lab4_pipeline_parallel.py`. Then draw a timeline for three requests: when is each GPU busy, and when is it waiting?

**How to choose**

| Situation | Method |
| --- | --- |
| The model fits on one GPU and you need more traffic | **Copies** (data parallelism) |
| The model does not fit on one GPU | **Tensor parallelism** inside one machine |
| It does not fit in one machine | Tensor parallelism inside each, **pipeline** between them |
| The GPU count does not divide the heads, or links are slow | **Pipeline**, if the model supports it |
| Very large mixture-of-experts model | **Expert parallelism**: each GPU holds some experts |

You have already measured copies in [Test 3](../tests/03-two-gpu/README.md).

**Check yourself:** you have four GPUs and a model that fits on two. Do you split it across four, or run two copies on two each?

<details><summary>Answer</summary>

For many users, usually two copies: each request involves fewer exchanges. Splitting across four gives one large KV cache, which can suit very long prompts. Measure both.

</details>

---

## Module 5: Keeping parameters in sync

This is **training**, where weights change at every step.

**Learn**

- **DDP** (distributed data parallel): every GPU has the full model and different data. Start with the same weights, then average the gradients at each step. Equal weights plus equal updates stay equal.
- **FSDP:** each GPU stores only part of the weights and gathers the rest when needed. For models too large to copy.
- **Gradient accumulation:** add up several small batches before one update, when a large batch does not fit.
- **Mixed precision:** calculate in FP16/BF16 to save memory and time.

**Do:** run `lab5_training_sync.py` and find these results:

| Step | Gap between the two copies |
| --- | --- |
| Different starting weights | Large |
| After broadcast | 0 |
| Training without syncing | Large again: two different models |
| Averaging gradients by hand | 0 |
| PyTorch DDP | 0: it does the same for you |

The last line matters most: two GPUs with half the data each gave the same model as one GPU with all of it.

Then:

1. Average the **weights** once at the end instead of the gradients at every step. Is the result the same as one GPU?
2. Add gradient accumulation: split each GPU's data in two, call `backward()` on each half (divide each loss by 2), then update once. The result should match the original.

<details><summary>Answers</summary>

1. No. The copies agree with each other after averaging, but the model differs from the one-GPU result, because each copy had already moved in its own direction.
2. Yes, apart from tiny rounding differences. It uses less memory per step and takes more steps to calculate.

</details>

**What does need to match in inference?**

- **Model version:** pin `--revision`, as [vllm-qwen4.yaml](../k8s/vllm-qwen4.yaml) does, so every pod loads the same files.
- **Settings:** same precision, context length and chat template in every copy.
- **Updates:** during a rolling update, old and new copies answer side by side. Decide whether that is acceptable.
- **Not the KV cache:** each copy has its own. That is why sending a user back to the same copy can be faster.

**Read:** [DDP tutorial](https://docs.pytorch.org/tutorials/intermediate/ddp_tutorial.html); [FSDP tutorial](https://docs.pytorch.org/tutorials/intermediate/FSDP_tutorial.html).

---

## Module 6: The same ideas on two real GPUs

Use the VM from [Test 5](../tests/05-qwen4-two-gpu/README.md). The commands below have not been run yet: record the output as in the other tests.

**6a. How are the GPUs connected?**

```bash
nvidia-smi topo -m
```

`NV#` means NVLink. `PIX`, `PHB`, `NODE` and `SYS` are PCIe paths, from closer to further apart.

**6b. Run the labs with NCCL.** Do this before starting vLLM, or remove vLLM first.

```bash
cd ~/ai-inference && export KUBECONFIG=$HOME/.kube/config
kubectl apply -f labs/distributed/pod.yaml
kubectl wait --for=condition=Ready pod/labs --timeout=20m
kubectl cp labs/distributed labs:/tmp/labs
kubectl exec labs -- bash -c "cd /tmp/labs && python3 lab2_tensor_parallel.py"
kubectl delete pod labs
```

In the `NCCL INFO` lines, find which path it chose between the GPUs.

**6c. Compare three ways to use two GPUs** with the same small model, Qwen2.5-7B. This is Test 12 in the [test list](../tests/README.md):

| Setup | How | Expect |
| --- | --- | --- |
| Two copies | Already measured in Test 3 and 4 | Most requests served |
| Tensor parallel | `--tensor-parallel-size=2`, 2 GPUs in one pod | Fastest single answer |
| Pipeline parallel | `--pipeline-parallel-size=2`, 2 GPUs in one pod | Least traffic, no faster for one user |

These are predictions. Tensor parallelism may help one user and still lose with many: over PCIe, [one published test](https://www.systemdesign.academy/llm-inference-interview-questions) on two RTX 4090s found one user 1.70 times faster, but the total at 64 users only 0.79 times that of a single card. Measure one user first, then the rates 4, 8, 12 and 16 with [routing-load.py](../bench/routing-load.py).

**6d. Run Test 5:** a model that needs the split.

---

## Module 7: Finding bottlenecks and failures

**Watch the traffic between GPUs** while a load test runs. The `rxpci` and `txpci` columns are MB/s over PCIe:

```bash
nvidia-smi dmon -s ut
```

Compare long prompts with short ones, and tensor with pipeline parallelism. Does it match your calculation from module 2?

**Break it on purpose**

| Do this | Learn this |
| --- | --- |
| Set the `/dev/shm` size to 64Mi | How vLLM fails when its processes cannot talk |
| Set `--tensor-parallel-size=3` | The error for heads that do not divide |
| Ask for 2 GPUs while another pod uses one | A pod stuck in `Pending` |
| Kill one GPU's worker process in the pod | Whether the whole server stops: **a split model is only as reliable as its weakest GPU** |

For each, write down the symptom, the log line that explained it, and the fix.

**Profile:** record a short run with the [vLLM profiler](https://docs.vllm.ai/en/latest/contributing/profiling.html) and find how much time goes to calculation and how much to communication. For the exam, also learn what [Nsight Systems](https://docs.nvidia.com/nsight-systems/UserGuide/index.html) shows.

---

## Module 8: Beyond one machine

Reading only; you do not need to rent this.

| Topic | Know this |
| --- | --- |
| NVLink and NVSwitch | Fast links inside a server. Fabric Manager is the service that sets up NVSwitch |
| InfiniBand and RoCE | Fast networks between servers |
| RDMA and GPUDirect | Data moves between machines without passing through the CPU |
| Magnum IO | NVIDIA's name for its data-movement software, NCCL and GPUDirect included |
| Expert parallelism | Spreading a mixture-of-experts model's experts across GPUs |
| Disaggregated serving | Some GPUs read prompts, others write answers; the KV cache is sent between them |
| LeaderWorkerSet | Kubernetes object that starts and restarts a multi-machine group together |
| MIG | The opposite: cutting one large GPU into several small ones |

**Read:** [NCCL user guide](https://docs.nvidia.com/deeplearning/nccl/user-guide/docs/index.html); [vLLM disaggregated prefilling](https://docs.vllm.ai/en/latest/features/disagg_prefill.html); [LeaderWorkerSet](https://lws.sigs.k8s.io/docs/).

**Exercise:** on one page, design hosting for Kimi K3.1 Pro on one server with eight B300 GPUs. Which method, which links, what fails first, and what do you monitor?

---

## Exam coverage

Objective numbers are from NVIDIA's [NCP-GENL study guide](https://dam-cdn.nvd.orangelogic.com/AssetLink/a38r3688v26wf6u414c64805b8i6awa3.pdf).

| NCP-GENL objective | Module | Covered |
| --- | --- | --- |
| 7.1 Multi-GPU setups: DDP, FSDP, model, pipeline, tensor, data, sequence, expert parallelism | 2, 4, 5, 8 | Mostly. Sequence parallelism is not here; FSDP is reading only |
| 7.2 Mixed precision, batch and memory management | 3, 5 | Partly |
| 7.3 Distributing attention, gradient accumulation | 3, 5 | Yes |
| 7.4 Finding bottlenecks with CUDA profiling | 7 | Partly: Nsight needs its own practice |
| 4.6 Optimization methods, KV caching | 3 | Partly |
| 8.3 Serving on Kubernetes, live monitoring | 6 | Yes, with the earlier tests |
| 9.2 Logs, errors, root causes | 7 | Yes |

The GPU acceleration domain (7.x) is **14%** of NCP-GENL. This plan covers most of it and touches three others. It does **not** cover fine-tuning (13%), prompt engineering (13%), data preparation (9%), most of model optimization (17%), LLM architecture beyond attention, or safety.

For NCP-AIO it gives background on Fabric Manager, Magnum IO, MIG and Kubernetes. It does not cover Slurm, Base Command Manager or Run:ai.

## You are done when you can explain, without notes

1. Why inference does not sync parameters, and what it exchanges instead.
2. Why a split model gives the same answer as one GPU.
3. Why three GPUs do not work for a model with 16 heads.
4. When to use copies, tensor, pipeline and expert parallelism.
5. How DDP keeps two copies equal, and what happens without it.
6. What a hang means in a multi-GPU server, and where to look first.
