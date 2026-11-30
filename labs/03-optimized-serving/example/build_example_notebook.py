#!/usr/bin/env python3
"""Regenerates example/lab3_example.ipynb (run: python build_example_notebook.py)."""
import json
from pathlib import Path


def md(src):
    return {"cell_type": "markdown", "metadata": {}, "source": src.strip("\n").splitlines(keepends=True)}


def code(src):
    return {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
            "source": src.strip("\n").splitlines(keepends=True)}


cells = [
    md("""
# Lab 3 – worked example: reading a serving benchmark (prefill vs. decode vs. TTFT)

This is the facilitator's walkthrough of the Lab 3 analysis. It uses the **same code as the
solution notebook**, but by default it reads a bundled sample (`sample_runs.json`), so it runs
anywhere: no GPU, no cluster, no MLflow.

> **The sample numbers are SYNTHETIC.** They have the shape we expect on this cluster: 1× A100-80GB
> per node, no RDMA, `gemma-4-31b` FP8 (weight-only on A100), ~1500 prompt / ~1500 output tokens.
> They are not a measurement. Your team's real runs replace them.

Set `USE_SAMPLE = False` to read real runs from MLflow (experiment `serving-benchmarks`) instead.

**What to look at, in this order:**
1. **Decode time per request** and **TPOT**: the headline. Does the P/D split stream tokens faster and more evenly?
2. **Prefill time**: where it happens (`role=prefill` vs. `role=both`) and how it grows with load.
3. **TTFT**: the accepted trade-off. On A100 without RDMA the KV cache travels over TCP after prefill.
"""),
    code("""
import json, os
from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt

USE_SAMPLE = True                       # False -> read the real runs from MLflow
SAMPLE = Path("sample_runs.json")
TEAM = os.environ.get("LAB3_TEAM", "team-1")
PARTNER = {"team-1": "team-2", "team-2": "team-1", "team-3": "team-4", "team-4": "team-3"}[TEAM]

METRICS = [
    "decode_time_s_p50", "decode_time_s_p95", "server_tpot_ms_p50", "server_tpot_ms_p95", "tpot_ms_p50", "tpot_ms_p95",
    "itl_ms_p50", "prefill_time_s_p50", "prefill_time_s_p95", "queue_time_s_p50",
    "ttft_ms_p50", "ttft_ms_p95", "output_tokens_per_s",
]
BENCH_CONFIGS = ["aggregated", "pd-split", "plain-vllm"]
"""),
    md("""
## 1. Load the runs

`load_sample()` builds exactly what the solution builds from MLflow:
- `hist`: config → DataFrame of per-concurrency metrics (MLflow metric history, step = concurrency)
- `latest`: one row per config with the `metrics.peak_*` columns `log_to_mlflow.py` writes
"""),
    code("""
def load_sample(path=SAMPLE):
    data = json.loads(path.read_text())
    assert data.get("synthetic"), "sample file must be labelled synthetic"
    hist, rows = {}, {}
    for cfg, run in data["runs"].items():
        df = pd.DataFrame({m: {int(k): v for k, v in s.items()} for m, s in run["history"].items()})
        hist[cfg] = df.reindex(columns=METRICS).sort_index().rename_axis("concurrency")
        row = {"workspace": run["workspace"], "run_id": f"sample-{cfg}"}
        peak = int(df.index.max())
        for m in METRICS:
            row[f"metrics.peak_{m}"] = hist[cfg].loc[peak, m]
        for role, vals in run.get("peak_role", {}).items():
            for m, v in vals.items():
                row[f"metrics.peak_role.{role}.{m}"] = v
        rows[cfg] = row
    return hist, pd.DataFrame.from_dict(rows, orient="index")


def load_mlflow():
    import mlflow
    from mlflow.tracking import MlflowClient
    mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", "https://rh-ai.apps.ocp.paladinaura.com/mlflow"))
    client = MlflowClient()
    frames = []
    for ws in (TEAM, PARTNER):
        try:
            mlflow.set_workspace(ws)
            exp = client.get_experiment_by_name("serving-benchmarks")
            if exp:
                frames.append(mlflow.search_runs([exp.experiment_id], filter_string="attributes.status = 'FINISHED'",
                                                 order_by=["attributes.start_time DESC"]).assign(workspace=ws))
        except Exception as exc:
            print(f"cannot read {ws}: {exc}")
    runs = pd.concat(frames, ignore_index=True)
    latest = runs[runs["tags.config"].isin(BENCH_CONFIGS)].drop_duplicates("tags.config").set_index("tags.config")
    hist = {}
    for cfg, row in latest.iterrows():
        mlflow.set_workspace(row["workspace"])
        hist[cfg] = pd.concat([pd.Series({p.step: p.value for p in client.get_metric_history(row["run_id"], m)},
                                         name=m, dtype="float64") for m in METRICS], axis=1
                              ).sort_index().rename_axis("concurrency")
    return hist, latest


hist, latest = load_sample() if USE_SAMPLE else load_mlflow()
print("source:", "SYNTHETIC sample" if USE_SAMPLE else "MLflow", "| configs:", list(hist))
latest[["workspace", "run_id"]]
"""),
    md("""
## 2. The decode table (headline)

`decode_time_s` is how long a request spends streaming its ~1500 output tokens. `server_tpot_ms`
(vLLM's own measurement) and `tpot_ms` (guidellm, client side) should agree within a millisecond or two.
"""),
    code("""
decode_table = pd.concat({cfg: df[["decode_time_s_p50", "decode_time_s_p95", "server_tpot_ms_p50", "tpot_ms_p50"]]
                          for cfg, df in hist.items()}, axis=1)
decode_table
"""),
    md("""
## 3. Plot it: decode first, TTFT last

Same four panels as the solution notebook.
"""),
    code("""
fig, axes = plt.subplots(1, 4, figsize=(20, 4))
for cfg, df in hist.items():
    line, = axes[0].plot(df.index, df["decode_time_s_p50"], marker="o", label=f"{cfg} p50")
    axes[0].plot(df.index, df["decode_time_s_p95"], linestyle="--", color=line.get_color(), label=f"{cfg} p95")
    axes[1].plot(df.index, df["server_tpot_ms_p50"], marker="o", color=line.get_color(), label=f"{cfg} server")
    axes[1].plot(df.index, df["tpot_ms_p50"], linestyle=":", marker=".", color=line.get_color(), label=f"{cfg} client")
    axes[2].plot(df.index, df["prefill_time_s_p50"], marker="o", color=line.get_color(), label=cfg)
    axes[3].plot(df.index, df["ttft_ms_p50"], marker="o", color=line.get_color(), label=cfg)
titles = ["decode time per request (s)  ← headline", "TPOT p50 (ms)", "prefill time p50 (s)",
          "TTFT p50 (ms)  (accepted trade-off)"]
for ax, title in zip(axes, titles):
    ax.set_title(title); ax.set_xlabel("concurrent requests"); ax.grid(alpha=.3); ax.legend(fontsize=7)
if USE_SAMPLE:
    fig.suptitle("SYNTHETIC sample data", color="crimson")
plt.tight_layout()
"""),
    md("""
## 4. Where does prefill happen? (per pod role, peak load)

In `aggregated` every pod does both (`role=both`). In `pd-split` the prefill pod reports prefill
time and the decode pod reports decode time.
"""),
    code("""
rows = []
for cfg, row in latest.iterrows():
    for role in ("prefill", "decode", "both"):
        vals = {m: row.get(f"metrics.peak_role.{role}.{m}", float("nan"))
                for m in ("prefill_time_s_p50", "decode_time_s_p50", "queue_time_s_p50")}
        if all(pd.isna(v) for v in vals.values()):
            continue
        rows.append({"config": cfg, "role": role, **vals})
roles = pd.DataFrame(rows).set_index(["config", "role"])
roles
"""),
    md("""
## 5. One number per question: P/D ÷ aggregated at peak load

Below 1.0 means P/D is better (lower) for that metric. The solution notebook logs these ratios as
a `comparison` run in MLflow. The example only prints them.
"""),
    code("""
RATIO_METRICS = ["decode_time_s_p50", "decode_time_s_p95", "server_tpot_ms_p50", "prefill_time_s_p50",
                 "ttft_ms_p50", "output_tokens_per_s"]
agg, pd_ = latest.loc["aggregated"], latest.loc["pd-split"]
ratios = pd.Series({m: pd_[f"metrics.peak_{m}"] / agg[f"metrics.peak_{m}"] for m in RATIO_METRICS},
                   name="pd_vs_agg").round(2)
ratios.to_frame()
"""),
    code("""
if not USE_SAMPLE:
    import mlflow
    mlflow.set_workspace(TEAM)
    mlflow.set_experiment("serving-benchmarks")
    with mlflow.start_run(run_name="comparison"):
        mlflow.set_tag("config", "comparison")
        mlflow.log_figure(fig, "prefill_decode_vs_load.png")
        mlflow.log_metrics({f"pd_vs_agg_{k}": float(v) for k, v in ratios.items()})
else:
    print("USE_SAMPLE=True -> nothing logged to MLflow")
"""),
    md("""
## 6. How to read it (what the facilitator says)

With the sample's shape:

- **Decode improves, mostly at p95 and under load.** In `aggregated`, another request's 1500-token
  prefill is batched into the same GPU steps and stalls everyone's token stream. TPOT p95 climbs
  fast (31 → 77 ms). The P/D decode pod only decodes, so TPOT stays flat (28.5 → 42 ms) and
  `decode_time_s` at concurrency 16 drops by roughly a fifth.
- **Prefill moves, and gets a little faster.** It now runs on its own pod (`role=prefill`) without
  competing with decode steps.
- **TTFT gets worse at every load level.** That's the accepted trade-off: after prefill, the KV cache
  (hundreds of MB for 1500 tokens) crosses from the prefill node to the decode node **over TCP**
  (`UCX_TLS=tcp,cuda_copy`), because these nodes have one A100 each and no RDMA. With RDMA or
  NVLink that hop would be much cheaper.
- **Throughput is roughly the same.** Both configs use 2 GPUs. P/D buys a better, steadier token
  stream, not more tokens per second.

**Decision rule for arbiter** (3 long-output LLM calls per request): output-heavy and sensitive to
streaming speed, so P/D is attractive. Revisit if prompts get much longer than outputs, if TTFT
becomes the SLO, or if the hardware changes (RDMA / multi-GPU nodes).
"""),
]

nb = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                                   "language_info": {"name": "python"}},
      "nbformat": 4, "nbformat_minor": 4}
out = Path(__file__).with_name("lab3_example.ipynb")
out.write_text(json.dumps(nb, indent=1) + "\n")
print("wrote", out)
