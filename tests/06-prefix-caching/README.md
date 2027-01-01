# Test 6: prefix caching on one GPU

Many apps start every request with the same long text. This test measures what the server saves by reusing that work, and what breaks the reuse.
Script: [prefix-test.sh](../../bench/prefix-test.sh).

Status (2026-12-31): written, not run on a GPU. The scripts were tried on a laptop against a stand-in server.

## Questions

1. How much sooner does the first token arrive when 2,000 tokens are shared?
2. Does it raise the rate that one GPU can handle?
3. What happens when the date is at the top of the prompt instead of the end?
4. Does caching slow down requests that share nothing?

## Why this setup

| Choice | Why |
| --- | --- |
| About 2,000 shared tokens and a 50-word question | Like an assistant with long instructions |
| 2, 4 and 8 requests per second | Below, at and above the safe rate in the [baseline](../../bench/results.md) |
| 200 requests per run, 128 tokens per answer | The same count and answer length as the baseline. Prompts are longer here, so do not compare the numbers directly |
| The same arrival times in every setup | Only the setting changes |
| New random text for every run | Nothing left in the cache from the run before |
| vLLM 0.35.0, Qwen2.5-7B | The same as Tests 1 to 4 |

Five setups, each at three rates:

| Cache | Prompts | Shows |
| --- | --- | --- |
| Off | `shared` | The cost without caching |
| On | `shared` | The saving |
| On | `unique` | Whether caching costs anything when nothing repeats |
| On | `date-first` | A changing line at the top |
| On | `date-last` | The same line after the shared text |

**Write down your prediction first:** which setups will have a cached share near 0%, and which near 100%?

## Machine

A VM with one RTX 3090, set up as in [tests/README.md](../README.md). The test should take about half an hour after the model is downloaded. This is an estimate.

## Commands (VM, inside tmux)

1. Get the new files and run a quick trial. If the error is that another model uses the GPU, the message says what to remove.

```bash
cd ~/ai-inference && git pull && export KUBECONFIG=$HOME/.kube/config
RATES=2 REQUESTS=20 bash bench/prefix-test.sh
```

Pass: a table with five rows and 0 in the `Failed` column.

Output: not captured yet.

2. The full test:

```bash
bash bench/prefix-test.sh
```

Output: not captured yet.

## Reading the table

- **Cached:** share of prompt tokens found in the cache, from vLLM's own counters. With the cache off it shows `-` or 0%.
- **First token:** measured from when the request was due, so waiting in the queue counts.
- **Prompt tokens:** the real average. Check it is similar in all setups.

Caching shortens the reading of the prompt, not the writing of the answer. If the first token improves and the whole answer hardly does, that is why.

## Results

Not run yet.

## Limits

- Random words, so this measures speed, not answer quality.
- One shared text. Real apps have several, which compete for the same memory.
- One run per setting: small differences could be chance.
