# Test 2: Grafana metrics for the GSM8K runs

Read on 2026-12-27 from the Prometheus behind Grafana (samples every 15 s). Times are UTC, 2026-12-27. 16 questions were sent at a time.
The 8 and 30 prompt rounds sent one question at a time and are not listed: they were not load tests.

| Measure | Original | AWQ |
| --- | --- | --- |
| Ended | 04:01:03 | 03:44:50 |
| Window read (s) | 690 | 451 |
| Peak running / waiting | 16 / 0 | 16 / 0 |
| Peak KV cache (%) | 23 | 9 |
| Preemptions | 0 | 0 |
| Tokens per engine step | 93 | 89 |
| GPU used | 0 | 0 |
| GPU average busy (%) | 96 | 97 |
| GPU peak memory (GiB) | 20.9 | 20.7 |
| GPU peak power (W) | 350 | 350 |
| GPU peak temperature (°C) | 66 | 67 |
| Input tokens | 1415468 | 1448415 |
| Output tokens | 285743 | 301657 |
| Peak output tokens/s | 468 | 695 |
| First token P50 / P99 (s) | 0.36 / 0.96 | 0.33 / 0.75 |
| Between tokens P99 (s) | 0.29 | 0.28 |
| Full answer P99 (s) | 18.5 | 12.8 |

Delays and token counts are Prometheus estimates from wide buckets and can be some way off.
