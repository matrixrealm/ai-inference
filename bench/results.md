# Benchmark results

Fill this in after Step 9 of the guide.

## Setup

| Item | Value |
| --- | --- |
| GPU | RTX 3090 24 GB |
| Provider and price per hour | Vast.ai, $0.378 |
| Model | Qwen/Qwen2.5-7B-Instruct |
| vLLM version (pinned tag) | 0.35.0 (run from the `latest` tag, not pinned) |
| Date | 2026-12-12 |

## Command

```bash
kubectl exec -it deploy/vllm -- vllm bench serve \
  --model Qwen/Qwen2.5-7B-Instruct \
  --dataset-name random --random-input-len 512 --random-output-len 128 \
  --num-prompts 200 --request-rate <RATE>
```

## Rate versus latency and cost

| Request rate | Generated tokens/s | TTFT p99 (s) | Inter-token latency (ms) | Cost per 1M tokens ($) |
| --- | --- | --- | --- | --- |
| 2 | 248 | 0.41 | 26 | 0.42 |
| 4 | 483 | 0.65 | 38 | 0.22 |
| 8 | 706 | 7.91 | 144 | 0.15 |
| 16 | 752 | 18.34 | 142 | 0.14 |

Cost per 1M generated tokens = (GPU price per hour / (generated tokens per second x 3600)) x 1,000,000

## Prefix caching

Compare a run with one shared 2,000+ token system prompt against a run with unique prompts: prefix cache hit rate and TTFT for each.

## Findings

Where latency begins to climb (the safe capacity): between 4 and 8 requests per second. At 4 the server kept up (3.77 completed per second, P99 time to first token 0.65 s). At 8 it completed only 5.51 per second and P99 rose to 7.9 s. The most it completed was about 5.9 per second.

The inter-token latency column is the mean. 200 requests per run, all succeeded except 1 at rate 2 (cause not checked). Limits: one short run per rate, and the tester ran inside the server's pod (no network delay). The prefix cache hit rate in Prometheus was 0, so caching did not flatter any run.
