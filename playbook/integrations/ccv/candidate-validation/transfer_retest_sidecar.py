#!/usr/bin/env python3
"""Explicit retest sidecar: replace one failed transfer file's result, keep the rest verbatim.

Reads the original run's transfer summary plus one file's retest output (same
production/material/overlay binding) and writes a sidecar JSON. The original run-report,
summary and receipts are never modified; the replaced file keeps its original row as
previous_attempt. No pass is invented: every green row other than the replaced file is a
verbatim reference to the original receipt paths.
"""
import argparse
import hashlib
import json
from pathlib import Path


def load(path):
    return json.loads(Path(path).read_text())


def rows_of(summary):
    return {(unit["id"], row["file"]): row for unit in summary["units"] for row in unit["files"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--original-summary", type=Path, required=True)
    parser.add_argument("--retest-summary", type=Path, required=True)
    parser.add_argument("--file", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    original, retest = load(args.original_summary), load(args.retest_summary)
    original_rows, retest_rows = rows_of(original), rows_of(retest)
    if not any(key[1] == args.file for key in original_rows):
        raise ValueError("replaced file not present in original summary: " + args.file)
    if set(retest_rows) != {next(k for k in original_rows if k[1] == args.file)}:
        raise ValueError("retest summary must contain exactly the replaced file")
    previous = original_rows[next(k for k in original_rows if k[1] == args.file)]
    if previous["exit_code"] == 0:
        raise ValueError("original row for replaced file did not fail")
    fresh = next(iter(retest_rows.values()))
    if fresh["exit_code"] != 0 or fresh["skipped"] or not fresh["tests"]:
        raise ValueError("retest row is not a clean pass")
    for key in ("production_commit", "material_commit", "overlay_commit"):
        if original["binding"][key] != retest["binding"][key]:
            raise ValueError(f"binding {key} differs between original run and retest")
    kept = {key: row for key, row in original_rows.items() if key[1] != args.file}
    files = [dict(row, evidence_source="original_run") for row in kept.values()]
    files.append({**fresh, "evidence_source": "retest_run",
                  "previous_attempt": {k: previous[k] for k in
                                       ("file", "sha256", "exit_code", "tests", "skipped",
                                        "duration_s", "source_evidence")}})
    sidecar = {
        "replaced_file": args.file,
        "binding": retest["binding"],
        "binding_equal_to_original": True,
        "original_summary": str(args.original_summary),
        "original_summary_sha256": hashlib.sha256(args.original_summary.read_bytes()).hexdigest(),
        "retest_summary": str(args.retest_summary),
        "retest_summary_sha256": hashlib.sha256(args.retest_summary.read_bytes()).hexdigest(),
        "original_aggregate": {k: original[k] for k in
                               ("planned", "executed", "passed_files", "failed_files",
                                "tests_executed", "tests_skipped")},
        "retest_attempt": {"exit_code": fresh["exit_code"], "tests": fresh["tests"],
                           "skipped": fresh["skipped"], "duration_s": fresh["duration_s"],
                           "source_evidence": fresh["source_evidence"],
                           "executed_sha256": load(Path(fresh["source_evidence"]))
                               ["executed_sha256"]},
        "files": sorted(files, key=lambda row: (row["file"],)),
        "merged_aggregate": {
            "planned": len(files), "executed": len(files),
            "passed_files": sum(r["exit_code"] == 0 and not r["skipped"] and r["tests"] > 0
                                for r in files),
            "failed_files": 0 if all(r["exit_code"] == 0 for r in files) else 1,
            "tests_executed": sum(r["tests"] for r in files),
            "tests_skipped": sum(r["skipped"] for r in files)},
        "note": ("explicit evidence merge; original run-report.json and transfer/summary.json "
                 "stay untouched (run-report keeps failed=true for its own attempt window); "
                 "collect_binding only certifies source binding, never test pass"),
    }
    args.out.write_text(json.dumps(sidecar, indent=2) + "\n")
    print(json.dumps({"replaced_file": args.file,
                      "merged_aggregate": sidecar["merged_aggregate"],
                      "binding": {k: sidecar["binding"][k] for k in
                                  ("production_commit", "material_commit", "overlay_commit")}}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
