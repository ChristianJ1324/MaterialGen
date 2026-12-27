"""Unreal-side entry point invoked by generate_material.py.

Reads the job JSON from the MATERIALGEN_JOB environment variable, runs the
job (optional master auto-build + texture import + MaterialInstanceConstant
creation), and writes the JSON result to MATERIALGEN_RESULT.

This script is executed by UnrealEditor-Cmd.exe; do not run it with a plain
system Python (it imports `unreal`).
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import unreal  # noqa: E402
import ue_materialgen  # noqa: E402

job_path = os.environ.get("MATERIALGEN_JOB", "")
result_path = os.environ.get("MATERIALGEN_RESULT", "")

if not job_path:
    raise RuntimeError("MATERIALGEN_JOB environment variable is required")

if not result_path:
    try:
        result_path = str(ue_materialgen._saved_dir() / "job_result.json")
    except Exception:
        result_path = str(Path(__file__).resolve().parents[2] / "Saved" / "MaterialGen" / "job_result.json")

job = json.loads(Path(job_path).read_text(encoding="utf-8"))
if job.get("config"):
    ue_materialgen.set_config(job["config"])

if job.get("mode") == "build_masters":
    report = ue_materialgen.build_masters()
else:
    report = ue_materialgen.run_job(job)

out = Path(result_path)
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(report, indent=2), encoding="utf-8")

summary = "MATERIALGEN job done mode=%s ok=%s result=%s" % (
    job.get("mode", "instance"),
    report.get("ok"),
    out,
)
unreal.log(summary)
print(summary)
