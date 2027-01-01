"""Lab 5: keeping parameters in sync. This is needed in TRAINING, not in inference.

Both GPUs hold a full copy of the model and see different data.
"""
import copy

import torch
import torch.distributed as dist
from torch.nn.parallel import DistributedDataParallel

from common import GPUS, USE_GPU, device, run, say

STEPS = 20


def new_model():
    return torch.nn.Sequential(torch.nn.Linear(8, 16), torch.nn.Tanh(), torch.nn.Linear(16, 1))


def flat(model):
    return torch.cat([p.detach().flatten() for p in model.parameters()])


def gap_between_gpus(model):
    """Largest difference between the two copies of the weights."""
    mine = flat(model)
    copies = [torch.empty_like(mine) for _ in range(GPUS)]
    dist.all_gather(copies, mine)
    return (copies[0] - copies[1]).abs().max().item()


def train(model, x, y, sync_by_hand=False):
    optimizer = torch.optim.SGD(model.parameters(), lr=0.1)
    for _ in range(STEPS):
        optimizer.zero_grad()
        torch.nn.functional.mse_loss(model(x), y).backward()
        if sync_by_hand:
            for p in model.parameters():
                dist.all_reduce(p.grad)        # add both GPUs' gradients...
                p.grad /= GPUS                 # ...and take the average
        optimizer.step()
    return model


def lab(rank):
    where = device(rank)
    torch.manual_seed(100 + rank)              # different starting weights on purpose
    start = new_model().to(where)
    say(rank, f"gap at the start:                 {gap_between_gpus(start):.6f}")
    for p in start.parameters():
        dist.broadcast(p.data, src=0)          # step 1 of syncing: same starting weights
    say(rank, f"gap after broadcast:              {gap_between_gpus(start):.6f}")

    torch.manual_seed(0)
    all_x = torch.randn(64, 8)
    all_y = all_x.sum(dim=1, keepdim=True)
    my_x, my_y = all_x.chunk(GPUS)[rank].to(where), all_y.chunk(GPUS)[rank].to(where)

    alone = train(copy.deepcopy(start), my_x, my_y)
    say(rank, f"gap, no syncing while training:   {gap_between_gpus(alone):.6f}   (two different models)")

    by_hand = train(copy.deepcopy(start), my_x, my_y, sync_by_hand=True)
    say(rank, f"gap, gradients averaged by hand:  {gap_between_gpus(by_hand):.6f}")

    ddp = DistributedDataParallel(copy.deepcopy(start), device_ids=[rank] if USE_GPU else None)
    train(ddp, my_x, my_y)
    say(rank, f"gap, PyTorch DDP:                 {gap_between_gpus(ddp):.6f}")

    one_gpu = train(copy.deepcopy(start), all_x.to(where), all_y.to(where))
    difference = (flat(by_hand) - flat(one_gpu)).abs().max().item()
    say(rank, f"by hand vs one GPU with all data: {difference:.6f}")


if __name__ == "__main__":
    run(lab)
