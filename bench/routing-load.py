#!/usr/bin/env python3
"""Send a burst of chat requests and record who answered each one.

Used by bench/routing-test.sh. Needs only Python 3.
Prompts are random words, so prefix caching plays no part.
"""
import argparse
import json
import random
import threading
import time
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path

WORDS = ("time year people way day man thing woman life child world school state family "
         "student group country problem hand part place case week company system program "
         "question work night point home water room mother area money story fact month lot "
         "right study book eye job word business issue side kind head house service friend").split()


def one_request(args, number, due, results):
    time.sleep(max(0, due - time.time()))
    rng = random.Random(args.seed * 100000 + number)
    body = {
        "model": args.model,
        "messages": [{"role": "user", "content": " ".join(rng.choices(WORDS, k=args.words))}],
        "max_tokens": args.max_tokens,
        "temperature": 0,
        "ignore_eos": True,  # every answer has the same length
    }
    request = urllib.request.Request(f"{args.url}/v1/chat/completions", json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
    row = {"number": number, "status": 0, "served_by": None}
    try:
        with urllib.request.urlopen(request, timeout=900) as response:
            reply = json.load(response)
            row["status"] = response.status
            # LiteLLM says which model answered; without it, there is only one.
            row["served_by"] = response.headers.get("x-litellm-model-id") or args.model
            usage = reply.get("usage") or {}
            row["prompt_tokens"] = usage.get("prompt_tokens")
            row["completion_tokens"] = usage.get("completion_tokens")
    except urllib.error.HTTPError as error:
        row["status"] = error.code
        row["error"] = error.read(300).decode(errors="replace")
    except Exception as error:  # timeout, connection reset
        row["error"] = str(error)
    row["seconds"] = round(time.time() - due, 3)
    results[number] = row


def summarize(rows, deadline, max_tokens):
    answered = [r for r in rows if r["status"] == 200]
    in_time = [r for r in answered if r["seconds"] <= deadline]
    rejected = [r for r in rows if r["status"] in (429, 503)]
    served = Counter(r["served_by"] for r in answered)
    return {
        "sent": len(rows),
        "in_time": len(in_time),
        "in_time_percent": round(100 * len(in_time) / len(rows), 1),
        "late": len(answered) - len(in_time),
        "rejected": len(rejected),
        "failed": len(rows) - len(answered) - len(rejected),
        "served_by": dict(served),
        "awq_percent": round(100 * sum(n for name, n in served.items() if "awq" in name.lower())
                             / len(answered), 1) if answered else 0.0,
        "last_answer_seconds": max((r["seconds"] for r in answered), default=0),
        "short_answers": sum(1 for r in answered if r.get("completion_tokens") != max_tokens),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--requests", type=int, default=600)
    parser.add_argument("--rate", type=float, default=20, help="requests sent per second")
    parser.add_argument("--deadline", type=float, default=30)
    parser.add_argument("--words", type=int, default=1000, help="prompt length")
    parser.add_argument("--max-tokens", type=int, default=256)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    results = [None] * args.requests
    start = time.time() + 1
    threads = [threading.Thread(target=one_request, args=(args, n, start + n / args.rate, results))
               for n in range(args.requests)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    summary = summarize(results, args.deadline, args.max_tokens)
    args.out.write_text(json.dumps({"summary": summary, "requests": results}, indent=1),
                        encoding="utf-8")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
