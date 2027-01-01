# Test 5: Qwen4 35B A3B, one model split across two GPUs

Tests 3 and 4 ran a complete model on each GPU. This test runs **one** larger model across both (tensor parallelism).
Manifest: [vllm-qwen4.yaml](../../k8s/vllm-qwen4.yaml).

Status (2026-12-30): planned, not run.

## Questions

1. Does Qwen4 35B A3B run on two RTX 3090s with the standard vLLM image?
2. How does it compare with two copies of Qwen2.5-7B on the same two GPUs, in speed and in GSM8K score?
3. How much does speculative decoding help?
4. Does the official 8-bit version fit too?

## Why this setup

- **Two GPUs, not three:** the model has 16 attention heads, and vLLM needs that number to divide evenly by the number of GPUs. 16 divides by 2 and 4, not by 3.
- **4-bit first:** [Avesed/Qwen4-35B-A3B-INT4-W4A16](https://huggingface.co/Avesed/Qwen4-35B-A3B-INT4-W4A16) (AWQ, Apache 2.0). Its author measured it on two RTX 3090s: 12 GiB of weights per GPU, about 125 tokens/s for one user, about 180 with speculative decoding. It is one person's upload, not an official Qwen release.
- **8-bit second:** [Qwen/Qwen4-35B-A3B-FP8](https://huggingface.co/Qwen/Qwen4-35B-A3B-FP8) is official, but we found no report of it on two RTX 3090s. About 20 GB of weights per GPU leaves little room.
- **KV cache left at full precision:** a [vLLM issue](https://github.com/vllm-project/vllm/issues/74381) reports worse long coding answers with an FP8 KV cache on RTX 3090s.
- **Text only, 32K context:** saves GPU memory.

## Machine

A **VM** (not a container), Ubuntu 22.04, with:

- 2x RTX 3090 (24 GB each)
- 64 GB of RAM or more: the model's author reports about 35 GB used by the server
- 250 GB of disk
- a fast download: the first model is 47 GB and the image about 10 GB

The last such machine cost $0.638 per hour. Set a spending limit before starting.

## Commands

### 1. Set up the machine

Follow **Setup** and, for the graphs, **Monitoring** in [tests/README.md](../README.md). The new files must be on the VM: push them first, or copy them with `scp`.

Then check the memory, the disk and how the GPUs are connected:

```bash
cd ~/ai-inference && export KUBECONFIG=$HOME/.kube/config
free -g | head -2
df -h /
nvidia-smi topo -m
kubectl describe node | grep -i "nvidia.com/gpu"
```

Go on only if `nvidia.com/gpu` shows 2 and at least 40 GB of RAM is available.

Output: not captured yet.

### 2. Start the 4-bit model

It needs both GPUs, so stop anything else that uses one. `--ignore-not-found` avoids an error on a new machine.

```bash
kubectl delete scaledobject --all 2>/dev/null
kubectl delete deploy vllm vllm-awq --ignore-not-found
kubectl apply -f k8s/vllm-qwen4.yaml
kubectl rollout status deploy/vllm-qwen4 --timeout=50m
```

In a second SSH session, watch it start:

```bash
export KUBECONFIG=$HOME/.kube/config
kubectl logs -f deploy/vllm-qwen4
```

Output: not captured yet.

### 3. Check that it works on both GPUs

```bash
export QWEN4=http://$(kubectl get svc vllm-qwen4 -o jsonpath='{.spec.clusterIP}'):8000
export MODEL=Avesed/Qwen4-35B-A3B-INT4-W4A16
curl -s $QWEN4/v1/chat/completions -H 'Content-Type: application/json' \
  -d "{\"model\":\"$MODEL\",\"messages\":[{\"role\":\"user\",\"content\":\"What is 17 * 23? Answer with the number.\"}],\"max_tokens\":4000}"; echo
nvidia-smi --query-gpu=index,memory.used,memory.total --format=csv
kubectl logs deploy/vllm-qwen4 | grep -iE "KV cache size|maximum concurrency|model loading took"
```

Pass: the answer is 391 and both GPUs use a similar amount of memory. Note the KV cache size.

Output: not captured yet.

### 4. Load test

The same load as the two-copy run in Test 3, so the two can be compared.

```bash
OUT=bench/qwen4-results/$(date +%Y%m%d-%H%M%S)-int4 && mkdir -p $OUT
for rate in 4 8 12 16; do
  python3 bench/routing-load.py --url $QWEN4 --model $MODEL --requests 600 --rate $rate --out $OUT/rate-$rate.json
  sleep 20
done
```

To compare with (two copies of Qwen2.5-7B, queue limit 20 each, [2026-12-27](../../bench/routing-results/20261227-051949-two-original/summary.md)):

| Rate/s | Two copies of 7B, in time | Qwen4 split across two GPUs, in time |
| --- | --- | --- |
| 4 | 88.0% | |
| 8 | 51.2% | |
| 12 | 35.3% | |
| 16 | 26.7% | |

The prompts are the same words, but each model counts tokens its own way, so check `prompt_tokens` in the results. The vLLM version also differs (0.35.0 then, 0.36.0 now).

Output: not captured yet.

### 5. GSM8K

Install lm-eval as in [Test 2](../02-quality/README.md), then try 20 questions:

```bash
~/lmeval/bin/python -m lm_eval run --model local-chat-completions \
  --model_args model=$MODEL,base_url=$QWEN4/v1/chat/completions,tokenizer_backend=None,num_concurrent=16,max_gen_toks=8192 \
  --tasks gsm8k --apply_chat_template --limit 20 \
  --output_path bench/gsm8k-trial --log_samples
```

If the answers look complete, run it again without `--limit 20` and with `--output_path bench/gsm8k-results`.

`max_gen_toks` is 8192 instead of 1024 because Qwen4 thinks before it answers, and those tokens count. That makes this a comparison of the models as people would use them, not at equal answer length.

Our earlier scores: Qwen2.5-7B 84.9%, its AWQ version 83.4%.

Output: not captured yet.

### 6. Speculative decoding

The model guesses the next tokens and checks them together. It should help most with few users.

First, measure one user without it:

```bash
python3 bench/routing-load.py --url $QWEN4 --model $MODEL --requests 10 --rate 0.1 --out $OUT/one-user.json
```

Turn it on and wait for the restart:

```bash
sed 's/#MTP //' k8s/vllm-qwen4.yaml | kubectl apply -f -
kubectl rollout status deploy/vllm-qwen4 --timeout=50m
```

Then repeat the one-user command and step 4, with `-int4-mtp` in the folder name instead of `-int4`.

Output: not captured yet.

### 7. Official 8-bit version (may not fit)

A 60 GB download. Only the model name and its pinned version change.

```bash
sed -e 's|Avesed/Qwen4-35B-A3B-INT4-W4A16|Qwen/Qwen4-35B-A3B-FP8|' \
    -e 's|884221765326a0002c6137dab4b945c0fe9fc539|96ea0a8503cae69ab63ba4710bce595e50d2998e|' \
    k8s/vllm-qwen4.yaml | kubectl apply -f -
kubectl rollout status deploy/vllm-qwen4 --timeout=50m
export MODEL=Qwen/Qwen4-35B-A3B-FP8
```

If it starts, repeat steps 3 to 5 with `-fp8` in the folder name. If it runs out of memory, that is the result: write down the message, then try once with `--max-model-len=8192` and `--gpu-memory-utilization=0.95`.

Output: not captured yet.

### 8. Save the results and destroy the VM

On the laptop (PowerShell, in the repo folder):

```powershell
scp -r -P <PORT> "root@<VM_IP>:ai-inference/bench/qwen4-results" bench
scp -r -P <PORT> "root@<VM_IP>:ai-inference/bench/gsm8k-results" bench
```

Check that the files arrived, then **delete** the VM. Stopping it is not enough: billing goes on.

## If two GPUs are not enough

| What happens | What to do |
| --- | --- |
| `Insufficient space in /dev/shm` | The shared memory setting is missing; the manifest sets 4 GB, vLLM needs at least 160 MB |
| Out of GPU memory on start | `--max-model-len=16384`, then `8192` |
| Out of GPU memory under load | `--gpu-memory-utilization=0.85` |
| Pod killed, `OOMKilled` or exit code 137 | Not enough normal RAM: rent a machine with more, not more GPUs |
| Hangs while the GPUs connect | Add `--disable-custom-all-reduce` |
| The 4-bit model works but is too slow under load | **4 GPUs**: `replicas: 2`, so two pods with 2 GPUs each |
| The 8-bit model does not fit | **4 GPUs** with `--tensor-parallel-size=4` and `nvidia.com/gpu: 4`, or stay with 4-bit |

**Do not rent three GPUs.** `--tensor-parallel-size=3` cannot work with this model. vLLM's other way of splitting, `--pipeline-parallel-size=3`, is not listed as supported for Qwen4.

In a [test on four RTX A5000s](https://github.com/vllm-project/vllm/issues/72030) (24 GB, same GPU generation), two pairs served about twice as much as one model split across all four at 32 users. So if the 4-bit model fits on two, use further GPUs for a second copy.

## Results

Not run yet.
