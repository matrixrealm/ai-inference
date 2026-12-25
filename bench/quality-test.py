#!/usr/bin/env python3
"""Compare the answers of two models on your own prompts.

Run on the VM with the vLLM port-forward open. Needs only Python 3.

  python3 bench/quality-test.py ask        # with the original model running
  python3 bench/quality-test.py ask        # again, with the AWQ model running
  python3 bench/quality-test.py report     # side by side, without model names

Prompts are in bench/quality-prompts.jsonl, one JSON object per line:
  {"id": "...", "prompt": "...", "must_contain": ["..."]}
"must_contain" is optional: text a correct answer has to include.
"""
import argparse
import json
import random
import re
import sys
import urllib.request
from pathlib import Path

BENCH = Path(__file__).resolve().parent


def call(url, body=None):
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url, data, {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=300) as response:
        return json.load(response)


def load_prompts(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    prompts = [json.loads(line) for line in lines if line.strip()]
    ids = [p["id"] for p in prompts]
    if len(ids) != len(set(ids)):
        sys.exit("Two prompts have the same id.")
    return prompts


def passed(answer, must_contain):
    """True or False by looking for the required text; None if there is none."""
    if not must_contain:
        return None
    # Ignore case and thousands separators, so "1,284" matches "1284".
    clean = lambda text: re.sub(r"(?<=\d),(?=\d{3})", "", text.lower())
    # Whole words and numbers only: "12" must not match inside "112".
    return all(
        re.search(rf"(?<![\w.]){re.escape(clean(want))}(?!\w|\.\d)", clean(answer))
        for want in must_contain
    )


def ask(args):
    model = call(f"{args.url}/v1/models")["data"][0]["id"]
    results = {}
    for p in load_prompts(args.prompts):
        reply = call(f"{args.url}/v1/chat/completions", {
            "model": model,
            "messages": [{"role": "user", "content": p["prompt"]}],
            "temperature": 0,
            "max_tokens": args.max_tokens,
        })["choices"][0]
        results[p["id"]] = {
            "prompt": p["prompt"],
            "must_contain": p.get("must_contain", []),
            "answer": reply["message"]["content"],
            "cut_off": reply["finish_reason"] == "length",
        }
        print(f"asked {p['id']}")
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / (model.replace("/", "__") + ".json")
    path.write_text(json.dumps({"model": model, "results": results}, indent=2), encoding="utf-8")
    print(f"Saved {len(results)} answers from {model} to {path}")


def report(args):
    runs = [json.loads(f.read_text(encoding="utf-8")) for f in sorted(args.out.glob("*.json"))
            if f.name != "key.json"]
    if len(runs) != 2:
        sys.exit(f"Need the answers of exactly 2 models in {args.out}, found {len(runs)}.")
    first, second = runs
    if first["results"].keys() != second["results"].keys():
        sys.exit("The two runs used different prompts. Run 'ask' again for both.")
    for key, one in first["results"].items():
        if one["prompt"] != second["results"][key]["prompt"]:
            sys.exit(f"Prompt {key} changed between runs. Run 'ask' again for both.")

    if (args.out / "review.md").exists():
        sys.exit(f"{args.out / 'review.md'} already exists and may hold your marks. "
                 "Rename or delete it to make a new one.")

    lines = ["# Which answer is right?", "",
             "Mark A and B yourself. The model names are in key.json: open it afterwards.", ""]
    key = {}
    for prompt_id, item in first["results"].items():
        pair = [first, second]
        random.shuffle(pair)
        key[prompt_id] = {"A": pair[0]["model"], "B": pair[1]["model"]}
        lines += [f"## {prompt_id}", "", "**Prompt**", "", "~~~text", item["prompt"], "~~~", ""]
        if item["must_contain"]:
            lines += [f"Should contain: {', '.join(item['must_contain'])}", ""]
        for letter, run in zip("AB", pair):
            answer = run["results"][prompt_id]
            note = " (cut off at the token limit)" if answer["cut_off"] else ""
            lines += [f"**Answer {letter}**{note}", "", "~~~text", answer["answer"], "~~~", ""]
        lines += ["Verdict: A = right / wrong, B = right / wrong", ""]

    (args.out / "review.md").write_text("\n".join(lines), encoding="utf-8")
    (args.out / "key.json").write_text(json.dumps(key, indent=2), encoding="utf-8")

    print("Automatic check (only prompts with must_contain):")
    for run in runs:
        marks = [passed(r["answer"], r["must_contain"]) for r in run["results"].values()]
        checked = [m for m in marks if m is not None]
        print(f"  {run['model']}: {sum(checked)} of {len(checked)}")
    print(f"Now read {args.out / 'review.md'}")


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["ask", "report"])
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--prompts", type=Path, default=BENCH / "quality-prompts.jsonl")
    parser.add_argument("--out", type=Path, default=BENCH / "quality-results")
    parser.add_argument("--max-tokens", type=int, default=512)
    args = parser.parse_args()
    {"ask": ask, "report": report}[args.command](args)


if __name__ == "__main__":
    main()
