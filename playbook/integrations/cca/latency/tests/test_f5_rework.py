"""f5 谓词修复直接测试：两 argv 形态命中、非 worker mode 排除、f5 原件 7/7 离线关联。

f5 run 本身已 exit 0 全绿，不重跑；离线复算只写新文件，不改旧 summary/raw。
"""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen_env import bootstrap  # noqa: E402

bootstrap()
from pilot import attempt_associate  # noqa: E402

F5_RUN = Path(os.environ.get("CCA_F5_RUN") or "/nonexistent")
if not F5_RUN.is_dir():
    raise SystemExit(
        "CCA_F5_RUN 未设置或不存在（f5 原件 7/7 关联依赖旧实验域 .pi/r/f5/run 的"
        "可读副本，属私有证据不随包迁移）"
    )


def write_probe(probe_dir, name, argv, agent, request_id="req-x", channel="rpc"):
    entry = {"event": "entry", "perf_ns": 1, "unix_ns": 100, "pid": 1, "agent": agent,
             "cpu_s": 0.01, "argv": json.dumps(argv)}
    span = {"event": "http_span", "perf_ns": 2, "channel": channel, "request_id": request_id,
            "send_ns": 10, "recv_ns": 30, "bytes": 9}
    exit_row = {"event": "exit", "perf_ns": 40, "unix_ns": 200, "cpu_s": 0.03}
    (probe_dir / name).write_text("\n".join(json.dumps(row) for row in (entry, span, exit_row)),
                                  encoding="utf-8")


def test_gate_predicate_both_shapes_and_exclusions():
    with tempfile.TemporaryDirectory(prefix="f5-pred-") as tmp:
        probe = Path(tmp) / "probe"
        probe.mkdir()
        write_probe(probe, "probe-1.jsonl", ["/x/cca_gate.py", "batch"], "ses_w1", "req-full")
        write_probe(probe, "probe-2.jsonl", ["batch"], "ses_w2", "req-legacy")
        write_probe(probe, "probe-3.jsonl", ["/x/cca_gate.py", "analysis-functions"], "main", "req-main")
        write_probe(probe, "probe-4.jsonl", ["/x/cca_state.py", "reserve", "--session", "s"], "main", "req-cli")
        write_probe(probe, "probe-5.jsonl", ["/x/mock_reply.py"], None, "req-reply", channel="decide")
        finishes = attempt_associate.load_probes(probe)
        keys = sorted((task, agent, group[0]["mode"]) for (task, agent), group in finishes.items() for _ in [0])
        assert (None, "ses_w1", "batch") in keys and (None, "ses_w2", "batch") in keys, keys
        assert len(finishes) == 2, "非 worker mode/Main CLI/reply 必须全部排除: %s" % keys
        assert finishes[(None, "ses_w1")][0]["rpc"][0]["request_id"] == "req-full"


def test_f5_real_artifacts_full_association_recomputed():
    with tempfile.TemporaryDirectory(prefix="f5-assoc-") as tmp:
        run_dir = Path(tmp) / "run"
        (run_dir / "l" / "w" / "_cca_analysis").mkdir(parents=True)
        shutil.copytree(F5_RUN / "probe", run_dir / "probe")
        shutil.copy(F5_RUN / "worker-records.json", run_dir / "worker-records.json")
        shutil.copy(F5_RUN / "l" / "w" / "_cca_analysis" / "service.log",
                    run_dir / "l" / "w" / "_cca_analysis" / "service.log")
        rows = attempt_associate.attempt_rows(run_dir)
        assert len(rows) == 7
        for row in rows:
            assert not row["probe_missing"] and not row["service_debug_missing"], row["label"]
            assert row["phase"] in ("analysis", "eqclass"), "f5 生产者已落真实 phase"
            process = row["finish_processes"][0]
            assert process["mode"] == "batch" and process["cpu_s"] and process["cpu_s"] > 0
            assert process["rpc"][0]["request_id"] and process["rpc"][0]["client_ns"] > 0
            end = row["service_ends"][0]
            assert end["method"] == "gate" and end["duration_ns"] > 0
            assert end["lock_wait_ns"] is not None and end["lock_held_ns"] is not None
            assert end["request_id"] == process["rpc"][0]["request_id"]
        summary = attempt_associate.summarize(rows)
        assert summary["probe_missing_count"] == 0 and summary["service_debug_missing_count"] == 0
        assert len(summary["finish_rpc_client_ns"]) == 7 and len(summary["finish_service_wall_ns"]) == 7
        assert len(summary["finish_cpu_s"]) == 7
        document = {"source": "f5 原件离线复算（新文件；原 summary/raw 未动）", "rows": len(rows),
                    "summary": summary,
                    "attempts": [{key: row.get(key) for key in ("label", "phase", "task_id", "agent",
                                                                "wait_planned_ns", "wait_actual_mono_ns",
                                                                "probe_missing", "service_debug_missing")}
                                 for row in rows]}
        out = Path(__file__).resolve().parents[1] / "f5-attempt-timing-recomputed.json"
        out.write_text(json.dumps(document, ensure_ascii=False, indent=1), encoding="utf-8")
        assert out.is_file()


def run():
    for name, case in sorted({key: value for key, value in globals().items() if key.startswith("test_")}.items()):
        case()
        print("PASS %s" % name)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
