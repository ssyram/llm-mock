#!/usr/bin/env python3
"""Direct real-CLI proof of the EqClass wrong-phase dependency face.

Executed against the production cca_state CLI on the synthetic host -- NOT
through any OC call path. The refusal face under test is the CLI-level policy
error (component cca_state, "EqClass cannot start" with the exact pending
target list), which is distinct from the native FSM tool-whitelist denial
already recorded separately by the runner; a host tool denial must never be
cited as CLI phase-local proof and no arbitrary refusal proves isolation.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
SUT = Path(os.environ.get("EV_944_SUT", "/tmp/oc944/current-sut"))
sys.path.insert(0, str(SUT / "scripts/tests"))
sys.path.insert(0, str(SUT / "scripts"))
from cca_v2_fixture import Fixture  # noqa: E402
from ev_fixture_gen import EV1_SOURCE  # noqa: E402

checks, failures = [], 0


def ok(name, condition, detail=""):
    global failures
    checks.append({"name": name, "ok": bool(condition), "detail": str(detail)[:200]})
    if not condition:
        failures += 1


def main():
    fixture = Fixture(functions=7, capacity=1, cap=3)
    try:
        fixture.source.joinpath("input.c").write_text(EV1_SOURCE)
        env = {**fixture.env, "CCV_HOME": str(SUT)}
        cli = ["/opt/homebrew/bin/python3.11", str(SUT / "scripts/cca_state.py")]

        def run(args):
            return subprocess.run(cli + args, capture_output=True, text=True, env=env, timeout=60)

        proc = run(["init", "--session", "test-root", "--agent", "main", "--workspace", str(fixture.workspace),
                    "--source-root", str(fixture.source), "--operation", "eq-init"])
        init = json.loads(proc.stdout)
        seven = sorted(n["id"] for n in init["nodes"] if n.get("kind") == "function")
        ok("init ok (real CLI, 7 functions, no OC involved)", proc.returncode == 0 and len(seven) == 7)

        proc = run(["reserve", "--session", "test-root", "--agent", "main", "--workspace", str(fixture.workspace),
                    "--phase", "eqclass", "--operation", "eq-wrong-phase-probe"])
        receipt = json.loads(proc.stdout) if proc.stdout.strip() else {}
        error_text = str(receipt.get("error", ""))
        listed = sorted(re.findall(r'"target":\s*"([^"]+)"', error_text))
        ok("wrong-phase eqclass reserve is refused BY THE CLI POLICY (component=cca_state, no batches)",
           receipt.get("status") == "error" and receipt.get("component") == "cca_state"
           and not receipt.get("batches") and "EqClass cannot start" in error_text,
           error_text[:120])
        ok("the CLI refusal lists EXACTLY the pending analysis targets (all seven, phase-local dependency)",
           listed == seven and all('"missing accepted report"' in error_text for _ in [0]),
           {"listed": len(listed), "expected": len(seven)})
        ok("this face is NOT the host FSM tool-whitelist denial (no gate marks in the CLI receipt)",
           "FSM 门禁" not in proc.stdout and "not in whitelist" not in proc.stdout)
        proc = run(["reserve", "--session", "test-root", "--agent", "main", "--workspace", str(fixture.workspace),
                    "--phase", "analysis", "--operation", "eq-s", "--max-in-one-batch", "3"])
        analysis = json.loads(proc.stdout)
        ok("the same probe in the correct phase dispatches (isolation is phase-local, not a global refusal)",
           analysis.get("status") == "reserved" and analysis.get("batches"),
           analysis.get("status"))
    finally:
        fixture.close()
    print(json.dumps({"checks": checks, "failures": failures, "executed_as": "direct real cca_state CLI, no OC"},
                      indent=1, ensure_ascii=False))
    print(f"ev1-eqclass-refusal: PASS={len(checks) - failures} FAIL={failures}")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
