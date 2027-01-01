"""Lab 6: why servers batch, and why one long prompt can freeze everyone.

A simulation, not a real model. Each step writes one token for every active
request. Most of a step is reading the weights, which costs the same for 1
request or for 8. The times below are invented; the pattern is what matters.
"""
import random

SLOTS = 8           # how many requests fit in the batch
READ_WEIGHTS = 10   # ms per step, however many requests share it
PER_REQUEST = 0.3   # ms per step for each active request
PER_PROMPT_TOKEN = 0.1  # ms to read one prompt token

random.seed(1)
lengths = [random.randint(10, 200) for _ in range(64)]  # tokens each answer needs


def one_at_a_time():
    now, finished = 0, []
    for length in lengths:
        now += length * (READ_WEIGHTS + PER_REQUEST)
        finished.append(now)
    return finished


def static():
    """Start 8 together; nobody new joins until the longest one is done."""
    now, finished = 0, []
    for i in range(0, len(lengths), SLOTS):
        batch = lengths[i:i + SLOTS]
        for step in range(1, max(batch) + 1):
            active = sum(length >= step for length in batch)
            now += READ_WEIGHTS + PER_REQUEST * active
            finished += [now] * sum(length == step for length in batch)
    return finished


def continuous():
    """As soon as one request finishes, the next one takes its place."""
    now, finished, waiting, active = 0, [], list(lengths), []
    while waiting or active:
        while waiting and len(active) < SLOTS:
            active.append(waiting.pop(0))
        now += READ_WEIGHTS + PER_REQUEST * len(active)
        active = [left - 1 for left in active]
        finished += [now] * active.count(0)
        active = [left for left in active if left > 0]
    return finished


print("Part 1: 64 answers, all requested at once\n")
print(f"{'Method':<15}{'Total time':>12}{'Tokens/s':>10}{'Average wait':>14}")
for name, method in [("One at a time", one_at_a_time), ("Static", static), ("Continuous", continuous)]:
    done = method()
    assert len(done) == len(lengths)
    total = max(done) / 1000
    print(f"{name:<15}{total:>10.1f} s{sum(lengths) / total:>10.0f}{sum(done) / len(done) / 1000:>12.1f} s")

print("\nPart 2: 7 people are receiving answers when a 12,000-token prompt arrives\n")
print(f"{'Prompt tokens per step':<24}{'Longest freeze':>15}{'New prompt read in':>20}")
for budget in (12_000, 2_048, 512):
    left, steps = 12_000, []
    while left > 0:
        piece = min(left, budget)
        left -= piece
        steps.append(READ_WEIGHTS + PER_REQUEST * 7 + PER_PROMPT_TOKEN * piece)
    print(f"{budget:<24}{max(steps):>12.0f} ms{sum(steps):>17.0f} ms")
