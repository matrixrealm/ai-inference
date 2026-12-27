# Test 4: Grafana metrics per run

Worked out on the laptop from [grafana-history.json](../grafana-history.json) (15 s samples). The time window of each rate is estimated from the run folder's start time, so treat these as approximate; short runs have few samples.

| Setup | Rate/s | Peak running (per copy) | Peak waiting (per copy) | Peak KV cache % (per copy) | GPU 0 / 1 average busy % | GPU 0 / 1 peak W | GPU 0 / 1 peak °C | Peak output tokens/s | Samples |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Original + AWQ | 4 | 20/18 | 0/0 | 26/8 | 95 / 82 | 347 / 345 | 65 / 75 | 1088 | 11 |
| Original + AWQ | 8 | 20/20 | 4/1 | 25/9 | 80 / 100 | 347 / 347 | 64 / 75 | 1105 | 5 |
| Original + AWQ | 12 | 20/20 | 5/0 | 25/9 | 100 / 100 | 349 / 350 | 66 / 76 | 1251 | 4 |
| Original + AWQ | 16 | 20/20 | 0/0 | 24/10 | 33 / 100 | 347 / 347 | 63 / 77 | 1056 | 3 |
| Original + original | 4 | 20/20 | 0/0 | 26/25 | 82 / 82 | 349 / 338 | 67 / 76 | 1014 | 11 |
| Original + original | 8 | 20/20 | 2/0 | 27/24 | 100 / 100 | 349 / 349 | 68 / 80 | 1051 | 5 |
| Original + original | 12 | 20/20 | 4/0 | 25/24 | 100 / 100 | 348 / 348 | 67 / 82 | 1005 | 4 |
| Original + original | 16 | 20/20 | 5/2 | 27/25 | 100 / 100 | 349 / 346 | 67 / 83 | 833 | 3 |
