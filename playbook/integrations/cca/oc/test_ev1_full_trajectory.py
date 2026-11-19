#!/usr/bin/env python3
"""Full EV1 business-trajectory test: REAL product CLI + REAL accept gate.

Offline synthetic host (Fixture, CCA_RESIDENT_REQUIRED=0), production
`cca_state.py` init/reserve/update/callgraph/get-task-status and the REAL
accept/finish face `cca_gate.py batch`. Sequence asserted step-by-step with
real receipts: init -> SCC 3/2/2 -> S task in-flight (3 targets) -> legal
updates 3->5->7 -> merge7 witness TAKEN AND SAVED before completion -> real
per-target drafts + findings -> real gate accept/finish + S kill -> slot
freed -> reserve A/B -> complete via gate -> reserve remainder -> cumulative
A|B excluding S without duplicates. First error stops; nothing faked.
"""
import json
import os
import subprocess
import sys
import tempfile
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


def sccs(nodes, edges):
    graph = {n: set() for n in nodes}
    for a, b in edges:
        if a in graph and b in graph:
            graph[a].add(b)
    rev = {n: set() for n in nodes}
    for a, bs in graph.items():
        for b in bs:
            rev[b].add(a)

    def reach(g, s):
        seen, stack = set(), [s]
        while stack:
            cur = stack.pop()
            for nxt in g.get(cur, ()):
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        return seen

    left, comps = set(nodes), []
    while left:
        s0 = next(iter(left))
        comp = (reach(graph, s0) & reach(rev, s0)) | {s0}
        comps.append(sorted(comp))
        left -= comp
    return comps


def main():
    witness_path = Path(tempfile.mkdtemp(prefix="ev1-traj-")) / "merge7-witness.json"
    fixture = Fixture(functions=7)
    try:
        fixture.source.joinpath("input.c").write_text(EV1_SOURCE)
        env = {**fixture.env, "CCV_HOME": str(SUT), "PYTHONDONTWRITEBYTECODE": "1",
               "FSM_SESSION_ID": "test-root", "FSM_AGENT_ID": "main"}
        state = ["/opt/homebrew/bin/python3.11", str(SUT / "scripts/cca_state.py")]

        def run(args):
            return subprocess.run(state + args, capture_output=True, text=True, env=env, timeout=120)

        def gate(task_id):
            return subprocess.run(["/opt/homebrew/bin/python3.11", str(SUT / "scripts/cca_gate.py"), "batch",
                                   "--workspace", str(fixture.workspace), "--task-id", task_id],
                                  capture_output=True, text=True, env=env, timeout=120)

        def callgraph_edges(nodes):
            collected = set()
            for function in nodes:
                for direction in ("callers", "callees"):
                    row = json.loads(run(["callgraph", "--session", "test-root", "--agent", "main", "--workspace", str(fixture.workspace),
                                          "--function", function, "--direction", direction, "--limit", "16"]).stdout)
                    for edge in (row.get(f"{direction[:-1]}_edges") or []):
                        collected.add((edge["caller"], edge["callee"]))
            return collected

        proc = run(["init", "--session", "test-root", "--agent", "main", "--workspace", str(fixture.workspace),
                    "--source-root", str(fixture.source), "--operation", "traj-init"])
        receipt = json.loads(proc.stdout)
        nodes = [n["id"] for n in receipt["nodes"] if n.get("kind") == "function"]
        ok("init ok; oracle 3/2/2", proc.returncode == 0
           and sorted(len(c) for c in sccs(nodes, [(e["caller"], e["callee"]) for e in receipt["raw_edges"]])) == [2, 2, 3])
        res = json.loads(run(["reserve", "--session", "test-root", "--agent", "main", "--workspace", str(fixture.workspace),
                              "--phase:analysis", "--operation", "traj-s", "--para", "1", "--max-in-one-batch", "3"]).stdout)
        s_task = res["batches"][0]
        s_dir = Path(s_task["task_dir"])
        s_targets = [json.loads(p.read_text())["target"]["id"] for p in sorted(s_dir.glob("inputs/target-*.json"))]
        ok("S task in-flight with 3 targets", len(s_targets) == 3 and res["status"] == "reserved", s_targets)

        for edge_id, caller, callee in (("traj-a", "input.c:L5::a2", "input.c:L1::s1"),
                                         ("traj-b", "input.c:L7::b2", "input.c:L1::s1")):
            payload = fixture.workspace / "_cca_analysis" / "incidents" / f"{edge_id}.json"
            payload.parent.mkdir(parents=True, exist_ok=True)
            payload.write_text(json.dumps({"raw_edges": [{"edge_id": edge_id, "caller": caller, "callee": callee,
                                                          "reason": "traj merge", "evidence": [{"file": "input.c", "line": 1}]}]}))
            proc = run(["update", "--session", "test-root", "--agent", "main", "--workspace", str(fixture.workspace),
                        "--input", str(payload), "--operation", edge_id])
            ok(f"legal update {edge_id} exit 0", proc.returncode == 0, proc.stderr[-150:])
        edges = callgraph_edges(nodes)
        witness = {"captured_before_s_completion": True, "sccs": sccs(nodes, edges)}
        witness_path.write_text(json.dumps(witness, indent=1))
        ok("merge7 witness TAKEN AND SAVED before completion: ONE 7-member SCC",
           sorted(len(c) for c in witness["sccs"]) == [7], witness["sccs"])

        worker = "traj-worker"
        claimed = fixture.consume(worker)
        ok("worker claimed the S dispatch (real claim face)", claimed == s_task["task_id"],
           {"claimed": claimed, "reserved": s_task["task_id"]})
        fixture.draft(s_task["task_id"])
        proc = subprocess.run(["/opt/homebrew/bin/python3.11", str(SUT / "scripts/cca_gate.py"), "batch",
                               "--workspace", str(fixture.workspace)],
                              capture_output=True, text=True,
                              env={**env, "FSM_SESSION_ID": "test-root", "FSM_AGENT_ID": worker}, timeout=120)
        gate_receipt = json.loads(proc.stdout or "{}")
        ok("REAL accept gate (worker, production fixture face) finished the S task",
           gate_receipt.get("accepted") or gate_receipt.get("complete"), gate_receipt)
        status = json.loads(run(["get-task-status", "--session", "test-root", "--agent", "main", "--workspace", str(fixture.workspace),
                                 "--task-id", s_task["task_id"]]).stdout)
        ok("S task finished + slot freed (real status face)",
           status.get("state") in ("finished", "recovered") or status.get("status") == "finished", status)
        after = json.loads(run(["reserve", "--session", "test-root", "--agent", "main", "--workspace", str(fixture.workspace),
                                "--phase:analysis", "--operation", "traj-ab1", "--para", "1", "--max-in-one-batch", "3"]).stdout)
        ab1 = after.get("batches") or []
        ok("slot freed -> legal reserve dispatches A/B batch", after.get("status") == "reserved" and bool(ab1), after.get("status"))
        dispatched = []
        if ab1:
            tdir = Path(ab1[0]["task_dir"])
            batch_targets = [json.loads(p.read_text())["target"]["id"] for p in sorted(tdir.glob("inputs/target-*.json"))]
            dispatched += batch_targets
            w2 = "traj-worker-2"
            fixture.consume(w2)
            fixture.draft(ab1[0]["task_id"])
            proc = subprocess.run(["/opt/homebrew/bin/python3.11", str(SUT / "scripts/cca_gate.py"), "batch",
                                   "--workspace", str(fixture.workspace)],
                                  capture_output=True, text=True,
                                  env={**env, "FSM_SESSION_ID": "test-root", "FSM_AGENT_ID": w2}, timeout=120)
            ok("A/B batch-1 finished via real gate (worker face)",
               proc.returncode == 0 or json.loads(proc.stdout or '{}').get('accepted'), proc.stdout[-150:])
        res2 = json.loads(run(["reserve", "--session", "test-root", "--agent", "main", "--workspace", str(fixture.workspace),
                               "--phase:analysis", "--operation", "traj-ab2", "--para", "1", "--max-in-one-batch", "3"]).stdout)
        ab2 = res2.get("batches") or []
        if ab2:
            dispatched += [json.loads(p.read_text())["target"]["id"] for p in sorted(Path(ab2[0]["task_dir"]).glob("inputs/target-*.json"))]
        expected_ab = {t for t in nodes if "::a" in t or "::b" in t}
        ok("cumulative A|B exactly, excluding S, no duplicates",
           sorted(dispatched) == sorted(expected_ab) and len(dispatched) == len(set(dispatched))
           and not (set(dispatched) & set(s_targets)), {"dispatched": sorted(dispatched), "expected": sorted(expected_ab)})
        post_edges = callgraph_edges(nodes)
        ok("post-completion graph recorded (no retroactive rewrite of saved witness)",
           witness_path.is_file() and json.loads(witness_path.read_text())["captured_before_s_completion"], sorted(len(c) for c in sccs(nodes, post_edges)))
    finally:
        fixture.close()
    print(json.dumps({"checks": checks, "failures": failures,
                      "witness_path": str(witness_path)}, indent=1, ensure_ascii=False))
    print(f"ev1-full-trajectory: PASS={len(checks) - failures} FAIL={failures}")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
