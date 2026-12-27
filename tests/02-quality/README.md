# Test 2: answer quality, original against AWQ

The same prompts go to both models with temperature 0, and the answers are compared side by side.
Script: [quality-test.py](../../bench/quality-test.py). Prompts: [quality-prompts.jsonl](../../bench/quality-prompts.jsonl)
(eight example prompts for this first pass, so treat the outcome as a quick check, not a verdict).

Status (2026-12-26): done, in two rounds: eight prompts, then [30 harder ones](#round-2-30-harder-prompts).

Run on the VM, inside tmux, after [Test 1](../01-burst/README.md).

## Why this test

AWQ answered more requests in Test 1, which is only useful if its answers are still good enough.

- **Temperature 0:** so differences come from the model, not from random sampling.
- **Names hidden (A and B):** so the judge is not swayed by knowing which model wrote which.
- **Automatic check plus reading:** the check is quick but only looks for expected text; reading catches bad reasoning.
- **No load:** quality depends on the model that answers, not on how busy the server is.

## 1. Ask the original model

```bash
cd ~/ai-inference && export KUBECONFIG=$HOME/.kube/config
kubectl rollout status deploy/vllm --timeout=30m
kubectl port-forward svc/vllm 8000:8000 > /tmp/pf.log 2>&1 &
sleep 3
curl -s localhost:8000/v1/models; echo
python3 bench/quality-test.py ask
```

`rollout status` waits for vLLM. `port-forward` makes it reachable at `localhost:8000`. `curl` shows which model is loaded (it should not end in `-AWQ`). `ask` sends every prompt and saves the answers in `bench/quality-results/`.

## 2. Switch to AWQ and ask again

```bash
sed -e 's|vllm-openai:latest|vllm-openai:v0.35.0|' -e 's|Qwen2.5-7B-Instruct|Qwen2.5-7B-Instruct-AWQ|' k8s/vllm.yaml | kubectl apply -f -
kubectl rollout status deploy/vllm --timeout=30m
pkill -f "port-forward svc/vllm"; sleep 3
kubectl port-forward svc/vllm 8000:8000 > /tmp/pf.log 2>&1 &
sleep 3
python3 bench/quality-test.py ask
```

`sed` changes the model name in the settings sent to Kubernetes, not in the file. The port-forward is restarted because the old pod is gone.

## 3. Compare, then restore the original

```bash
python3 bench/quality-test.py report
pkill -f "port-forward svc/vllm"
sed 's|vllm-openai:latest|vllm-openai:v0.35.0|' k8s/vllm.yaml | kubectl apply -f -
cat bench/quality-results/review.md
```

`report` prints an automatic score (does the answer contain the expected text?) and writes `review.md`, with the model names hidden as A and B. Mark each answer before opening `key.json`.

## Problems seen

On 2026-12-26 the second `ask` failed with `RemoteDisconnected`: the new port-forward exited straight away and the script reached the old one as it closed. The likely cause is that the new one started before the old one had let go of port 8000. The `sleep 3` after `pkill` was added for this. The original model's eight answers were already saved.

## Results

Automatic check, 2026-12-26 (the six prompts that have `must_contain`):

| Model | Passed |
| --- | --- |
| Qwen2.5-7B-Instruct | 6 of 6 |
| Qwen2.5-7B-Instruct-AWQ | 6 of 6 |

No difference on these prompts. They are few and easy, and the check only looks for expected text, so this does not show the two models are equally good. ### Side-by-side review

Marked by Claude on 2026-12-26 from `review.md`, without knowing which model wrote A or B. Check the marks yourself before quoting them.

| Prompt | A | B | Note |
| --- | --- | --- | --- |
| maths-1 | right | right | |
| maths-2 | right | right | |
| logic-1 | right | right | Both reach "Carla" but each contains the same garbled sentence about Ben |
| extract-1 | right | right | |
| json-1 | right | right | Both wrap the JSON in a code block, although asked for JSON only |
| code-1 | right | right | B also keeps non-English letters; A removes them |
| summary-1 | right | right | Both turn "an alert 30 days before expiry" into a vaguer "30-day alert system" |
| explain-1 | wrong | wrong | Neither says the cache holds attention keys and values; B is a little closer |

Result: no meaningful difference between the two models on these eight prompts. Their mistakes are the same ones.

## Command output (2026-12-26)

First `ask`, original model (other lines not captured):

```text
Saved 8 answers from Qwen/Qwen2.5-7B-Instruct to .../quality-results/Qwen__Qwen2.5-7B-Instruct.json
```

Switch to AWQ and the failed first attempt (shortened):

```text
persistentvolumeclaim/hf-cache unchanged
deployment.apps/vllm configured
service/vllm unchanged
deployment "vllm" successfully rolled out
[2]+  Exit 1    kubectl port-forward svc/vllm 8000:8000 > /tmp/pf.log 2>&1
...
http.client.RemoteDisconnected: Remote end closed connection without response
```

After restarting the port-forward, `curl -s localhost:8000/v1/models` (shortened):

```text
{"object":"list","data":[{"id":"Qwen/Qwen2.5-7B-Instruct-AWQ", ... "max_model_len":8192, ...}]}
```

`ask` and `report`:

```text
asked maths-1
asked maths-2
asked logic-1
asked extract-1
asked json-1
asked code-1
asked summary-1
asked explain-1
Saved 8 answers from Qwen/Qwen2.5-7B-Instruct-AWQ to .../quality-results/Qwen__Qwen2.5-7B-Instruct-AWQ.json
Automatic check (only prompts with must_contain):
  Qwen/Qwen2.5-7B-Instruct-AWQ: 6 of 6
  Qwen/Qwen2.5-7B-Instruct: 6 of 6
```

The full answers are in [review.md](review.md).

Restoring the original model:

```text
persistentvolumeclaim/hf-cache unchanged
deployment.apps/vllm configured
service/vllm unchanged
```

## Round 2: 30 harder prompts

Status (2026-12-26): done. Original 21 of 30, AWQ 19 of 30 by reading the answers.

**Why:** eight easy prompts showed no difference. These 30 ([quality-prompts-hard.jsonl](../../bench/quality-prompts-hard.jsonl)) cover multi-step maths, logic, extraction with changes and traps, strict formats, code reading and fixing, and text. 26 have an automatic check; the expected answers were verified on the laptop. The check only looks for the expected text, so read the answers too.

The results go to a separate folder, so round 1 is kept. `--max-tokens 800` leaves room for worked answers.

1. Laptop (PowerShell, in the repo folder): copy the prompts to the VM.

```powershell
scp -P <PORT> bench\quality-prompts-hard.jsonl root@<VM_IP>:ai-inference/bench/
```

2. VM: with the original model running, start the port-forward and ask.

```bash
cd ~/ai-inference && export KUBECONFIG=$HOME/.kube/config
kubectl rollout status deploy/vllm --timeout=30m
pkill -f "port-forward svc/vllm"; sleep 3
kubectl port-forward svc/vllm 8000:8000 > /tmp/pf.log 2>&1 &
sleep 3
curl -s localhost:8000/v1/models; echo
python3 bench/quality-test.py ask --prompts bench/quality-prompts-hard.jsonl --out bench/quality-results-hard --max-tokens 800
```

3. VM: switch to AWQ, ask again and compare.

```bash
sed -e 's|vllm-openai:latest|vllm-openai:v0.35.0|' -e 's|Qwen2.5-7B-Instruct|Qwen2.5-7B-Instruct-AWQ|' k8s/vllm.yaml | kubectl apply -f -
kubectl rollout status deploy/vllm --timeout=30m
pkill -f "port-forward svc/vllm"; sleep 3
kubectl port-forward svc/vllm 8000:8000 > /tmp/pf.log 2>&1 &
sleep 3
curl -s localhost:8000/v1/models; echo
python3 bench/quality-test.py ask --prompts bench/quality-prompts-hard.jsonl --out bench/quality-results-hard --max-tokens 800
python3 bench/quality-test.py report --out bench/quality-results-hard
```

4. VM: restore the original model. Laptop: copy the results.

```bash
pkill -f "port-forward svc/vllm"
sed 's|vllm-openai:latest|vllm-openai:v0.35.0|' k8s/vllm.yaml | kubectl apply -f -
```

```powershell
scp -r -P <PORT> "root@<VM_IP>:ai-inference/bench/quality-results-hard" bench
```

First attempt at step 2 (2026-12-26): the port-forward exited at once (`Exit 1`) and `ask` failed with `ConnectionRefusedError`. No answers were saved.

Cause, from `/tmp/pf.log`: `bind: address already in use`. The old port-forward was still holding port 8000 although its pod had been replaced; it then stopped with `lost connection to pod`. `kubectl get pods -l app=vllm` showed `1/1 Running`. Fix: check that port 8000 is free (`ss -ltnp | grep :8000` prints nothing), then start the port-forward again.

Retry succeeded:

```text
Saved 30 answers from Qwen/Qwen2.5-7B-Instruct to bench/quality-results-hard/Qwen__Qwen2.5-7B-Instruct.json
```

First attempt at step 3 (2026-12-26): the port-forward exited again (`Exit 1`), `ask` failed with `ConnectionRefusedError`, and `report` said `Need the answers of exactly 2 models ... found 1`. The reason for this exit was not captured.

Change for the retry: no port-forward. On a single k3s machine the Service's cluster address is reachable directly, so the script is pointed at it.

First, check that AWQ is the model being served. `rollout status` waits until vLLM is ready, `VLLM=...` stores the Service address, and `curl` asks which model is loaded (the name should end in `-AWQ`):

```bash
cd ~/ai-inference && export KUBECONFIG=$HOME/.kube/config
kubectl rollout status deploy/vllm --timeout=30m
VLLM=http://$(kubectl get svc vllm -o jsonpath='{.spec.clusterIP}'):8000
curl -s $VLLM/v1/models; echo
```

Output (shortened), 2026-12-26: AWQ is loaded.

```text
deployment "vllm" successfully rolled out
{"object":"list","data":[{"id":"Qwen/Qwen2.5-7B-Instruct-AWQ", ... "max_model_len":8192, ...}]}
```

Then, in the same terminal, send the 30 prompts to AWQ (`ask`) and score both sets of answers (`report`):

```bash
python3 bench/quality-test.py ask --url $VLLM --prompts bench/quality-prompts-hard.jsonl --out bench/quality-results-hard --max-tokens 800
python3 bench/quality-test.py report --out bench/quality-results-hard
```

Output of `ask`, 2026-12-26 (the 30 `asked ...` lines left out): AWQ answered all 30.

```text
Saved 30 answers from Qwen/Qwen2.5-7B-Instruct-AWQ to bench/quality-results-hard/Qwen__Qwen2.5-7B-Instruct-AWQ.json
```

First `report`, 2026-12-26: it stopped because a `review.md` was already there. When that file was made is not known.

```text
bench/quality-results-hard/review.md already exists and may hold your marks. Rename or delete it to make a new one.
```

Fix: rename the old `review.md` and its `key.json` (kept, not deleted; the two belong together because A and B are shuffled on every run), then run `report` again:

```bash
mv -n bench/quality-results-hard/review.md bench/quality-results-hard/review-old.md
mv -n bench/quality-results-hard/key.json bench/quality-results-hard/key-old.json
python3 bench/quality-test.py report --out bench/quality-results-hard
```

That failed: the script reads every `.json` file in the folder except `key.json` as a model's answers, so it counted `key-old.json` as a third.

```text
Need the answers of exactly 2 models in bench/quality-results-hard, found 3.
```

Fix: give the old key a name that does not end in `.json`, then run `report` again:

```bash
mv -n bench/quality-results-hard/key-old.json bench/quality-results-hard/key-old.txt
python3 bench/quality-test.py report --out bench/quality-results-hard
```

It worked (2026-12-26):

```text
Automatic check (only prompts with must_contain):
  Qwen/Qwen2.5-7B-Instruct-AWQ: 17 of 26
  Qwen/Qwen2.5-7B-Instruct: 18 of 26
Now read bench/quality-results-hard/review.md
```

| Model | Passed (automatic check) |
| --- | --- |
| Qwen2.5-7B-Instruct | 18 of 26 |
| Qwen2.5-7B-Instruct-AWQ | 17 of 26 |

A gap of one prompt. The check only looks for expected text, so read the answers before drawing a conclusion.

Next, from the laptop (PowerShell, in the repo folder), copy the results so the answers can be read:

```powershell
scp -r -P <PORT> "root@<VM_IP>:ai-inference/bench/quality-results-hard" bench
```

`<PORT>` is the VM's SSH port, the same one used to log in (`ssh -p` takes a small `p`, `scp -P` a capital one). Copied on 2026-12-26.

### Round 2 side-by-side review

Marked by Claude on 2026-12-26 from [review.md](../../bench/quality-results-hard/review.md), with the model names hidden; `key.json` was opened only after all 30 were marked. Check the marks yourself before quoting them.

| Model | Right, by reading (30 prompts) | Automatic check (26 prompts) |
| --- | --- | --- |
| Qwen2.5-7B-Instruct | 21 | 18 |
| Qwen2.5-7B-Instruct-AWQ | 19 | 17 |

Where they differed:

| Prompt | Original | AWQ | What happened |
| --- | --- | --- | --- |
| code-01 (mutable default argument) | right | wrong | AWQ said it prints `[2]`; it prints `[1, 2]` |
| code-03 (fix a binary search) | right | wrong | AWQ's fix still crashes on an empty list. The original's code is correct, though its explanation is garbled |

Both models got these nine wrong:

| Prompt | Correct answer |
| --- | --- |
| maths-06 (journey time) | 745 minutes (they said 735 and 625) |
| logic-01 (race order) | Meera |
| logic-02 (100 days after Wednesday) | Friday |
| logic-04 (mislabelled boxes) | Mixed |
| extract-03 (count error lines) | 3 |
| extract-04 (top salary in Sales) | Chetan |
| extract-05 (end of notice period) | 24 April |
| format-04 (refund rule) | REJECT |
| text-02 (Hindi translation) | both second sentences are nonsense |

Notes:

- Seven of the nine shared mistakes were on prompts that asked for the answer only. A likely reason is that the model had no room to work it out, but this was not tested.
- maths-07: both answers were cut off at 800 tokens, after reaching the right number (301).
- code-04: both gave the same query, marked right. It can repeat a row when two people share a salary, and `rank` as a column name fails in some databases (MySQL 8).

Result: AWQ did slightly worse, by two prompts out of 30, both about code. That is too few to say whether AWQ is really weaker at code. Most mistakes belong to the 7B model itself, with or without AWQ.

## Round 3: GSM8K maths benchmark

Status (2026-12-26): both models run. Original 84.9%, AWQ 83.4%.

**Why:** 30 prompts are too few to tell the models apart. GSM8K is a public set of school maths word problems with known answers (1,319 test questions), so a small difference in accuracy is easier to see. It measures maths only. The tool is `lm_eval`.

1. VM: install `lm_eval` in its own Python environment (`~/lmeval`), so the system Python is left alone.

```bash
apt-get update && apt-get install -y python3-venv
python3 -m venv ~/lmeval
~/lmeval/bin/pip install "lm_eval[api]"
```

Output (shortened), 2026-12-26: installed.

```text
Successfully installed ... lm_eval-0.4.13 ...
```

2. VM: trial run on 20 questions with AWQ, to catch setup mistakes before the full run.

```bash
cd ~/ai-inference && export KUBECONFIG=$HOME/.kube/config
VLLM=http://$(kubectl get svc vllm -o jsonpath='{.spec.clusterIP}'):8000
~/lmeval/bin/python -m lm_eval run --model local-chat-completions \
  --model_args model=Qwen/Qwen2.5-7B-Instruct-AWQ,base_url=$VLLM/v1/chat/completions,tokenizer_backend=None,num_concurrent=16,max_gen_toks=1024 \
  --tasks gsm8k --apply_chat_template --limit 20 \
  --output_path bench/gsm8k-trial --log_samples
```

`num_concurrent=16` sends 16 questions at a time. `max_gen_toks=1024` leaves room for worked answers (the default is 256). `--apply_chat_template` is needed for the chat address. `tokenizer_backend=None` avoids installing extra libraries. `--limit 20` stops after 20 questions. `--log_samples` saves every answer.

Output (shortened): the setup works. 20 questions took about 8 seconds.

```text
Requesting API: 100%| 20/20 [00:08<00:00,  2.34it/s]
|Tasks|Version|     Filter     |n-shot|  Metric   |   |Value|   |Stderr|
|gsm8k|      3|flexible-extract|     5|exact_match|↑  |  0.7|±  |0.1051|
```

`0.7` is 14 of 20 right. This only checks the setup; 20 questions are too few to judge the model.

3. VM: the full run on all 1,319 questions with AWQ. Same command without `--limit`, saving to a different folder. At the trial's speed it should take about 10 minutes.

```bash
~/lmeval/bin/python -m lm_eval run --model local-chat-completions \
  --model_args model=Qwen/Qwen2.5-7B-Instruct-AWQ,base_url=$VLLM/v1/chat/completions,tokenizer_backend=None,num_concurrent=16,max_gen_toks=1024 \
  --tasks gsm8k --apply_chat_template \
  --output_path bench/gsm8k-results --log_samples
```

Output (shortened), AWQ: all 1,319 questions in 7 minutes 28 seconds.

```text
Requesting API: 100%| 1319/1319 [07:28<00:00,  2.94it/s]
|Tasks|Version|     Filter     |n-shot|  Metric   |   |Value |   |Stderr|
|gsm8k|      3|flexible-extract|     5|exact_match|↑  |0.8340|±  |0.0102|
|     |       |strict-match    |     5|exact_match|↑  |0.1585|±  |0.0101|
```

We use `flexible-extract`, which takes the last number in the answer. `strict-match` only counts answers written in the exact form `#### 42`; it is low most likely because the chat model words its answers differently (not checked).

4. VM: switch to the original model and check that it is loaded (the name should not end in `-AWQ`).

```bash
sed 's|vllm-openai:latest|vllm-openai:v0.35.0|' k8s/vllm.yaml | kubectl apply -f -
kubectl rollout status deploy/vllm --timeout=30m
curl -s $VLLM/v1/models; echo
```

Output (shortened): the original model is loaded.

```text
deployment "vllm" successfully rolled out
{"object":"list","data":[{"id":"Qwen/Qwen2.5-7B-Instruct", ... "max_model_len":8192, ...}]}
```

5. VM: the same full run on the original model. Only the model name differs.

```bash
~/lmeval/bin/python -m lm_eval run --model local-chat-completions \
  --model_args model=Qwen/Qwen2.5-7B-Instruct,base_url=$VLLM/v1/chat/completions,tokenizer_backend=None,num_concurrent=16,max_gen_toks=1024 \
  --tasks gsm8k --apply_chat_template \
  --output_path bench/gsm8k-results --log_samples
```

Output (shortened), original model:

```text
|Tasks|Version|     Filter     |n-shot|  Metric   |   |Value |   |Stderr|
|gsm8k|      3|flexible-extract|     5|exact_match|↑  |0.8491|±  |0.0099|
|     |       |strict-match    |     5|exact_match|↑  |0.1994|±  |0.0110|
```

### GSM8K result

| Model | Right (`flexible-extract`, 1,319 questions) |
| --- | --- |
| Qwen2.5-7B-Instruct | 84.9% |
| Qwen2.5-7B-Instruct-AWQ | 83.4% |

AWQ scored 1.5 points lower, about 20 questions. Each score has an uncertainty of about 1 point (`Stderr`), so a gap this size could be chance. Both models answered the same questions, so comparing them question by question with the saved answers would be a sharper test (not done). This measures maths only.

Time taken, from the saved `results_*.json` files (`total_evaluation_time_seconds`, 16 questions at a time): original 692 s, AWQ 470 s. So the original took about 1.5 times as long. One run each, not a controlled speed test.

6. Laptop (PowerShell, in the repo folder): copy the results before destroying the VM.

```powershell
scp -r -P <PORT> "root@<VM_IP>:ai-inference/bench/gsm8k-results" bench
```

Grafana numbers for these runs: [metrics.md](metrics.md).
