# Benchmark results

Fill this in after Step 9 of the guide.

## Setup

| Item | Value |
| --- | --- |
| GPU | |
| Provider and price per hour | |
| Model | Qwen/Qwen2.5-7B-Instruct |
| vLLM version (pinned tag) | |
| Date | |

## Command

```bash
kubectl exec -it deploy/vllm -- vllm bench serve \
  --model Qwen/Qwen2.5-7B-Instruct \
  --dataset-name random --random-input-len 512 --random-output-len 128 \
  --num-prompts 200 --request-rate <RATE>
```

## Rate versus latency and cost

| Request rate | Generated tokens/s | TTFT p95 (s) | Inter-token latency (ms) | Cost per 1M tokens ($) |
| --- | --- | --- | --- | --- |
| 2 | | | | |
| 4 | | | | |
| 8 | | | | |
| 16 | | | | |

Cost per 1M generated tokens = (GPU price per hour / (generated tokens per second x 3600)) x 1,000,000

## Prefix caching

Compare a run with one shared 2,000+ token system prompt against a run with unique prompts: prefix cache hit rate and TTFT for each.

## Findings

Where latency begins to climb (the safe capacity):
