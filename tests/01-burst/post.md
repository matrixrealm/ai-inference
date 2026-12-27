# 600 requests hit one GPU. A queue limit helped more than a smaller model.

What happens when a rush of requests arrives and you cannot add a GPU? I tried it on one RTX 3090 running vLLM on Kubernetes.

## The test

- **Model:** Qwen2.5-7B-Instruct, and its compressed version, Qwen2.5-7B-Instruct-AWQ
- **Server:** vLLM v0.35.0 on k3s, one RTX 3090 (24 GB), prefix caching on
- **Burst:** 600 requests at 20 per second, sent with `vllm bench serve`
- **Each request:** 1,024 random input tokens and 256 output tokens
- **Success:** answered within 30 seconds

Two things changed between runs: the model, and a **queue limit**.

A queue limit (`--max-num-queued-reqs`) is the most requests vLLM holds at once, running and waiting together. Extra requests are turned away at once with HTTP 503.

```
600 requests --> [ vLLM holds at most N ] --> GPU
                        |
                        +--> full? "503, try again later"
```

## The results

| Setting | Model | Answered within 30 s | Answered in total | Rejected | Slowest answer | Last answer at |
| --- | --- | --- | --- | --- | --- | --- |
| No limit | Original | 23 | 600 | 0 | 190 s | 219 s |
| No limit | AWQ | 0 | 600 | 0 | 186-193 s | 210-217 s |
| Limit 20 | Original | 80 | 80 | 520 | 10 s | 38 s |
| Limit 20 | AWQ | 100 | 100 | 500 | 7-8 s | 35-36 s |
| Limit 80 | Original | 87 | 100 | 500 | 31 s | 38 s |
| Limit 80 | AWQ | 110 | 124 | 476 | 30 s | 38 s |

No request failed with an error other than the intended rejections.

## What I learned

**1. Accepting everything served almost nobody in time.** All 600 requests were eventually answered, but the server finished about 2.7 per second while 20 arrived. Half of the users waited more than 86 seconds for the first word.

**2. A queue limit changed that.** On the original model, answers within 30 seconds went from 23 to 80. The price is that most requests were turned away. Your application has to handle that, by retrying or showing a "busy" message.

**3. AWQ helped only together with the limit.** With a limit it answered about 25% more in time. Without one it answered none in time, although it finished the whole burst slightly sooner. My guess is that the extra memory let it take on more requests at once, slowing each one. I have not confirmed that.

**4. A higher limit bought little.** Going from 20 to 80 gave about 10% more answers in time and made them three to four times slower.

## What to use

| If you care most about | Choose |
| --- | --- |
| Fast answers | AWQ with a limit of 20 |
| The most users served in time | AWQ with a limit of 80 |
| Nobody turned away, delay is fine (batch jobs) | No limit |

## Limits of this test

- One machine, and most settings were run once or twice.
- Random text of one fixed length. Real traffic has mixed lengths and shared system prompts.
- **AWQ answer quality is not measured yet.** Do not switch models on these numbers alone.
- The right queue limit depends on your GPU, request size and deadline. Measure your own.

## Reproduce it

```bash
git clone https://github.com/matrixrealm/ai-inference.git && cd ai-inference
bash setup.sh
export KUBECONFIG=$HOME/.kube/config
bash bench/burst-test.sh            # limit worked out from the first run
LIMIT=80 bash bench/burst-test.sh   # or choose it yourself
```

Full commands and raw tables: [README.md](README.md).

---

## Short version for social media

> I sent 600 requests in 30 seconds to one RTX 3090 running vLLM.
>
> Accept everything: 23 answered within 30 s.
> Cap the queue at 20: 80 answered in time, the rest told "busy" immediately.
> Cap it and use the AWQ model: 100.
>
> The smaller model alone did not help. Deciding how many requests to accept did.
>
> (One machine, random prompts, answer quality not yet measured.)
