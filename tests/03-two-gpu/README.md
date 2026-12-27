# Test 3: original model, one GPU against two

600 requests at 20 per second, with a queue limit so high that it has no effect.
Script: [routing-test.sh](../../bench/routing-test.sh). Compare these two runs with each other only:
the prompts differ from Test 1.

Status (2026-12-27): done. In time: 3.7% on one GPU, 8.8% on two.

## Why this test

One GPU could not keep up in Test 1. This shows what a second GPU buys, and gives the baseline that routing (Test 4) has to be judged against.

- **`original`, then `two-original`:** same model and load, one copy against two.
- **`LIMIT=100000`:** so high that nothing is rejected, so only the GPU count differs.
- **`RATES=20`:** the same arrival rate as Test 1.

## Commands (VM, inside tmux)

1. One GPU. The script sets up the model server itself, sends 600 requests, prints a result table and then puts the normal setup back.

```bash
cd ~/ai-inference && export KUBECONFIG=$HOME/.kube/config
LIMIT=100000 RATES=20 bash bench/routing-test.sh original
```

Output (2026-12-27, VM clock in UTC):

```text
== Starting setup 'original', queue limit 100000 per pod
== 600 requests at 20 per second
{"sent": 600, "in_time": 22, "in_time_percent": 3.7, "late": 578, "rejected": 0, "failed": 0, "served_by": {"Qwen/Qwen2.5-7B-Instruct": 600}, "awq_percent": 0.0, "last_answer_seconds": 192.158, "short_answers": 0}
Setup: original, queue limit 100000, deadline 30 s

| Rate/s | In time | Late | Rejected | Failed | Answered by AWQ | Last answer (s) | Short answers |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 20 | 3.7% | 578 | 0 | 0 | 0.0% | 192.158 | 0 |
Saved in bench/routing-results/20261227-042436-original
```

One GPU answered 22 of 600 requests within 30 s. None were rejected or failed; the rest were late.

2. Two GPUs: the same load on two copies of the original model.

```bash
LIMIT=100000 RATES=20 bash bench/routing-test.sh two-original
```

Output (2026-12-27):

```text
== Starting setup 'two-original', queue limit 100000 per pod
== 600 requests at 20 per second
{"sent": 600, "in_time": 53, "in_time_percent": 8.8, "late": 547, "rejected": 0, "failed": 0, "served_by": {"Qwen/Qwen2.5-7B-Instruct": 600}, "awq_percent": 0.0, "last_answer_seconds": 93.762, "short_answers": 0}
| 20 | 8.8% | 547 | 0 | 0 | 0.0% | 93.762 | 0 |
Saved in bench/routing-results/20261227-044627-two-original
```

## Find where two copies break

Added on 2026-12-27. The same two copies with rising rates and a queue limit of 20, to find the rate where answers in time start to drop. Test 4 repeats these settings with one copy replaced by AWQ.

```bash
cd ~/ai-inference && export KUBECONFIG=$HOME/.kube/config
LIMIT=20 RATES="4 8 12 16" bash bench/routing-test.sh two-original
```

Output (2026-12-27), saved in `bench/routing-results/20261227-051949-two-original`:

| Rate/s | In time | Late | Rejected | Failed | Answered by AWQ | Last answer (s) | Short answers |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 4 | 88.0% | 0 | 72 | 0 | 0.0% | 10.366 | 0 |
| 8 | 51.2% | 0 | 293 | 0 | 0.0% | 10.194 | 0 |
| 12 | 35.3% | 0 | 388 | 0 | 0.0% | 9.961 | 0 |
| 16 | 26.7% | 0 | 440 | 0 | 0.0% | 9.804 | 0 |

Two copies were already turning people away at the lowest rate tried (12% rejected at 4 per second), so the breaking point is at or below 4 per second with this queue limit. Every accepted request finished in about 10 s.

## Results

| Setup | In time | Late | Rejected | Failed | Last answer (s) |
| --- | --- | --- | --- | --- | --- |
| One GPU (`original`) | 3.7% (22 of 600) | 578 | 0 | 0 | 192 |
| Two GPUs (`two-original`) | 8.8% (53 of 600) | 547 | 0 | 0 | 94 |

The second GPU roughly halved the longest wait (192 s to 94 s; the "Last answer" column is the longest any one request waited) and raised answers in time from 22 to 53, about 2.4 times. That is still under one request in ten: without a queue limit, two GPUs cannot keep up with 20 requests a second either. One run of each.

Grafana numbers for these runs: [metrics.md](metrics.md).
