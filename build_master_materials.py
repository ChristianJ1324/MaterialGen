"""Build the four master materials inside Unreal Engine 5.9.

Run inside Unreal (Editor Python):

    UnrealEditor-Cmd.exe "<project>/Sequence.uproject" -run=pythonscript ^
        -script="<project>/Tools/MaterialGen/build_master_materials.py" ^
        -unattended -nosplash -nop4 -stdout -FullStdOutLogOutput

or from the editor's Python console / Output Log:

    py "<project>/Tools/MaterialGen/build_master_materials.py"

Creates the four masters and their default textures at the paths and with the
names set in materialgen_config.json (defaults: /Game/Sequence/Mats/Masters/...).
Set MATERIALGEN_CONFIG to use a different config file.

Writes a JSON report to $MATERIALGEN_RESULT or
<project>/<working_folder>/build_masters_report.json.
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import unreal  # noqa: E402
import ue_materialgen  # noqa: E402


def _result_path() -> Path:
    env = os.environ.get("MATERIALGEN_RESULT")
    if env:
        return Path(env)
    try:
        root = ue_materialgen._project_root()
    except Exception:
        root = Path(__file__).resolve().parents[2]
    work = ue_materialgen.get_config()["working_folder"]
    return root.joinpath(*work.split("/")) / "build_masters_report.json"


report = ue_materialgen.build_masters()
result_path = _result_path()
result_path.parent.mkdir(parents=True, exist_ok=True)
result_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
summary = "MATERIALGEN build_masters ok=%s result=%s" % (report.get("ok"), result_path)
unreal.log(summary)
print(summary)
