#!/usr/bin/env python3
"""Resume the fixed SHA256 scenario through current, unmodified FSM hard gates."""
import json
import shutil
import sys
import traceback

from rc_content import fill_input
from rc_lane import ARCHIVE
from rc_worker import LoopDriver
from sha_analysis import goal, lifecycle
from sha_intent import intent
from sha_reviews import analysis_review
from sha_session import Session


def walk(run_id, until="V_CONTRACT"):
    session = Session(run_id)
    lane, ws = session.lane, session.ws
    state = session.state()[1]
    try:
        if not (lane.out / "provenance.json").is_file():
            lane.provenance()
            fill_input(ws)
        if session.state()[0] != "CCodeVerify":
            session.fsm.enter(run_id, ws, {"toolchain_switch": "fcil", "parallel_worker_capacity": "2"})
            state = "V_INTAKE"
        if state == "V_INTAKE":
            session.commit("V_INTAKE: original byte-identical SHA256 inputs/targets")
            state = session.step("V_A_INTENT")
        if state == "V_A_INTENT":
            session.write("proof/nl-analysis/intent.md", intent())
            session.commit("V_A_INTENT: reconstructed intent, not original transcript")
            state = session.step("V_A_LOOP")
        if state == "V_A_LOOP":
            LoopDriver(lane, session.fsm, run_id, session).run_loop()
            session.commit("V_A_LOOP: real production workers/receipts complete")
            state = session.step("V_A_LIFECYCLE")
        if state == "V_A_LIFECYCLE":
            session.write("proof/nl-analysis/lifecycle.md", lifecycle())
            session.commit("V_A_LIFECYCLE: reconstruct original action/state/ownership scope")
            state = session.step("V_A_SYNTH")
        if state == "V_A_SYNTH":
            session.write("proof/nl-analysis/goal.md", goal())
            session.commit("V_A_SYNTH: reconstruct original three targets and limitations")
            state = session.step("V_TRANSFORM")
        if state == "V_ANALYSIS_REVIEW":
            session.write("proof/user-feedback-analysis.md", analysis_review(ws))
            session.commit("V_ANALYSIS_REVIEW: explicit simulated decision, not human approval")
            state = session.step("V_TRANSFORM")
        if state == "V_TRANSFORM":
            inventory = json.loads((ws / "proof/nl-analysis/functions.json").read_text())["functions"]
            session.write("proof/function-map.json", json.dumps({"schema_version": 1, "mappings": [
                {"id": row["id"], "final_ident": row["baseline_ident"]} for row in inventory]}, indent=2) + "\n")
            for name in ("source_transforms.json", "transform.diff", "transform-diff.md"):
                source = ARCHIVE / "source-chain/run/proof" / name
                if source.is_file() and not (ws / "proof" / name).is_file():
                    shutil.copyfile(source, ws / "proof" / name)
            session.commit("V_TRANSFORM: original zero source transforms")
            result = session.fsm.transition(run_id, "main", "V_ANALYSIS_REVIEW", "Mock review route", cwd=ws)
            session.note(op="review-route", result=result)
            if result["status"] == 200:
                session.write("proof/user-feedback-analysis.md", analysis_review(ws))
                session.commit("V_ANALYSIS_REVIEW: explicit simulated original-scope decision")
                session.step("V_TRANSFORM")
            state = session.step("V_CONTRACT")
        if state == until:
            print(json.dumps({"checkpoint": state, "workspace": str(ws)}, ensure_ascii=False), flush=True)
            return 0
        if state in {"V_CONTRACT", "V_PROVE", "V_CONFIRM", "V_VERIFIED"}:
            raise RuntimeError("SHA256 faithful borrow embedding is kernel-refuted; see compat/COUNTEREXAMPLE.md. "
                               "Do not strengthen PRE; the autonomous alternate is union_walk.py.")
        return 0 if state == "V_DELIVER" else 1
    except BaseException as error:
        session.note(op="failure", state=state, error=str(error), traceback=traceback.format_exc())
        raise
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(walk(sys.argv[1] if len(sys.argv) > 1 else "s2-sha2",
                          sys.argv[2] if len(sys.argv) > 2 else "V_CONTRACT"))
