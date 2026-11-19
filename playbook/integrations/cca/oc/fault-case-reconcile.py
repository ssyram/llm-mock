#!/usr/bin/env python3
"""离线/实时共用的单故障 case 对账入口（raw 原件只读；产物只写 --out）。

对齐生产 CLI 实测语义（SUT scripts/cca_bench.py cmd_run_matrix）：
- 退出码 = 0 if report.all_done else 1；--only 部分profile 必然 all_done=false → exit1。
- case-status.json 是全 case 数组；按 --selector 子串匹配 case_id 必须恰好一项。
- expected_rejection 类 case 的真实故障字段在 result.json mock.fault_scenario / mock.fault_kind
  （生产 EXPECTED 映射，运行时 ast 读 SUT）；receipt.first_fault 应为 null（预期注入≠未处理故障）。
- launcher exit1 仅当 所选case已达EXPECTED终态 且 bench_matrix_done(all_done=false).tally 计入该状态
  时判合法；其余 exit1 一律非绿。产品语义本身错误交主lane，不改raw。
"""
import argparse
import ast
import json
import sys
from pathlib import Path


def load_expected(sut, fault):
    src = Path(sut) / "scripts/cca_bench/suites/mock_faults.py"
    table = None
    for node in ast.parse(src.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "EXPECTED" for t in node.targets):
            table = ast.literal_eval(node.value)
    if fault == "rate429_declared_load":
        return "completed", None, "声明负载非异常"
    if not table or fault not in table:
        sys.exit(f"reconcile: fault={fault} 不在生产 EXPECTED/声明负载集(ast 静态解析): {src}")
    return "expected_rejection", table[fault], "生产EXPECTED映射"


def bench_done(ctrl):
    log = Path(ctrl) / "launch.log"
    if not log.is_file():
        return None
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
        if '"bench_matrix_done"' not in line:
            continue
        try:
            return json.loads(line[line.index("{"):])["bench_matrix_done"]
        except (ValueError, KeyError):
            continue
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--matrix-dir", default=None,
                    help="case-status.json 所在矩阵根目录(OUT); 缺省=run_dir/../..")
    ap.add_argument("--ctrl-dir", required=True)
    ap.add_argument("--selector", required=True, help="case 选择子串(--only 同款), 按 case_id 精确定位")
    ap.add_argument("--fault", required=True)
    ap.add_argument("--sut", required=True)
    ap.add_argument("--launcher-exit", required=True, help="launcher 实际退出码; unknown=未取得")
    ap.add_argument("--launcher-exit-basis", default="live wait")
    ap.add_argument("--status-observed", default="", help="实时观测触发(仅记录); 离线复算传 offline-recompute")
    ap.add_argument("--out", required=True, help="对账 JSON 输出路径(不得位于 run 目录内)")
    a = ap.parse_args()
    run, ctrl = Path(a.run_dir), Path(a.ctrl_dir)
    matrix = Path(a.matrix_dir) if a.matrix_dir else run.parent.parent
    problems, summary = [], {"selector": a.selector, "status_observed": a.status_observed, "matrix_dir": str(matrix)}

    expect_status, expect_kind, kind_src = load_expected(a.sut, a.fault)
    summary["expected"] = {"status": expect_status, "kind": expect_kind, "source": kind_src}

    cases_path, selected, idx = matrix / "case-status.json", None, None
    try:
        cases = json.loads(cases_path.read_text(encoding="utf-8"))
        hits = [(i, c) for i, c in enumerate(cases) if a.selector in (c.get("case_id") or "")]
    except Exception as exc:
        problems.append(f"case-status 不可读: {exc}")
        hits = []
    if len(hits) == 0 and not problems:
        problems.append(f"selector 未命中任何 case: {a.selector}")
    elif len(hits) > 1:
        problems.append(f"selector 命中 {len(hits)} 项(重复case, 拒绝对账): {[h[1].get('case_id') for h in hits]}")
    elif hits:
        idx, selected = hits[0]
        summary["selected_case"] = {"index": idx, "case_id": selected.get("case_id"),
                                    "status": selected.get("status"), "wall_s": selected.get("wall_s")}
        if selected.get("status") != expect_status:
            problems.append(f"case status={selected.get('status')} != EXPECTED {expect_status}")

    try:
        rec = json.loads((run / "terminal-receipt.json").read_text(encoding="utf-8"))
    except Exception as exc:
        rec, problems = None, problems + [f"terminal-receipt 不可读: {exc}"]
    if rec:
        summary["receipt"] = {"status": rec.get("status"), "exit_code": rec.get("exit_code"),
                              "first_fault": rec.get("first_fault"), "cleanup_error": rec.get("cleanup_error")}
        if rec.get("status") != expect_status:
            problems.append(f"receipt status={rec.get('status')} != EXPECTED {expect_status}")
        if rec.get("exit_code") != 0:
            problems.append(f"receipt exit_code={rec.get('exit_code')}")
        ff = rec.get("first_fault")
        if ff:
            problems.append(f"first_fault 非null(预期注入不应产生未处理故障): {str(ff)[:160]}")
        if rec.get("cleanup_error"):
            problems.append(f"cleanup_error 非null: {str(rec.get('cleanup_error'))[:160]}")
        if rec.get("unconfirmed_processes"):
            problems.append("unconfirmed non-empty")
        if not rec.get("owned_processes_stopped"):
            problems.append("owned_processes_stopped empty")

    try:
        result = json.loads((run / "result.json").read_text(encoding="utf-8"))
    except Exception as exc:
        result, problems = None, problems + [f"result.json 不可读: {exc}"]
    if result:
        mock = result.get("mock") or {}
        inj = mock.get("injection") or {}
        summary["result_mock"] = {"case_id": result.get("case_id"), "fault_scenario": mock.get("fault_scenario"),
                                  "fault_kind": mock.get("fault_kind"),
                                  "injection_at_ns": inj.get("at_ns"), "injection_detail": inj.get("detail")}
        if selected and result.get("case_id") != selected.get("case_id"):
            problems.append(f"result.case_id 与所选 case 不一致: {result.get('case_id')}")
        if expect_kind:
            if mock.get("fault_scenario") != a.fault:
                problems.append(f"result.mock.fault_scenario={mock.get('fault_scenario')} != {a.fault}")
            if mock.get("fault_kind") != expect_kind:
                problems.append(f"result.mock.fault_kind={mock.get('fault_kind')} != EXPECTED {expect_kind} (缺失也算非绿)")
            if not inj:
                problems.append("result.mock.injection 缺失(注入未记录)")
        else:
            if mock.get("fault_scenario") not in (a.fault, None):
                problems.append(f"声明负载 run 不应带异常场景: {mock.get('fault_scenario')}")
            r429 = (result.get("counts") or {}).get("rate429")
            if not r429:
                problems.append(f"声明负载 run counts.rate429={r429} 应>0")

    bd = bench_done(ctrl)
    summary["launcher"] = {"exit": a.launcher_exit, "basis": a.launcher_exit_basis,
                           "product_contract": "run-matrix: 0 if all_done else 1 (scripts/cca_bench.py)",
                           "bench_matrix_done": bd}
    if a.launcher_exit == "alive-past-budget":
        problems.append("launcher 活过收尾预算(unconfirmed, 非绿)")
    elif a.launcher_exit == "unknown":
        problems.append("launcher 退出码未取得")
    else:
        try:
            lex = int(a.launcher_exit)
        except ValueError:
            problems.append(f"launcher 退出码不可解析: {a.launcher_exit}")
            lex = None
        if lex == 1:
            legal = (bd is not None and bd.get("all_done") is False
                     and selected is not None and selected.get("status") == expect_status
                     and (bd.get("tally") or {}).get(expect_status, 0) >= 1)
            if not legal:
                problems.append(f"launcher exit1 无部分profile合法基础(需 all_done=false+所选case达EXPECTED终态+tally计入): {bd}")
            else:
                summary["launcher"]["exit1_verdict"] = "legal-partial-profile(--only 未全跑, 非 case 失败)"
        elif lex != 0:
            problems.append(f"launcher 非法退出码 {lex}(仅 0 或 1 按产品契约可能出现)")

    try:
        p2 = json.loads((ctrl / "p2-verdict.json").read_text(encoding="utf-8"))
        summary["p2_verdict"] = p2.get("p2_verdict")
        if p2.get("p2_verdict") != "satisfied":
            problems.append(f"P2={p2.get('p2_verdict')} (missing evidence is not green)")
    except Exception as exc:
        problems.append(f"P2 verdict 不可读: {exc}")

    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps({"summary": summary, "problems": problems,
                                       "green": not problems}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("[reconcile] " + json.dumps(summary, ensure_ascii=False))
    for pr in problems:
        print("[reconcile] FAILED-item:", pr)
    print(f"[reconcile] evidence: {run} | ctrl: {ctrl} | out: {a.out}")
    return 0 if not problems else 5


if __name__ == "__main__":
    sys.exit(main())
