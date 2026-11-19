#!/usr/bin/env python3
"""Reuse only unchanged passed evidence; retain prior failures beside new receipts."""
import argparse
import hashlib
import json
from pathlib import Path

WAVE_SOURCES = ("fuzz_lane.py", "fuzz_plan.py", "lane_runtime.py", "protocol_host.py",
                "revision_scenarios.py", "submission_scenarios.py", "run-fuzz-wave.sh")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--prior", required=True, type=Path)
    parser.add_argument("--retry", required=True, type=Path)
    parser.add_argument("--wave", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    here = Path(__file__).resolve().parent
    plan = json.loads((here / "transfer-scenarios.json").read_text())
    prior, retry = [json.loads(p.read_text()) for p in (args.prior, args.retry)]
    if prior["source_commit"] != plan["source_commit"] or retry["source_commit"] != plan["source_commit"]:
        raise ValueError("transfer source commit changed")
    wave = json.loads((args.wave / "wave.json").read_text())
    checks = []
    for run in wave["runs"]:
        verdict = json.loads(Path(run["verdict"]).read_text())
        if not verdict["passed"] or verdict["source"]["commit"] != plan["source_commit"]:
            raise ValueError("cannot reuse incomplete or differently sourced wave")
        for name in WAVE_SOURCES:
            path = here / name
            if verdict["source"]["source_sha256"].get(str(path)) != hashlib.sha256(path.read_bytes()).hexdigest():
                raise ValueError("wave execution source changed: " + name)
        checks.append(run["run"])
    old = {r["file"]: r for u in prior["units"] for r in u["files"]}
    new = {r["file"]: r for u in retry["units"] for r in u["files"]}
    units, missing = [], []
    for unit in plan["units"]:
        records = []
        for name in unit["files"]:
            row = new.get(name) or old.get(name)
            if row is None:
                missing.append(name)
                continue
            if row["sha256"] != plan["source_sha256"][name]:
                raise ValueError("transfer test source changed: " + name)
            if name not in new and (row["exit_code"] or row["skipped"] or not row["tests"]):
                raise ValueError("failed/skipped old matrix cannot be reused: " + name)
            record = {**row, "evidence_source": str(args.retry if name in new else args.prior)}
            if name in new and name in old:
                record["previous_attempt"] = old[name]
            records.append(record)
        units.append({"id": unit["id"], "files": records})
    rows = [r for u in units for r in u["files"]]
    summary = {"source_commit": plan["source_commit"], "layer": plan["layer"], "units": units,
        "planned": sum(len(u["files"]) for u in plan["units"]), "executed": len(rows),
        "passed_files": sum(not r["exit_code"] and not r["skipped"] and r["tests"] > 0 for r in rows),
        "failed_files": sum(r["exit_code"] != 0 for r in rows), "missing_files": missing,
        "tests_executed": sum(r["tests"] for r in rows), "tests_skipped": sum(r["skipped"] for r in rows),
        "reused_transfer_files": sorted(set(old) - set(new)), "new_transfer_files": sorted(new),
        "reused_wave": {"path": str(args.wave), "source_files_verified": list(WAVE_SOURCES), "cases": checks}}
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    return 1 if summary["failed_files"] or missing or summary["tests_skipped"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
