#!/usr/bin/env python3
"""Send streaming chat requests to one vLLM server and time every answer.

Two ways to send:
  --rate 4     4 new requests per second, however slow the server is (Test 6)
  --users 8    8 people, each asking again as soon as they have an answer (Test 8)

Needs only Python. Saves every request and a summary in one JSON file.
"""
import argparse
import json
import queue
import random
import statistics
import threading
import time
import urllib.request
from pathlib import Path

WORDS = ("time year people way day man thing woman life child world school state family student "
         "group country problem hand part place case week company system program question work "
         "night point home water room mother area money story fact month lot right study book eye "
         "job word business issue side kind head house service friend father power hour game line").split()

TOPICS = ("tides, rust, yeast, glaciers, vaccines, batteries, rainbows, earthquakes, compost, volcanoes, "
          "insulin, soil, lightning, migration, sleep, memory, inflation, mortgages, insurance, auctions, "
          "elections, juries, passports, tariffs, lighthouses, canals, bridges, elevators, bicycles, trains, "
          "submarines, satellites, telescopes, clocks, printing, paper, glass, concrete, steel, cheese, "
          "coffee, chocolate, bread, tea, chess, origami, violins, marathons").split(", ")
TASKS = ["Explain how {} work to a ten-year-old.", "Write a short story that involves {}.",
         "List five surprising facts about {}.", "What are common mistakes people make about {}?",
         "Write a quiz with four questions and answers about {}.", "Give a short history of {}.",
         "Write a friendly email inviting a colleague to a talk about {}.",
         "Compare how people thought about {} 200 years ago and today.",
         "Plan a one-hour lesson about {}.", "Write a dialogue between two friends arguing about {}."]

NOUNS = "order invoice parcel ticket booking recipe sensor player course device report asset".split()
STEPS = ['''def add_{n}(items, {n}, limit={k}):
    """Add one {n}, unless the list is full."""
    if len(items) >= limit:
        raise ValueError("too many {n}s")
    items.append({n})
    return len(items)''',
         '''def total_{n}_price(items, tax=0.{k}):
    """Sum the prices and add tax."""
    total = 0
    for item in items:
        total += item["price"] * item["quantity"]
    return round(total * (1 + tax), 2)''',
         '''def find_{n}(items, number):
    """Return the {n} with this number, or None."""
    for item in items:
        if item["number"] == number:
            return item
    return None''',
         '''def group_{n}s(items, key="status"):
    """Collect the items into lists by one field."""
    groups = {{}}
    for item in items:
        groups.setdefault(item[key], []).append(item)
    return groups''',
         '''def oldest_{n}(items, days={k}):
    """Return the oldest item that is at least this many days old."""
    old = [item for item in items if item["age"] >= days]
    if not old:
        return None
    return max(old, key=lambda item: item["age"])''']


def some_words(seed, count):
    return " ".join(random.Random(seed).choices(WORDS, k=count))


def prefix_prompt(args, n):
    """Test 6: a long system message and a short question."""
    run = f"{args.label}-{args.workload}-{args.rate}-{args.seed}"   # nothing left over from other runs
    shared = some_words(run, args.shared_words)
    now = f"Current time: 2027-01-01 {n // 3600:02}:{n // 60 % 60:02}:{n % 60:02}"
    system = {"shared": shared, "unique": some_words(f"{run}-{n}", args.shared_words),
              "date-first": f"{now}\n{shared}", "date-last": f"{shared}\n{now}"}[args.workload]
    question = some_words(f"{run}-question-{n}", 50)
    return [{"role": "system", "content": system}, {"role": "user", "content": question}], None


def chat_prompts():
    prompts = [task.format(topic) for topic in TOPICS for task in TASKS]
    random.Random(1).shuffle(prompts)
    return prompts


def edit_prompt(n):
    """Code to return with one name changed: most of the answer is a copy."""
    rng = random.Random(f"edit-{n}")
    noun = rng.choice(NOUNS)
    code = "\n\n\n".join(s.format(n=noun, k=rng.randint(10, 99)) for s in rng.sample(STEPS, 4))
    old = rng.choice([line.split("(")[0][4:] for line in code.splitlines() if line.startswith("def ")])
    new = f"{old}_{rng.choice(['safely', 'quickly', 'again', 'now'])}_{n}"
    text = (f"Rename the function {old} to {new}. Change nothing else. "
            f"Return only the complete code.\n\n```python\n{code}\n```")
    return [{"role": "user", "content": text}], (f"def {old}(", f"def {new}(")


def build(args):
    if args.workload == "chat":
        chosen = chat_prompts()[args.skip:args.skip + args.requests]
        if len(chosen) < args.requests:
            raise SystemExit(f"Only {len(TOPICS) * len(TASKS)} different chat prompts exist.")
        return [([{"role": "user", "content": text}], None) for text in chosen]
    if args.workload == "edit":
        return [edit_prompt(args.skip + n) for n in range(args.requests)]
    return [prefix_prompt(args, n) for n in range(args.requests)]


def ask(args, messages, due, keep_going):
    body = {"model": args.model, "messages": messages, "max_tokens": args.max_tokens, "temperature": 0,
            "stream": True, "stream_options": {"include_usage": True}}
    if keep_going:
        body["ignore_eos"] = True       # every answer has the same length
    request = urllib.request.Request(f"{args.url}/v1/chat/completions", json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
    row, text, first, last = {"ok": False}, [], None, None
    try:
        with urllib.request.urlopen(request, timeout=900) as response:
            for line in response:
                if not line.startswith(b"data: ") or line.strip() == b"data: [DONE]":
                    continue
                event = json.loads(line[6:])
                if "error" in event:
                    raise RuntimeError(str(event["error"])[:300])
                for choice in event.get("choices", []):
                    piece = choice["delta"].get("content")
                    if piece:
                        last = time.time()
                        first = first or last
                        text.append(piece)
                    row["finish"] = choice.get("finish_reason") or row.get("finish")
                if event.get("usage"):
                    row["prompt_tokens"] = event["usage"]["prompt_tokens"]
                    row["tokens"] = event["usage"]["completion_tokens"]
        if first is None or "tokens" not in row:
            raise RuntimeError("the answer was empty or incomplete")
        row.update(ok=True, first_token=first - due, done=last - due, text="".join(text))
        if last > first:
            row["tokens_per_second"] = (row["tokens"] - 1) / (last - first)
    except Exception as error:
        row["error"] = str(error)[:300]
    return row


def counters(url):
    """Add up the vLLM counters this test needs."""
    wanted = {"vllm:prefix_cache_hits_total": "hits", "vllm:prefix_cache_queries_total": "queries",
              "vllm:spec_decode_num_drafts_total": "drafts",
              "vllm:spec_decode_num_draft_tokens_total": "guessed",
              "vllm:spec_decode_num_accepted_tokens_total": "accepted"}
    found = dict.fromkeys(wanted.values(), 0.0)
    with urllib.request.urlopen(f"{url}/metrics", timeout=30) as response:
        for line in response.read().decode().splitlines():
            name = line.split("{")[0].split(" ")[0]
            if name in wanted:
                found[wanted[name]] += float(line.rsplit(" ", 1)[1])
    return found


def percentile(values, p):
    values = sorted(values)
    return values[min(len(values) - 1, int(len(values) * p / 100))] if values else None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--workload", required=True,
                        choices=["shared", "unique", "date-first", "date-last", "chat", "edit"])
    how = parser.add_mutually_exclusive_group(required=True)
    how.add_argument("--rate", type=float)
    how.add_argument("--users", type=int)
    parser.add_argument("--requests", type=int, required=True)
    parser.add_argument("--skip", type=int, default=0, help="leave out this many prompts first")
    parser.add_argument("--max-tokens", type=int, default=128)
    parser.add_argument("--shared-words", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--label", default="")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    prompts = build(args)
    fixed_length = args.workload not in ("chat", "edit")
    # Warm up with text that no run uses, so the first answer is not slower than the rest.
    for n in range(3):
        ask(args, [{"role": "user", "content": some_words(f"warm-up-{time.time()}-{n}", 100)}], time.time(), False)
    time.sleep(2)
    before, rows = counters(args.url), [None] * len(prompts)

    def one(n, due):
        messages, check = prompts[n]
        row = ask(args, messages, due, fixed_length)
        if check and row["ok"]:
            row["edit_correct"] = check[0] not in row["text"] and check[1] in row["text"]
        rows[n] = row

    start = time.time()
    threads = []
    if args.rate:
        rng, due = random.Random(f"arrivals-{args.rate}-{args.seed}"), start   # same arrivals in every setup
        for n in range(len(prompts)):
            due += rng.expovariate(args.rate)
            time.sleep(max(0, due - time.time()))
            threads.append(threading.Thread(target=one, args=(n, due)))
            threads[-1].start()
    else:
        todo = queue.SimpleQueue()
        for n in range(len(prompts)):
            todo.put(n)

        def person():
            while True:
                try:
                    n = todo.get_nowait()
                except queue.Empty:
                    return
                one(n, time.time())
        threads = [threading.Thread(target=person) for _ in range(args.users)]
        for thread in threads:
            thread.start()
    for thread in threads:
        thread.join()
    seconds = time.time() - start
    time.sleep(2)                       # let the server publish its last numbers
    after = counters(args.url)
    change = {name: after[name] - before[name] for name in after}

    good = [r for r in rows if r["ok"]]
    speeds = [r["tokens_per_second"] for r in good if "tokens_per_second" in r]
    edits = [r["edit_correct"] for r in good if "edit_correct" in r]
    summary = {
        "label": args.label, "workload": args.workload, "rate": args.rate, "users": args.users,
        "sent": len(rows), "failed": len(rows) - len(good), "seconds": round(seconds, 1),
        "prompt_tokens": round(statistics.mean(r["prompt_tokens"] for r in good)) if good else None,
        "first_token_p50": percentile([r["first_token"] for r in good], 50),
        "first_token_p99": percentile([r["first_token"] for r in good], 99),
        "done_p99": percentile([r["done"] for r in good], 99),
        "person_tokens_per_second": statistics.median(speeds) if speeds else None,
        "total_tokens_per_second": sum(r["tokens"] for r in good) / seconds,
        "cached_percent": 100 * change["hits"] / change["queries"] if change["queries"] else None,
        "kept_per_guess": change["accepted"] / change["drafts"] if change["drafts"] else None,
        "accepted_percent": 100 * change["accepted"] / change["guessed"] if change["guessed"] else None,
        "correct_edits_percent": 100 * sum(edits) / len(edits) if edits else None,
        "cut_off": sum(r.get("finish") == "length" for r in good),
    }
    Path(args.out).write_text(json.dumps({"summary": summary, "counters": change, "requests": rows}))
    print(f"   {len(good)} of {len(rows)} answered in {seconds:.0f} s, "
          f"{summary['total_tokens_per_second']:.0f} tokens/s")
    if len(good) < len(rows):
        print("   First error:", next(r["error"] for r in rows if not r["ok"]))
    if not good:
        raise SystemExit("No request succeeded.")


if __name__ == "__main__":
    main()
