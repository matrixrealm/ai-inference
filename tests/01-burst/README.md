# Test 1: burst on one GPU

600 requests at 20 per second, four runs: original and AWQ, each without and with a queue limit.
Script: [burst-test.sh](../../bench/burst-test.sh). Each request has 1024 input and 256 output tokens.

Status (2026-12-26): done with queue limits of 20 and 80; the AWQ runs at 20 were repeated.

Run the commands on the VM, after [setup](../README.md).

## Why this test

The earlier benchmark showed where the server falls behind. This one asks what to do about it when no GPU can be added.

| Choice | Why |
| --- | --- |
| 600 requests at 20/s | Far more than one GPU can finish, so a queue must form |
| 1024 input, 256 output tokens, forced | Every request costs the same, and both models do equal work |
| Random prompts | Nothing to reuse from the prefix cache, so it cannot flatter a run |
| 30 s deadline | Counts what a waiting user would accept, not just throughput |
| Queue limit | Tests rejecting early against letting everyone wait |
| AWQ | Tests whether a smaller model, leaving more KV cache room, serves more |
| Autoscaling off | A second pod would change the result |
| Restart between runs | Each run starts with an empty queue and cache |

## 1. Start vLLM

```bash
sed 's|vllm-openai:latest|vllm-openai:v0.35.0|' k8s/vllm.yaml | kubectl apply -f -
kubectl rollout status deploy/vllm --timeout=30m
```

`sed` prints `k8s/vllm.yaml` with the image version fixed to v0.35.0 (the file itself is not changed), and `kubectl apply` creates the model disk, the server and its Service in the `default` namespace. `rollout status` waits until the pod is ready.

While it waited, in a second session:

```bash
kubectl get pods
kubectl describe pod -l app=vllm | tail -15
kubectl logs -f deploy/vllm
```

`describe` shows the pod's events (image download, start, health checks). `logs` shows the model loading; it works once the container has started.

What we saw: the image (about 10 GB) was pulled in 5 m 31 s. The startup probe then failed with `connection refused` while the model loaded, which is expected. The log ended with `Application startup complete`.

## 2. Run the burst test

```bash
tmux attach -t burst
cd ~/ai-inference && export KUBECONFIG=$HOME/.kube/config
bash bench/burst-test.sh
```

`tmux` keeps the test running if SSH drops (detach with `Ctrl+B`, then `D`). The script restarts vLLM before each run, sends the burst with `vllm bench serve`, and saves a report, the raw results and the queue length for each run under `bench/burst-results/<time>/`.

## 3. Check run 1

The script chose a queue limit of 20 for run 2, its minimum. That meant very few requests had been answered in time, so we checked whether run 1 had failed:

```bash
cd ~/ai-inference
R=$(ls -d bench/burst-results/*/ | tail -1)
python3 bench/burst-summary.py table $R 30
tail -45 $R/normal-no-limit.txt
python3 -c "
import json,collections,sys
d=json.load(open(sys.argv[1]))
print(collections.Counter(e[:150] for e in d['errors']).most_common(5))
" $R/normal-no-limit.json
```

`R` is the newest results folder. The first command prints the summary table with a 30 second deadline, the second shows the benchmark report, and the last counts the error messages. All 600 errors were empty, so nothing failed.

## Results

### Run 1: original model, no queue limit (2026-12-26)

| Run | Sent | Answered within 30 s | Answered in total | Turned away | Failed | Slowest answer (s) | Time to last answer (s) | Peak waiting |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| normal-no-limit | 600 | 23 | 600 | 0 | 0 | 190 | 219 | 508 |

From the benchmark report:

| Measure | Value |
| --- | --- |
| Request throughput | 2.74 requests/s |
| Output tokens | 702 /s (peak 2368 /s) |
| Total tokens (input and output) | 3509 /s |
| Time to first token | median 86 s, P99 183 s |
| Inter-token latency | mean 103 ms |

What it means: requests arrived at 20 per second and were finished at under 3 per second, so about 500 were waiting at the peak and most users waited far too long.

### All four runs (2026-12-26, `bench/burst-results/20261226-223422`)

| Run | Sent | Answered within 30 s | Answered in total | Turned away | Failed | Slowest answer (s) | Time to last answer (s) | Peak waiting |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| normal-no-limit | 600 | 23 | 600 | 0 | 0 | 190 | 219 | 508 |
| normal-limit-20 | 600 | 80 | 80 | 520 | 0 | 10 | 38 | 10 |
| awq-no-limit | 600 | 0 | 600 | 0 | 0 | 186 | 210 | 456 |
| awq-limit-20 | 600 | 100 | 100 | 500 | 0 | 7 | 36 | 11 |

- A queue limit of 20 raised the answers within 30 s from 23 to 80 (original) and from 0 to 100 (AWQ), and turned away 500 or more requests.
- AWQ with the limit answered 100 against 80, and its slowest answer took 7 s against 10 s.
- Without a limit, AWQ finished the burst only slightly sooner (210 s against 219 s) and answered nothing within 30 s. The cause has not been checked.
- Peak waiting of 10 to 11 under a limit of 20 suggests only about 10 requests were running, so the GPU was probably underused.
- One run of each setting.

## Repeat of the AWQ runs

Started 2026-12-26 with the same limit, to see whether the AWQ results hold. Runs only the two AWQ runs and saves them in a new folder.

```bash
MODELS=awq LIMIT=20 bash bench/burst-test.sh
```

Result (`bench/burst-results/20261226-230507`):

| Run | Sent | Answered within 30 s | Answered in total | Turned away | Failed | Slowest answer (s) | Time to last answer (s) | Peak waiting |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| awq-no-limit | 600 | 0 | 600 | 0 | 0 | 186 | 210 | 458 |
| awq-limit-20 | 600 | 100 | 100 | 500 | 0 | 8 | 35 | 9 |

The first results repeated: the same counts, with times within 1 s.

## Follow-up

The limit of 20 is probably too low to keep the GPU busy. Repeat with 80 (about 2.74 requests/s for 30 s):

```bash
LIMIT=80 bash bench/burst-test.sh
```

Result (2026-12-26, all four runs):

| Run | Sent | Answered within 30 s | Answered in total | Turned away | Failed | Slowest answer (s) | Time to last answer (s) | Peak waiting |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| normal-no-limit | 600 | 23 | 600 | 0 | 0 | 190 | 219 | 504 |
| normal-limit-80 | 600 | 87 | 100 | 500 | 0 | 31 | 38 | 53 |
| awq-no-limit | 600 | 0 | 600 | 0 | 0 | 193 | 217 | 464 |
| awq-limit-80 | 600 | 110 | 124 | 476 | 0 | 30 | 38 | 53 |

Compared with limit 20:

| | Original, 20 | Original, 80 | AWQ, 20 | AWQ, 80 |
| --- | --- | --- | --- | --- |
| Answered within 30 s | 80 | 87 | 100 | 110 |
| Slowest answer (s) | 10 | 31 | 7 | 30 |

A limit four times higher gave about 10% more answers in time and made accepted requests three to four times slower. The limit of 20 was therefore not as wasteful as first suspected. The no-limit runs repeated the earlier result.

A finished run can also be judged against another deadline without running it again:

```bash
python3 bench/burst-summary.py table bench/burst-results/<run>/ 60
```

## Command output (2026-12-26)

Copied from the terminal and the saved result files.

`kubectl describe pod -l app=vllm` (events):

```text
Normal   Scheduled  Successfully assigned default/vllm-6fd65576b5-w97tp to ubuntu
Normal   Pulling    Pulling image "vllm/vllm-openai:v0.35.0"
Normal   Pulled     Successfully pulled image in 5m30.638s. Image size: 9998305618 bytes.
Normal   Created    Container created
Normal   Started    Container started
Warning  Unhealthy  (x6 over 57s) Startup probe failed: /health: connect: connection refused
```

`kubectl logs -f deploy/vllm` (selected lines):

```text
Loading model from scratch...
Using Transformers modeling backend.
Using FlashAttention version 2
Initializing model took 2.702328 seconds
```

Burst test console:

```text
== Starting Qwen/Qwen2.5-7B-Instruct, queue limit: none
Waiting for the server (the first start of a model also downloads it)...
Sending 600 requests at 20 per second...
...
Saved in bench/burst-results/20261226-223422
== Putting the normal model back
```

### Benchmark report of every run

`20261226-223422/awq-limit-20.txt`:

```text
============ Serving Benchmark Result ============
Successful requests:                     100       
Failed requests:                         500       
Request rate configured (RPS):           20.00     
Benchmark duration (s):                  35.86     
Total input tokens:                      102400    
Total generated tokens:                  25600     
Request throughput (req/s):              2.79      
Output token throughput (tok/s):         713.87    
Peak output token throughput (tok/s):    1680.00   
Peak concurrent requests:                35.00     
Total token throughput (tok/s):          3569.33   
---------------Time to First Token----------------
Mean TTFT (ms):                          1874.51   
Median TTFT (ms):                        1906.43   
P99 TTFT (ms):                           3333.29   
-----Time per Output Token (excl. 1st token)------
Mean TPOT (ms):                          18.68     
Median TPOT (ms):                        18.24     
P99 TPOT (ms):                           26.85     
---------------Inter-token Latency----------------
Mean ITL (ms):                           18.79     
Median ITL (ms):                         12.03     
P99 ITL (ms):                            404.33    
==================================================
```

`20261226-223422/awq-no-limit.txt`:

```text
============ Serving Benchmark Result ============
Successful requests:                     600       
Failed requests:                         0         
Request rate configured (RPS):           20.00     
Benchmark duration (s):                  210.28    
Total input tokens:                      614400    
Total generated tokens:                  153600    
Request throughput (req/s):              2.85      
Output token throughput (tok/s):         730.44    
Peak output token throughput (tok/s):    3204.00   
Peak concurrent requests:                600.00    
Total token throughput (tok/s):          3652.22   
---------------Time to First Token----------------
Mean TTFT (ms):                          78846.10  
Median TTFT (ms):                        80153.20  
P99 TTFT (ms):                           167551.89 
-----Time per Output Token (excl. 1st token)------
Mean TPOT (ms):                          248.81    
Median TPOT (ms):                        283.82    
P99 TPOT (ms):                           359.04    
---------------Inter-token Latency----------------
Mean ITL (ms):                           248.81    
Median ITL (ms):                         74.66     
P99 ITL (ms):                            545.73    
==================================================
```

`20261226-223422/normal-limit-20.txt`:

```text
============ Serving Benchmark Result ============
Successful requests:                     80        
Failed requests:                         520       
Request rate configured (RPS):           20.00     
Benchmark duration (s):                  38.31     
Total input tokens:                      81920     
Total generated tokens:                  20480     
Request throughput (req/s):              2.09      
Output token throughput (tok/s):         534.62    
Peak output token throughput (tok/s):    940.00    
Peak concurrent requests:                35.00     
Total token throughput (tok/s):          2673.11   
---------------Time to First Token----------------
Mean TTFT (ms):                          1851.00   
Median TTFT (ms):                        1761.37   
P99 TTFT (ms):                           3311.52   
-----Time per Output Token (excl. 1st token)------
Mean TPOT (ms):                          29.24     
Median TPOT (ms):                        30.01     
P99 TPOT (ms):                           35.75     
---------------Inter-token Latency----------------
Mean ITL (ms):                           29.24     
Median ITL (ms):                         21.75     
P99 ITL (ms):                            400.69    
==================================================
```

`20261226-223422/normal-no-limit.txt`:

```text
============ Serving Benchmark Result ============
Successful requests:                     600       
Failed requests:                         0         
Request rate configured (RPS):           20.00     
Benchmark duration (s):                  218.85    
Total input tokens:                      614400    
Total generated tokens:                  153600    
Request throughput (req/s):              2.74      
Output token throughput (tok/s):         701.86    
Peak output token throughput (tok/s):    2368.00   
Peak concurrent requests:                588.00    
Total token throughput (tok/s):          3509.30   
---------------Time to First Token----------------
Mean TTFT (ms):                          87848.02  
Median TTFT (ms):                        85622.15  
P99 TTFT (ms):                           182548.30 
-----Time per Output Token (excl. 1st token)------
Mean TPOT (ms):                          103.29    
Median TPOT (ms):                        104.57    
P99 TPOT (ms):                           145.52    
---------------Inter-token Latency----------------
Mean ITL (ms):                           103.34    
Median ITL (ms):                         39.33     
P99 ITL (ms):                            445.85    
==================================================
```

`20261226-230507/awq-limit-20.txt`:

```text
============ Serving Benchmark Result ============
Successful requests:                     100       
Failed requests:                         500       
Request rate configured (RPS):           20.00     
Benchmark duration (s):                  34.64     
Total input tokens:                      102400    
Total generated tokens:                  25600     
Request throughput (req/s):              2.89      
Output token throughput (tok/s):         739.04    
Peak output token throughput (tok/s):    1762.00   
Peak concurrent requests:                29.00     
Total token throughput (tok/s):          3695.21   
---------------Time to First Token----------------
Mean TTFT (ms):                          1756.29   
Median TTFT (ms):                        1743.52   
P99 TTFT (ms):                           3264.88   
-----Time per Output Token (excl. 1st token)------
Mean TPOT (ms):                          18.47     
Median TPOT (ms):                        18.54     
P99 TPOT (ms):                           26.07     
---------------Inter-token Latency----------------
Mean ITL (ms):                           18.53     
Median ITL (ms):                         11.57     
P99 ITL (ms):                            398.46    
==================================================
```

`20261226-230507/awq-no-limit.txt`:

```text
============ Serving Benchmark Result ============
Successful requests:                     600       
Failed requests:                         0         
Request rate configured (RPS):           20.00     
Benchmark duration (s):                  210.43    
Total input tokens:                      614400    
Total generated tokens:                  153600    
Request throughput (req/s):              2.85      
Output token throughput (tok/s):         729.95    
Peak output token throughput (tok/s):    3208.00   
Peak concurrent requests:                600.00    
Total token throughput (tok/s):          3649.74   
---------------Time to First Token----------------
Mean TTFT (ms):                          78876.90  
Median TTFT (ms):                        80123.00  
P99 TTFT (ms):                           167930.31 
-----Time per Output Token (excl. 1st token)------
Mean TPOT (ms):                          249.30    
Median TPOT (ms):                        284.55    
P99 TPOT (ms):                           361.14    
---------------Inter-token Latency----------------
Mean ITL (ms):                           249.30    
Median ITL (ms):                         74.42     
P99 ITL (ms):                            544.15    
==================================================
```

`20261226-234355/awq-limit-80.txt`:

```text
============ Serving Benchmark Result ============
Successful requests:                     124       
Failed requests:                         476       
Request rate configured (RPS):           20.00     
Benchmark duration (s):                  38.03     
Total input tokens:                      126976    
Total generated tokens:                  31744     
Request throughput (req/s):              3.26      
Output token throughput (tok/s):         834.61    
Peak output token throughput (tok/s):    2800.00   
Peak concurrent requests:                89.00     
Total token throughput (tok/s):          4173.03   
---------------Time to First Token----------------
Mean TTFT (ms):                          5312.75   
Median TTFT (ms):                        3885.68   
P99 TTFT (ms):                           13056.25  
-----Time per Output Token (excl. 1st token)------
Mean TPOT (ms):                          63.58     
Median TPOT (ms):                        78.71     
P99 TPOT (ms):                           88.42     
---------------Inter-token Latency----------------
Mean ITL (ms):                           63.76     
Median ITL (ms):                         28.82     
P99 ITL (ms):                            438.04    
==================================================
```

`20261226-234355/awq-no-limit.txt`:

```text
============ Serving Benchmark Result ============
Successful requests:                     600       
Failed requests:                         0         
Request rate configured (RPS):           20.00     
Benchmark duration (s):                  217.28    
Total input tokens:                      614400    
Total generated tokens:                  153600    
Request throughput (req/s):              2.76      
Output token throughput (tok/s):         706.93    
Peak output token throughput (tok/s):    3123.00   
Peak concurrent requests:                600.00    
Total token throughput (tok/s):          3534.66   
---------------Time to First Token----------------
Mean TTFT (ms):                          82254.81  
Median TTFT (ms):                        83522.15  
P99 TTFT (ms):                           174402.64 
-----Time per Output Token (excl. 1st token)------
Mean TPOT (ms):                          257.10    
Median TPOT (ms):                        294.32    
P99 TPOT (ms):                           372.12    
---------------Inter-token Latency----------------
Mean ITL (ms):                           257.10    
Median ITL (ms):                         77.09     
P99 ITL (ms):                            565.33    
==================================================
```

`20261226-234355/normal-limit-80.txt`:

```text
============ Serving Benchmark Result ============
Successful requests:                     100       
Failed requests:                         500       
Request rate configured (RPS):           20.00     
Benchmark duration (s):                  37.81     
Total input tokens:                      102400    
Total generated tokens:                  25600     
Request throughput (req/s):              2.65      
Output token throughput (tok/s):         677.13    
Peak output token throughput (tok/s):    2000.00   
Peak concurrent requests:                87.00     
Total token throughput (tok/s):          3385.67   
---------------Time to First Token----------------
Mean TTFT (ms):                          5775.00   
Median TTFT (ms):                        4774.28   
P99 TTFT (ms):                           13243.84  
-----Time per Output Token (excl. 1st token)------
Mean TPOT (ms):                          76.19     
Median TPOT (ms):                        84.61     
P99 TPOT (ms):                           100.14    
---------------Inter-token Latency----------------
Mean ITL (ms):                           76.19     
Median ITL (ms):                         40.43     
P99 ITL (ms):                            449.09    
==================================================
```

`20261226-234355/normal-no-limit.txt`:

```text
============ Serving Benchmark Result ============
Successful requests:                     600       
Failed requests:                         0         
Request rate configured (RPS):           20.00     
Benchmark duration (s):                  218.91    
Total input tokens:                      614400    
Total generated tokens:                  153600    
Request throughput (req/s):              2.74      
Output token throughput (tok/s):         701.67    
Peak output token throughput (tok/s):    2367.00   
Peak concurrent requests:                588.00    
Total token throughput (tok/s):          3508.36   
---------------Time to First Token----------------
Mean TTFT (ms):                          87835.99  
Median TTFT (ms):                        85598.91  
P99 TTFT (ms):                           182555.43 
-----Time per Output Token (excl. 1st token)------
Mean TPOT (ms):                          103.31    
Median TPOT (ms):                        104.57    
P99 TPOT (ms):                           145.55    
---------------Inter-token Latency----------------
Mean ITL (ms):                           103.35    
Median ITL (ms):                         39.51     
P99 ITL (ms):                            445.62    
==================================================
```

Grafana numbers for these runs: [metrics.md](metrics.md).
