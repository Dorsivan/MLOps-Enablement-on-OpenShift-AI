"""Small helpers shared by the labs' check.py scripts (exit 0 = done, 1 = not yet)."""

from __future__ import annotations

import sys
from typing import Any

import mlflow
from mlflow.tracking import MlflowClient


class Checker:
    def __init__(self, title: str):
        self.title = title
        self.failures = 0
        print(f"=== {title} ===")

    def ok(self, msg: str) -> None:
        print(f"  [PASS] {msg}")

    def fail(self, msg: str, hint: str = "") -> None:
        self.failures += 1
        print(f"  [FAIL] {msg}")
        if hint:
            print(f"         hint: {hint}")

    def expect(self, cond: Any, msg: str, hint: str = "") -> bool:
        if cond:
            self.ok(msg)
        else:
            self.fail(msg, hint)
        return bool(cond)

    def done(self) -> None:
        if self.failures:
            print(f"\n{self.failures} check(s) failed. Not done yet.")
            sys.exit(1)
        print("\nAll checks passed.")
        sys.exit(0)


def get_experiment(name: str):
    return MlflowClient().get_experiment_by_name(name)


def recent_traces(experiment_id: str, max_results: int = 200) -> list:
    """Most recent traces of an experiment as Trace objects (MLflow 3.x)."""
    try:
        return mlflow.search_traces(
            experiment_ids=[experiment_id],
            max_results=max_results,
            order_by=["timestamp_ms DESC"],
            return_type="list",
        )
    except TypeError:  # older client without return_type
        return MlflowClient().search_traces(
            experiment_ids=[experiment_id], max_results=max_results
        )


def trace_tags(trace) -> dict[str, str]:
    return dict(getattr(trace.info, "tags", {}) or {})
