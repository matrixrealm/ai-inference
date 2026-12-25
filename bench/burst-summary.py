#!/usr/bin/env python3
"""Summarise the results of bench/burst-test.sh.

  burst-summary.py table RESULTS_DIR DEADLINE_SECONDS   print one row per run
  burst-summary.py limit RESULT_JSON DEADLINE_SECONDS   suggest a queue limit
"""
import json
import sys
from pathlib import Path


def stats(path, deadline):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    ok_times, turned_away, failed = [], 0, 0
    for error, tokens, seconds in zip(data["errors"], data["output_lens"], data["latencies"]):
        if not error and tokens > 0:
            ok_times.append(seconds)
        elif "Service Unavailable" in error:  # HTTP 503: the queue limit said no
            turned_away += 1
        else:
            failed += 1
    return {
        "sent": len(data["errors"]),
        "answered": len(ok_times),
        "in_time": sum(1 for s in ok_times if s <= deadline),
        "turned_away": turned_away,
        "failed": failed,
        "slowest": max(ok_times, default=0),
        "duration": data["duration"],
    }


def peak_waiting(queue_file):
    if not queue_file.exists():
        return "-"
    values = [float(line.split()[0]) for line in queue_file.read_text().splitlines() if line.strip()]
    return int(max(values)) if values else "-"


def table(folder, deadline):
    print(f"| Run | Sent | Answered within {deadline:g} s | Answered in total | Turned away | "
          "Failed | Slowest answer (s) | Time to last answer (s) | Peak waiting |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for path in sorted(Path(folder).glob("*.json"), key=lambda p: p.stat().st_mtime):
        s = stats(path, deadline)
        print(f"| {path.stem} | {s['sent']} | {s['in_time']} | {s['answered']} | {s['turned_away']} | "
              f"{s['failed']} | {s['slowest']:.0f} | {s['duration']:.0f} | "
              f"{peak_waiting(path.with_suffix('.queue'))} |")


def limit(path, deadline):
    # What the server answered in time without a limit, less 10 percent for safety.
    print(max(20, int(stats(path, deadline)["in_time"] * 0.9)))


if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[1] not in ("table", "limit"):
        sys.exit(__doc__)
    {"table": table, "limit": limit}[sys.argv[1]](sys.argv[2], float(sys.argv[3]))
