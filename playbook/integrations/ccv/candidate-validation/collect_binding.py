#!/usr/bin/env python3
"""Aggregate one candidate run's source bindings; stale-source contamination fails."""
import argparse
import hashlib
import json
from pathlib import Path

N1_EXPECT = {"fn_count": 16, "node_count": 19, "edge_count": 28, "scc_count": 1}


def load(path):
    return json.loads(path.read_text()) if path.is_file() else None


def wave_commits(results):
    wave = load(results / "wave/wave.json") or {}
    commits = []
    for row in wave.get("runs", []):
        if row.get("state") in ("passed", "failed"):
            verdict = load(Path(row["verdict"]))
            commits.append({"run": row["run"], "state": row["state"],
                            "commit": (verdict or {}).get("source", {}).get("commit"),
                            "snapshot": (verdict or {}).get("source", {}).get("snapshot")})
    return wave, commits


def n1_facts(results):
    rows = []
    for path in sorted((results / "n1d").rglob("n1-graph-evidence.json")):
        for stage, facts in (load(path) or {}).items():
            rows.append({"file": str(path), "stage": stage,
                         "fn_count": facts.get("fn_count"), "node_count": facts.get("node_count"),
                         "edge_count": facts.get("edge_count"), "scc_count": len(facts.get("scc", []))})
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--fsm-bin", type=Path, required=True)
    args = parser.parse_args()
    overlay = load(args.results / "overlay-report.json")
    wave, commits = wave_commits(args.results)
    transfer = load(args.results / "transfer/summary.json")
    n1 = n1_facts(args.results)
    mismatches = []
    if not overlay:
        mismatches.append("missing overlay-report.json")
    elif overlay["production_commit"] != args.candidate:
        mismatches.append(f"overlay production {overlay['production_commit']} != candidate")
    if wave.get("mode") != "execute":
        mismatches.append("wave.json missing or not execute mode")
    if not commits:
        mismatches.append("no executed wave verdicts found")
    for row in commits:
        if row["commit"] != args.candidate:
            mismatches.append(f"wave {row['run']} source commit {row['commit']} != candidate")
    binding = (transfer or {}).get("binding") or {}
    if not transfer:
        mismatches.append("missing transfer/summary.json")
    else:
        if binding.get("production_commit") != args.candidate:
            mismatches.append(f"transfer production {binding.get('production_commit')} != candidate")
        if binding.get("mode") != "candidate-overlay":
            mismatches.append("transfer summary not in candidate-overlay mode")
        if binding.get("material_commit") != "c7f8feab9dab020cf447b257f820a349a7e60ce1":
            mismatches.append(f"transfer material {binding.get('material_commit')} != c7")
    for row in n1:
        for key, expected in N1_EXPECT.items():
            if row[key] != expected:
                mismatches.append(f"n1 {row['file']}#{row['stage']} {key}={row[key]} != {expected}")
    if not n1:
        mismatches.append("no n1-graph-evidence.json found under n1d/")
    report = {"candidate": args.candidate, "results": str(args.results),
              "overlay": overlay, "wave": {"mode": wave.get("mode"), "commits": commits},
              "transfer_binding": binding, "n1_graph_facts": n1,
              "fsm_sha256": hashlib.sha256(args.fsm_bin.read_bytes()).hexdigest(),
              "probes": {p.name: load(p) for p in sorted((args.results / "probes").glob("*.json"))},
              "mismatches": mismatches}
    (args.results / "binding.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"candidate": args.candidate, "wave_cases": len(commits),
                      "n1_stages": len(n1), "mismatches": mismatches}, ensure_ascii=False))
    return 1 if mismatches else 0


if __name__ == "__main__":
    raise SystemExit(main())
