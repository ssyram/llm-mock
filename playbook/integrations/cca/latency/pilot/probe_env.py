"""Lane 观测环境接线：probe PYTHONPATH + CCA_DEBUG（纯观测，不改任何冻结源码/权限）。

lane.env 在首个进程 spawn 前注入：lane 内所有 python3 子进程（含 OC bash 工具里的
cca_state.py 与 mock 回复脚本）加载本域 probe/sitecustomize.py，把解释器 entry/exit、
自身 CPU 与 http.client 双向 span（含服务 RPC wire request_id）写入 probe 目录；
CCA_DEBUG 使常驻服务在 service.log 落 request_end（request_id/duration/lock_hold/
lock_wait）。probe 自身开销（每进程若干行 JSON 写）计入观测开销面，不拆进生产分项。
"""
from pathlib import Path

from cca_bench.suites.mock_run import REPLY_SCRIPT

PROBE_SOURCE_DIR = Path(__file__).resolve().parents[1] / "probe"


def install_probe_env(lane, run_dir):
    probe_dir = Path(run_dir) / "probe"
    probe_dir.mkdir(parents=True, exist_ok=True)
    lane.env["CCA_GATE_PROBE_DIR"] = str(probe_dir)
    lane.env["CCA_DEBUG"] = "1"
    lane.env["CCA_REPLY_SCRIPT"] = str(REPLY_SCRIPT)
    lane.env["CCA_REPLY_TRACE_DIR"] = str(Path(run_dir) / "reply-trace")
    existing = lane.env.get("PYTHONPATH")
    lane.env["PYTHONPATH"] = "%s%s%s" % (PROBE_SOURCE_DIR, ":" if existing else "", existing or "")
    return {"probe_dir": str(probe_dir), "probe_source": str(PROBE_SOURCE_DIR / "sitecustomize.py"),
            "cca_debug": "1", "reply_trace": lane.env["CCA_REPLY_TRACE_DIR"]}
