#!/usr/bin/env python3
"""Fixture test for ev1_merge_witness: real pagination, result_ref, coverage.

REAL product callgraph CLI pages (limit 1, --after continuation) drive the
witness consumption; a REAL oversized init response provides a genuine
result_ref envelope to follow; incomplete coverage (a dropped continuation)
and a tampered result_ref must both stay red. SCC partitions are checked
against the known EV1 topology without importing the runner.
"""
import hashlib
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
from ev_fixture_gen import EV1_SOURCE, chain_source  # noqa: E402
from ev1_merge_witness import collect_edges, progression, resolve_documents, scc_sizes  # noqa: E402

checks, failures = [], 0


def ok(name, condition, detail=""):
    global failures
    checks.append({"name": name, "ok": bool(condition), "detail": str(detail)[:200]})
    if not condition:
        failures += 1


def main():
    fixture = Fixture(functions=7, capacity=1, cap=3)
    try:
        fixture.source.joinpath("input.c").write_text(EV1_SOURCE)
        env = {**fixture.env, "CCV_HOME": str(SUT)}
        state_cli = ["/opt/homebrew/bin/python3.11", str(SUT / "scripts/cca_state.py")]

        def cli(args):
            proc = subprocess.run(state_cli + args, capture_output=True, text=True, env=env, timeout=60)
            return json.loads(proc.stdout)

        init = cli(["init", "--session", "test-root", "--agent", "main", "--workspace", str(fixture.workspace),
                    "--source-root", str(fixture.source), "--operation", "w-init"])
        seven = [n["id"] for n in init["nodes"] if n.get("kind") == "function"]
        base_edges = {(e["caller"], e["callee"]) for e in init["raw_edges"]}
        ok("t0 partition from init raw edges is 3/2/2", scc_sizes(base_edges, seven) == [2, 2, 3],
           scc_sizes(base_edges, seven))

        payload = fixture.workspace / "_cca_analysis" / "incidents" / "w-a.json"
        payload.parent.mkdir(parents=True, exist_ok=True)
        payload.write_text(json.dumps({"raw_edges": [{"edge_id": "w-a", "caller": "input.c:L5::a2",
                                                       "callee": "input.c:L1::s1", "reason": "witness probe",
                                                       "evidence": [{"file": "input.c", "line": 1}]}]}))
        cli(["update", "--session", "test-root", "--agent", "main", "--workspace", str(fixture.workspace),
             "--input", str(payload), "--operation", "w-a"])

        rows = []
        for function in seven:
            for direction in ("callers", "callees"):
                after = None
                for _ in range(8):
                    args = ["callgraph", "--session", "test-root", "--agent", "main", "--workspace", str(fixture.workspace),
                            "--function", function, "--direction", direction, "--limit", "1"]
                    if after:
                        args += ["--after", after]
                    row = cli(args)
                    rows.append(row)
                    after = row.get(direction[:-1] + "_next_after")
                    if not after:
                        break
        edges, subjects, incomplete = collect_edges(rows)
        ok("paginated collection covers every subject after the update (2/5, real CLI)",
           not incomplete and len(subjects) == 14 and scc_sizes(edges, seven) == [2, 5],
           {"subjects": len(subjects), "incomplete": incomplete[:2]})

        s1 = next(n for n in seven if n.endswith("::s1"))
        s1_caller_rows = [row for row in rows if row.get("function", {}).get("id") == s1
                          and row.get("direction") == "callers"]
        ok("the probe subject really paginated (s1 callers >= 2 pages)", len(s1_caller_rows) >= 2,
           len(s1_caller_rows))
        partial_rows = [row for row in rows if row not in s1_caller_rows] + s1_caller_rows[:1]
        _, _, partial_incomplete = collect_edges(partial_rows)
        ok("dropping s1's continuation page leaves coverage red (never a pass)",
           bool(partial_incomplete) and all(row["function"] == s1 for row in partial_incomplete),
           partial_incomplete[:1])
    finally:
        fixture.close()

    big = Fixture(functions=56, capacity=1, cap=3)
    try:
        big.source.joinpath("input.c").write_text(chain_source(56))
        env = {**big.env, "CCV_HOME": str(SUT)}
        proc = subprocess.run(["/opt/homebrew/bin/python3.11", str(SUT / "scripts/cca_state.py"),
                               "init", "--session", "test-root", "--agent", "main", "--workspace", str(big.workspace),
                               "--source-root", str(big.source), "--operation", "w-init-56"],
                              capture_output=True, text=True, env=env, timeout=60)
        envelope = json.loads(proc.stdout)
        ref = envelope.get("result_ref")
        ok("oversized init really returns a result_ref envelope (>24576B)", bool(ref) and ref.get("sha256"),
           sorted(envelope.keys()))
        if ref:
            document = resolve_documents([envelope])
            ok("result_ref followed with sha256 verified to the full document",
               document and len(document[0].get("nodes") or []) == 56,
               len(document[0].get("nodes") or []) if document else 0)
            tampered = {"result_ref": {**ref, "sha256": "0" * 64}}
            try:
                resolve_documents([tampered])
                ok("tampered result_ref sha256 hardfails", False, "no raise")
            except ValueError:
                ok("tampered result_ref sha256 hardfails", True)
    finally:
        big.close()

    boundary = [
        {"nodes": [], "raw_edges": [{"caller": "a", "callee": "b"}]},
        {"operation": "ev1-add-a"},
        {"direction": "callers", "function": {"id": "a"}, "callers_total": 1,
         "caller_edges": [{"caller": "b", "callee": "a"}]},
        {"direction": "callees", "function": {"id": "a"}, "callees_total": 1,
         "callee_edges": [{"caller": "a", "callee": "b"}]},
        {"operation": "ev1-add-b"},
        {"direction": "callers", "function": {"id": "a"}, "callers_total": 1,
         "caller_edges": [{"caller": "b", "callee": "a"}]},
    ]
    report = progression(boundary, ["a", "b"])
    ok("progression segments stick after each update boundary",
       [s["scc_sizes"] for s in report["segments"]] == [[1, 1], [2], [1, 1]]
       and report["segments"][1]["coverage_complete"] and report["segments"][2]["coverage_complete"],
       [s["scc_sizes"] for s in report["segments"]])

    print(json.dumps({"checks": checks, "failures": failures}, indent=1, ensure_ascii=False))
    print(f"ev1-merge-witness: PASS={len(checks) - failures} FAIL={failures}")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
