#!/usr/bin/env python3
"""Move a prompt alias to a version (promote or roll back) and show the effect.

    python promote.py --prompt arbiter-review-system --alias production --version 2
    python promote.py --prompt arbiter-review-system --alias production --version 1   # rollback

Your deployed arbiter picks the change up within ARBITER_PROMPT_CACHE_TTL
seconds (default 30), with no redeploy.
"""

from __future__ import annotations

import argparse
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))  # labs/

import mlflow  # noqa: E402
import requests  # noqa: E402

from common import workshop_env  # noqa: E402


def current(name: str, alias: str) -> int | None:
    try:
        return int(mlflow.genai.load_prompt(f"prompts:/{name}@{alias}").version)
    except Exception:  # noqa: BLE001
        return None


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--prompt", required=True, help="e.g. arbiter-review-system")
    p.add_argument("--alias", default="production")
    p.add_argument("--version", type=int, required=True)
    p.add_argument("--show-arbiter", action="store_true", help="query GET $ARBITER_URL/prompts?refresh=true afterwards")
    args = p.parse_args()

    workshop_env.load_env(experiment="arbiter", quiet=True)
    workshop_env.setup_mlflow("arbiter")

    before = current(args.prompt, args.alias)
    mlflow.genai.set_prompt_alias(args.prompt, alias=args.alias, version=args.version)
    after = current(args.prompt, args.alias)
    print(f"{args.prompt}@{args.alias}: v{before} -> v{after}")

    if args.show_arbiter:
        url = os.environ["ARBITER_URL"].rstrip("/")
        resolved = requests.get(f"{url}/prompts", params={"refresh": "true"}, timeout=30).json()
        print(f"arbiter now serves {args.prompt}: {resolved.get(args.prompt)}")


if __name__ == "__main__":
    main()
