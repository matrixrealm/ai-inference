"""Lab 2: split one layer across two GPUs and get the same answer as one GPU.

The feed-forward part of a transformer is two matrix multiplications:
    hidden = relu(x @ A)      answer = hidden @ B
Each GPU keeps half of A's columns and the matching half of B's rows.
"""
import torch
import torch.distributed as dist

from common import GPUS, device, run, say

SIZE, HIDDEN = 512, 2048


def lab(rank):
    torch.manual_seed(0)                       # both processes build the same full weights
    A = torch.randn(SIZE, HIDDEN) / SIZE ** 0.5
    B = torch.randn(HIDDEN, SIZE) / HIDDEN ** 0.5
    x = torch.randn(1, SIZE)                   # one token
    one_gpu_answer = torch.relu(x @ A) @ B     # what a single GPU would compute

    # Keep only this GPU's half. The full A and B are used above just for checking.
    my_A = A.chunk(GPUS, dim=1)[rank].to(device(rank))
    my_B = B.chunk(GPUS, dim=0)[rank].to(device(rank))
    before = (my_A.sum() + my_B.sum()).item()
    held = (my_A.numel() + my_B.numel()) / (A.numel() + B.numel())
    say(rank, f"holds {held:.0%} of the weights; sum of my weights: {before:.4f}")

    answer = torch.relu(x.to(device(rank)) @ my_A) @ my_B
    error = (answer.cpu() - one_gpu_answer).abs().max().item()
    say(rank, f"before all_reduce, largest error: {error:.4f}   (only half the sum)")

    dist.all_reduce(answer)                    # add the two halves together
    error = (answer.cpu() - one_gpu_answer).abs().max().item()
    say(rank, f"after  all_reduce, largest error: {error:.7f}")

    after = (my_A.sum() + my_B.sum()).item()
    say(rank, f"weights changed: {before != after}; "
              f"sent for this token: {answer.numel() * answer.element_size()} bytes, "
              f"weights held: {(my_A.numel() + my_B.numel()) * 4 / 1e6:.1f} MB")


if __name__ == "__main__":
    run(lab)
