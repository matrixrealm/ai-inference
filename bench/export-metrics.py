#!/usr/bin/env python3
"""Save the Prometheus history behind Grafana to one JSON file.

Run on the VM. Needs only Python 3.

  python3 bench/export-metrics.py http://<prometheus-address>:9090
"""
import datetime
import json
import sys
import time
import urllib.parse
import urllib.request

START = datetime.datetime(2026, 12, 26, 22, 30, tzinfo=datetime.timezone.utc).timestamp()
G = "DCGM_FI_DEV_"
LATENCY = "histogram_quantile(0.99, sum by (le) (rate(vllm:{}_seconds_bucket[1m])))"

QUERIES = {
    "running": "sum by (pod) (vllm:num_requests_running)",
    "waiting": "sum by (pod) (vllm:num_requests_waiting)",
    "kv_cache": "max by (pod) (vllm:kv_cache_usage_perc)",
    "preemptions_total": "sum by (pod) (vllm:num_preemptions_total)",
    "prompt_tokens_total": "sum by (pod) (vllm:prompt_tokens_total)",
    "generation_tokens_total": "sum by (pod) (vllm:generation_tokens_total)",
    "requests_finished_total": "sum by (pod,finished_reason) (vllm:request_success_total)",
    "http_responses_total": 'sum by (pod,status) (http_requests_total{handler=~"/v1/.*"})',
    "output_tokens_per_s": "sum by (pod) (rate(vllm:generation_tokens_total[1m]))",
    "input_tokens_per_s": "sum by (pod) (rate(vllm:prompt_tokens_total[1m]))",
    "ttft_p99_s": LATENCY.format("time_to_first_token"),
    "itl_p99_s": LATENCY.format("inter_token_latency"),
    "e2e_p99_s": LATENCY.format("e2e_request_latency"),
    "gpu_busy": f"max by (gpu) ({G}GPU_UTIL_RATIO)",
    "gpu_memory_bytes": f"max by (gpu) ({G}FB_USED_BYTES)",
    "gpu_temperature_c": f"max by (gpu) ({G}GPU_TEMP_CELSIUS)",
    "gpu_power_w": f"max by (gpu) ({G}BOARD_POWER_WATTS)",
    "cpu_used": '1 - avg(rate(node_cpu_seconds_total{mode="idle"}[5m]))',
    "memory_used": "1 - sum(node_memory_MemAvailable_bytes) / sum(node_memory_MemTotal_bytes)",
}


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    end = time.time()
    series = {}
    for name, query in QUERIES.items():
        params = urllib.parse.urlencode({"query": query, "start": START, "end": end, "step": 15})
        with urllib.request.urlopen(f"{sys.argv[1]}/api/v1/query_range?{params}", timeout=60) as reply:
            result = json.load(reply)["data"]["result"]
        series[name] = {"query": query,
                        "data": [{"labels": r["metric"], "values": r["values"]} for r in result]}
        print(f"{name}: {sum(len(r['values']) for r in result)} readings")
    with open("grafana-history.json", "w", encoding="utf-8") as out:
        json.dump({"start": START, "end": end, "series": series}, out)
    print("Saved grafana-history.json")


if __name__ == "__main__":
    main()
