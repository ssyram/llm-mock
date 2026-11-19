"""b8 首因回归（f6）：_watch 预算走查 vs 活 OC index.lock 瞬态删除竞态。

全部走生产 caller（真实 case_body._watch + 真实冻结 directory_bytes + 真实文件系统），
不手写等价 copy。竞态不靠 sleep 赌时序：在 Path.stat 边界注入确定性事件——锁文件第一次
stat（is_file 内）真实存在后真实 unlink，第二次 stat（genexpr）拿到真实文件系统 ENOENT，
与 b8 traceback 链同构。覆盖：竞态容忍＋后续拍正常走查且不跳过前置检查、真实超额仍
冻结（不被掩盖）、非 ENOENT（权限）原样上抛不计竞态、竞态记录成功 outcome 与失败
dump 两路可见、记录不含环境秘密。
"""
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen_env import bootstrap  # noqa: E402

bootstrap()
from pilot import case_body, failure_dump  # noqa: E402
from b8_watch_race_fakes import (  # noqa: E402
    FakeLane, FakeMachine, RejectSecondStat, VanishOnFirstStat, build_tree)


def test_vanishing_lock_race_tolerated():
    with tempfile.TemporaryDirectory(prefix="b8-race-") as tmp:
        root = Path(tmp)
        lock = build_tree(root)
        machine, lane = FakeMachine(done_after=2), FakeLane()
        with VanishOnFirstStat(lock):
            case_body._watch(lane, machine, root, {"artifact_budget_bytes": 1 << 30}, 60)
        assert machine.freezes == [], machine.freezes
        assert machine.deadline_clock_ns is not None
        report = machine.watch_walk
        assert report["tolerated_walk_races"] == 1, report
        sample = report["race_samples"][0]
        assert sample["path"].endswith("index.lock") and sample["at_ns"] > 0
        assert not lock.exists(), "锁文件必须被真实删除（真实删除链，非伪造异常）"
        assert (root / "l" / "w" / "src" / "graph.c").exists(), "稳定文件不受竞态影响"
        assert lane.status_calls == 2, "竞态拍不得跳过前置死进程/重试检查"
        assert set(report) == {"tolerated_walk_races", "race_samples"}
        assert set(sample) == {"path", "at_ns"}


def test_budget_exhaustion_still_freezes():
    with tempfile.TemporaryDirectory(prefix="b8-budget-") as tmp:
        root = Path(tmp)
        lock = build_tree(root)
        machine, lane = FakeMachine(done_after=1), FakeLane()
        case_body._watch(lane, machine, root, {"artifact_budget_bytes": 1}, 60)
        assert machine.freezes == [("artifact_budget_exhausted",
                                    "run directory exceeded artifact_budget_bytes")]
        assert machine.watch_walk["tolerated_walk_races"] == 0
        assert lock.exists(), "无竞态时树保持原样（真实超额路径不走容忍分支）"


def test_non_enoent_fault_propagates():
    with tempfile.TemporaryDirectory(prefix="b8-perm-") as tmp:
        root = Path(tmp)
        lock = build_tree(root)
        machine, lane = FakeMachine(done_after=1), FakeLane()
        raised = None
        with RejectSecondStat(lock):
            try:
                case_body._watch(lane, machine, root, {"artifact_budget_bytes": 1 << 30}, 60)
            except PermissionError as error:
                raised = error
        assert raised is not None and str(lock) in str(raised)
        assert machine.freezes == [] and machine.frozen_ns is None
        assert machine.watch_walk["tolerated_walk_races"] == 0, "权限故障不得计入竞态"
        assert machine.watch_walk["race_samples"] == []


def test_failure_dump_surfaces_walk_races():
    with tempfile.TemporaryDirectory(prefix="b8-dump-") as tmp:
        run_dir = Path(tmp) / "run"
        machine = FakeMachine(done_after=1)
        machine.watch_walk = {"tolerated_walk_races": 1,
                              "race_samples": [{"path": "/x/index.lock", "at_ns": 1}]}
        document = failure_dump.dump_failure(run_dir, RuntimeError("primary"), {"machine": machine})
        assert document["watch_walk"]["tolerated_walk_races"] == 1
        assert document["primary_error"] == "RuntimeError: primary"
        on_disk = json.loads((run_dir / "cleanup.json").read_text(encoding="utf-8"))
        assert on_disk["watch_walk"]["race_samples"][0]["path"] == "/x/index.lock"


def test_report_carries_no_secrets():
    os.environ["B8_SECRET_CANARY"] = "s3cret-value-148"
    try:
        with tempfile.TemporaryDirectory(prefix="b8-leak-") as tmp:
            root = Path(tmp)
            lock = build_tree(root)
            machine, lane = FakeMachine(done_after=1), FakeLane()
            with VanishOnFirstStat(lock):
                case_body._watch(lane, machine, root, {"artifact_budget_bytes": 1 << 30}, 60)
            assert "s3cret-value-148" not in json.dumps(machine.watch_walk)
    finally:
        os.environ.pop("B8_SECRET_CANARY", None)


def run():
    for name, case in sorted({key: value for key, value in globals().items() if key.startswith("test_")}.items()):
        case()
        print("PASS %s" % name)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
