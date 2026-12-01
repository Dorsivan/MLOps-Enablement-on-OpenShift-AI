"""Constant, phased load against one OpenAI-compatible endpoint (for watching Grafana live).

Phases: concurrency 8 for 5 min, then 16 for 5 min, then 4 for 5 min (PHASES env overrides,
format "8:300,16:300,4:300"). Decode-heavy: ~1500 prompt tokens, 1500 output tokens (ignore_eos).
Prints one status line per 30 s: phase, in-flight, completed, errors, mean latency.
"""
import asyncio, os, time, random
from openai import AsyncOpenAI

BASE = os.environ["TARGET_BASE"]                       # e.g. http://demo-gateway.../workshop-demo/gemma-agg/v1
MODEL = os.environ.get("MODEL", "gemma-4-31b")
OUT = int(os.environ.get("OUTPUT_TOKENS", "1500"))
PHASES = [(int(c), int(s)) for c, s in (p.split(":") for p in os.environ.get("PHASES", "8:300,16:300,4:300").split(","))]
WORDS = "kubernetes pod service ingress gateway route deployment replica volume secret configmap node scheduler".split()
PROMPT = " ".join(random.Random(7).choice(WORDS) for _ in range(1500))   # ~1500 tokens, identical for both models

client = AsyncOpenAI(base_url=BASE, api_key="none", timeout=900, max_retries=0)
stats = {"done": 0, "err": 0, "lat": 0.0, "inflight": 0}

async def one():
    t = time.time(); stats["inflight"] += 1
    try:
        await client.chat.completions.create(model=MODEL, max_tokens=OUT, temperature=0.7,
            messages=[{"role": "user", "content": "Summarize and expand at length:\n" + PROMPT}],
            extra_body={"ignore_eos": True})
        stats["done"] += 1; stats["lat"] += time.time() - t
    except Exception as e:
        stats["err"] += 1; print("error:", type(e).__name__, str(e)[:120], flush=True)
    finally:
        stats["inflight"] -= 1

async def worker(stop_at):
    while time.time() < stop_at:
        await one()

async def reporter(label):
    while True:
        await asyncio.sleep(30)
        d = stats["done"]; print(f"{time.strftime('%H:%M:%S', time.gmtime())}Z {label} inflight={stats['inflight']} done={d} err={stats['err']} mean_lat={stats['lat']/d if d else 0:.1f}s", flush=True)

async def main():
    print(f"start {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} target={BASE} phases={PHASES}", flush=True)
    for conc, secs in PHASES:
        label = f"conc={conc}"; rep = asyncio.create_task(reporter(label))
        print(f"{time.strftime('%H:%M:%S', time.gmtime())}Z phase {label} for {secs}s", flush=True)
        stop_at = time.time() + secs
        await asyncio.gather(*(worker(stop_at) for _ in range(conc)))
        rep.cancel()
    print(f"end {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} done={stats['done']} err={stats['err']}", flush=True)

asyncio.run(main())
