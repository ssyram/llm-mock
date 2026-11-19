#!/usr/bin/env python3
"""EV1 scenario construction test: every label's step list is really built.

Offline, no OC/model. Covers: (1) all Ev1Scenario labels (base + overrides)
constructed and fully materialized against the desensitized real-shape fixture;
(2) the _update_step real code path (update commands with --operation
ev1-add-a/b and --input paths under lane.workspace/_cca_analysis); (3) V3
replay-before-kill adds the same-operation re-send; (4) __call__ integration
drives one label to "phase script complete" and sets its done event; (5) a
NameError canary: a subclass replicating the pre-fix _update_step verbatim
raises NameError through the exact production path (__call__->_steps), while
the fixed class constructs cleanly on the same input.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from ev_offline_fixture import FSM_STATE, INIT_RESPONSE, OfflineLane, assert_step_shape, materialize, request_for  # noqa: E402

SUT = os.environ.get("OC_MOCK_PRODUCT", "/tmp/oc-ev5829-sut/current-sut")
sys.path.insert(0, f"{SUT}/scripts/tests")
sys.path.insert(0, f"{SUT}/scripts")
from cca_v2_oc_scenario import CampaignScenario  # noqa: E402
from ev1_merge_kill_scenario import Ev1Scenario, edge_input  # noqa: E402
from ev_anchor_map import map_roles  # noqa: E402


def main():
    failures, checks = [], []
    root = Path(tempfile.mkdtemp(prefix="ev1-construct-"))
    lane = OfflineLane(root)
    roles = map_roles(INIT_RESPONSE)

    def ok(name):
        checks.append(name)

    for variant, replay in (("V1", False), ("V3", True)):
        scenario = Ev1Scenario()
        scenario.lane = lane
        scenario.roles = roles
        scenario.replay_before_kill = replay
        for label in sorted(scenario.done):
            label_request = request_for(label)
            steps = scenario._steps(label, label_request)
            built = materialize(steps)
            if not built:
                failures.append(f"{variant} {label}: empty step list")
                continue
            if all(assert_step_shape(step, failures, f"{variant} {label}") for step in built):
                ok(f"{variant} {label}: {len(built)} steps built+materialized")
        commands = [step["arguments"]["command"] for label in ("CCA_ANALYSIS_RESERVE", "CCA_EV1_VERIFY")
                    for step in materialize(scenario._steps(label, request_for(label)))
                    if step["tool"] == "bash"]
        joined = "\n".join(commands)
        for needle, name in (
                ("--operation ev1-reserve-s --max-in-one-batch 3", f"{variant} reserve-s whitelist argument order"),
                ("--max-in-one-batch 3", f"{variant} cap3 present"),
                ("--operation ev1-blocked-x", f"{variant} blocked-x present"),
                (f"--input {lane.workspace}/_cca_analysis/incidents/ev1-a.json", f"{variant} _update_step incidents input a"),
                (f"--input {lane.workspace}/_cca_analysis/incidents/ev1-b.json", f"{variant} _update_step incidents input b"),
                ("--operation ev1-add-a", f"{variant} update edge a"),
                ("--operation ev1-add-b", f"{variant} update edge b"),
                ("--operation ev1-followup-1", f"{variant} followup-1 present"),
                
                ("callgraph", f"{variant} callgraph observation present")):
            if needle in joined:
                ok(name)
            else:
                failures.append(f"{variant} missing '{needle}' in RESERVE/EV1_VERIFY commands")
        replay_count = joined.count("--operation ev1-add-a")
        expected = 2 if replay else 1
        if replay_count == expected:
            ok(f"{variant} ev1-add-a count {replay_count}=={expected}")
        else:
            failures.append(f"{variant} ev1-add-a count {replay_count}!={expected} (replay={replay})")

    # _update_step payload fidelity: edge_input JSON equals the fixture edge contract
    scenario = Ev1Scenario()
    scenario.lane = lane
    scenario.roles = roles
    from ev_offline_fixture import BATCH as _BATCH
    one_dispatch = request_for("CCA_EV1_VERIFY", payloads=(FSM_STATE,
                                {"operation": "ev1-followup-1", "status": "reserved",
                                 "batches": [{"task_id": "t-1", "phase": "analysis"}]}, _BATCH))
    verify_stepped = materialize(scenario._steps("CCA_EV1_VERIFY", one_dispatch))
    stepped_cmds = "\n".join(s["arguments"].get("command", "") for s in verify_stepped if s["tool"] == "bash")
    if "--operation ev1-followup-1" not in stepped_cmds or not any(s["tool"] in ("agent", "Agent") for s in verify_stepped):
        failures.append("stepped VERIFY missing the dispatched batch's reserve or its agent spawn")
    scenario.__dict__["spawned_tasks"] = {"t-1"}  # the round advances only after the batch's spawn
    verify_next = materialize(scenario._steps("CCA_EV1_VERIFY", one_dispatch))
    next_cmds = "\n".join(s["arguments"].get("command", "") for s in verify_next if s["tool"] == "bash")
    if "--operation ev1-followup-2" not in next_cmds:
        failures.append("stepped VERIFY missing followup-2 after one spawned dispatch")
    reserve_steps = materialize(scenario._steps("CCA_ANALYSIS_RESERVE", request_for("CCA_ANALYSIS_RESERVE")))
    write_steps = [s for s in reserve_steps if s["tool"] == "write"]
    if write_steps:
        payload = json.loads(write_steps[0]["arguments"]["content"])
        edge = payload["raw_edges"][0]
        if edge["caller"] == roles["A"][1] and edge["callee"] == roles["S"][0] and "evidence" in edge:
            ok("edge_input payload carries A->S edge with evidence")
        else:
            failures.append(f"edge payload mismatch: {edge}")
    else:
        failures.append("no write steps in RESERVE construction")

    # __call__ integration on the fixed class (production decision entry, offline)
    scenario = Ev1Scenario()
    scenario.lane = lane
    scenario.roles = roles
    # NOTE: keep the name `request` UNDEFINED in this function's scope: the
    # canary's pre-fix method body must resolve it to NameError, so no local
    # named `request` may exist here (nested methods close over it otherwise).
    call_request = request_for("CCA_ANALYSIS_RESERVE")
    seen = []
    for _ in range(96):
        value = scenario(call_request)
        if isinstance(value, str):
            break
        assert_step_shape(value, failures, "__call__")
        seen.append(value["tool"])
    if isinstance(value, str) and scenario.done["CCA_ANALYSIS_RESERVE"].is_set():
        ok(f"__call__ exhausted RESERVE in {len(seen)} steps, done event set")
    else:
        failures.append(f"__call__ did not complete: last={str(value)[:80]}")

    # NameError canary: pre-fix code replicated verbatim (attempt2 source) must raise through __call__
    class PreFixEv1(Ev1Scenario):
        def _update_step(self, edge_id, caller, callee, operation):
            payload = json.dumps(edge_input(edge_id, caller, callee))
            path = self.lane.workspace / f"_cca_analysis/{edge_id}.json"
            return [self._write(path, payload),
                    self._state_command(f"update {self._identity(request)} --input {path} --operation {operation}")]

        def _steps(self, label, request):
            if label == "CCA_ANALYSIS_RESERVE" and self.roles:
                updates = (("ev1-a", self.roles["A"][1], "ev1-add-a"), ("ev1-b", self.roles["B"][1], "ev1-add-b"))
                merge = [self._tool("fsm_fsm_get_state", {})]
                for edge_id, member, operation in updates:
                    merge += self._update_step(edge_id, member, self.roles["S"][0], operation)
                return merge
            return super()._steps(label, request)

    buggy = PreFixEv1()
    buggy.lane = lane
    buggy.roles = roles
    try:
        buggy(request_for("CCA_ANALYSIS_RESERVE"))
        failures.append("canary: pre-fix class did NOT raise (regression harness broken)")
    except NameError as exc:
        if "request" in str(exc):
            ok(f"canary: pre-fix NameError reproduced via __call__ ({exc})")
        else:
            failures.append(f"canary: unexpected NameError {exc}")
    fixed_now = Ev1Scenario()
    fixed_now.lane = lane
    fixed_now.roles = roles
    try:
        first = fixed_now(request_for("CCA_ANALYSIS_RESERVE"))
        if isinstance(first, dict):
            ok("fixed class constructs first step cleanly on same input")
        else:
            failures.append(f"fixed class returned {first!r}")
    except NameError as exc:
        failures.append(f"fixed class still raises NameError: {exc}")

    base_labels = sorted(CampaignScenario().done)
    print(json.dumps({"checks_passed": len(checks), "failures": failures,
                      "labels_swept_per_variant": len(checks) and len(Ev1Scenario().done),
                      "base_labels": base_labels}, indent=1))
    print(f"EV1 construction: PASS={len(checks)} FAIL={len(failures)}")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
