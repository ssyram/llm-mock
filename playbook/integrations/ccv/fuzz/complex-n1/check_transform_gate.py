#!/usr/bin/env python3
"""Hit the real transform gate (analysis_present) that rejected n1-s17-b; all phases fresh processes."""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

WIRING = r"""
import inspect, json
import n1_segment
import scenario_callgraph_integration as scenario
import scenario as base
rows = scenario.main_actions(base.View([]))
ids = [row["id"] for row in rows]
assert "write_review_trigger" not in ids, ids
assert ids[-4:] == ["write_goal", "commit_synth", "sc_transform", "tr_transform"], ids[-4:]
for row in rows:
    assert "blockers" not in inspect.getsource(row["emit"]), row["id"]
assert callable(rows[-1]["check"])
print(json.dumps({"tail_ids": ids[-4:], "rows": len(rows)}))
"""


def env_for(base_env, **overrides):
    env = {k: v for k, v in base_env.items() if not k.startswith("PYTHON")}
    env.update({k: str(v) for k, v in overrides.items()})
    return env


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def present(ws, home, snapshot, out_env):
    cli = snapshot / "scripts/checks/formal/analysis_present.py"
    return subprocess.run([sys.executable, str(cli), "proof/vst", "proof/nl-analysis", "input/targets.yaml"],
                          capture_output=True, text=True, env=out_env, cwd=str(ws))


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
    run = json.loads((lane / "run.json").read_text())
    lane_ws, lane_home = Path(run["workspace"]), Path(run["data_dir"]).parent / "home"
    preserved = {name: sha(lane / name) for name in ("validation.json", "status.json", "error.jsonl")}
    preserved["functions"] = sha(lane_ws / "proof/nl-analysis/functions.json")
    ws, home = out / "ws", out / "home"
    shutil.copytree(lane_ws, ws)
    shutil.copytree(lane_home, home)
    gate_env = env_for(os.environ, HOME=home)
    report = {"passed": False, "level": "transform-gate-direct-check", "snapshot_head": subprocess.check_output(
        ["git", "-C", str(snapshot), "rev-parse", "HEAD"], text=True).strip()}
    before = present(ws, home, snapshot, gate_env)
    report["reproduce_b_state"] = {"rc": before.returncode, "stderr": before.stderr.strip()}
    (ws / "proof/nl-analysis/blockers.md").unlink()
    after = present(ws, home, snapshot, gate_env)
    report["fixed_state_no_blockers_file"] = {"rc": after.returncode, "stderr": after.stderr.strip()}
    wiring = subprocess.run([sys.executable, "-c", WIRING], capture_output=True, text=True,
                            env=env_for(os.environ, CCV_FUZZ_SNAPSHOT=snapshot,
                                        CCV_SMOKE_ANALYSIS_STATE=snapshot / "scripts/checks/formal/analysis_state.py",
                                        CCV_SMOKE_TESTS=snapshot / "tests/mocker",
                                        CCV_N1_PLAN=lane / "n1-source-plan.json", CCV_SMOKE_WS=ws,
                                        CCV_SMOKE_OUT=out), cwd=str(HERE))
    report["cold_wiring"] = {"rc": wiring.returncode, "stdout": wiring.stdout.strip(),
                             "stderr": wiring.stderr.strip()}
    report["lane_b_untouched"] = preserved == {**{name: sha(lane / name) for name in
                                                  ("validation.json", "status.json", "error.jsonl")},
                                               "functions": sha(lane_ws / "proof/nl-analysis/functions.json")}
    report["sources"] = {p.name: sha(p) for p in HERE.iterdir() if p.suffix in (".py", ".md", ".sh")}
    checks = [before.returncode == 1 and "至少需要一行结构化 BLOCKER 记录" in before.stderr,
              after.returncode == 0, wiring.returncode == 0, report["lane_b_untouched"]]
    report["passed"] = all(checks)
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"passed": report["passed"], "reproduce_rc": before.returncode,
                      "fixed_rc": after.returncode, "wiring_rc": wiring.returncode,
                      "lane_b_untouched": report["lane_b_untouched"]}))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
