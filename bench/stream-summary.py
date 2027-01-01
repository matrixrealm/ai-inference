#!/usr/bin/env python3
"""Print the result table of Test 6 (prefix) or Test 8 (speculative).

    python3 bench/stream-summary.py prefix bench/prefix-results/<run>
    python3 bench/stream-summary.py speculative bench/speculative-results/<run>
"""
import json
import sys
from pathlib import Path


def number(value, digits=0, unit=""):
    return "-" if value is None else f"{value:.{digits}f}{unit}"


def table(heads, rows):
    print("| " + " | ".join(heads) + " |")
    print("| " + " | ".join("---" for _ in heads) + " |")
    for row in rows:
        print("| " + " | ".join(row) + " |")


def prefix(runs):
    order = ["shared", "unique", "date-first", "date-last"]
    runs.sort(key=lambda r: (r["summary"]["rate"], r["summary"]["label"] != "cache-off",
                             order.index(r["summary"]["workload"])))
    table(["Rate/s", "Cache", "Prompts", "Prompt tokens", "Cached", "First token, middle (s)",
           "First token P99 (s)", "Whole answer P99 (s)", "Tokens/s", "Failed"],
          [[f"{s['rate']:g}", s["label"].removeprefix("cache-"), s["workload"], number(s["prompt_tokens"]),
            number(s["cached_percent"], 0, "%"), number(s["first_token_p50"], 2), number(s["first_token_p99"], 2),
            number(s["done_p99"], 1), number(s["total_tokens_per_second"]), str(s["failed"])]
           for s in (r["summary"] for r in runs)])


def speculative(runs):
    order = ["none", "ngram", "suffix", "eagle3"]
    runs.sort(key=lambda r: (r["summary"]["workload"], r["summary"]["users"], order.index(r["summary"]["label"])))
    base = {(r["summary"]["workload"], r["summary"]["users"]): r for r in runs if r["summary"]["label"] == "none"}
    rows = []
    for run in runs:
        s = run["summary"]
        plain = base.get((s["workload"], s["users"]))
        gain = same = None
        if plain and plain is not run:
            gain = s["total_tokens_per_second"] / plain["summary"]["total_tokens_per_second"]
            pairs = [(a, b) for a, b in zip(run["requests"], plain["requests"]) if a["ok"] and b["ok"]]
            same = 100 * sum(a["text"] == b["text"] for a, b in pairs) / len(pairs) if pairs else None
        rows.append([s["workload"], str(s["users"]), s["label"], number(s["person_tokens_per_second"]),
                     number(s["total_tokens_per_second"]), number(gain, 2, "x"), number(s["kept_per_guess"], 2),
                     number(same, 0, "%"), number(s["correct_edits_percent"], 0, "%"),
                     str(s["cut_off"]), str(s["failed"])])
    table(["Work", "Users", "Guessing", "Tokens/s per person", "Tokens/s in total", "Total against none",
           "Guesses kept per try", "Same answer as none", "Correct edits", "Cut off", "Failed"], rows)


if len(sys.argv) != 3 or sys.argv[1] not in ("prefix", "speculative"):
    raise SystemExit(__doc__)
found = [json.loads(path.read_text()) for path in sorted(Path(sys.argv[2]).glob("*.json"))]
if not found:
    raise SystemExit(f"No result files in {sys.argv[2]}")
{"prefix": prefix, "speculative": speculative}[sys.argv[1]](found)
