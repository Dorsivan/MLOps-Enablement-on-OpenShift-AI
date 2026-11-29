#!/usr/bin/env python3
"""Register arbiter's 6 prompts in the MLflow Prompt Registry of your workspace.

Templates come from arbiter's code constants (app/prompts.py, MLflow
`{{variable}}` syntax). A new version is created only when the text differs
from the latest registered version. The given aliases are then pointed at
the resulting versions.

    python register_prompts.py -m "Initial import from app/prompts.py" -a staging -a production
"""

from __future__ import annotations

import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))  # labs/

import mlflow  # noqa: E402

from common.prompt_lab import PROMPT_CONSTANTS  # noqa: E402


def _latest(name: str):
    try:
        return mlflow.genai.load_prompt(f"prompts:/{name}@latest")
    except Exception:  # noqa: BLE001 - not registered yet
        return None


def register_all(
    commit_message: str | None = None,
    aliases: tuple[str, ...] = ("staging", "production"),
    templates: dict[str, str] | None = None,
) -> dict[str, int]:
    """Register (or reuse) a version per prompt; return {name: version}.

    `templates` optionally overrides the code text for some prompts
    ({registry name: template}).
    """
    from app import prompts

    templates = templates or {}
    versions: dict[str, int] = {}
    for name, const in PROMPT_CONSTANTS.items():
        text = templates.get(name, getattr(prompts, const))
        step, role = name.split("-")[1:3]
        latest = _latest(name)
        if latest is not None and latest.template == text:
            version = int(latest.version)
            status = "unchanged"
        else:
            pv = mlflow.genai.register_prompt(
                name=name,
                template=text,
                commit_message=commit_message,
                tags={"app": "arbiter", "step": step, "role": role},
            )
            version = int(pv.version)
            status = "registered"
        for alias in aliases:
            mlflow.genai.set_prompt_alias(name, alias=alias, version=version)
        versions[name] = version
        print(f"  {name:<26} v{version:<3} {status:<10} aliases={list(aliases)}")
    return versions


def main() -> None:
    from common import workshop_env

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-m", "--message", default="Initial import from app/prompts.py")
    parser.add_argument("-a", "--alias", action="append", default=None,
                        help="alias to point at the versions (repeatable; default: staging + production)")
    args = parser.parse_args()

    workshop_env.load_env(experiment="arbiter", quiet=True)
    workshop_env.setup_mlflow("arbiter")
    register_all(args.message, tuple(args.alias or ("staging", "production")))


if __name__ == "__main__":
    main()
