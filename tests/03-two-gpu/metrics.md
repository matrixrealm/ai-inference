# Test 3: Grafana metrics per run

Read on 2026-12-27 from the Prometheus behind Grafana (samples every 15 s). Times are UTC, 2026-12-27.

| Measure | One GPU (`original`) | Two GPUs (`two-original`) |
| --- | --- | --- |
| Window read | 04:24:30 to 04:28:30 | 04:46:20 to 04:48:30 |
| Peak running / waiting | 84 / 486 | 175 / 390 (both pods together) |
| Peak KV cache (%) | 100 | 100 and 99.5 |
| Preemptions | 104 | 95 |
| Tokens per engine step | 365 | 388 |
| GPU 0 / GPU 1 average busy (%) | 100 / 0 | 86 / 86 |
| GPU peak memory (GiB) | 20.7 | 20.7 / 20.7 |
| GPU peak power (W) | 349 | 349 / 350 |
| GPU peak temperature (°C) | 67 | 67 / 81 |
| Input tokens | 630022 | 685905 |
| Output tokens | 158714 | 156551 |
| Peak output tokens/s | 802 | 2313 |
| First token P50 / P99 (s) | 95 / 604 | 38 / 79 |
| Between tokens P99 (s) | 0.49 | 0.49 |
| Full answer P99 (s) | 237 | 118 |

Delays are rough estimates from wide Prometheus buckets; use the test's own summary table for results.

## Rising rates, queue limit 20

Worked out on the laptop from [grafana-history.json](../grafana-history.json) (15 s samples). The time window of each rate is estimated from the run folder's start time, so treat these as approximate; short runs have few samples.

| Setup | Rate/s | Peak running (per copy) | Peak waiting (per copy) | Peak KV cache % (per copy) | GPU 0 / 1 average busy % | GPU 0 / 1 peak W | GPU 0 / 1 peak °C | Peak output tokens/s | Samples |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Two originals, no overflow | 4 | 20/20 | 0/0 | 25/24 | 90 / 90 | 349 / 340 | 67 / 81 | 916 | 10 |
| Two originals, no overflow | 8 | 20/20 | 0/0 | 25/25 | 100 / 100 | 349 / 345 | 66 / 82 | 1061 | 6 |
| Two originals, no overflow | 12 | 20/20 | 0/0 | 27/24 | 75 / 75 | 350 / 346 | 65 / 82 | 1038 | 4 |
| Two originals, no overflow | 16 | 20/20 | 2/0 | 25/23 | 67 / 67 | 347 / 323 | 64 / 73 | 765 | 3 |
