#!/usr/bin/env python3
"""Offline check: private EV1 commands vs the REAL A_LOOP permission regexes.

Policy source is the verbatim gate rejection captured in attempt3's transcript
(never a hand-written policy fixture): the Bash `where command:` and Write
`where filePath:` rules are extracted from the preserved raw at runtime. The
scenario's commands are regenerated through the real _steps code with the run's
actual identity values; historical defective forms are the verbatim toolCall
strings from the preserved controller ledger.
"""
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
SUT = Path(os.environ.get("EV_944_SUT", "/tmp/oc944/current-sut"))
RUN = Path("/tmp/oc944-batch3/ev1-v1-fw")
sys.path.insert(0, str(SUT / "scripts/tests"))
sys.path.insert(0, str(SUT / "scripts"))
from ev1_merge_kill_scenario import Ev1Scenario  # noqa: E402
from ev_offline_fixture import INIT_RESPONSE  # noqa: E402
from ev_anchor_map import map_roles  # noqa: E402

SESSION = "ses_e2880c397ffeW2QuO1HbKv11TD"
WORKSPACE = "/tmp/cca-real-oc-gvmjzwpt/workspace"
checks, failures = [], 0


def ok(name, condition, detail=""):
    global failures
    checks.append({"name": name, "ok": bool(condition), "detail": str(detail)[:160]})
    if not condition:
        failures += 1


def policy_regexes():
    calls = json.loads((RUN / "output/model-requests.json").read_text())
    best = max(calls, key=lambda c: sum(1 for m in c.get("messages", []) if m.get("role") == "tool"))
    gate = next(m.get("content", "") for m in best.get("messages", [])
                if m.get("role") == "tool" and "工具 Bash 不允许使用" in m.get("content", ""))
    bash = write = None
    lines = gate.splitlines()
    for index, line in enumerate(lines):
        if line.strip().startswith("- name: ^(Bash|bash)$"):
            bash = lines[index + 1].split("where command:", 1)[1].strip()
        if line.strip().startswith("- name: ^(write|edit)$"):
            write = lines[index + 1].split("where filePath:", 1)[1].strip()
    return re.compile(bash), re.compile(write), gate


def regenerate():
    scenario = Ev1Scenario()
    scenario.lane = SimpleNamespace(workspace=Path(WORKSPACE), source=Path(WORKSPACE) / "src",
                                    deployment={"names": {}, "initial_vars": {}})
    scenario.roles = map_roles(INIT_RESPONSE)
    from ev_offline_fixture import request_for
    reserve = [s() if callable(s) else s for s in scenario._steps("CCA_ANALYSIS_RESERVE", request_for("CCA_ANALYSIS_RESERVE"))]
    verify = [s() if callable(s) else s for s in scenario._steps("CCA_EV1_VERIFY", request_for("CCA_EV1_VERIFY"))]
    commands = [s["arguments"]["command"] for s in reserve + verify if s["tool"] == "bash"]
    writes = [s["arguments"]["filePath"] for s in reserve + verify if s["tool"] == "write"]
    return commands, writes


def ledger_toolcalls():
    for line in (RUN / "fw/mock-ledger.jsonl").read_text().splitlines():
        d = json.loads(line)
        if d.get("event") == "machine_fault":
            messages = (((d.get("payload") or {}).get("request") or {}).get("context") or {}).get("messages") or []
            out = []
            for m in messages:
                for block in (m.get("content") or []) if isinstance(m.get("content"), list) else []:
                    if isinstance(block, dict) and block.get("type") == "toolCall":
                        out.append((block.get("name"), block.get("arguments") or {}))
            return out
    return []


def main():
    bash_rule, write_rule, gate = policy_regexes()
    ok("policy regexes extracted from real gate text", bool(bash_rule.pattern) and bool(write_rule.pattern))
    commands, writes = regenerate()
    by_op = {c.split("--operation ")[1].split()[0]: c for c in commands if "--operation " in c}
    ok("fixed reserve-s argument order matches real whitelist",
       bash_rule.match(by_op["ev1-reserve-s"]) is not None, by_op["ev1-reserve-s"])
    ok("update (prepare input) matches", all(bash_rule.match(c) for c in commands if " update " in c))
    ok("callgraph observation matches", bash_rule.match(by_op.get("__none__") or next(c for c in commands if "callgraph" in c)) is not None)
    ok("followup reserves match (same receipt shape already proved in-run)",
       bash_rule.match(by_op["ev1-followup-1"]) is not None)
    ok("complete matches", bash_rule.match(next(c for c in commands if " complete " in c)) is not None)
    ok("blocked-x intentionally does not match (declared refusal)",
       bash_rule.match(by_op["ev1-blocked-x"]) is None)
    ok("fixed write path matches Write whitelist",
       all(write_rule.match(w) for w in writes), writes)
    calls = ledger_toolcalls()
    historical_reserve = next(a["command"] for n, a in calls if n == "bash" and "ev1-reserve-s" in a.get("command", ""))
    historical_write = next(a["filePath"] for n, a in calls if n == "write" and "ev1-a.json" in str(a.get("filePath", "")))
    ok("historical reserve-s (max-before-operation) correctly rejected by real policy",
       bash_rule.match(historical_reserve) is None, historical_reserve[:120])
    ok("historical root-level write correctly rejected by real policy",
       write_rule.match(historical_write) is None, historical_write)
    historical_intent = next(a["filePath"] for n, a in calls if n == "write" and "intent.md" in str(a.get("filePath", "")))
    ok("historical intent.md write matched (extraction sanity, ran green in-run)",
       write_rule.match(historical_intent) is not None)
    print(json.dumps({"checks": checks, "failures": failures, "gate_head": gate[:120]}, indent=1, ensure_ascii=False))
    print(f"ev1-legal-commands: PASS={len(checks) - failures} FAIL={failures}")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
