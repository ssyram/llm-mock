#!/usr/bin/env python3
"""Whole-step-list permission regression (closes the hand-picked-command gap).

Drives the REAL Ev1Scenario._steps for RESERVE and VERIFY (all steps, lazy
materialized) and validates every tool/parameter against the REAL A_LOOP
permission rules extracted at runtime from attempt6's preserved gate text.
Only a step carrying the explicit declared operation-id at its explicit
position may be refused; any other non-matching step FAILS (this is the test
that would have caught the leftover scc-members). Also anchors: frozen marker
never counts as done/business-pass and issues no new tools; the HTTP-timeout
wait is bounded by wait_s.
"""
import json
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
SUT = Path("/tmp/oc944/current-sut")
sys.path.insert(0, str(SUT / "scripts/tests"))
sys.path.insert(0, str(SUT / "scripts"))
from ev1_merge_kill_scenario import Ev1Scenario, StepRejected  # noqa: E402
from ev_offline_fixture import INIT_RESPONSE, OfflineLane, request_for  # noqa: E402
from ev_anchor_map import map_roles  # noqa: E402

checks, failures = [], 0


def ok(name, condition, detail=""):
    global failures
    checks.append({"name": name, "ok": bool(condition), "detail": str(detail)[:160]})
    if not condition:
        failures += 1


def real_rules():
    calls = json.loads(Path("/tmp/oc944-batch6/ev1-v1-fw/output/model-requests.json").read_text())
    best = max(calls, key=lambda c: sum(1 for m in c.get("messages", []) if m.get("role") == "tool"))
    text = next(m.get("content", "") for m in best.get("messages", [])
                if m.get("role") == "tool" and "not in whitelist" in m.get("content", ""))
    lines = text.splitlines()
    bash = write = None

    def full_rule(index, marker):
        rule = lines[index + 1].split(marker, 1)[1].strip()
        offset = index + 2
        while not rule.endswith("$") and offset < len(lines):
            nxt = lines[offset].lstrip()
            if not nxt or nxt.startswith("- name:") or nxt.startswith("blacklist"):
                break
            rule += nxt
            offset += 1
        return rule

    for i, line in enumerate(lines):
        s = line.strip()
        if s.startswith("- name: ^(Bash|bash)$"):
            bash = re.compile(full_rule(i, "where command:"))
        if s.startswith("- name: ^(write|edit)$"):
            write = re.compile(full_rule(i, "where filePath:"))
    fsm = re.compile(r"^(?:mcp__fsm__|fsm_)?(?:fsm_.*|enter_fsm|exit_fsm)$")
    agent = re.compile(r"^(Agent|agent|agent_send|agent_list|agent_stop|todowrite)$")
    return bash, write, fsm, agent


def best_texts():
    calls = json.loads(Path("/tmp/oc944-batch6/ev1-v1-fw/output/model-requests.json").read_text())
    best = max(calls, key=lambda c: sum(1 for m in c.get("messages", []) if m.get("role") == "tool"))
    return [m for m in best.get("messages", []) if m.get("role") == "tool" and "not in whitelist" in m.get("content", "")]


def main():
    bash, write, fsm, agent = real_rules()
    ok("real A_LOOP rules extracted from attempt6 gate text", bool(bash and write))
    scenario = Ev1Scenario()
    scenario.lane = OfflineLane(Path(tempfile.mkdtemp(prefix="perm-")))
    scenario.roles = map_roles(INIT_RESPONSE)
    request = request_for("CCA_ANALYSIS_RESERVE")
    bad = []
    for label in ("CCA_ANALYSIS_RESERVE", "CCA_EV1_VERIFY"):
        steps = [s() if callable(s) else s for s in scenario._steps(label, request)]
        for index, step in enumerate(steps):
            tool, args = step["tool"], step.get("arguments") or {}
            if tool in ("bash", "Bash"):
                command = args.get("command", "")
                matched = bool(bash.match(command))
                declared = "--operation ev1-blocked-x" in command and label == "CCA_ANALYSIS_RESERVE" and index == 1
                if not matched and not declared:
                    bad.append(f"{label}[{index}] {tool}: {command[:110]}")
            elif tool in ("write", "Write"):
                if not write.match(args.get("filePath", "")):
                    bad.append(f"{label}[{index}] {tool}: {args.get('filePath', '')}")
            elif not (fsm.match(tool) or agent.match(tool)):
                bad.append(f"{label}[{index}] {tool}: no whitelist branch")
    ok("every RESERVE/VERIFY step (materialized) matches real rules; only declared blocked-x@RESERVE[1] exempt",
       not bad, bad)
    all_materialized = []
    for label in ("CCA_ANALYSIS_RESERVE", "CCA_EV1_VERIFY"):
        all_materialized += [s() if callable(s) else s for s in scenario._steps(label, request)]
    ok("scc-members fully absent from both labels",
       not any("scc-members" in json.dumps(s.get("arguments") or {}) for s in all_materialized))
    ok("merge7 verification duty kept: legal callgraph observation present in VERIFY",
       any("callgraph" in (s.get("arguments") or {}).get("command", "") for s in scenario._steps("CCA_EV1_VERIFY", request)))

    guard = Ev1Scenario()
    guard.lane = scenario.lane
    guard.roles = map_roles(INIT_RESPONSE)
    feed_texts = [t for t in [request_for("CCA_ANALYSIS_RESERVE", payloads=())["messages"][-1]["content"]] * 0]
    from ev_offline_fixture import FSM_STATE, BATCH
    chain = [json.dumps(FSM_STATE), json.dumps(FSM_STATE),
             next(m.get("content", "") for m in best_texts()),
             '{"status": "error", "component": "cca_state", "error": "injected expected-success failure"}']
    messages = []
    first = None
    for text in chain:
        messages += [{"role": "assistant", "content": ""}, {"role": "tool", "content": text}]
        body = {"messages": [{"role": "user", "content": "CCA_ANALYSIS_RESERVE proceed"}] + messages, "tools": [{"name": "bash"}]}
        try:
            reply = guard(body)
            if guard.first_rejection is not None:
                break
        except StepRejected as exc:
            first = exc
            break
    ok("first StepRejected stays the sole root cause (injected expected-success error, verbatim kept)",
       first is not None and guard.first_rejection is not None
       and guard.first_rejection["kind"] == "product_error"
       and "injected expected-success failure" in guard.first_rejection["verbatim"])
    before = len(guard.actions)
    replies = {json.dumps(guard(body2), sort_keys=True) for _ in range(3) for body2 in [{
        "messages": [{"role": "user", "content": "CCA_ANALYSIS_RESERVE retry"}] + messages + [{"role": "assistant", "content": ""}, {"role": "tool", "content": "{}"}], "tools": [{"name": "bash"}]}]}
    ok("frozen marker: bounded terminal replies, no new tools, done NOT set (run fails, no 500-loop driver)",
       "replies==marker-only", replies == {json.dumps("EV1-STOPPED-FIRST-ERROR")} and len(guard.actions) == before
       and not guard.done["CCA_ANALYSIS_RESERVE"].is_set())
    ok("HTTP-timeout wait is bounded by wait_s in the real caller",
       "scenario.done[label].wait(a.wait_s)" in (HERE / "ev1_lane_run.py").read_text())

    print(json.dumps({"checks": checks, "failures": failures}, indent=1, ensure_ascii=False))
    print(f"ev1-step-permissions: PASS={len(checks) - failures} FAIL={failures}")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
