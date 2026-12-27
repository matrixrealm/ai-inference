# Test 4: AWQ overflow routing through LiteLLM

Requests go to the original model; when it refuses (queue full), LiteLLM resends them to AWQ.
Script: [routing-test.sh](../../bench/routing-test.sh). Config: [litellm.yaml](../../k8s/litellm.yaml).

Status (2026-12-27): done at 4 to 16 requests per second.

## Why this test

Running AWQ only when the original model is full would keep full quality for most users and use AWQ for the overflow.

- **LiteLLM:** has ready-made fallback rules, so no router needs writing.
- **Low-limit check first:** the LiteLLM documentation does not say outright that a vLLM 503 triggers fallback.
- **Comparison with two copies of one model:** routing is only worth it if it beats the simpler setups on the same two GPUs.

## Commands (VM, inside `ai-inference`)

First check that a full queue reaches AWQ:

```bash
cd ~/ai-inference && export KUBECONFIG=$HOME/.kube/config
LIMIT=5 REQUESTS=50 RATES=20 bash bench/routing-test.sh routing
```

A queue limit of 5 and only 50 requests make the original model refuse some almost at once, which shows quickly whether they reach AWQ.

First attempt (2026-12-27): the router did not become ready in time, so no requests were sent.

```text
== Starting setup 'routing', queue limit 5 per pod
Waiting for the model servers (a first start also downloads the model)...
error: deployment "litellm" exceeded its progress deadline
```

The script removes the router when it exits, so to find the cause, start the router on its own (it needs no GPU) and look at it:

```bash
cd ~/ai-inference && export KUBECONFIG=$HOME/.kube/config
kubectl apply -f k8s/litellm.yaml
sleep 90
kubectl get pods -l app=litellm
kubectl describe pod -l app=litellm | tail -n 15
kubectl logs deploy/litellm --tail=30
```

Output (shortened): the router crashed on start, because this LiteLLM version refuses to run without a password (master key).

```text
litellm-7f898f6c5c-wf9b2   0/1     Running   1 (48s ago)   91s
Warning  BackOff    Back-off restarting failed container litellm
litellm.proxy.auth.master_key_boot_check.UnsafeMasterKeyError: LiteLLM proxy refused to start: no master key is set, so every request would be accepted without authentication.
```

Fix, on the VM's copy only (run once): allow it to start without a password. This is acceptable only because the router is reachable from inside the cluster alone (ClusterIP) and the VM is temporary. Do not use this setting on a real system.

```bash
sed -i 's/^    router_settings:/    general_settings:\n      dangerously_permit_weak_or_unset_master_key: true\n    router_settings:/' k8s/litellm.yaml
kubectl apply -f k8s/litellm.yaml
kubectl rollout restart deploy/litellm
kubectl rollout status deploy/litellm --timeout=5m
```

Output (shortened): the router starts.

```text
configmap/litellm-config configured
deployment.apps/litellm restarted
deployment "litellm" successfully rolled out
```

Then the low-limit check again (the same command as the first attempt):

```text
| Rate/s | In time | Late | Rejected | Failed | Answered by AWQ | Last answer (s) | Short answers |
| 20 | 20.0% | 0 | 40 | 0 | 50.0% | 6.886 | 0 |
Saved in bench/routing-results/20261227-051620-routing
```

It works: of the 10 requests answered, 5 came from the original and 5 from AWQ. The other 40 were rejected because both queues (limit 5) were full.

Only if "Answered by AWQ" is above 0%, run the full test with a queue limit of 20, as in Test 1 (set by hand, because the newest Test 1 files are from the limit-80 run):

```bash
export LIMIT=20
bash bench/routing-test.sh routing
```

To compare against two copies of one model at the same limit and rates:

```bash
bash bench/routing-test.sh original
bash bench/routing-test.sh two-original
bash bench/routing-test.sh two-awq
```

## Same stress as Test 3

First [Test 3](../03-two-gpu/README.md#find-where-two-copies-break) finds where two original copies start to fail. Then, after the low-limit check above, `routing` (one original, one AWQ) runs with the same settings:

```bash
LIMIT=20 RATES="4 8 12 16" bash bench/routing-test.sh routing
```

Output (2026-12-27), saved in `bench/routing-results/20261227-052840-routing`:

| Rate/s | In time | Late | Rejected | Failed | Answered by AWQ | Last answer (s) | Short answers |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 4 | 99.8% | 0 | 1 | 0 | 49.9% | 10.144 | 0 |
| 8 | 54.0% | 0 | 276 | 0 | 50.6% | 10.14 | 0 |
| 12 | 43.3% | 0 | 340 | 0 | 53.8% | 10.266 | 0 |
| 16 | 31.0% | 0 | 414 | 0 | 57.0% | 10.566 | 0 |

Optional: `two-awq` with the same settings.

## Failover: what if the original stops?

Added on 2026-12-27, then set aside (not what was wanted); no results. The runs above test overflow (the original is full). This tests a failure: the original disappears while requests are arriving, and AWQ on the other GPU has to take over.

1. Start AWQ and the router next to the original.

```bash
cd ~/ai-inference && export KUBECONFIG=$HOME/.kube/config
sed "s|image: vllm/vllm-openai:[^ ]*|image: vllm/vllm-openai:v0.35.0|" k8s/vllm-awq.yaml | kubectl apply -f -
kubectl scale deploy/vllm-awq --replicas=1
kubectl apply -f k8s/litellm.yaml
kubectl rollout status deploy/vllm-awq --timeout=30m
kubectl rollout status deploy/litellm --timeout=10m
kubectl get pods
```

Output: not captured yet.

2. Send 300 requests at 2 a second and remove the original after 60 s, with no time to shut down cleanly, like a crash. 2 a second is chosen so that one AWQ copy should be able to keep up.

```bash
URL=http://$(kubectl get svc litellm -o jsonpath='{.spec.clusterIP}'):4000
(sleep 60; kubectl scale deploy/vllm --replicas=0; kubectl delete pod -l app=vllm --grace-period=0 --force; echo "== original stopped") &
python3 bench/routing-load.py --url $URL --model qwen --requests 300 --rate 2 --out bench/routing-results/failover.json
```

Output: not captured yet.

3. Put the normal setup back.

```bash
kubectl delete -f k8s/litellm.yaml -f k8s/vllm-awq.yaml
kubectl scale deploy/vllm --replicas=1
```

## Overflow to a second original (no AWQ)

Added on 2026-12-27. The same routing and rates, but the second GPU runs the original model too. This gives two originals the same second try that the AWQ setup had, so the two can be compared fairly.

The two servers' settings differ only in the model name, so the name is changed in the VM's copies for this one run, then put back:

```bash
cd ~/ai-inference && export KUBECONFIG=$HOME/.kube/config
cp k8s/vllm-awq.yaml /tmp/vllm-awq.yaml.bak; cp k8s/litellm.yaml /tmp/litellm.yaml.bak
sed -i 's/Qwen2\.5-7B-Instruct-AWQ/Qwen2.5-7B-Instruct/' k8s/vllm-awq.yaml k8s/litellm.yaml
LIMIT=20 RATES="4 8 12 16" bash bench/routing-test.sh routing
cp /tmp/vllm-awq.yaml.bak k8s/vllm-awq.yaml; cp /tmp/litellm.yaml.bak k8s/litellm.yaml
```

In this run the column "Answered by AWQ" means answered by the second (backup) server, which is the original model.

Output (2026-12-27), saved in `bench/routing-results/20261227-060812-routing`:

| Rate/s | In time | Late | Rejected | Failed | Answered by AWQ (= backup) | Last answer (s) | Short answers |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 4 | 97.7% | 0 | 13 | 1 | 48.8% | 10.362 | 0 |
| 8 | 53.3% | 0 | 279 | 1 | 50.0% | 10.596 | 0 |
| 12 | 36.5% | 0 | 381 | 0 | 47.0% | 10.87 | 0 |
| 16 | 26.7% | 0 | 440 | 0 | 50.0% | 10.812 | 0 |

One request failed at 4 and at 8 per second; the cause was not checked.

## Higher limit: was 20 holding the GPUs back?

Added on 2026-12-27. In the runs above each copy never ran more than 20 requests at once and its KV cache was only about 25% full, so the limit of 20 may have caused some of the rejections (not confirmed). This repeats the AWQ overflow run with a limit of 80. `git checkout` first makes sure the AWQ settings file on the VM is unchanged.

```bash
cd ~/ai-inference && export KUBECONFIG=$HOME/.kube/config
git checkout k8s/vllm-awq.yaml
grep -n "Qwen2.5-7B" k8s/vllm-awq.yaml k8s/litellm.yaml
LIMIT=80 RATES="4 8 12 16" bash bench/routing-test.sh routing
```

First attempt (2026-12-27): the model servers did not become ready in time, so no requests were sent.

```text
== Starting setup 'routing', queue limit 80 per pod
Waiting for the model servers (a first start also downloads the model)...
error: timed out waiting for the condition
```

To find out why (events are kept for a while even after the pods are removed):

```bash
kubectl get pods
kubectl get events --sort-by=.lastTimestamp | tail -n 25
nvidia-smi
```

Output (shortened): no pod could use a GPU any more. The limit of 80 was not the cause.

```text
vllm-6fd65576b5-569vz   0/1     CrashLoopBackOff
Error: ... failed to fulfil mount request: open /run/nvidia-persistenced/socket: no such file or directory
Failed to initialize NVML: Driver/library version mismatch
NVML library version: 580.196
```

The tests had been running on driver 580.95.05. A version mismatch like this usually means the driver packages were updated while the old driver was still loaded, most likely by Ubuntu's automatic updates (not checked). A reboot loads the new driver.

Then the same limit with a second original as the backup, so the two can be compared fairly:

```bash
cp k8s/vllm-awq.yaml /tmp/vllm-awq.yaml.bak; cp k8s/litellm.yaml /tmp/litellm.yaml.bak
sed -i 's/Qwen2\.5-7B-Instruct-AWQ/Qwen2.5-7B-Instruct/' k8s/vllm-awq.yaml k8s/litellm.yaml
LIMIT=80 RATES="4 8 12 16" bash bench/routing-test.sh routing
cp /tmp/vllm-awq.yaml.bak k8s/vllm-awq.yaml; cp /tmp/litellm.yaml.bak k8s/litellm.yaml
```

Output: not captured yet.

## Results

Same rates and queue limit (20 per copy), answered within 30 s:

| Rate/s | Two originals | One original + one AWQ |
| --- | --- | --- |
| 4 | 88.0% | 99.8% |
| 8 | 51.2% | 54.0% |
| 12 | 35.3% | 43.3% |
| 16 | 26.7% | 31.0% |

Routing answered more at every rate, and half or more of its answers came from AWQ.

Two originals behind a plain Service do not retry a refused request on the other copy, so that comparison is not like for like. The run with a second original behind the router settles it:

| Rate/s | Two originals, no retry | Original + original, with overflow | Original + AWQ, with overflow |
| --- | --- | --- | --- |
| 4 | 88.0% | 97.7% | 99.8% |
| 8 | 51.2% | 53.3% | 54.0% |
| 12 | 35.3% | 36.5% | 43.3% |
| 16 | 26.7% | 26.7% | 31.0% |

- At 4 per second most of the gain comes from the retry: overflow to a second original already reaches 97.7%.
- At 12 and 16 per second AWQ makes the difference: 7 and 4 points more than overflow to a second original.
- At 8 per second there is little difference between the three.
- One run of each, so differences of a few points could be chance.


Grafana numbers for these runs: [metrics.md](metrics.md).
