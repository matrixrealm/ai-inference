# Test 1: Grafana metrics per run

Read on 2026-12-27 from the Prometheus behind Grafana (samples every 15 s). Times are UTC.
How to read them, and their limits: [bottom of this page](#how-much-to-trust-these).

Run folders under `bench/burst-results/`: A = `20261226-223422` (limit 20), B = `20261226-230507` (AWQ repeat, limit 20), C = `20261226-234355` (limit 80).

## Server

| Run | Ended (UTC) | Lasted (s) | Samples | Peak running | Peak waiting | Peak KV cache (%) | Preemptions | Tokens per engine step |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A original, no limit | 26 22:40:36 | 219 | 15 | 79 | 469 | 100 | 92 | 366 |
| A original, limit 20 | 26 22:43:48 | 38 | 3 | 20 | 5 | 25 | 0 | 112 |
| A AWQ, no limit | 26 22:50:22 | 210 | 14 | 224 | 435 | 100 | 52 | 1075 |
| A AWQ, limit 20 | 26 22:53:23 | 36 | 3 | 13 | 9 | 5 | 0 | 105 |
| B AWQ, no limit | 26 23:11:00 | 210 | 15 | 233 | 442 | 100 | 51 | 940 |
| B AWQ, limit 20 | 26 23:14:00 | 35 | 3 | 20 | 0 | 9 | 0 | 97 |
| C original, no limit | 26 23:49:58 | 219 | 15 | 86 | 493 | 97 | 92 | 403 |
| C original, limit 80 | 26 23:53:00 | 38 | 3 | 80 | 10 | 90 | 6 | 445 |
| C AWQ, no limit | 26 23:59:01 | 217 | 15 | 228 | 429 | 100 | 51 | 1165 |
| C AWQ, limit 80 | 27 00:02:03 | 38 | 3 | 68 | 12 | 30 | 0 | 454 |

## GPU (the one that ran the model)

The model did not always land on the same GPU, so the GPU number is shown. The other GPU was idle.

| Run | GPU | Average busy (%) | Peak memory (GiB) | Peak power (W) | Peak temperature (°C) |
| --- | --- | --- | --- | --- | --- |
| A original, no limit | 0 | 100 | 20.7 | 349 | 66 |
| A original, limit 20 | 1 | 100 | 20.7 | 338 | 66 |
| A AWQ, no limit | 0 | 93 | 21.3 | 350 | 66 |
| A AWQ, limit 20 | 1 | 50 | 20.8 | 343 | 67 |
| B AWQ, no limit | 0 | 100 | 21.6 | 349 | 66 |
| B AWQ, limit 20 | 0 | 67 | 20.8 | 349 | 57 |
| C original, no limit | 0 | 93 | 20.7 | 350 | 65 |
| C original, limit 80 | 1 | 67 | 20.7 | 326 | 64 |
| C AWQ, no limit | 1 | 93 | 22.5 | 344 | 80 |
| C AWQ, limit 80 | 0 | 67 | 20.8 | 349 | 55 |

## Tokens and delays

| Run | Input tokens | Output tokens | Peak output tokens/s | First token P50 (s) | First token P99 (s) | Between tokens P99 (s) | Full answer P99 (s) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A original, no limit | 633600 | 158400 | 1226 | 90.5 | 598 | 0.49 | 237 |
| A original, limit 20 | 86016 | 17971 | 505 | 1.75 | 4.87 | 0.43 | 14.7 |
| A AWQ, no limit | 636343 | 137314 | 2091 | 80.3 | 564 | 0.75 | 238 |
| A AWQ, limit 20 | 107520 | 23930 | 683 | 1.78 | 4.89 | 0.43 | 9.95 |
| B AWQ, no limit | 634880 | 155440 | 2168 | 80.0 | 566 | 0.75 | 238 |
| B AWQ, limit 20 | 96768 | 23891 | 783 | 1.77 | 4.89 | 0.36 | 9.95 |
| C original, no limit | 615834 | 149044 | 1225 | 87.5 | 584 | 0.49 | 237 |
| C original, limit 80 | 118272 | 22904 | 877 | 4.82 | 19.5 | 0.49 | 38.5 |
| C AWQ, no limit | 634880 | 126948 | 2090 | 84.8 | 596 | 0.75 | 238 |
| C AWQ, limit 80 | 123051 | 23567 | 895 | 4.71 | 19.5 | 0.49 | 29.9 |

## How much to trust these

- **For delays and token counts, use the benchmark reports in [README.md](README.md), not these.** Prometheus only keeps delays in wide buckets, so the P99 values are rough estimates. For example, it gives 598 s for the first token where the benchmark measured 183 s.
- Token totals are Prometheus estimates and can be several percent off.
- Runs of about 35 s have only 3 samples, so their peaks and averages can easily be missed or wrong.
- Grafana was installed while the first run was going on.
