# Test 8: speculative decoding on one GPU

The server guesses the next few tokens cheaply and lets the model check them together. This test finds how many users it takes before that stops helping.
Script: [speculative-test.sh](../../bench/speculative-test.sh).

Status (2026-12-31): written, not run on a GPU. The scripts were tried on a laptop against a stand-in server.

## Questions

1. How much faster is it for one person?
2. At how many users does the total speed fall below the normal server?
3. How much does the kind of work matter?

## Why this setup

| Choice | Why |
| --- | --- |
| `none`, `ngram`, `suffix` | The last two need no extra model or GPU memory for one |
| `eagle3`, as an extra step | Guesses with a small added model, so it may also help with new text |
| `chat` and `edit` | Chat writes new text. Edit returns given code with one name changed, which is easy to guess |
| 1, 8, 32 and 64 people, each asking again after an answer | The gain depends on how busy the GPU is |
| Answers end naturally, up to 512 tokens | Forcing longer answers makes models repeat themselves, which flatters guessing |
| Different prompts at every level | `suffix` learns from earlier answers; repeated prompts would be an unfair advantage |

A small Qwen2.5 model cannot be the guesser: vLLM requires equal vocabulary sizes, and Qwen2.5-0.5B (151,936) differs from 7B (152,064).

**Write down your prediction first,** using [lab 8](../../labs/serving/lab8_speculative.py). For comparison, [one published run](https://udaykamath.substack.com/p/from-19-to-016-a-step-by-step-guide) on a larger GPU (A100) with this model and `ngram` found 1.89 times the speed for one person editing code, and 0.72 times at 64.

## Machine

A VM with one RTX 3090, the same rental as [Test 6](../06-prefix-caching/README.md). The full test may take about an hour. This is an estimate.

## Commands (VM, inside tmux)

1. A quick trial:

```bash
cd ~/ai-inference && git pull && export KUBECONFIG=$HOME/.kube/config
USERS="1 8" bash bench/speculative-test.sh
```

Pass: 0 in the `Failed` column, and a number under `Guesses kept per try` for `ngram` and `suffix`. A `-` there means no guesses were made.

Output: not captured yet.

2. The full test:

```bash
bash bench/speculative-test.sh
```

Output: not captured yet.

3. Extra: EAGLE-3, added to the same results. Replace `<run>` with the folder name that step 2 printed.

```bash
OUT=bench/speculative-results/<run> MODES=eagle3 bash bench/speculative-test.sh
```

**This step may fail.** The [guessing model](https://huggingface.co/thoughtworks/Qwen2.5-7B-Instruct-Eagle3) (Apache 2.0, 0.7 GB) is a third-party upload made for SGLang. Its format matches what vLLM 0.35.0 expects, but we found no report of the two together. If vLLM crashes, the script prints the error and stops waiting.

Output: not captured yet.

## Reading the table

| Column | Meaning |
| --- | --- |
| Tokens/s per person | What one user feels |
| Tokens/s in total | What you pay for |
| Total against none | Above 1x is a gain, below 1x a loss |
| Guesses kept per try | How many guessed tokens were right each time |
| Same answer as none | Share of answers that are identical, letter for letter |
| Correct edits | The function was renamed and the old name is gone. A simple check, not a full one |
| Cut off | Answers that reached 512 tokens |

Guessing should not change what the model would say. Still, tiny rounding differences can change a word, more often with many users, so less than 100% in `Same answer` is not proof of a fault. A drop in `Correct edits` would be a reason to look.

## Results

Not run yet.

## Limits

- `edit` is the best case for guessing. Do not expect its gain when writing new code.
- 16 requests at one person is a small sample.
- One run per setting: small differences could be chance.
