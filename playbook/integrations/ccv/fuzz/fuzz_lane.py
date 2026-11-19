#!/usr/bin/env python3
"""Execute every planned event against private FSM and current production CLI."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
import traceback

from lane_runtime import LaneRuntime
from protocol_host import ProtocolHost
import revision_scenarios
import submission_scenarios


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--fsm-bin", type=Path, required=True)
    parser.add_argument("--snapshot", type=Path, required=True)
    args = parser.parse_args()
    snapshot = args.snapshot.resolve(strict=True)
    sys.path[:0] = [str(snapshot / "tests/mocker"), str(snapshot / "scripts/checks/tests")]
    from integration_native_fsm import NativeFSM
    import integration_commands
    import _analysis_test_workspace as fixture
    plan = json.loads(args.plan.read_text())
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    source = {str(p): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in Path(__file__).parent.iterdir() if p.suffix in (".py", ".md", ".sh")}
    provenance = {"snapshot": str(snapshot), "commit": subprocess.check_output(
        ["git", "-C", str(snapshot), "rev-parse", "HEAD"], text=True).strip(),
        "generator": plan["generator"], "plan_sha256": hashlib.sha256(args.plan.read_bytes()).hexdigest(),
        "source_sha256": source, "fsm_sha256": hashlib.sha256(args.fsm_bin.read_bytes()).hexdigest(),
        "level": "native-fsm-cli", "recovery_host": "private HTTP fixture, not OpenCode"}
    (out / "provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")
    native = host = lane = None
    executed, failure, budget = [], None, False
    started = time.monotonic()
    try:
        native = NativeFSM(args.fsm_bin, out / "native-fsm")
        host = ProtocolHost(out)
        native.env["OPENCODE_SERVER_URL"] = host.url
        lane = LaneRuntime(native, plan, out, fixture, integration_commands)
        for event in plan["events"]:
            lane.event = event["id"]
            if time.monotonic() - started >= plan["budgets"]["wall_s"]:
                raise TimeoutError("wall budget exhausted")
            op = event["op"]
            if op == "build":
                graph = plan["graph"]
                fixture.build_workspace(lane.ws, graph["targets"], graph["edges"], graph["externals"])
                lane.check("graph:actual-size", len(lane.nodes()) == graph["node_count"],
                           nodes=len(lane.nodes()), edges=sum(len(n["callees"]) for n in lane.nodes().values()))
            elif op == "premature":
                lane.state("complete", expect=1, unchanged=True, name="premature")
            elif op == "drain":
                lane.drain()
            elif op == "final":
                lane.final()
                if plan["axis"] == "callkind":
                    receipts = lane.graph()["metadata"]["runtime"]["receipts"]
                    lane.check("callkind:external", any(r["kind"] == "external" for r in receipts))
            elif op in ("graph", "requests"):
                getattr(revision_scenarios, op)(lane)
            elif op == "versions":
                revision_scenarios.versions(lane, host)
            elif op == "worker":
                submission_scenarios.worker(lane, host)
            else:
                getattr(submission_scenarios, op)(lane)
            executed.append(event["id"])
    except Exception as exc:
        budget = isinstance(exc, TimeoutError)
        failure = {"event": lane.event if lane else None, "type": type(exc).__name__, "reason": str(exc)}
        (out / "first_failure.txt").write_text(traceback.format_exc())
    finally:
        if lane:
            from _analysis_rpc import control, read_record, registry
            if read_record(registry(lane.ws)) is not None:
                (out / "owned-resident.json").write_text(json.dumps(control(lane.ws, "metrics"), indent=2) + "\n")
                control(lane.ws, "stop")
            lane.log.close()
        if host:
            host.stop()
        if native:
            native.stop()
    assertions = lane.assertions if lane else []
    hit = {r["id"] for r in assertions if r["passed"]}
    missing = sorted(set(plan["required_assertions"]) - hit)
    skipped = [e["id"] for e in plan["events"] if e["id"] not in executed and
               e["id"] != (failure or {}).get("event")]
    attempted = len(executed) + (1 if failure and failure["event"] not in executed else 0)
    passed = not failure and not missing and not skipped and len(executed) == len(plan["events"])
    verdict = {"passed": passed, "completed": passed, "source": provenance,
               "axis": plan["axis"], "seed": plan["seed"], "graph": plan["graph"],
               "events": {"planned": len(plan["events"]), "executed": attempted,
                          "succeeded": len(executed), "skipped": len(skipped), "skipped_ids": skipped},
               "calls": {"executed": len(lane.calls) if lane else 0,
                         "asserted": sum(r["expect"] is not None for r in lane.calls) if lane else 0},
               "assertions": assertions, "required_hit": sorted(set(plan["required_assertions"]) & hit),
               "required_missing": missing, "observations": [], "observation_assertion_coverage": 0,
               "first_failure": failure, "budget_exhausted": budget, "batches": lane.batches if lane else 0,
               "duration_s": round(time.monotonic() - started, 3)}
    (out / "verdict.json").write_text(json.dumps(verdict, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({k: verdict[k] for k in ("passed", "axis", "seed", "events", "required_missing", "first_failure")}))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
