"""Lab 3: split attention by heads, with a KV cache, and generate step by step.

Four heads, two GPUs: each GPU runs two heads and keeps the KV cache of those two.
"""
import torch
import torch.distributed as dist

from common import GPUS, device, run, say

SIZE, HEADS, STEPS = 64, 4, 6
HEAD = SIZE // HEADS


def attention_step(token, weights, cache, heads):
    """One new token. Adds its key and value to the cache, then looks at all of them."""
    Wq, Wk, Wv, Wo = weights
    q, k, v = ((token @ W).view(1, heads, HEAD).transpose(0, 1) for W in (Wq, Wk, Wv))
    cache["k"] = torch.cat([cache["k"], k], dim=1)
    cache["v"] = torch.cat([cache["v"], v], dim=1)
    scores = torch.softmax(q @ cache["k"].transpose(1, 2) / HEAD ** 0.5, dim=-1)
    return (scores @ cache["v"]).transpose(0, 1).reshape(1, heads * HEAD) @ Wo


def empty_cache(heads, where):
    return {name: torch.empty(heads, 0, HEAD, device=where) for name in ("k", "v")}


def lab(rank):
    if HEADS % GPUS:
        raise SystemExit(f"{HEADS} heads cannot be shared equally by {GPUS} GPUs.")
    torch.manual_seed(0)
    full = [torch.randn(SIZE, SIZE) / SIZE ** 0.5 for _ in range(4)]     # Wq, Wk, Wv, Wo
    # Q, K, V are cut by columns (whole heads); the output matrix by rows.
    mine = [W.chunk(GPUS, dim=1)[rank].to(device(rank)) for W in full[:3]]
    mine.append(full[3].chunk(GPUS, dim=0)[rank].to(device(rank)))

    one_gpu_cache = empty_cache(HEADS, "cpu")
    my_cache = empty_cache(HEADS // GPUS, device(rank))
    token = torch.randn(1, SIZE)
    worst = 0.0
    for _ in range(STEPS):
        expected = attention_step(token, full, one_gpu_cache, HEADS)
        answer = attention_step(token.to(device(rank)), mine, my_cache, HEADS // GPUS)
        dist.all_reduce(answer)                # the only exchange in this step
        worst = max(worst, (answer.cpu() - expected).abs().max().item())
        token = expected                       # feed the answer back in, like generation

    say(rank, f"{STEPS} steps, largest error against one GPU: {worst:.7f}")
    say(rank, f"my KV cache: {tuple(my_cache['k'].shape)} (heads, tokens, size); "
              f"one GPU would hold {tuple(one_gpu_cache['k'].shape)}")


if __name__ == "__main__":
    run(lab)
