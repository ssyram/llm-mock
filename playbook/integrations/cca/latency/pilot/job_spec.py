"""写出两个 pilot 的父级一次性执行规格（scheduled_wakeup scriptTask 直接可用）。

规格为静态 JSON：两条唯一启动 argv、锁/窗口前提、预算、首败语义、清理、终态 JSON 路径
与退出码。正式执行由 a688 安排；本模块只在准备阶段落档，不启动任何 run。
"""
import json
from pathlib import Path

FROZEN_DEFAULT = ".local/cca-e2e-99-glm-20261113-bdeb9cb4"


def pilot_argv(home, out, mode, seed=1, workers=2, graph_n=10):
    return ["python3", str(Path(__file__).resolve().parent / "run_pilot.py"),
            "--home", str(home), "--out", str(out), "--mode", mode,
            "--seed", str(seed), "--workers", str(workers), "--graph-n", str(graph_n)]


def build_job_spec(home, out_root, seed=1, workers=2, graph_n=10, deadline_s=900):
    out_root = Path(out_root)
    jobs = []
    for position, mode in enumerate(("fullset", "entries")):
        out = out_root / ("%s-%d-w%d-n%d-s%d" % (mode, 1, workers, graph_n, seed))
        jobs.append({
            "name": "pilot-148-" + mode,
            "sequence": position,
            "description": ("无 entries 全集义务" if mode == "fullset" else
                            "entries＋初始不可达子图＋必发桥边（closure→unreachable）"),
            "argv": pilot_argv(home, out, mode, seed=seed, workers=workers, graph_n=graph_n),
            "budget": {"deadline_s": deadline_s, "max_new_nodes": 2, "max_new_facts": 4,
                       "requests_cap": "case 内由 budgets 计算（tasks*40+400）"},
            "prerequisites": {
                "frozen_home": str(home),
                "source_manifest": str(Path(__file__).resolve().parents[1] / "frozen-source-manifest.json"),
                "fresh_out": "%s 必须不存在（存在即退出码 2 且零副作用）；两 pilot 按序列先后执行，前者未终态不启后者（防双启）" % out,
                "external_binaries": ["opencode", "mcp-server-fsm", "mcp-server-fsm-client",
                                      "mcp-server-fsm-hook", "MOCK_LLM_SERVER 或本仓 target/debug/"
                                      "mock-llm-server", "~/.mcp_server_fsm/fsm-plugin.js"],
                "isolation": "私有 lane（独立 XDG/HOME/FSM_DATA_DIR/端口/前缀）；不触碰共享 daemon 与既有注册",
                "network": "仅 127.0.0.1 回环；无真实 provider 模型 API",
                "background_load_note": "同机已知后台：协调者授权自分析 tmux cca-self-20261116（OC pid 54168、"
                                        "privateFSM /private/tmp/cca-self-261116/fsm、944/SunFlash para4batch16，"
                                        "未持 performance.lock）；不得停/连接；pilot 输出需携带 background_load 字段，"
                                        "性能锁不代表机器无其他负载",
                "performance_lock": "调度 wrapper（父）已持 performance.lock；case 内不加第二把锁"},
            "first_failure": "首个协议异常/预算耗尽/进程死亡即冻结，terminal 前 abort+静止确认+停本 lane 进程",
            "cleanup": "OC→Mock→自有常驻服务(marker+ps 核实)→FSM；未确认项写入 stop.unconfirmed",
            "final_state": {"summary": str(out / "pilot-summary.json"),
                            "detail": str(out / "run" / "final-state.json"),
                            "manifest": str(out / "manifest.json"),
                            "timing_rows": str(out / "run" / "attempt-timing.jsonl"),
                            "timing_summary": str(out / "run" / "timing-summary.json")},
            "exit_codes": {"0": "终门全过＋断言全绿＋采集无错",
                           "1": "断言失败/冻结/采集失败（pilot-summary.json 带首错与 collection_errors）",
                           "2": "argv·freshOUT·冻结源与 manifest 不符（逐文件 SHA 核验，不建 OUT）",
                           "3": "外部 binary 缺失（problems 附具体清单，不建 OUT）"},
            "model_foreground_wait": False})
    return {"purpose": "148 最小全流程 pilot（准备完成、未运行；由 a688 一次性调度）",
            "source_of_truth": ".pi/research/cca-98-99-dispatch/random-graph-full-fsm-design-150.md",
            "frozen_home": str(home), "jobs": jobs,
            "scheduling_owner": "唯一调度 owner＝a688（图 owner）：两条 argv 作为同一 scriptTask 的先后两步一次性执行；协调者只收抄送，不重复安排",
            "startup_contract": "启动先核后建 OUT：freshOUT/源 manifest（236 文件逐 SHA，声明面不含 tests/third_party/skills，非全仓）/binary 身份，任一不符零副作用拒绝（2/3）；N/C 同源保证由启动期同一 manifest 核验前置成立",
            "nc_independence": "N(--graph-n) 与 C(--workers) 独立；同 (mode,seed,N) 同初图/义务/逐标签发现计划",
            "wait_location": "controller hold()（决策锁外、ThreadingHTTPServer 每请求一线程），非 OC bash、非全局锁",
            "scheduled_wakeup_hint": "单次 scriptTask 顺序执行两条 argv；无需模型前台等待或轮询"}


def write_job_spec(path, home, out_root, **kwargs):
    document = build_job_spec(home, out_root, **kwargs)
    Path(path).write_text(json.dumps(document, ensure_ascii=False, indent=1), encoding="utf-8")
    return document
