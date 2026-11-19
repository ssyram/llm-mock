#!/usr/bin/env python3
"""两个极小全流程 pilot 的唯一 CLI 入口（fullset / entries），freshOUT、一次终止态。

  python3 run_pilot.py --home FROZEN_HOME --out OUT --mode fullset [--seed 1] \
      [--workers 2] [--graph-n 10] [--batch 4] [--deadline-s 900] \
      [--max-new-nodes 2] [--max-new-facts 4] [--source-manifest PATH]

N（--graph-n）与 C（--workers）为独立输入；同 (mode,seed,N) 必同初图/义务/发现计划。
启动契约（先核后建 OUT，拒绝零副作用）：freshOUT 冲突→2；冻结源逐文件 SHA 与
--source-manifest 不符→2（N/C 同源保证由此前置，不靠运行后 hash）；外部 binary 缺失
→3（附具体清单）。case 首异常冻结并原样保留；清理只停本 lane 出生进程与 marker 核实
的自有服务（在 case_body 内）。收尾契约：任何已创建 OUT 必得 pilot-summary.json，采集
/关联失败独立计入 collection_errors 且不可绿、不抹原 case 失败。退出码：0=终门全过＋
断言全绿＋采集无错；1=断言失败/冻结/采集失败；2=argv·freshOUT·源身份拒绝；3=binary。
"""
import argparse
import json
import sys
import time
import traceback
from pathlib import Path

PILOT_DIR = Path(__file__).resolve().parent
DOMAIN = PILOT_DIR.parent
sys.path.insert(0, str(DOMAIN))
sys.path.insert(0, str(DOMAIN / "tools"))
sys.path.insert(0, str(PILOT_DIR))
DEFAULT_SOURCE_MANIFEST = DOMAIN / "frozen-source-manifest.json"


def parse_args(argv):
    parser = argparse.ArgumentParser(description="148 minimal full-flow pilot (preparation entry)")
    parser.add_argument("--home", required=True, help="frozen cca-e2e-99 home (read-only)")
    parser.add_argument("--out", required=True, help="fresh output root; must not exist")
    parser.add_argument("--mode", choices=("fullset", "entries"), required=True)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--graph-n", type=int, default=10)
    parser.add_argument("--batch", type=int, default=4)
    parser.add_argument("--deadline-s", type=int, default=900)
    parser.add_argument("--max-new-nodes", type=int, default=2)
    parser.add_argument("--max-new-facts", type=int, default=4)
    parser.add_argument("--source-manifest", default=str(DEFAULT_SOURCE_MANIFEST),
                        help="declared frozen-source SHA manifest to verify before start")
    return parser.parse_args(argv)


def _refuse(payload, code):
    print(json.dumps(payload, ensure_ascii=False))
    return code


def main(argv=None):
    args = parse_args(argv if argv is not None else sys.argv[1:])
    if args.workers < 2:
        return _refuse({"refused": "workers must be >= 2 to observe independent waits"}, 2)
    if args.graph_n < 6:
        return _refuse({"refused": "graph-n must be >= 6"}, 2)
    out_root = Path(args.out).resolve()
    if out_root.exists():
        return _refuse({"refused": str(out_root), "reason": "fresh OUT required"}, 2)
    home = Path(args.home).resolve()
    if not (home / "scripts" / "cca_state.py").is_file():
        return _refuse({"refused": str(home), "reason": "frozen home has no scripts/cca_state.py"}, 2)
    manifest_path = Path(args.source_manifest).resolve()
    if not manifest_path.is_file():
        return _refuse({"refused": str(manifest_path), "reason": "source manifest missing"}, 2)
    sys.path.insert(0, str(home / "scripts"))
    from pilot import source_verify
    try:
        declared = json.loads(manifest_path.read_text(encoding="utf-8"))
    except ValueError as error:
        return _refuse({"refused": str(manifest_path), "reason": "bad manifest JSON: %s" % error}, 2)
    mismatches = source_verify.verify(home, declared)
    if mismatches:
        return _refuse({"refused": "frozen source differs from declared manifest",
                        "manifest": str(manifest_path), "mismatch_count": len(mismatches),
                        "mismatches": mismatches[:5], "scope": declared.get("scope")}, 2)
    from cca_bench.suites import mock_plan
    try:
        tools = mock_plan.binaries()
    except Exception as error:  # noqa: BLE001 - 只报具体缺失，不启动 case
        return _refuse({"refused": "external binaries unavailable", "detail": str(error)[:500]}, 3)
    binaries_identity = source_verify.binary_digests(tools)
    started = time.monotonic()
    params = {key: getattr(args, key) for key in ("mode", "seed", "workers", "graph_n", "batch",
                                                  "deadline_s", "max_new_nodes", "max_new_facts")}
    out_root.mkdir(parents=True)
    outcome = None
    try:
        from pilot.graph_spec import build_graph
        spec = build_graph(args.mode, args.seed, args.graph_n)
        from pilot import case_body
        outcome = case_body.run_pilot_case(home, out_root, spec, args.workers, args.batch,
                                           args.deadline_s, args.max_new_nodes, args.max_new_facts)
    except BaseException as error:  # noqa: BLE001 - 失败回执原样保留首错与栈顶
        outcome = {"status": "failed", "problems": [{"startup_error": "%s: %s" % (type(error).__name__, error)}],
                   "traceback_tail": traceback.format_exc()[-2000:]}
    run_dir = out_root / "run"
    collection_errors, timing_summary = [], None
    try:
        if (run_dir / "worker-records.json").is_file():
            from pilot import attempt_associate
            timing_summary = attempt_associate.write_timing(run_dir).get("summary")
        elif outcome.get("status") == "ok":
            collection_errors.append("worker-records missing for ok case; mock attempts not associable")
    except BaseException as error:  # noqa: BLE001 - 采集失败独立计，不抹原 case 失败
        collection_errors.append("timing: %s: %s" % (type(error).__name__, error))
    try:
        from manifest_build import build_manifest
        manifest = build_manifest(home, params, {"status": outcome.get("status"),
                                                 "wall_s": round(time.monotonic() - started, 3)},
                                  {"mode": args.mode, "timing": timing_summary is not None,
                                   "source_manifest": str(manifest_path),
                                   "binaries_sha256": binaries_identity})
        (out_root / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1),
                                                encoding="utf-8")
    except BaseException as error:  # noqa: BLE001
        collection_errors.append("manifest: %s: %s" % (type(error).__name__, error))
    status = "ok" if outcome.get("status") == "ok" and not collection_errors else "failed"
    summary = {"params": params, "status": status, "case_status": outcome.get("status"),
               "problems": outcome.get("problems"), "counts": outcome.get("counts"),
               "wall_s": outcome.get("wall_s") or round(time.monotonic() - started, 3),
               "traceback_tail": outcome.get("traceback_tail"),
               "first_error_detail": "run/cleanup.json" if (out_root / "run" / "cleanup.json").is_file() else None,
               "timing": timing_summary, "collection_errors": collection_errors or None,
               "binaries": tools, "source_manifest": {"path": str(manifest_path),
                                                      "scope": declared.get("scope"),
                                                      "declared_files": len(declared.get("files") or {})},
               "manifest": "manifest.json" if not collection_errors or
                           (out_root / "manifest.json").is_file() else None}
    (out_root / "pilot-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1),
                                                 encoding="utf-8")
    print(json.dumps({"status": status, "out": str(out_root),
                      "problems": (outcome.get("problems") or [])[:3],
                      "collection_errors": collection_errors or None}, ensure_ascii=False))
    return 0 if status == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
