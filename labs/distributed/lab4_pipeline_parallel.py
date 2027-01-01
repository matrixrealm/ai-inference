"""Lab 4: split by layers instead. GPU 0 runs the first half, GPU 1 the second half."""
import torch
import torch.distributed as dist

from common import GPUS, device, run, say

SIZE, LAYERS = 256, 6


def lab(rank):
    torch.manual_seed(0)
    layers = [torch.randn(SIZE, SIZE) / SIZE ** 0.5 for _ in range(LAYERS)]
    x = torch.randn(1, SIZE)
    expected = x
    for W in layers:
        expected = torch.tanh(expected @ W)

    per_gpu = LAYERS // GPUS
    first = rank * per_gpu
    mine = [W.to(device(rank)) for W in layers[first:first + per_gpu]]
    say(rank, f"holds layers {first} to {first + per_gpu - 1}")

    if rank == 0:
        h = x.to(device(rank))
    else:
        h = torch.empty(1, SIZE, device=device(rank))
        dist.recv(h, src=rank - 1)             # wait here: idle until GPU 0 is done
    for W in mine:
        h = torch.tanh(h @ W)
    if rank < GPUS - 1:
        dist.send(h, dst=rank + 1)
        say(rank, f"sent {h.numel() * h.element_size()} bytes, once, then free for the next request")
    else:
        error = (h.cpu() - expected).abs().max().item()
        say(rank, f"finished; largest error against one GPU: {error:.7f}")


if __name__ == "__main__":
    run(lab)
