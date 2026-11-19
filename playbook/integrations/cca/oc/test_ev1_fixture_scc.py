#!/usr/bin/env python3
"""EV1 initial-graph premise test: REAL production CLI + independent SCC oracle.

The old fixture was acyclic by design (its own docstring), so "S3 in-flight as
a real SCC" never existed — a fixture-side premise violation, not product cap
semantics. This test: (1) generates the NEW cycle source; (2) runs the REAL
`cca_state.py init` (CCA_RESIDENT_REQUIRED=0 synthetic host, no OC/FSM) on it;
(3) parses the ACTUAL exported structure (nodes + raw_edges from the real
receipt) and computes SCCs independently — must be exactly {s1,s2,s3}, {a1,a2},
{b1,b2}; (4) writes the merge premise into the authoritative graph via an
EXISTING legal update (a2->s1) and re-reads via the REAL callgraph face to
prove the edge landed. Missing evidence anywhere = hardfail, no inference from
C source alone.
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
    for caller, callee in edges:
        if caller in graph and callee in graph:
            graph[caller].add(callee)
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
        start = next(iter(left))
        comp = (reach(graph, start) & reach(rev, start)) | {start}
        comps.append(sorted(comp))
        left -= comp
    return comps


def main():
    fixture = Fixture(functions=7)
    try:
        fixture.source.joinpath("input.c").write_text(EV1_SOURCE)
        env = {**fixture.env, "CCV_HOME": str(SUT), "PYTHONDONTWRITEBYTECODE": "1"}
        base = ["/opt/homebrew/bin/python3.11", str(SUT / "scripts/cca_state.py")]

        def run(args):
            return subprocess.run(base + args, capture_output=True, text=True, env=env, timeout=120)

        proc = run(["init", "--session", "scc-oracle", "--agent", "main", "--workspace", str(fixture.workspace),
                    "--source-root", str(fixture.source), "--operation", "scc-premise"])
        ok("real init CLI exit 0", proc.returncode == 0, proc.stderr[-200:])
        receipt = json.loads(proc.stdout)
        nodes = [n["id"] for n in receipt.get("nodes", []) if n.get("kind") == "function"]
        edges = [(e["caller"], e["callee"]) for e in receipt.get("raw_edges", [])]
        ok("real receipt carries 7 function nodes + baseline edges",
           len(nodes) == 7 and len(edges) >= 6, {"nodes": len(nodes), "edges": len(edges)})
        comps = sccs(nodes, edges)
        expected = [["input.c:L1::s1", "input.c:L2::s2", "input.c:L3::s3"],
                    ["input.c:L4::a1", "input.c:L5::a2"], ["input.c:L6::b1", "input.c:L7::b2"]]
        ok("independent SCC oracle: exactly S3/A2/B2 real components",
           sorted(comps) == sorted(expected), comps)

        # --- full contract path: real reserve -> real task package (3 targets) ---
        res = run(["reserve", "--session", "scc-oracle", "--agent", "main", "--workspace", str(fixture.workspace),
                   "--phase:analysis", "--operation", "contract-s", "--para", "1", "--max-in-one-batch", "3"])
        receipt = json.loads(res.stdout) if res.returncode == 0 and res.stdout.strip().startswith("{") else {}
        batch = (receipt.get("batches") or [{}])[0]
        task_dir = Path(batch.get("task_dir") or "") if batch.get("task_dir") else \
            fixture.workspace / "_cca_analysis" / "tasks" / str(batch.get("task_id") or "none")
        targets = []
        for path in sorted(task_dir.glob("inputs/target-*.json")):
            targets.append(json.loads(path.read_text())["target"]["id"])
        ok("real reserve slot1/batch3 dispatches ONE task with THREE S targets",
           res.returncode == 0 and receipt.get("para") == 1 and receipt.get("max_in_one_batch") == 3
           and sorted(targets) == sorted(expected[0]), {"targets": targets, "para": receipt.get("para"),
                                                          "b": receipt.get("max_in_one_batch")})
        context = json.loads((task_dir / "inputs" / "context.json").read_text())
        ok("task package phase/kind/revision correspond (real package fields)",
           context.get("phase") == "analysis" and context.get("operation") == "contract-s"
           and context.get("task_id") == batch.get("task_id"), {k: context.get(k) for k in ("phase", "operation", "task_id")})

        merge_input = fixture.workspace / "_cca_analysis" / "incidents" / "merge-a.json"
        merge_input.parent.mkdir(parents=True, exist_ok=True)
        merge_input.write_text(json.dumps({"raw_edges": [
            {"edge_id": "merge-a", "caller": "input.c:L5::a2", "callee": "input.c:L1::s1",
             "reason": "EV1 merge premise via legal update", "evidence": [{"file": "input.c", "line": 1}]}]}))
        proc = run(["update", "--session", "scc-oracle", "--agent", "main", "--workspace", str(fixture.workspace),
                    "--input", str(merge_input), "--operation", "merge-a"])
        ok("legal update exit 0", proc.returncode == 0, proc.stderr[-200:])
        graph = run(["callgraph", "--session", "scc-oracle", "--agent", "main", "--workspace", str(fixture.workspace),
                     "--function", "input.c:L1::s1", "--direction", "callers", "--limit", "16"])
        ok("callgraph exit 0", graph.returncode == 0, graph.stderr[-200:])
        row = json.loads(graph.stdout)
        callers = [e["caller"] for e in (row.get("caller_edges") or [])]
        ok("merge edge landed in authoritative graph (real callgraph face)",
           "input.c:L5::a2" in callers, {"callers": callers, "shape": sorted(row.keys())})
        edges2 = list(edges) + [("input.c:L5::a2", "input.c:L1::s1")]
        merged = sccs(nodes, edges2)
        ok("oracle: after legal update S3+A2 form one 5-SCC, B2 intact (5+2)",
           sorted(len(c) for c in merged) == [2, 5], merged)

        # --- full seven-role caller_edges traversal -> oracle on the REAL query face ---
        def full_edges():
            collected = set()
            for function in nodes:
                row = json.loads(run(["callgraph", "--session", "scc-oracle", "--agent", "main",
                                      "--workspace", str(fixture.workspace), "--function", function,
                                      "--direction", "callers", "--limit", "16"]).stdout)
                for edge in row.get("caller_edges") or []:
                    collected.add((edge["caller"], edge["callee"]))
                row = json.loads(run(["callgraph", "--session", "scc-oracle", "--agent", "main",
                                      "--workspace", str(fixture.workspace), "--function", function,
                                      "--direction", "callees", "--limit", "16"]).stdout)
                for edge in row.get("callee_edges") or []:
                    collected.add((edge["caller"], edge["callee"]))
            return collected

        queried = full_edges()
        ok("seven-role traversal collects complete caller/callee structure (>= baseline+merge)",
           len(queried) >= len(edges2), {"collected": len(queried), "baseline+merge": len(edges2)})
        ok("oracle on REAL query face: 5+2 after first merge",
           sorted(len(c) for c in sccs(nodes, queried)) == [2, 5], sccs(nodes, queried))

        merge_b = fixture.workspace / "_cca_analysis" / "incidents" / "merge-b.json"
        merge_b.write_text(json.dumps({"raw_edges": [
            {"edge_id": "merge-b", "caller": "input.c:L7::b2", "callee": "input.c:L1::s1",
             "reason": "EV1 merge premise via legal update", "evidence": [{"file": "input.c", "line": 1}]}]}))
        proc = run(["update", "--session", "scc-oracle", "--agent", "main", "--workspace", str(fixture.workspace),
                    "--input", str(merge_b), "--operation", "merge-b"])
        ok("second legal update exit 0", proc.returncode == 0, proc.stderr[-150:])
        final_components = sccs(nodes, full_edges() | set(edges))
        ok("contract 3->5->7: ONE seven-member SCC on the real query face",
           sorted(len(c) for c in final_components) == [7], final_components)
    finally:
        fixture.close()
    print(json.dumps({"checks": checks, "failures": failures}, indent=1, ensure_ascii=False))
    print(f"ev1-fixture-scc: PASS={len(checks) - failures} FAIL={failures}")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
