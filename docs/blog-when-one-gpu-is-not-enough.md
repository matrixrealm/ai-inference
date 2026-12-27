# When one GPU is not enough

## The question

What do you do when more requests arrive than your GPU can answer? I tested three things: a queue limit, a compressed model, and a second GPU.

- **Models:** Qwen2.5-7B-Instruct, and its compressed version, Qwen2.5-7B-Instruct-AWQ
- **Server:** vLLM v0.35.0 on k3s (a small Kubernetes)
- **Hardware:** two rented RTX 3090s (24 GB each), $0.638 an hour
- **Load:** about 1,000 tokens in and 256 tokens out per request
- **Success:** an answer within 30 seconds

This follows my earlier posts on setting up the model, watching it, and scaling it with KEDA.

## A queue limit helped most

I sent 600 requests at 20 a second to one GPU. With no limit, the original model answered only 23 within 30 seconds. With a limit, it answered up to 87.

A queue limit (`--max-num-queued-reqs`) tells vLLM to turn extra requests away at once instead of letting everyone wait.

![A queue limit turns extra requests away at once](images/blog-gpu-rush/01-queue-limit.png)

| Queue limit | Model | Answered within 30 s | Turned away | Slowest answer |
| --- | --- | --- | --- | --- |
| None | Original | 23 | 0 | 190 s |
| None | AWQ | 0 | 0 | 186–193 s |
| 20 | Original | 80 | 520 | 10 s |
| 20 | AWQ | 100 | 500 | 7–8 s |
| 80 | Original | 87 | 500 | 31 s |
| 80 | AWQ | 110 | 476 | 30 s |

- **AWQ helped only with a limit.** It then answered about 25% more in time.
- **A higher limit bought little.** Going from 20 to 80 added about 10% and made the slowest answer three to four times longer.
- **The cost is rejections.** Your app must retry, or tell the user it is busy.

## AWQ gave up very little quality

![AWQ was faster and scored slightly lower](images/blog-gpu-rush/02-awq-quality.png)

On 1,319 school maths problems (GSM8K), the original scored 84.9% and AWQ 83.4%. Each score is uncertain by about one point, so that gap could be chance.

On 30 harder prompts written for this test, the original got 21 right and AWQ 19. The two extra misses were both coding questions. An LLM judge marked the answers without knowing which model wrote them.

AWQ also finished the maths set sooner: 470 seconds against 692, sending 16 questions at a time. That was one run each.

## Adding a second GPU

### Way 1: a plain Service splits the requests

First I ran two copies of the original model, one per GPU, behind a plain Kubernetes Service. The Service splits requests between them from the start, with no waiting for one to fill up. In this run there was no queue limit, so nobody was turned away. All 600 requests arrived within about 30 seconds, far faster than the GPUs could answer them, so a long line formed. One GPU answered only 22 of the 600 within 30 seconds, and the longest wait was about three minutes. Two GPUs answered 53 in time, and their longest wait was about half that. Faster, but more than 9 in 10 people still waited too long.

![A plain Service splits requests between both GPUs](images/blog-gpu-rush/03-plain-service.png)

With a queue limit of 20, a full copy turns extra requests away, and nothing retries them on the other copy.

![Plain Service: share answered in time at 4 to 16 requests a second](images/blog-gpu-rush/04-plain-service-rates.png)

### Way 2: a router sends overflow to the second GPU

So I added a queue limit of 20 and a router. Each request goes to the first GPU, and moves to the second only if the first refuses it.

![A full first GPU passes the extra requests to the second](images/blog-gpu-rush/05-overflow.png)

![Overflow: share answered in time with the original or AWQ on the second GPU](images/blog-gpu-rush/06-overflow-rates.png)

- **At 4 requests a second,** the second try did most of the work. A second original model was nearly as good as AWQ, with full quality for everyone.
- **At 12 and 16,** AWQ served more people.
- **At 8,** there was little difference.

About half of the answers came from the second GPU, so it shares the load all the time. It is not an idle standby.

## What I would do, and what broke

1. **Set a queue limit first.** It is one setting, and it made the biggest difference.
2. **If your GPUs are only slightly overloaded, set up overflow before you buy another.** If one GPU refuses a request, try it on the other. At 4 requests a second, this raised answers in time from 88% to about 98%.
3. **Use AWQ where small quality losses are acceptable.** Check it on your own prompts, especially code.
4. **Test your own limit.** Mine was 20 per GPU, and each GPU's cache stayed about 25% full. A higher limit may do better with two GPUs; I did not test it.

Things that went wrong along the way:

- LiteLLM v1.115.1 would not start without a master key. I used its test-only override, which you should not do in production. The override is not in the repo, so add it yourself before running the router ([steps](../tests/04-routing/README.md)).
- The GPU driver appears to have been updated under the running machine, and the next run failed with a version mismatch.
- Grafana's delay percentiles were rough: one showed 598 seconds where the benchmark measured 183.

**Limits of these tests:** one rented machine, random prompts of a fixed length, and mostly one run per setting. The second-GPU tests used a different load script from the one-GPU test, so do not compare numbers between them.

The code and full results are on [GitHub](https://github.com/matrixrealm/ai-inference).
