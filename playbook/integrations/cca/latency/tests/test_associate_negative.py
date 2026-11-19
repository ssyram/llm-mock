"""关联器负测：乱序/缺失/重复/时钟域不混算，全按 ID 配对不按行序。

合成最小 run 目录（不跑任何真实流程）：worker records、probe、service.log 的顺序打乱、
request_id 重复、probe 缺文件、跨域时间戳——断言 null＋计数、重复全序列保留、配对不受
行序影响。
"""
import json
import random
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen_env import bootstrap  # noqa: E402

bootstrap()
from pilot import attempt_associate  # noqa: E402


def write_run(tmp, shuffle_seed=7, drop_probe=False, duplicate_request_id=True):
    run_dir = Path(tmp) / "run"
    (run_dir / "l" / "w" / "_cca_analysis").mkdir(parents=True, exist_ok=True)
    (run_dir / "probe").mkdir(parents=True, exist_ok=True)
    records = [{"label": "w1", "session": "ses_1", "attempt": 1, "task_id": "task-1", "actor_id": "ag1",
                "phase": "analysis", "task_kind": "analysis_batch", "targets": ["x", "y"],
                "wait_planned_ns": 900_000_000, "wait_start_ns": 1000, "wait_end_ns": 1000 + 900_000_000,
                "wait_actual_ns": 900_000_000, "submit_start_ns": 2000, "terminal_ns": 3000}]
    (run_dir / "worker-records.json").write_text(json.dumps(records), encoding="utf-8")
    span = {"event": "http_span", "channel": "rpc", "request_id": "req-abc", "send_ns": 10, "recv_ns": 30,
            "bytes": 5, "perf_ns": 5}
    exit_row = {"event": "exit", "perf_ns": 40, "unix_ns": 5000, "cpu_s": 0.02}
    probe_rows = [{"event": "entry", "perf_ns": 1, "unix_ns": 100, "pid": 11,
                   "argv": json.dumps(["/x/cca_state.py", "finish", "--task-id", "task-1",
                                       "--agent", "ag1", "--session", "ses", "--operation", "op"]), "cpu_s": 0.01},
                  span, exit_row]
    if not drop_probe:
        (run_dir / "probe" / "probe-11.jsonl").write_text(
            "\n".join(json.dumps(row) for row in probe_rows), encoding="utf-8")
    service_rows = [{"component": "cca_service", "event": "request_end", "request_id": "req-abc",
                     "duration_s": 0.001, "lock_wait_s": 0.0001, "lock_hold_s": 0.0008, "method": "finish",
                     "operation": "op"},
                    {"component": "cca_service", "event": "request_end", "request_id": "req-abc",
                     "duration_s": 0.0011, "lock_wait_s": 0.0002, "lock_hold_s": 0.0009, "method": "finish",
                     "operation": "op"}] if duplicate_request_id else []
    service_rows.append({"component": "cca_service", "event": "request_end", "request_id": "req-unmatched",
                         "duration_s": 0.5})
    random.Random(shuffle_seed).shuffle(service_rows)
    (run_dir / "l" / "w" / "_cca_analysis" / "service.log").write_text(
        "\n".join(json.dumps(row) for row in service_rows), encoding="utf-8")
    return run_dir


def test_id_pairing_survives_shuffle_duplicate_missing():
    with tempfile.TemporaryDirectory(prefix="assoc-neg-") as tmp:
        rows = attempt_associate.attempt_rows(write_run(tmp))
        assert len(rows) == 1
        row = rows[0]
        assert row["finish_processes"] and row["finish_processes"][0]["rpc"][0]["request_id"] == "req-abc"
        assert row["service_debug_missing"] is False
        assert len(row["service_ends"]) == 2, "重复 request_end 必须全序列保留，不末值覆盖"
        assert {end["lock_wait_ns"] for end in row["service_ends"]} == {100_000, 200_000}
        unmatched = [end for end in row["service_ends"] if end["request_id"] == "req-unmatched"]
        assert not unmatched, "无关 request_id 不得串到本 attempt"


def test_missing_probe_is_null_not_zero():
    with tempfile.TemporaryDirectory(prefix="assoc-neg-") as tmp:
        rows = attempt_associate.attempt_rows(write_run(tmp, drop_probe=True))
        row = rows[0]
        assert row["probe_missing"] is True and row["finish_processes"] == []
        assert row["service_debug_missing"] is True, "缺 probe 即无 request_id 桥，服务端分项只报缺失计数"
        summary = attempt_associate.summarize(rows)
        assert summary["probe_missing_count"] == 1 and summary["service_debug_missing_count"] == 1
        assert summary["finish_rpc_client_ns"] == [] and summary["finish_service_wall_ns"] == []


def test_clock_domains_never_crossed():
    with tempfile.TemporaryDirectory(prefix="assoc-neg-") as tmp:
        rows = attempt_associate.attempt_rows(write_run(tmp))
        row = rows[0]
        process = row["finish_processes"][0]
        assert abs(process["cpu_s"] - 0.01) < 1e-9, "子进程 CPU 只在进程内差值域"
        assert set(process) >= {"entry_unix_ns", "exit_unix_ns", "cpu_s"}
        summary = attempt_associate.summarize(rows)
        assert "probe_perf" in summary["clock_domains"] and "residual_policy" in summary["clock_domains"]
        assert not any("io" in field.lower() for field in summary["clock_domains"]), "分项不得出现 IO 命名"


def run():
    for name, case in sorted({key: value for key, value in globals().items() if key.startswith("test_")}.items()):
        case()
        print("PASS %s" % name)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
