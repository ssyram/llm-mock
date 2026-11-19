#!/usr/bin/env python3
"""Consolidate current receipts; historical completed/observe never imply coverage."""
import argparse
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_text()) if path.is_file() else None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--wave", type=Path, required=True)
    parser.add_argument("--native", type=Path, required=True)
    parser.add_argument("--transfer", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    wave = read(args.wave / "wave.json")
    cases = []
    for row in (wave or {}).get("runs", []):
        verdict = read(Path(row["verdict"])) if row.get("verdict") else None
        cases.append({"run": row["run"], "state": row["state"],
            "passed": bool(verdict and verdict["passed"]),
            "source": (verdict or {}).get("source"), "graph": (verdict or {}).get("graph"),
            "events": (verdict or {}).get("events"),
            "required_hit": (verdict or {}).get("required_hit", []),
            "required_missing": (verdict or {}).get("required_missing", []),
            "assertions_passed": sum(r["passed"] for r in (verdict or {}).get("assertions", [])),
            "assertions_failed": sum(not r["passed"] for r in (verdict or {}).get("assertions", [])),
            "budget_exhausted": (verdict or {}).get("budget_exhausted"),
            "failure": (verdict or {}).get("first_failure")})
    native = read(args.native / "validation.json")
    receipt = read(args.native / "analysis-exit.json")
    native_pass = bool(native and native["exit_code"] == 0 and receipt and
                       receipt["state"] == "V_TRANSFORM" and receipt["transition"] and native["stop"]["stopped"])
    transfer = read(args.transfer / "summary.json")
    report = {"native": {"passed": native_pass, "level": "native-oc-fsm-mock",
                         "source": read(args.native / "provenance.json"), "validation": native,
                         "analysis_exit": receipt, "evidence": str(args.native)},
              "fuzz": {"wave": wave, "cases": cases, "evidence": str(args.wave)},
              "transfer": transfer,
              "boundaries": ["HTTP recovery fixture is not OC recovery proof",
                  "Mock soft-review responses do not establish semantic analysis quality",
                  "Historical v1 completed waves and observe variants supply zero current assertion coverage"]}
    report["passed"] = bool(native_pass and wave and wave["mode"] == "execute" and not wave["failed"] and
                            not wave["skipped"] and wave["executed"] == wave["planned"] and transfer and
                            transfer["executed"] == transfer["planned"] and not transfer["failed_files"] and
                            not transfer["tests_skipped"])
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"passed": report["passed"], "native_passed": native_pass,
                      "fuzz_passed": sum(c["passed"] for c in cases),
                      "fuzz_cases": len(cases), "transfer": {k: v for k, v in (transfer or {}).items()
                                                            if k != "units"}}, ensure_ascii=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
