#!/usr/bin/env python3
"""EV1 single-case real-OC entry (S3 in-flight -> merge 7 -> kill original S once).

Bounded: label waits only (no wall sleep loops), first failure preserved verbatim,
witness JSON written before exit. Runs ONLY inside a granted resource window --
this file is the window executable, it never self-schedules.
"""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from ev_lane_common import DEFAULT_SUT, Verdict, Refused, verify_sut, add_sys_paths, by_operation, prompt_bounded, child_session  # noqa: E402
from ev_fixture_gen import EV1_SOURCE  # noqa: E402
from ev_anchor_map import map_roles
from ev1_lane_witness import base_verdict, record_merge_witness  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sut", default=DEFAULT_SUT)
    ap.add_argument("--ctrl", required=True, help="fresh control/output directory (must not exist)")
    ap.add_argument("--variant", choices=("V1", "V2", "V3"), default="V1")
    ap.add_argument("--framework", action="store_true",
                    help="route Scenario decisions through the mock-with-pi framework binary (Unified mount) "
                         "instead of RealOcLane's self-built SSE provider")
    ap.add_argument("--wait-s", type=int, default=60)
    a = ap.parse_args()
    ctrl = Path(a.ctrl)
    if ctrl.exists():
        print(f"ev1-lane-run: ctrl exists, refusing to overwrite: {ctrl}", file=sys.stderr)
        return 2
    try:
        sut = verify_sut(a.sut)
    except Refused as exc:
        print(f"ev1-lane-run: {exc}", file=sys.stderr)
        return 2
    add_sys_paths(sut)
    from cca_v2_real_oc import RealOcLane
    from cca_runtime.storage import Authority
    from ev1_merge_kill_scenario import Ev1Scenario

    scenario = Ev1Scenario()
    scenario.order = {"V2": "B-first"}.get(a.variant, "A-first")
    scenario.replay_before_kill = a.variant == "V3"
    verdict = base_verdict(Verdict, a, sut, a.framework)
    ctrl.mkdir(parents=True)
    if a.framework:
        from ev_fw_adapter import framework_lane
        lane_cm = framework_lane(ctrl / "output", scenario, ctrl / "fw")
    else:
        lane_cm = RealOcLane(ctrl / "output", scenario)

    class _GuardStop(Exception):
        """First unexpected rejection recorded; bounded stop for the whole run."""

    from ev1_task_targets import complete_blocked_targets, followup_dispatch_face, killed_task_states
    owner_workspace = None

    try:
        with lane_cm as lane:
            scenario.lane = lane
            owner_workspace = lane.workspace
            (lane.source / "input.c").write_text(EV1_SOURCE, encoding="utf-8")

            def prompt_guarded(session, label, name):
                try:
                    done, err = prompt_bounded(lane, scenario, session, label, a.wait_s)
                except TimeoutError:
                    # RealOcLane's HTTP read has a hard 60s timeout, but the
                    # server-side turn keeps running; a slow turn is not a fault
                    done, err = scenario.done[label].wait(a.wait_s), None
                verdict.check(name, done and not err, err or done)
                rejection = getattr(scenario, "first_rejection", None)
                if rejection:
                    verdict.check("step-guard-first-rejection", False, rejection)
                    raise _GuardStop()

            root = lane.create_session()
            prompt_guarded(root, "CCA_ANALYSIS_START", "start-label-done")
            from ev_lane_common import tool_results
            init = next((row for row in reversed(tool_results(lane)) if row.get("nodes")), None)
            try:
                roles = map_roles(init or {})
                scenario.roles = roles
                verdict.check("roles-dynamic-anchor", len(roles["S"]) == 3 and len(set(roles["S"] + roles["A"] + roles["B"])) == 7,
                              roles.get("anchors"))
            except ValueError as exc:
                verdict.check("roles-dynamic-anchor", False, exc)
                verdict.write(ctrl / "witness.json")
                return verdict.exit_code()
            prompt_guarded(root, "CCA_ANALYSIS_RESERVE", "reserve-label-done")
            ops = by_operation(lane)
            live_a_b = set(roles["A"]) | set(roles["B"])
            init_ids = set(roles["S"]) | live_a_b
            record_merge_witness(verdict, ctrl, lane, init_ids)
            roots = [lane.workspace / "_cca_analysis", ctrl / "output" / "cca-state"]
            reserved = ops.get("ev1-reserve-s")
            reserve_ok, reserve_detail = False, (reserved.get("batches") if reserved else "ev1-reserve-s response missing")
            if reserved and reserved.get("batches"):
                face = followup_dispatch_face(reserved, roots, init_ids)
                reserve_ok = (set(face["dispatched"]) == set(roles["S"])
                              and not face["unresolved_task_ids"] and not face["foreign"])
                reserve_detail = face
            verdict.check("s3-inflight-batch", reserve_ok, reserve_detail)
            blocked = ops.get("ev1-blocked-x")
            declared = getattr(scenario, "refusals_observed", [])
            verdict.check("wrong-phase-reserve-refused:host-gate-denial",
                          bool(blocked and blocked.get("status") in ("refused", "rejected", "partial"))
                          or any("ev1-blocked-x" in row.get("command", "") for row in declared),
                          {"json_receipt": blocked,
                           "host_gate_denials": [row["verbatim"][:200] for row in declared
                                                 if "ev1-blocked-x" in row.get("command", "")]})
            if a.variant == "V3":
                replays = [row for row in tool_results(lane) if row.get("replayed")]
                verdict.check("replay-before-kill-zero-effect", bool(replays), [r.get("operation") for r in replays])
            driven_children = set()
            child = child_session(lane, root, driven_children, wait_s=6)
            verdict.check("worker-child-exists", child is not None, child)
            for label in ("CCA_ANALYSIS_CHILD_WRITE", "CCA_ANALYSIS_CHILD_TRANSITION"):
                if child:
                    prompt_guarded(child, label, f"{label.lower()}-done")
            prompt_guarded(root, "CCA_EV1_VERIFY", "verify-label-done")
            # dynamic task loop: each followup dispatch gets a real child cycle
            # (claim/write incl. scc-invariant/gate finish) before the next
            # reserve, reusing the same generated Main/Worker steps
            from ev1_task_targets import receipt_sequence
            for followup_label, next_reserve in (("CCA_EV1_FOLLOWUP_1", "ev1-followup-1"),
                                                 ("CCA_EV1_FOLLOWUP_2", "ev1-followup-2")):
                sequence_now = receipt_sequence(lane)
                dispatched_now = [b for r in sequence_now if r["operation"] == next_reserve
                                  for b in (r["receipt"].get("batches") or [])]
                if not dispatched_now:
                    break
                scenario.begin_task_cycle()
                child2 = child_session(lane, root, driven_children, wait_s=6)
                verdict.check(f"{followup_label.lower()}-child-exists", child2 is not None,
                              child2 or f"{next_reserve} dispatched a real batch but no spawned child; agent call missing or refused")
                if child2 is None:
                    raise _GuardStop()  # never skip a dispatched batch's cycle: that falsifies the loop
                prompt_guarded(child2, "CCA_ANALYSIS_CHILD_WRITE", f"{followup_label.lower()}-write")
                prompt_guarded(child2, "CCA_ANALYSIS_CHILD_TRANSITION", f"{followup_label.lower()}-transition")
                prompt_guarded(root, "CCA_EV1_VERIFY", f"{followup_label.lower()}-reverify")
            sequence = receipt_sequence(lane)
            followups = {r["operation"] for r in sequence if r["operation"].startswith("ev1-followup")}
            from ev1_task_targets import dispatched_targets
            cumulative = dispatched_targets(sequence, roots, init_ids, prefix="ev1-followup")
            s_ids = set(roles["S"])
            no_dup = len(cumulative["dispatched"]) == len(set(cumulative["dispatched"]))
            excludes_s = not (set(cumulative["dispatched"]) & s_ids)
            verdict.check("followup-accumulated-excludes-s-covers-ab-exactly-once",
                          bool(followups) and not cumulative["unresolved_task_ids"] and not cumulative["foreign"]
                          and no_dup and excludes_s and set(cumulative["dispatched"]) == live_a_b,
                          {"followup_ops": sorted(followups), "face": cumulative})
            results = tool_results(lane)
            # EqClass in this task is refusal-face recording ONLY: the declared
            # wrong-phase probe's refusal is kept verbatim; CLI-level phase-local
            # dependency is proven separately by direct real-CLI tests (never via
            # this OC call path, and never from a host tool-whitelist denial)
            refusals = getattr(scenario, "refusals_observed", [])
            blocked_view = next((row for row in refusals if "ev1-blocked-x" in row.get("command", "")), None)
            verdict.check("eqclass-wrong-phase-refusal-recorded", blocked_view is not None,
                          (blocked_view or {}).get("verbatim", "ev1-blocked-x refusal missing")[:200])
            complete = next((row for row in reversed(results) if row.get("complete") is False), None)
            verdict.check("analysis-incomplete-ab-pending", complete is not None, "complete=false response found" if complete else "missing")
            verdict.meta["complete_blocked_targets"] = complete_blocked_targets(complete)
            verdict.meta["killed_task_states_preserved_db"] = killed_task_states(
                lane.workspace / "_cca_analysis" / "callgraph.db", sorted(init_ids))
            s_set = set(roles["S"])
            with Authority(lane.workspace).reading() as tx:
                state = tx.state
                accepted = set(state["accepted"]["analysis"])
                s_tasks = [t for t in state["tasks"].values() if s_set & set(t.get("targets") or [])]
                verdict.check("s-accepted-3", s_set <= accepted, sorted(s_set & accepted))
                verdict.check("s-killed-exactly-one-task", len(s_tasks) == 1 and s_tasks[0]["state"] == "finished",
                              [(t["id"], t["state"]) for t in s_tasks])
                verdict.check("no-active-task-touches-s", not any(t["state"] == "active" and s_set & set(t.get("targets") or [])
                                                                 for t in state["tasks"].values()), "live view excludes S")
                # every dispatched batch (S + both followups) is finished and no
                # slot stays occupied: a missing child gate leaves a live task red
                dispatched_all = [b["task_id"] for r in sequence for b in (r["receipt"].get("batches") or [])]
                verdict.check("all-dispatched-batches-finished",
                              bool(dispatched_all) and all(state["tasks"].get(i, {}).get("state") == "finished"
                                                           for i in dispatched_all),
                              {i: state["tasks"].get(i, {}).get("state") for i in dispatched_all})
            final_probe = next((row for row in reversed(results) if row.get("operation") == "ev1-final-probe"), None)
            verdict.check("final-reserve-empty-slot-rests",
                          final_probe is not None and not (final_probe.get("batches") or [])
                          and final_probe.get("status") == "complete" and final_probe.get("free_slots") == 1,
                          {k: final_probe.get(k) for k in ("status", "batches", "free_slots", "active")} if final_probe else "final probe receipt missing")
            verdict.meta["root_session"], verdict.meta["roles"] = root, roles["anchors"]
            verdict.meta["ops"] = sorted(k for k in ops if k)
            verdict.meta["scc_members_observation"] = next((row for row in reversed(results) if isinstance(row.get("members"), list) or "no on-going big cycle" in str(row.get("error", ""))), None)
    except _GuardStop:
        pass
    if verdict.problems:
        # business failure is a failure too: consistent pre-exit snapshot on the
        # product's supported read surface (WAL-visible; unobserved stays
        # unobserved); the merge witness is saved verbatim even when false
        from ev1_state_snapshot import save_failure_snapshot
        verdict.meta["business_snapshot"] = save_failure_snapshot(
            ctrl, [owner_workspace, ctrl / "output" / "cca-state"], witness=verdict.meta.get("merge_witness"))
    verdict.write(ctrl / "witness.json")
    print(f"[ev1-lane-run] green={not verdict.problems} witness={ctrl / 'witness.json'}")
    return verdict.exit_code()


if __name__ == "__main__":
    sys.exit(main())
