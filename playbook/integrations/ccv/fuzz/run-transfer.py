#!/usr/bin/env python3
"""Five local scenario units retain pinned slow matrices without copying 25 files."""
import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", required=True, type=Path)
    parser.add_argument("--fsm-bin", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--only", nargs="+")
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--production-commit", help="candidate mode: 受测产品commit(完整SHA)")
    parser.add_argument("--overlay-report", type=Path, help="candidate mode: overlay_build产生的报告")
    parser.add_argument("--validate-only", action="store_true", help="只验绑定不执行测试")
    args = parser.parse_args()
    if not args.validate_only and args.output is None:
        parser.error("--output is required unless --validate-only")
    if bool(args.production_commit) != bool(args.overlay_report):
        parser.error("candidate mode requires both --production-commit and --overlay-report")
    source = Path(__file__).with_name("transfer-scenarios.json")
    plan = json.loads(source.read_text())
    snapshot = args.snapshot.resolve(strict=True)
    head = subprocess.check_output(["git", "-C", str(snapshot), "rev-parse", "HEAD"], text=True).strip()
    all_materials = sorted({name for unit in plan["units"] for name in unit["files"]})
    # helper 前推集合：overlay 报告里 same_as_material=false 的保留件，校验用候选版 hash。
    advanced = {}
    if args.overlay_report and Path(args.overlay_report).exists():
        _rep = json.loads(Path(args.overlay_report).read_text())
        advanced = {row["file"]: row["candidate_sha256"]
                    for row in _rep.get("retained_current", [])
                    if not row.get("same_as_material")}

    def git(*parts):
        return subprocess.check_output(["git", "-C", str(snapshot), *parts], text=True).strip()

    def overlay_binding():
        report = json.loads(args.overlay_report.read_text())
        if git("status", "--porcelain"):
            raise ValueError("candidate overlay worktree dirty")
        if head != report["overlay_commit"]:
            raise ValueError("overlay HEAD is not the reported overlay commit: " + head)
        production = git("rev-parse", args.production_commit + "^{commit}")
        if report["production_commit"] != production:
            raise ValueError("overlay report production commit mismatch")
        if git("rev-parse", "HEAD^") != production:
            raise ValueError("overlay commit parent is not the production commit")
        changed = set(git("diff", "--name-only", production, "HEAD").splitlines())
        restored = set(report["restored_files"])
        if changed != restored:
            raise ValueError("overlay diff outside restored material set: " +
                             str(sorted(changed ^ restored)))
        advanced_local = {row["file"]: row["candidate_sha256"]
                          for row in report.get("retained_current", [])
                          if not row.get("same_as_material")}
        for name in all_materials:
            material = snapshot / "scripts/checks/tests" / name
            actual = hashlib.sha256(material.read_bytes()).hexdigest()
            expected = advanced_local.get(name, plan["source_sha256"][name])
            if actual != expected:
                raise ValueError("pinned transfer source changed: " + name)
        return {"mode": "candidate-overlay", "production_commit": production,
                "material_commit": report["material_commit"], "overlay_commit": head,
                "overlay_report": str(args.overlay_report),
                "overlay_report_sha256": hashlib.sha256(args.overlay_report.read_bytes()).hexdigest()}

    if args.production_commit:
        binding = overlay_binding()
    elif head != plan["source_commit"]:
        raise ValueError("transfer scenarios require their pinned source commit")
    else:
        binding = {"mode": "legacy-c7", "production_commit": head,
                   "material_commit": plan["source_commit"], "overlay_commit": None}
    if args.validate_only:
        print(json.dumps(binding))
        return 0
    if args.only:
        known = {name for unit in plan["units"] for name in unit["files"]}
        if set(args.only) - known:
            raise ValueError("unknown transfer files: " + str(set(args.only) - known))
        plan["units"] = [{**unit, "files": [name for name in unit["files"] if name in args.only]}
                         for unit in plan["units"]]
        plan["units"] = [unit for unit in plan["units"] if unit["files"]]
    args.output.mkdir(parents=True, exist_ok=False)
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "OP32_FSM_BIN": str(args.fsm_bin),
           "CCV_PROOF_FSM_BIN": str(args.fsm_bin),
           "PATH": str(args.fsm_bin.parent) + os.pathsep + os.environ["PATH"]}
    env.pop("CCV_HOME", None)
    env.update(TMPDIR="/private/tmp", TMP="/private/tmp", TEMP="/private/tmp",
               CCV_CLIGHT_INSPECTOR="/Users/ssyram/.local/bin/ccv-clight-inspector",
               CCV_REQUIRE_CLIGHT_HELPER="1")
    helper = {"path": env["CCV_CLIGHT_INSPECTOR"], "required": True,
              "sha256": hashlib.sha256(Path(env["CCV_CLIGHT_INSPECTOR"]).read_bytes()).hexdigest(),
              "opamroot": env.get("OPAMROOT")}

    def unit_run(unit):
        folder = args.output / unit["id"]
        folder.mkdir()
        records = []
        for name in unit["files"]:
            path = snapshot / "scripts/checks/tests" / name
            source_hash = hashlib.sha256(path.read_bytes()).hexdigest()
            if source_hash != advanced.get(name, plan["source_sha256"][name]):
                raise ValueError("pinned transfer source changed: " + name)
            command = [sys.executable, str(Path(__file__).with_name("transfer_fixture_entry.py")),
                       "--test", str(path), "--snapshot", str(snapshot),
                       "--output", str(folder / (name + ".evidence"))]
            started = time.monotonic()
            result = subprocess.run(command, cwd=snapshot, env=env, capture_output=True, text=True)
            text = result.stdout + result.stderr
            (folder / (name + ".log")).write_text(text)
            counts = re.findall(r"Ran (\d+) tests?", text)
            skips = re.findall(r"skipped=(\d+)", text)
            records.append({"file": name, "sha256": source_hash, "helper": helper,
                "binding": binding,
                "budget_exhausted": result.returncode == 124,
                "source_evidence": str(folder / (name + ".evidence/source.json")),
                "command": command, "exit_code": result.returncode, "tests": int(counts[-1]) if counts else 0,
                "skipped": int(skips[-1]) if skips else 0, "duration_s": round(time.monotonic()-started, 3)})
            (folder / "results.json").write_text(json.dumps(records, indent=2) + "\n")
        return {"id": unit["id"], "files": records}

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        units = list(pool.map(unit_run, plan["units"]))
    rows = [row for unit in units for row in unit["files"]]
    summary = {"source_commit": head, "layer": plan["layer"], "binding": binding, "units": units,
               "helper": helper,
               "planned": sum(len(u["files"]) for u in plan["units"]), "executed": len(rows),
               "passed_files": sum(r["exit_code"] == 0 and r["skipped"] == 0 and r["tests"] > 0 for r in rows),
               "failed_files": sum(r["exit_code"] != 0 for r in rows),
               "tests_executed": sum(r["tests"] for r in rows), "tests_skipped": sum(r["skipped"] for r in rows)}
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k != "units"}))
    return 1 if summary["failed_files"] or summary["tests_skipped"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
