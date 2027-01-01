# Learning plan, part 2: inference engineering

Modules 9 to 16, continuing the [distributed inference plan](distributed-inference-learning-plan.md) (modules 1 to 8). That plan covers how GPUs share a model. This one covers what companies ask about next: batching, caching, faster decoding, engines, cost and interviews.

Researched on 2026-12-31. The labs run on a laptop with plain Python. The GPU tests **have not been run**.

## What the research showed

| Topic | Who asks for it | Before this plan |
| --- | --- | --- |
| KV cache size, batching, first-token against per-token speed | Every interview guide read | Measured, not studied |
| Prefix caching and cache-aware routing | Baseten, Fireworks, llm-d | Switched on, never tested |
| Speculative decoding | Baseten, Together, Fireworks | Optional step in Test 5 |
| Separate prefill and decode | Baseten, Fireworks | Reading only |
| vLLM, SGLang, TensorRT-LLM | Baseten, Together, Fireworks | vLLM only |
| JSON output and LoRA | Baseten | Missing |
| Cost per token, use of the GPU | Baseten, most cost articles | Cost at full load only |
| Benchmarks, quality checks, autoscaling | Baseten, interview guides | **Done** (Tests 1 to 4, KEDA) |
| Profiling and GPU kernels (CUDA, Triton) | Fireworks performance role, Baseten kernel role | Profiling in module 7; kernels missing |

Company rows come from their own job posts and engineering pages: [Baseten performance role](https://jobs.ashbyhq.com/baseten/7cb19a05-8e5b-44cf-b3e7-19949e2eff04), [Baseten platform role](https://jobs.ashbyhq.com/baseten/14c4a663-0b1f-4c11-93ff-1359741ee456), [Fireworks performance role](https://jobs.ashbyhq.com/fireworks/7ad6d17e-950e-4413-be33-9c1489f069d8), [Together field role](https://job-boards.greenhouse.io/togetherai/jobs/5131941007). Interview guides are written by third parties, not the companies.

## Progress

| # | Module | Where | Priority | Done |
| --- | --- | --- | --- | --- |
| 9 | Batching and scheduling | Laptop | First | |
| 10 | Prefix caching and routing | Laptop, then Tests 6 and 7 | First | |
| 11 | Speculative decoding | Laptop, then Test 8 | First | |
| 12 | KV cache beyond the GPU | Reading, then Test 9 | Second | |
| 13 | Choosing an engine | Reading, then Test 10 | Second | |
| 14 | JSON output and LoRA | Reading, then Test 11 | Third | |
| 15 | Cost | Laptop | First | |
| 16 | Interview practice | Laptop | Throughout | |

Run the labs from the project folder, for example `python labs/serving/lab6_batching.py`. As before: predict, run, explain. **The labs are simulations with invented timings.** Use them for the pattern, never as a benchmark.

---

## Module 9: Batching and scheduling

**Learn**

- **Prefill** reads the prompt all at once and is limited by calculation. **Decode** writes one token at a time and is limited by memory speed.
- Each decode step reads all the weights, whether for 1 person or 30. Sharing that read is why batching is cheap.
- **Static batching** waits for the longest answer. **Continuous batching** gives a free place to the next request at once.
- **Chunked prefill** reads a long prompt in pieces, so other people's answers do not freeze. vLLM: `--max-num-batched-tokens`.

**Do:** run `lab6_batching.py`. Then set `SLOTS` to 32. Why does the gain shrink as the batch grows?

<details><summary>Answer</summary>

The cost of reading the weights is already shared by many requests, so the cost that each request adds starts to matter. There are also only 64 requests, so places stay empty near the end. On a real GPU the KV cache fills up too.

</details>

**Read:** the first four steps of [From $19 to $0.16](https://udaykamath.substack.com/p/from-19-to-016-a-step-by-step-guide). The author measured each step with Qwen2.5-7B, the model used in this project.

---

## Module 10: Prefix caching and routing

**Learn**

- Requests that **start** with the same tokens can reuse the KV cache of that part. The match stops at the first difference.
- A date or user name at the top of the prompt stops reuse of everything after it. Put fixed text first.
- With several copies, each has its own cache. Round robin ignores that. Sending everything to the copy with the cache overloads it.

**Do:** run `lab7_prefix_routing.py` and explain why the router with the **highest** cache rate is the slowest. Then set `SYSTEM = 0`. What changes, and why?

<details><summary>Answer</summary>

Every conversation starts with the same system prompt, so the first copy always looks best and gets all requests.

With `SYSTEM = 0` the cache rates fall, but "cache only" still sends everything to the first copy: a new conversation is cached nowhere, and the tie goes to the first in the list. A router must look at load too.

</details>

**In practice:** [Baseten reports](https://www.baseten.co/blog/how-baseten-achieved-2x-faster-inference-with-nvidia-dynamo/) 50% lower time to first token with cache-aware routing, on long coding prompts with an 89% hit rate. [llm-d](https://github.com/llm-d/llm-d) does this on Kubernetes, which makes it the closest match to this project.

**Read:** [vLLM prefix caching](https://docs.vllm.ai/en/latest/features/automatic_prefix_caching.html).

---

## Module 11: Speculative decoding

**Learn**

- A cheap method guesses a few tokens; the large model checks them all in one pass.
- With correct accept and reject rules, the large model's probabilities do not change.
- It uses spare calculation. A quiet server has plenty; a busy one does not.

| Method | Where guesses come from | Extra model |
| --- | --- | --- |
| N-gram | Text already in the prompt | No |
| Suffix | The prompt and earlier answers | No |
| Draft model | A small model | Yes |
| EAGLE-3, MTP | A small head that reads the large model's internal state | Head only |
| DFlash, DSpark | Several tokens guessed in parallel | Yes, trained for the model |

**Do:** run `lab8_speculative.py`. At how many people does it stop helping when 60% of guesses are accepted? Then set `GUESSES = 6` and compare 1 person with 64.

**Read:** [vLLM speculative decoding](https://docs.vllm.ai/en/latest/features/speculative_decoding/); the abstract of [DSpark](https://arxiv.org/abs/2607.05147), which checks fewer guesses when the server is busy.

---

## Module 12: KV cache beyond the GPU

**Learn**

- When the cache is full, old entries are thrown away and a returning user's whole conversation is read again.
- **Offloading** moves them to CPU memory or disk instead. Loading them back is usually faster than reading again, for long conversations.
- **Separate prefill and decode:** different GPUs read and write, and the cache is sent between them. Long prompts then stop disturbing answers, but two ordinary copies can produce more tokens in total.

| Tool | What it does |
| --- | --- |
| vLLM `--kv-offloading-size` | Built-in offload to CPU memory |
| [LMCache](https://docs.lmcache.ai/) | CPU, disk and shared cache for several servers |
| [SGLang HiCache](https://docs.sglang.io/advanced_features/hicache.html) | GPU, CPU and storage levels in SGLang |
| [Strata](https://arxiv.org/abs/2508.18572) | Research built on SGLang: faster loading, and scheduling that allows for loading time |
| NVIDIA Dynamo, [llm-d](https://github.com/llm-d/llm-d) | Routing, offloading and separate prefill and decode across many servers |

**Work it out:** Qwen2.5-7B needs 57 KB of cache per token (module 3). How long does an 8,192-token conversation take to load over PCIe at 20 GB/s? How long to read again at 8,000 tokens per second?

<details><summary>Answer</summary>

About 470 MB, so roughly 23 ms to load against about 1 second to read again. Real loading is slower than the link speed, because the cache is stored in many small pieces. That is the problem Strata works on.

</details>

---

## Module 13: Choosing an engine

| Engine | Good for | Limit |
| --- | --- | --- |
| **vLLM** | The usual default: many models and many kinds of hardware | Needs tuning for each workload |
| **SGLang** | Conversations and agents that share text; very large models | Check that your model and hardware are supported |
| **TensorRT-LLM** | Newest NVIDIA cards at scale | NVIDIA only, harder to set up |
| **llama.cpp, Ollama** | Laptops, one or a few users | Not built for heavy traffic |
| **AirLLM** | Proving that a huge model can run on a tiny GPU | Far too slow to serve |

**AirLLM** loads one layer at a time from disk, uses it and drops it. Its idea is worth knowing, but its [reported speed](https://dev.to/arshtechpro/airllm-runs-a-70b-model-on-a-4gb-gpu-its-true-and-thats-not-the-interesting-part-hha) for Kimi K3 is 292 seconds per token.

**Work it out:** a 70B model at 2 bytes per weight is 140 GB. With a disk that reads 3.5 GB/s, how long does one token take?

<details><summary>Answer</summary>

About 40 seconds, because every token needs all the weights. A 100-token answer takes over an hour.

</details>

**Comparing engines fairly:** same GPU, model files, prompts and client, and the **same memory for the KV cache**. In [one published test](https://www.systemdesign.academy/llm-inference-interview-questions), SGLang wrote 222 tokens per second with its defaults and 606 with memory matched, against 639 for vLLM. Do not trust a "29% faster" headline without checking this.

---

## Module 14: JSON output and LoRA

- **Structured output:** at each step the engine blocks tokens that would break the JSON schema. This guarantees the shape, not the facts, and an answer cut off by `max_tokens` is still incomplete.
- **LoRA:** many fine-tuned versions share one base model, each adding a small file. It saves GPUs, but reserves memory that the KV cache could use.

**Read:** [structured outputs](https://docs.vllm.ai/en/latest/features/structured_outputs.html); [LoRA adapters](https://docs.vllm.ai/en/latest/features/lora.html).

---

## Module 15: Cost

Most articles and posts repeat the same few ideas. In rough order of what to try first:

| Idea | Why it saves | Watch out for |
| --- | --- | --- |
| Keep the GPU busy | An idle GPU costs the same | Waiting times rise near the limit |
| Cap answer length on the server | One endless answer holds a place for minutes | Cut-off answers |
| Fixed text first in the prompt | Reuses the prefix cache | A date or name at the top |
| 4-bit or 8-bit weights | More users per GPU | Check quality, as in Test 2 |
| Small model first, large if needed | Easy requests cost less | Measure wrong routing; a different model cannot reuse the cache |
| Batch work at quiet hours | Fills idle time | Only for work that can wait |
| Offload the KV cache | Avoids reading conversations again | Needs memory and a fast link |
| Reuse answers to similar questions (semantic cache) | Skips the model | Wrong, old or another customer's answer |
| Interruptible (spot) GPUs | Lower price | Can vanish; needs spare capacity |

**Do:** run `lab10_cost.py`. It uses this project's measured numbers and **made-up API prices**. Put in a real price list, then explain why the GPU can be cheaper per token and still cost more per day.

**Break-even claims disagree.** One [Substack guide](https://theaiengineer.substack.com/p/should-you-self-host-inference) says about 2 million tokens a day; others say 50 million against cheap open-model APIs. The answer depends on the price you compare with and how busy the GPU is, so calculate your own.

---

## Module 16: Interview practice

**How interviews are described** ([general](https://outcomeschool.com/blog/llm-inference-engineer-interview), [Baseten](https://www.techinterview.org/post/3233477134/baseten-engineering-interview/), [Fireworks](https://www.techinterview.org/companies/fireworks-ai/); third-party guides):

1. **Practical build:** make a small server faster and prove it, sometimes with a coding agent. Measure, change one thing, check the answers are the same, measure again.
2. **Fundamentals:** prefill and decode, KV cache size, batching.
3. **Depth:** quantization, speculative decoding, caching, and when each one hurts.
4. **System design:** serve a large model with a latency target and a budget.
5. **Coding:** often queues, limits and timeouts. Fireworks kernel roles also expect CUDA.

**Do:** write your own solution to the task at the top of `lab9_fair_dispatch.py`, then compare. Say aloud what happens to a small model's requests when another model is stuck.

**Practise these aloud, in two minutes each.** The third column is your own evidence.

| Question | Module | Use this |
| --- | --- | --- |
| How large is the KV cache for 8,192 tokens? | 3 | 57 KB per token, about 470 MB |
| Why did time to first token jump under load? | 9 | 0.65 s at 4 requests/s, 7.91 s at 8 ([results](../bench/results.md)) |
| What do you do when a rush arrives and you cannot add a GPU? | 9 | [Test 1](../tests/01-burst/README.md) |
| How do you prove quantization did not hurt quality? | 15 | [Test 2](../tests/02-quality/README.md): GSM8K 84.9% and 83.4% |
| Does a second GPU double capacity? | 4 | [Test 3](../tests/03-two-gpu/README.md) |
| Split the model or run copies? | 4 | Tests 3 and 5 |
| What should autoscaling watch? | 9 | Queue length, not CPU or "GPU busy" |
| The cache rate went up but p99 got worse. Why? | 10 | Lab 7 |
| When does speculative decoding slow a server down? | 11 | Lab 8 |
| When should you separate prefill and decode? | 12 | Reading only: say so |
| How would you compare vLLM and SGLang? | 13 | Method above |
| When is an API cheaper than your own GPU? | 15 | Lab 10 |
| Serve a 70B model under 200 ms to first token. | All | Start with weights, cache, traffic and budget |

**More questions:** [50 with measured answers](https://www.systemdesign.academy/llm-inference-interview-questions). **Free book:** [Inference Engineering](https://www.baseten.co/inference-engineering/) by Philip Kiely of Baseten, which can be read online.

---

## GPU tests for these modules

All tests, done and planned, are sorted by category in [tests/README.md](../tests/README.md), with the running order and settings. The ones for this plan are 6 to 11. **None has been run.** [Test 6](../tests/06-prefix-caching/README.md) and [Test 8](../tests/08-speculative-decoding/README.md) are written; the others are not.

**Start with Test 6, prefix caching.** It mostly changes one setting and is an open item in [bench/results.md](../bench/results.md). The results so far used random prompts that could not be cached.

## Newest topics to follow

Know what these are and why they matter. No need to run them.

| Topic | In one line |
| --- | --- |
| [Agent-aware scheduling](https://vllm.ai/blog) (vLLM, December 2026) | Agents make many linked calls, so schedule the whole task and keep its cache |
| [Leyline](https://arxiv.org/abs/2606.01065) | Agents edit their history, which breaks prefix caching; this edits the cache instead |
| [DSpark](https://arxiv.org/abs/2607.05147) | Speculative decoding that adapts to load |
| [Fleet simulation](https://arxiv.org/abs/2603.16054) | How many GPUs to buy, using queues and real request lengths |
| [InferenceX](https://inferencex.semianalysis.com/) | Public benchmark of hardware and engines, updated often |
| Reasoning models | Users wait for the first **answer** token, after all the thinking tokens |

## Not covered

- **Writing GPU kernels** in CUDA or Triton. Needed for kernel roles; a separate, longer course.
- **Image, video and speech models.**
- **NCP-GENL topics** still missing from both plans: fine-tuning, prompt engineering, data preparation and safety.

## Limits of this research

- **LinkedIn** posts could not be read properly: search returned mostly profiles. Nothing here rests on LinkedIn.
- **Medium** refused automated reading, so only search summaries were seen. The advice to cap answer length comes from there.
- Company speed claims are their own measurements, not independent tests.
