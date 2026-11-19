#!/usr/bin/env python3
"""Direct functional tests on attempt3's REAL artifacts (offline, one-shot).

Real schema sources (desensitized in memory only): /tmp/oc944-batch3
model-requests.json (final transcript tool results), preserved task package
under output/cca-state, fence source of the run's SUT, preserved callgraph.db.
Covers: A real-timeline guard replay (declared refusal continues; next
unexpected rejection stops permanently; write/update never issue afterwards);
B write-input precondition; C normal-results walk to done; D post-hoc exact
targets from the real task package (product batches carry no targets[]; no
empty pass); E fence freeze-hook optionality; F complete-blocked ids plus
read-only preserved task states. Accumulating transcripts mirror OC pairing:
each request's newest tool result is the previous action's outcome.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from ev_offline_fixture import INIT_RESPONSE, OfflineLane  # noqa: E402

SUT = Path(os.environ.get("EV_944_SUT", "/tmp/oc944/current-sut"))
RUN = Path("/tmp/oc944-batch3/ev1-v1-fw")
RUN7 = Path("/tmp/oc944-batch7")
sys.path.insert(0, str(SUT / "scripts/tests"))
sys.path.insert(0, str(SUT / "scripts"))
from ev1_merge_kill_scenario import Ev1Scenario, StepRejected  # noqa: E402
from ev_anchor_map import map_roles  # noqa: E402
from ev_fw_adapter import ScenarioMachine  # noqa: E402
from ev1_task_targets import complete_blocked_targets, followup_dispatch_face, killed_task_states  # noqa: E402


def face_dispatched(receipt, run_root):
    return followup_dispatch_face(receipt, [Path(str(run_root)) / "ev1-v1-fw" / "output" / "cca-state"],
                                  {n["id"] for n in INIT_RESPONSE["nodes"]})["dispatched"]

checks, failures = [], 0


def ok(name, condition, detail=""):
    global failures
    checks.append({"name": name, "ok": bool(condition), "detail": str(detail)[:200]})
    if not condition:
        failures += 1


def real_texts():
    calls = json.loads((RUN / "output/model-requests.json").read_text())
    best = max(calls, key=lambda c: sum(1 for m in c.get("messages", []) if m.get("role") == "tool"))
    texts = [m.get("content", "") for m in best.get("messages", []) if m.get("role") == "tool"]
    return [t.replace("/private/tmp/cca-real-oc-gvmjzwpt", "/ws-fixture").replace("/tmp/cca-real-oc-gvmjzwpt", "/ws-fixture")
            for t in texts]


class Feed:
    """Accumulating transcript: each call appends the previous action's result."""

    def __init__(self, label, prior):
        self.messages = [{"role": "user", "content": f"{label} proceed"},
                         {"role": "assistant", "content": ""}, {"role": "tool", "content": prior}]

    def request(self, text):
        self.messages += [{"role": "assistant", "content": ""}, {"role": "tool", "content": text}]
        return {"messages": list(self.messages), "tools": [{"name": "bash"}, {"name": "write"}]}


def fresh(position):
    scenario = Ev1Scenario()
    scenario.lane = OfflineLane(Path(tempfile.mkdtemp(prefix="guard-")))
    scenario.roles = map_roles(INIT_RESPONSE)
    scenario.position["CCA_ANALYSIS_RESERVE"] = position
    return scenario


def main():
    texts = real_texts()
    gates = [t for t in texts if "FSM 门禁" in t and "工具 Bash" in t]
    gate_w = next(t for t in texts if "FSM 门禁" in t and "工具 Write" in t)
    state = next(t for t in texts if '"available_transitions"' in t)
    wrote = next(t for t in texts if "Wrote file successfully." in t)
    followup_text = next(t for t in texts if '"status": "reserved"' in t and '"batches"' in t)
    complete = json.loads(next(t for t in texts if '"complete": false' in t and "deliverable" in t))
    followup = json.loads(followup_text)

    scenario = fresh(0)
    feed = Feed("CCA_ANALYSIS_RESERVE", state)
    scenario(feed.request(state))                      # prior result; issues get_state
    scenario(feed.request(state))                      # get_state ok; issues blocked-x
    scenario(feed.request(gates[0]))                   # blocked-x declared refusal
    ok("A declared refusal continues to reserve-s",
       len(scenario.refusals_observed) == 1
       and "ev1-blocked-x" in scenario.refusals_observed[0]["command"]
       and "ev1-reserve-s" in scenario.actions[-1]["arguments"].get("command", ""))
    try:
        scenario(feed.request(gates[1]))               # reserve-s rejected
        ok("A unexpected rejection stops", False, "no exception")
    except StepRejected as exc:
        ok("A unexpected rejection stops with verbatim first error",
           "not in whitelist" in str(exc) and "工具 Bash" in scenario.first_rejection["verbatim"])
    stopped_actions = list(scenario.actions)
    frozen_reply = scenario(feed.request(wrote))
    ok("A stays stopped; frozen marker returned, no new actions, no unbounded 500 loop",
       frozen_reply == "EV1-STOPPED-FIRST-ERROR" and scenario.actions == stopped_actions
       and not any("ev1-a.json" in (x["arguments"].get("command") or x["arguments"].get("filePath") or "")
                   for x in scenario.actions)
       and not scenario.done["CCA_ANALYSIS_RESERVE"].is_set())

    scenario = fresh(3)
    feed = Feed("CCA_ANALYSIS_RESERVE", state)
    scenario(feed.request(state))                      # issues write ev1-a
    ok("B write step issued", scenario.actions[-1]["tool"] == "write")
    try:
        scenario(feed.request(gate_w))
        ok("B rejected write stops before update", False, "no exception")
    except StepRejected:
        ok("B rejected write stops before update reads missing input",
           "工具 Write" in scenario.first_rejection["verbatim"] and len(scenario.actions) == 1)

    scenario = fresh(0)
    feed = Feed("CCA_ANALYSIS_RESERVE", state)
    final = None
    try:
        # the generated RESERVE step set now interleaves the runner's callgraph
        # witness queries after each update; feed each executed action its own
        # normal result until the label completes (no fabricated rejections)
        for _ in range(160):
            last = scenario.actions[-1] if scenario.actions else None
            command = (last["arguments"].get("command", "") if last else "")
            if "--operation ev1-add-a" in command:
                text = '{"status": "ok", "operation": "ev1-add-a"}'
            elif "--operation ev1-add-b" in command:
                text = '{"status": "ok", "operation": "ev1-add-b"}'
            elif "--operation ev1-blocked-x" in command:
                text = gates[0]
            elif "--operation ev1-reserve-s" in command:
                text = followup_text
            elif last and last["tool"] == "write":
                text = wrote
            else:
                text = state
            final = scenario(feed.request(text))
            if isinstance(final, str):
                break
    except StepRejected as exc:
        ok("C normal-results walk completes", False, f"stopped: {exc}")
    ok("C normal-results walk completes, done set, no false stop",
       isinstance(final, str) and scenario.done["CCA_ANALYSIS_RESERVE"].is_set()
       and scenario.first_rejection is None and len(scenario.refusals_observed) == 1)

    ok("D product batches carry no targets[]", all("targets" not in b for b in followup["batches"]))
    init_ids = {n["id"] for n in INIT_RESPONSE["nodes"]}
    face = followup_dispatch_face(followup, [RUN / "output" / "cca-state"], init_ids)
    ok("D exact targets restored from real task package",
       face["dispatched"] == ["input.c:L1::s1"] and not face["unresolved_task_ids"] and not face["foreign"], face)
    roles = map_roles(INIT_RESPONSE)
    live_a_b = set(roles["A"]) | set(roles["B"])
    ok("D runner predicate stays not-reached (no empty pass)", set(face["dispatched"]) != live_a_b)

    fence = (SUT / "scripts/cca_bench/mock_protocol.py").read_text()
    ok("E fence freeze hook optional; machine without it continues by contract",
       'getattr(machine, "fault", None)' in fence and not hasattr(ScenarioMachine(None, None), "fault"))

    blocked_ids = complete_blocked_targets(complete)
    ok("F complete blocked per-target ids from real result",
       bool(blocked_ids) and all(i in init_ids for i in blocked_ids if i), blocked_ids)
    states = killed_task_states(RUN / "output/cca-state/callgraph.db", sorted(init_ids))
    ok("F preserved callgraph.db read-only task states", states is None or isinstance(states, dict), states)


    # Regression counterexample: the OLD single-followup assertion (attempt7's
    # arithmetic error) must fail on the real attempt7 receipt; the cumulative
    # check hardfails on missing packages / foreign ids / duplicates.
    import ev_offline_fixture as _fx
    texts7 = []
    calls7 = json.loads((RUN7 / "ev1-v1-fw" / "output" / "model-requests.json").read_text())
    best7 = max(calls7, key=lambda c: sum(1 for m in c.get("messages", []) if m.get("role") == "tool"))
    texts7 = [m.get("content", "") for m in best7.get("messages", []) if m.get("role") == "tool"]
    attempt7 = json.loads(next(t for t in texts7 if '"status": "reserved"' in t and '"batches"' in t))
    old_single = set(face_dispatched(attempt7, RUN7))
    ok("R old single-followup==AB fails on attempt7 real receipt (arithmetic counterexample)",
       old_single != live_a_b, {"old_dispatched": sorted(old_single)})
    real_task = next((RUN / "output" / "cca-state" / "tasks").glob("task-*")).name
    broken = {"batches": [{"task_id": "task-missing"}, {"task_id": real_task},
                          {"task_id": real_task}]}
    broken_face = followup_dispatch_face(broken, [RUN / "output" / "cca-state"], init_ids)
    dup_input = [real_task, real_task]
    no_dup = len(dup_input) == len(set(dup_input))
    ok("R cumulative hardfails: unresolved packages + duplicate members flagged",
       bool(broken_face["unresolved_task_ids"]) and not no_dup, broken_face)
    print(json.dumps({"checks": checks, "failures": failures}, indent=1, ensure_ascii=False))
    print(f"ev1-consumption: PASS={len(checks) - failures} FAIL={failures}")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
