"""Lab 9: an interview-style coding task.

"Send a batch of requests to several models. Respect a limit per model. One
slow or broken model must not hold up the others."

Try it yourself before reading dispatch().
"""
import asyncio
import time
from collections import defaultdict

LIMIT = 2          # requests running at once, per model
MAX_WAITING = 6    # more than this waiting for one model: refuse at once
TIMEOUT = 0.5      # seconds
SPEED = {"small": 0.02, "large": 0.10, "stuck": 60, "broken": None}


async def call_model(model):
    """Stands in for a real HTTP call."""
    if SPEED[model] is None:
        raise ConnectionError("connection refused")
    await asyncio.sleep(SPEED[model])


async def dispatch(requests, one_shared_limit=False):
    limits = defaultdict(lambda: asyncio.Semaphore(LIMIT))
    waiting = defaultdict(int)
    start = time.perf_counter()

    async def handle(model):
        lane = "everyone" if one_shared_limit else model
        if not one_shared_limit and waiting[model] >= MAX_WAITING:
            return model, "refused", 0.0           # say no now, not after a long wait
        waiting[model] += 1
        async with limits[lane]:
            waiting[model] -= 1
            try:
                await asyncio.wait_for(call_model(model), TIMEOUT)
                result = "ok"
            except asyncio.TimeoutError:
                result = "timeout"
            except ConnectionError:
                result = "error"                   # one failure stays one failure
        return model, result, time.perf_counter() - start

    return await asyncio.gather(*(handle(model) for model in requests))


def show(title, results):
    print(f"\n{title}\n{'Model':<9}{'Last answer':>12}   Results")
    for model in SPEED:
        mine = [r for r in results if r[0] == model]
        counts = defaultdict(int)
        for _, result, _ in mine:
            counts[result] += 1
        print(f"{model:<9}{max(r[2] for r in mine):>10.2f} s   {dict(counts)}")


batch = ["stuck"] * 4 + ["large"] * 10 + ["broken"] * 2 + ["small"] * 4
show("One limit shared by all models", asyncio.run(dispatch(batch, one_shared_limit=True)))
show("A limit per model", asyncio.run(dispatch(batch)))
