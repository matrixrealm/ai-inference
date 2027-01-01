"""Lab 10: what does a request really cost, and when is an API cheaper?

The GPU numbers are this project's own (README results, RTX 3090, 4 requests
per second, 512 tokens in and 128 out). THE API PRICES ARE MADE-UP EXAMPLES:
replace them with a real price list before drawing a conclusion.
"""
import math

GPU_PER_HOUR = 0.378
SAFE_RATE = 4            # requests per second that still met the target
TOKENS_IN, TOKENS_OUT = 512, 128
WRITTEN_PER_SECOND = 483  # generated tokens per second, measured at that rate

API_IN, API_OUT = 0.10, 0.30   # dollars per million tokens: EXAMPLE ONLY

print("1. The same GPU, more or less busy\n")
best = GPU_PER_HOUR / (WRITTEN_PER_SECOND * 3600) * 1e6
for busy in (1.0, 0.5, 0.25, 0.10):
    print(f"   busy {busy:>4.0%}: ${best / busy:.2f} per million generated tokens")

api_request = (TOKENS_IN * API_IN + TOKENS_OUT * API_OUT) / 1e6
gpu_day = GPU_PER_HOUR * 24
even = gpu_day / api_request
print("\n2. One GPU against the example API\n")
print(f"   GPU: ${gpu_day:.2f} per day, busy or not. API: ${api_request * 1000:.4f} per 1,000 requests.")
print(f"   Equal at {even:,.0f} requests a day, which is {even / (SAFE_RATE * 86400):.0%} of what the GPU can serve.")

print("\n3. Paying for the peak\n")
for average, peak in ((1, 2), (1, 10)):
    gpus = math.ceil(peak / (SAFE_RATE * 0.8)) + 1   # run at 80% of the safe rate, plus a spare
    ours, api = gpus * gpu_day, average * 86400 * api_request
    print(f"   average {average}/s, peak {peak}/s: {gpus} GPUs, ${ours:.2f} a day. API: ${api:.2f} a day.")
