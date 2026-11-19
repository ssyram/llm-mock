#!/usr/bin/env python3
"""Cold-entry regression for the write_intent render boundary; every phase is a fresh python3."""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

OLD_INIT_ONLY = r"""
import os, sys
from pathlib import Path
snapshot = Path(os.environ["CCV_FUZZ_SNAPSHOT"])
sys.path[:0] = [str(Path(os.environ["N1_OLD_PARENT"])), str(snapshot / "tests/mocker")]
import checker, analysis_text
analysis_text.intent(checker.functions())
"""

COLD_BOUNDARY = r"""
import hashlib, json, os
from pathlib import Path
import n1_segment
import scenario_callgraph_integration as scenario
import checker
text = scenario.prior._intent_text()
import _analysis_intent_format as fmt
origin = Path(fmt.__file__).resolve()
expected = (Path(os.environ["CCV_FUZZ_SNAPSHOT"]) / "scripts/checks/formal/_analysis_intent_format.py").resolve()
assert origin == expected, (origin, expected)
(checker.ws() / "proof/nl-analysis/intent.md").write_text(text)
print(json.dumps({"intent_sha256": hashlib.sha256(text.encode()).hexdigest(), "formatter": str(origin),
                  "formatter_sha256": hashlib.sha256(origin.read_bytes()).hexdigest()}))
"""

COLD_DRAFTS = r"""
import json
import n1_segment
import checker, normal_worker
from _toolchain import activate
activate()
from _analysis_graph import readonly_graph
from _analysis_package import runtime_nodes
from _analysis_draft import contract_shape_lint, record_sections
nodes = runtime_nodes(readonly_graph(checker.ws()))
draft = normal_worker.original.draft
errors, validated = [], []
for target, node in sorted(nodes.items()):
    if node.get("contract_baseline"):
        continue
    kind = "external" if node["kind"] == "external" else "SP-TD"
    path = checker.ws() / node["output"]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(draft(target, node))
    record_sections(path, kind, bool(node["callees"]))
    contract_shape_lint(checker.ws(), node["output"], kind, target, errors)
    validated.append({"target": target, "kind": kind})
assert len(validated) == 17, validated
assert not errors, errors
print(json.dumps({"validated": validated}, ensure_ascii=False))
"""

STOP_RESIDENT = r"""
import json
import n1_segment
import checker
from _analysis_rpc import control, read_record, registry
record = read_record(registry(checker.ws()))
print(json.dumps({"resident_record": record, "stopped": None if record is None else control(checker.ws(), "stop")}))
"""


def run(code, env, cwd):
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, cwd=str(cwd))
    return {"rc": result.returncode, "stdout": result.stdout, "stderr": result.stderr}


def env_for(base, **overrides):
    env = {k: v for k, v in base.items() if not k.startswith("PYTHON")}
    env.update({k: str(v) for k, v in overrides.items()})
    return env


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--lane-results", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    snapshot = args.snapshot.resolve(strict=True)
    lane = args.lane_results.resolve(strict=True)
    lane_ws = Path(json.loads((lane / "run.json").read_text())["workspace"])
    lane_home = Path(json.loads((lane / "run.json").read_text())["data_dir"]).parent / "home"
    preserved = {"functions": sha(lane_ws / "proof/nl-analysis/functions.json"), "status": sha(lane / "status.json")}
    ws = out / "ws"
    shutil.copytree(lane_ws, ws)
    home = out / "home"
    shutil.copytree(lane_home, home)
    common = env_for(os.environ, CCV_FUZZ_SNAPSHOT=snapshot, CCV_N1_PLAN=lane / "n1-source-plan.json",
                     CCV_SMOKE_WS=ws, CCV_SMOKE_OUT=out)
    report = {"passed": False, "level": "cold-entry-write-intent-regression", "snapshot_head": subprocess.check_output(
        ["git", "-C", str(snapshot), "rev-parse", "HEAD"], text=True).strip()}
    phases = {}
    negative = run(OLD_INIT_ONLY, env_for(common, N1_OLD_PARENT=HERE.parent), HERE)
    phases["old_init_reproduces_failure"] = {
        "rc": negative["rc"],
        "reproduced": negative["rc"] != 0 and "ModuleNotFoundError" in negative["stderr"]
                      and "_analysis_intent_format" in negative["stderr"],
        "stderr_tail": negative["stderr"].strip().splitlines()[-1] if negative["stderr"].strip() else "",
        "stderr": negative["stderr"]}
    boundary = run(COLD_BOUNDARY, common, HERE)
    phases["cold_write_intent"] = boundary
    if boundary["rc"] == 0:
        cli = snapshot / "scripts/checks/formal/analysis_intent.py"
        gate_env = env_for(os.environ, CCV_FUZZ_SNAPSHOT=snapshot, CCV_SMOKE_WS=ws, CCV_SMOKE_OUT=out, HOME=home)
        gate_env.pop("CCV_CLIGHT_INSPECTOR", None)
        gate_env.pop("CCV_REQUIRE_CLIGHT_HELPER", None)
        gate = subprocess.run([sys.executable, str(cli), "check", str(ws)], capture_output=True, text=True,
                              env=gate_env, cwd=str(ws))
        phases["production_intent_check"] = {"rc": gate.returncode, "stdout": gate.stdout,
                                             "stderr": gate.stderr}
        drafts = run(COLD_DRAFTS, common, HERE)
        phases["cold_17_drafts_production_validators"] = drafts
    stop = run(STOP_RESIDENT, common, HERE)
    phases["resident_stop"] = stop
    report["preserved_lane_untouched"] = preserved == {
        "functions": sha(lane_ws / "proof/nl-analysis/functions.json"), "status": sha(lane / "status.json")}
    report["phases"] = {name: {"rc": value["rc"], "stdout": value.get("stdout", "").strip(),
                               "stderr": value.get("stderr", "").strip(),
                               **({"reproduced": value["reproduced"]} if "reproduced" in value else {})}
                        for name, value in phases.items()}
    checks = [phases["old_init_reproduces_failure"]["reproduced"], boundary["rc"] == 0,
              phases.get("production_intent_check", {"rc": 1})["rc"] == 0,
              phases.get("cold_17_drafts_production_validators", {"rc": 1})["rc"] == 0,
              stop["rc"] == 0, report["preserved_lane_untouched"]]
    report["sources"] = {p.name: sha(p) for p in HERE.iterdir() if p.suffix in (".py", ".md", ".sh")}
    report["snapshot_formal_formatter_sha256"] = sha(snapshot / "scripts/checks/formal/_analysis_intent_format.py")
    report["passed"] = all(checks)
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"passed": report["passed"],
                      "phases": {name: value["rc"] for name, value in phases.items()}}))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
