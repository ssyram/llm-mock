#!/usr/bin/env python3
"""EV3 scenario construction test: label sweep + closure execution (no OC/model).

Covers: (1) every Ev3Scenario label (base + CCA_EV3_START override) built and
materialized against the desensitized real-shape fixture; (2) init_step closure
with identity available renders the production init command bound to
lane.source; (3) consumer_read closure with an envelope in the request renders
the real shasum+wc read of result_ref.path; (4) without an envelope it renders
the explicit EV3-NO-ENVELOPE marker (no fabricated read); (5) init_step without
any FSM state renders EV3-WAITING-FOR-IDENTITY (no fabricated identity).
"""
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from ev_offline_fixture import ENVELOPE, OfflineLane, assert_step_shape, materialize, request_for  # noqa: E402

SUT = os.environ.get("OC_MOCK_PRODUCT", "/tmp/oc-ev5829-sut/current-sut")
sys.path.insert(0, f"{SUT}/scripts/tests")
sys.path.insert(0, f"{SUT}/scripts")
from ev3_pageref_scenario import Ev3Scenario  # noqa: E402


def main():
    failures, checks = [], []
    lane = OfflineLane(Path(tempfile.mkdtemp(prefix="ev3-construct-")))
    scenario = Ev3Scenario()
    scenario.lane = lane
    for label in sorted(scenario.done):
        steps = scenario._steps(label, request_for(label))
        built = materialize(steps)
        if not built:
            failures.append(f"{label}: empty step list")
            continue
        if all(assert_step_shape(step, failures, label) for step in built):
            checks.append(f"{label}: {len(built)} steps built+materialized")

    steps = materialize(scenario._steps("CCA_EV3_START", request_for("CCA_EV3_START", envelope=True)))
    commands = [s["arguments"]["command"] for s in steps if s["tool"] == "bash"]
    joined = "\n".join(commands)
    for needle, name in (
            (f"init --session ses-OFFLINE-0001 --agent main --workspace {lane.workspace} --source-root {lane.source} --operation ev3-init",
             "init_step renders production init bound to lane.source"),
            (f"shasum -a 256 {ENVELOPE['result_ref']['path']} && wc -c {ENVELOPE['result_ref']['path']}",
             "consumer_read renders real shasum+wc of result_ref.path")):
        if needle in joined:
            checks.append(name)
        else:
            failures.append(f"EV3_START missing: {needle}")

    no_envelope = Ev3Scenario()
    no_envelope.lane = lane
    steps = materialize(no_envelope._steps("CCA_EV3_START", request_for("CCA_EV3_START", envelope=False)))
    joined = "\n".join(s["arguments"]["command"] for s in steps if s["tool"] == "bash")
    if "EV3-NO-ENVELOPE" in joined and "shasum" not in joined:
        checks.append("no-envelope path renders explicit marker, no fabricated read")
    else:
        failures.append(f"no-envelope path wrong: {joined[:160]}")

    no_state = Ev3Scenario()
    no_state.lane = lane
    bare = request_for("CCA_EV3_START", payloads=())
    steps = materialize(no_state._steps("CCA_EV3_START", bare))
    joined = "\n".join(s["arguments"]["command"] for s in steps if s["tool"] == "bash")
    if "EV3-WAITING-FOR-IDENTITY" in joined and "--session" not in joined:
        checks.append("no-state path renders waiting marker, no fabricated identity")
    else:
        failures.append(f"no-state path wrong: {joined[:160]}")

    print(json.dumps({"checks": checks, "failures": failures,
                      "labels_swept": sorted(Ev3Scenario().done)}, indent=1))
    print(f"EV3 construction: PASS={len(checks)} FAIL={len(failures)}")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
