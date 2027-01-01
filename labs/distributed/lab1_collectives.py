"""Lab 1: the four ways GPUs exchange data. Everything later is built from these."""
import torch
import torch.distributed as dist

from common import GPUS, device, run, say


def lab(rank):
    # Each GPU starts with different numbers.
    mine = torch.tensor([1.0, 2.0], device=device(rank)) * (10 ** rank)
    say(rank, f"start:      {mine.tolist()}")

    # broadcast: GPU 0's copy replaces everyone's. Used to hand out starting weights.
    x = mine.clone()
    dist.broadcast(x, src=0)
    say(rank, f"broadcast:  {x.tolist()}")

    # all_reduce: add everyone's numbers; everyone gets the total.
    x = mine.clone()
    dist.all_reduce(x)
    say(rank, f"all_reduce: {x.tolist()}")

    # all_gather: everyone gets everyone's pieces, side by side.
    pieces = [torch.empty_like(mine) for _ in range(GPUS)]
    dist.all_gather(pieces, mine)
    say(rank, f"all_gather: {torch.cat(pieces).tolist()}")

    # send / recv: one GPU to one other GPU.
    if rank == 0:
        dist.send(mine, dst=1)
        say(rank, "send:       sent my numbers to GPU 1")
    else:
        x = torch.empty_like(mine)
        dist.recv(x, src=0)
        say(rank, f"recv:       {x.tolist()}")


if __name__ == "__main__":
    run(lab)
