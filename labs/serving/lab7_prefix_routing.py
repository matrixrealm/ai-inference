"""Lab 7: which copy of the model should get the next request?

Four copies, each with its own prefix cache. A simulation: 40 conversations of
6 turns, all starting with the same 2,000-token system prompt. Each copy works
on one request at a time, so a copy that gets too many builds a queue.
"""
import random

COPIES = 4
SYSTEM = 2_000        # tokens every request starts with
PER_TOKEN = 0.1       # ms to read one prompt token that is not cached
ANSWER = 100          # ms to write the answer

random.seed(1)
requests = []         # (arrival time, conversation, prompt length)
for chat in range(40):
    time, prompt = random.uniform(0, 8_000), SYSTEM
    for turn in range(6):
        prompt += random.randint(200, 1_500)     # the conversation grows
        requests.append((time, chat, prompt))
        time += random.uniform(1_500, 4_000)     # the person reads and types
requests.sort()


def simulate(choose):
    free_at = [0.0] * COPIES                     # when each copy finishes its queue
    caches = [{} for _ in range(COPIES)]         # conversation -> tokens cached
    waits, hit, total, count = [], 0, 0, [0] * COPIES
    for number, (now, chat, prompt) in enumerate(requests):
        cached = [c.get(chat, SYSTEM if c else 0) for c in caches]
        queue = [max(0.0, t - now) for t in free_at]
        copy = choose(number, cached, queue, prompt)
        reading = (prompt - cached[copy]) * PER_TOKEN
        waits.append(queue[copy] + reading)      # time to first token
        free_at[copy] = now + queue[copy] + reading + ANSWER
        caches[copy][chat] = prompt
        hit += cached[copy]
        total += prompt
        count[copy] += 1
    waits.sort()
    return 100 * hit / total, waits[len(waits) // 2], waits[int(len(waits) * 0.95)], count


def round_robin(number, cached, queue, prompt):
    return number % COPIES


def cache_only(number, cached, queue, prompt):
    return cached.index(max(cached))


def cache_and_load(number, cached, queue, prompt):
    first_token = [q + (prompt - c) * PER_TOKEN for q, c in zip(queue, cached)]
    return first_token.index(min(first_token))


print("TTFT = time to first token\n")
print(f"{'Router':<18}{'Cached':>8}{'TTFT middle':>13}{'TTFT p95':>11}   Requests per copy")
for name, choose in [("Round robin", round_robin), ("Cache only", cache_only), ("Cache and load", cache_and_load)]:
    hit, middle, p95, count = simulate(choose)
    print(f"{name:<18}{hit:>7.0f}%{middle:>10.0f} ms{p95:>8.0f} ms   {count}")
