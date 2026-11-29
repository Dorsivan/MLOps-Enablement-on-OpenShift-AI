#!/usr/bin/env python3
"""Lab 2 check: the 6 arbiter prompts are registered with 'staging' and 'production'
aliases, production was promoted past v1, and a trace served with alias
'production' used the current production version."""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))  # labs/

import mlflow  # noqa: E402

from common import workshop_env  # noqa: E402
from common.checks import Checker, get_experiment, recent_traces, trace_tags  # noqa: E402
from common.prompt_lab import PROMPT_CONSTANTS  # noqa: E402

c = Checker("Lab 2: integrated prompt management")
workshop_env.load_env(experiment="arbiter", quiet=True)
workshop_env.setup_mlflow("arbiter")

production: dict[str, int] = {}
for name in PROMPT_CONSTANTS:
    try:
        latest = mlflow.genai.load_prompt(f"prompts:/{name}@latest")
    except Exception:  # noqa: BLE001
        c.fail(f"prompt {name} is registered", "run register_prompts.py")
        continue
    c.ok(f"prompt {name} is registered (latest v{latest.version})")
    for alias in ("staging", "production"):
        try:
            pv = mlflow.genai.load_prompt(f"prompts:/{name}@{alias}")
            if alias == "production":
                production[name] = int(pv.version)
        except Exception:  # noqa: BLE001
            c.fail(f"{name}@{alias} is set", f"mlflow.genai.set_prompt_alias('{name}', '{alias}', <version>)")

c.expect(
    any(v > 1 for v in production.values()),
    f"production was promoted past v1 for at least one prompt ({production})",
    "register a v2 and move the 'production' alias to it (solution/promote.py)",
)

exp = get_experiment("arbiter")
match = None
if exp is not None:
    for t in recent_traces(exp.experiment_id, max_results=200):
        tags = trace_tags(t)
        if tags.get("arbiter.prompt_alias") != "production":
            continue
        promoted = [n for n, v in production.items() if v > 1]
        if promoted and all(tags.get(f"arbiter.prompt.{n}") == str(production[n]) for n in promoted):
            match = t
            break
c.expect(
    match is not None,
    "a trace served with alias 'production' used the promoted prompt version(s)",
    "after promoting, wait ~30s (cache TTL) and send a new request to your arbiter",
)
c.done()
