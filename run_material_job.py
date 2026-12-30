"""Unreal-side entry point invoked by generate_material.py.

Reads the job JSON from the UNIVERSAL_MATERIAL_IMPORTER_JOB environment variable, runs the
job (optional master auto-build + texture import + MaterialInstanceConstant
creation), and writes the JSON result to UNIVERSAL_MATERIAL_IMPORTER_RESULT.

This script is executed by UnrealEditor-Cmd.exe; do not run it with a plain
system Python (it imports `unreal`).
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import unreal  # noqa: E402
import ue_universal_material_importer  # noqa: E402

job_path = os.environ.get("UNIVERSAL_MATERIAL_IMPORTER_JOB", "")
result_path = os.environ.get("UNIVERSAL_MATERIAL_IMPORTER_RESULT", "")

if not job_path:
    raise RuntimeError("UNIVERSAL_MATERIAL_IMPORTER_JOB environment variable is required")

if not result_path:
    try:
        result_path = str(ue_universal_material_importer._saved_dir() / "job_result.json")
    except Exception:
        result_path = str(Path(__file__).resolve().parents[2] / "Saved" / "UniversalMaterialImporter" / "job_result.json")

job = json.loads(Path(job_path).read_text(encoding="utf-8"))
if job.get("config"):
    ue_universal_material_importer.set_config(job["config"])

if job.get("mode") == "build_masters":
    report = ue_universal_material_importer.build_masters()
else:
    report = ue_universal_material_importer.run_job(job)

out = Path(result_path)
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(report, indent=2), encoding="utf-8")

summary = "UNIVERSAL_MATERIAL_IMPORTER job done mode=%s ok=%s result=%s" % (
    job.get("mode", "instance"),
    report.get("ok"),
    out,
)
unreal.log(summary)
print(summary)
