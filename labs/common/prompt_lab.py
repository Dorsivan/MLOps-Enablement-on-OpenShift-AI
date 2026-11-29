"""Helpers for Lab 1 (prompt crafting) and Lab 2 (prompt management).

arbiter's prompts are resolved by ``app.prompt_store.get_prompt(step, role)``.
With ``ARBITER_PROMPT_SOURCE=code`` it reads the constants in ``app.prompts``
at call time, so a lab can try a prompt variant in-process by temporarily
replacing a constant. Templates use MLflow's ``{{variable}}`` syntax.
"""

from __future__ import annotations

import contextlib
import json
import os
import pathlib
from typing import Any, Iterator

import mlflow

# Prompt constant names in arbiter's app/prompts.py, keyed by registry name
PROMPT_CONSTANTS = {
    "arbiter-analyze-system": "ANALYZE_SYSTEM_PROMPT",
    "arbiter-analyze-user": "ANALYZE_USER_TEMPLATE",
    "arbiter-generate-system": "GENERATE_SYSTEM_PROMPT",
    "arbiter-generate-user": "GENERATE_USER_TEMPLATE",
    "arbiter-review-system": "REVIEW_SYSTEM_PROMPT",
    "arbiter-review-user": "REVIEW_USER_TEMPLATE",
}
CONSTANT_TO_NAME = {v: k for k, v in PROMPT_CONSTANTS.items()}

BEST_PROMPTS_PATH = pathlib.Path.home() / "lab1_best_prompts.json"


def show_prompt(constant: str) -> str:
    """Print and return the current code version of an arbiter prompt."""
    from app import prompts

    text = getattr(prompts, constant)
    print(f"--- {constant} ({CONSTANT_TO_NAME[constant]}) ---\n{text}\n")
    return text


@contextlib.contextmanager
def prompt_overrides(**overrides: str) -> Iterator[None]:
    """Temporarily replace arbiter prompt constants.

    Example::

        with prompt_overrides(ANALYZE_SYSTEM_PROMPT=my_text):
            run_pipeline(...)
    """
    from app import prompt_store, prompts

    unknown = set(overrides) - set(CONSTANT_TO_NAME)
    if unknown:
        raise ValueError(f"Unknown prompt constants: {sorted(unknown)}")
    saved = {k: getattr(prompts, k) for k in overrides}
    saved_source = os.environ.get("ARBITER_PROMPT_SOURCE")
    os.environ["ARBITER_PROMPT_SOURCE"] = "code"
    for k, v in overrides.items():
        setattr(prompts, k, v)
    prompt_store.clear_cache()
    try:
        yield
    finally:
        for k, v in saved.items():
            setattr(prompts, k, v)
        if saved_source is None:
            os.environ.pop("ARBITER_PROMPT_SOURCE", None)
        else:
            os.environ["ARBITER_PROMPT_SOURCE"] = saved_source
        prompt_store.clear_cache()


@contextlib.contextmanager
def temperature(value: float | None) -> Iterator[None]:
    """Temporarily set arbiter's sampling temperature (ARBITER_TEMPERATURE)."""
    if value is None:
        yield
        return
    saved = os.environ.get("ARBITER_TEMPERATURE")
    os.environ["ARBITER_TEMPERATURE"] = str(value)
    try:
        yield
    finally:
        if saved is None:
            os.environ.pop("ARBITER_TEMPERATURE", None)
        else:
            os.environ["ARBITER_TEMPERATURE"] = saved


def token_usage_table(trace) -> list[dict[str, Any]]:
    """One row per span: name, type, duration (ms) and token usage, if recorded."""
    rows = []
    for span in trace.data.spans:
        usage = None
        for attr in ("mlflow.chat.tokenUsage", "llm.token_usage"):
            try:
                usage = span.get_attribute(attr)
            except Exception:
                usage = None
            if usage:
                break
        usage = usage or {}
        duration = None
        if getattr(span, "end_time_ns", None) and getattr(span, "start_time_ns", None):
            duration = round((span.end_time_ns - span.start_time_ns) / 1e6)
        rows.append(
            {
                "span": span.name,
                "type": str(span.span_type),
                "duration_ms": duration,
                "input_tokens": usage.get("input_tokens"),
                "output_tokens": usage.get("output_tokens"),
                "total_tokens": usage.get("total_tokens"),
            }
        )
    return rows


def json_reliability(
    n: int = 5,
    description: str = "A Python Flask web app with PostgreSQL and Redis",
) -> float:
    """Call arbiter's `analyze` step n times; return the share of valid JSON plans."""
    from app.pipeline import analyze

    ok = 0
    for _ in range(n):
        try:
            analyze(description, None, "lab1")
            ok += 1
        except Exception as exc:  # JSON decode / validation errors
            print(f"  analyze failed: {type(exc).__name__}: {str(exc)[:120]}")
    rate = ok / n
    print(f"analyze returned a valid plan {ok}/{n} times ({rate:.0%})")
    if mlflow.active_run():
        mlflow.log_metric("analyze_json_valid_rate", rate)
    return rate


def run_variant(
    name: str,
    overrides: dict[str, str] | None = None,
    temp: float | None = None,
    n_records: int = 4,
    check_json: bool = False,
    notes: str = "",
):
    """Run one prompt variant as an MLflow run and score it with the quick scorers.

    Logs params (variant, temperature, overridden prompts), the prompt texts
    as artifacts, and the quick-scorer metrics from llm_evaluation.evaluate.
    Returns the evaluation result.
    """
    from llm_evaluation import evaluate

    from common.arbiter_eval import QUICK_SCORERS, RECORDS, predict_inprocess

    overrides = overrides or {}
    with mlflow.start_run(run_name=name, tags={"lab": "1", "variant": name}):
        mlflow.log_params(
            {
                "variant": name,
                "temperature": temp if temp is not None else os.environ.get("ARBITER_TEMPERATURE", "0.2"),
                "model": os.environ.get("MODEL_NAME", ""),
                "overridden_prompts": ",".join(sorted(overrides)) or "none",
                "n_records": n_records,
            }
        )
        if notes:
            mlflow.set_tag("mlflow.note.content", notes)
        for const, text in overrides.items():
            mlflow.log_text(text, f"prompts/{CONSTANT_TO_NAME[const]}.txt")

        with prompt_overrides(**overrides), temperature(temp):
            if check_json:
                json_reliability()
            result = evaluate(
                data=RECORDS[:n_records],
                predict_fn=predict_inprocess,
                scorers=QUICK_SCORERS,
                skip_excel=True,
            )
    print(f"[{name}] " + ", ".join(f"{k}={v:.2f}" for k, v in sorted(result.metrics.items()) if isinstance(v, (int, float))))
    return result


def compare_runs(experiment_name: str = "arbiter"):
    """DataFrame of Lab 1 runs with their metrics, best first."""
    runs = mlflow.search_runs(
        experiment_names=[experiment_name],
        filter_string="tags.lab = '1'",
        order_by=["attributes.start_time DESC"],
    )
    if runs.empty:
        print("No Lab 1 runs yet.")
        return runs
    cols = ["tags.mlflow.runName", "params.temperature", "params.overridden_prompts"] + sorted(
        c for c in runs.columns if c.startswith("metrics.")
    )
    return runs[[c for c in cols if c in runs.columns]]


def save_best(overrides: dict[str, str], path: pathlib.Path = BEST_PROMPTS_PATH) -> pathlib.Path:
    """Save the winning Lab 1 prompt texts (by registry name) for Lab 2."""
    payload = {CONSTANT_TO_NAME[k]: v for k, v in overrides.items()}
    path.write_text(json.dumps(payload, indent=2))
    print(f"Saved {len(payload)} prompt(s) to {path}: {sorted(payload)}")
    return path


def load_best(path: pathlib.Path = BEST_PROMPTS_PATH) -> dict[str, str]:
    """Load Lab 1's winning prompts ({registry name: template}); {} if none."""
    if path.exists():
        return json.loads(path.read_text())
    return {}
