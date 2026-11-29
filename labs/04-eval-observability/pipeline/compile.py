"""Compile the pipeline to IR YAML (upload it in the RHOAI pipelines UI or submit with run_pipeline.py).

    python pipeline/compile.py            # -> pipeline/arbiter_eval_pipeline.yaml
"""
import pathlib
import sys

from kfp import compiler

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from arbiter_eval_pipeline import arbiter_prompt_ci  # noqa: E402

out = HERE / "arbiter_eval_pipeline.yaml"
compiler.Compiler().compile(arbiter_prompt_ci, package_path=str(out))
print(f"compiled -> {out}")
