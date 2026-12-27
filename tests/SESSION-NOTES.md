# Session notes: where to pick up (2026-12-26)

## Goal

Learn LLM inference serving on Kubernetes with vLLM by running four GPU tests, recording the commands, steps, reasons and outputs for later blog posts.

## How the user likes to work

- The user rents the VM and runs every command there; Claude gives exact commands and does not run anything on the VM unless asked.
- One step at a time, in simple, plain language.
- Keep the documents in this folder updated as results come in. Never write the VM's IP, port or any password into them.

## Where each test stands

| # | Test | State |
| --- | --- | --- |
| 1 | [Burst on one GPU](01-burst/README.md) | Done, limits 20 and 80. Blog draft: [post.md](01-burst/post.md) |
| 2 | [Answer quality](02-quality/README.md) | Done: 8 prompts, 30 harder ones, then GSM8K |
| 3 | [One GPU vs two](03-two-gpu/README.md) | Done: 3.7% in time on one GPU, 8.8% on two |
| 4 | [AWQ routing](04-routing/README.md) | Done |

Setup, machine details and Grafana: [README.md](README.md).

## Findings so far

- 600 requests at 20/s on one RTX 3090, answered within 30 s: no limit 23 (original), 0 (AWQ); limit 20: 80 and 100; limit 80: 87 and 110.
- A queue limit mattered most. AWQ added about 25% with a limit. A limit of 80 added little over 20 and made answers much slower.
- Quality round 1: both models passed 6 of 6 automatic checks; reading the answers showed no meaningful difference.
- GSM8K (1,319 maths questions): original 84.9%, AWQ 83.4%; a gap that could be chance.
- Quality round 2: by reading, original 21 of 30, AWQ 19 of 30 (automatic 18 and 17 of 26). The two differences were both code prompts; nine mistakes were shared.

## Next steps, in order

1. The user is destroying the VM (all results are copied to the laptop). A new machine is needed for any further test.
2. Commit the notes, results and prompts when the user asks.
3. Blog posts: results are for the queue limits stated; overflow was tested at a limit of 20 only (the limit-80 run could not start after a driver update on the VM).

## Things to remember

- Nothing from this work is committed: `tests/`, `bench/quality-prompts-hard.jsonl` and the result folders under `bench/` exist only on the laptop. `.idea/` is always left out of commits.
- Last pushed commit on `main`: `ed083bd` (quality and routing test scripts).
