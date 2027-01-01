"""Starts two processes that act as two GPUs. Each lab imports run() from here.

On a laptop they talk through "gloo" (ordinary CPU memory). On a machine with
two NVIDIA GPUs, set LAB_GPU=1 and they use "nccl", as vLLM does.
"""
import os
import tempfile
from pathlib import Path

import torch
import torch.distributed as dist
import torch.multiprocessing as mp

GPUS = 2
USE_GPU = os.environ.get("LAB_GPU") == "1"


def device(rank):
    return torch.device(f"cuda:{rank}" if USE_GPU else "cpu")


def say(rank, text):
    """Print in order: GPU 0 first, then GPU 1."""
    for turn in range(GPUS):
        if turn == rank:
            print(f"[GPU {rank}] {text}", flush=True)
        dist.barrier()


def _start(rank, lab, meeting_file):
    # "rank" is the number of this process: 0 or 1.
    if USE_GPU:
        torch.cuda.set_device(rank)
    dist.init_process_group("nccl" if USE_GPU else "gloo", rank=rank, world_size=GPUS,
                            init_method=Path(meeting_file).as_uri())
    try:
        lab(rank)
    finally:
        dist.destroy_process_group()


def run(lab):
    if USE_GPU and torch.cuda.device_count() < GPUS:
        raise SystemExit(f"LAB_GPU=1 needs {GPUS} GPUs, found {torch.cuda.device_count()}.")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        mp.spawn(_start, args=(lab, str(Path(folder) / "meet")), nprocs=GPUS)
