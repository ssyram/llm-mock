"""rework 负测的合成 records/state 桩（从 test_rework_negative.py 按自然缝提取）。

record＝计时字段齐形的 worker record 工厂；bridge_fixture＝entries 桥边界
检查的三态输入；synthetic_state/machine_stub＝phase 义务与计时完整性检查
所需的最小真实形状载体。不含断言。
"""
from types import SimpleNamespace

from pathlib import Path  # noqa: E402

from cca_bench import owned_processes  # noqa: E402
from cca_bench.native_lane import LaneProcess  # noqa: E402
from cca_bench.suites import mock_plan  # noqa: E402
from cca_bench.suites.mock_lane import Lane  # noqa: E402
from pilot.graph_spec import build_graph  # noqa: E402


def record(label, phase, targets, **extra):
    base = {"logical_task_tag": label, "phase": phase, "targets": targets, "session": "ses-" + label,
            "first_request_ns": 100, "terminal_ns": 5000, "submit_start_ns": 900,
            "wait_planned_ns": 600_000_000, "wait_start_ns": 2000, "wait_end_ns": 2600,
            "wait_actual_mono_ns": 600_000_000, "terminal_outcome": "accepted"}
    base.update(extra)
    return base


def bridge_fixture(first_request):
    deltas = SimpleNamespace(bridge_state="fired",
                             bridge_records=[{"label": "L0", "granted": True, "record": {}}])
    bridge_worker = record("bw", "analysis", ["c2"], delta={"label": "L0"},
                           submit_start_ns=1000, terminal_ns=9000)
    u_worker = record("uw", "analysis", ["u0"], first_request_ns=first_request)
    return build_graph("entries", 1, 10), deltas, [bridge_worker, u_worker]


def synthetic_state():
    return {"nodes": {"n1": {"kind": "function", "classification": "active"},
                      "n2": {"kind": "function", "classification": "active"},
                      "d3": {"kind": "function", "classification": "active"},
                      "x9": {"kind": "function", "classification": "extern"}},
            "raw_edges": {"e1": {"caller": "n1", "callee": "n2"}},
            "entries": [{"id": "n1"}],
            "tasks": {},
            "accepted": {"analysis": {"n1": {}}, "eqclass": {"n1": {}},
                         "analysis_final": {"f": {}}, "eqclass_final": {"f": {}},
                         "analysis_pre": {}, "eqclass_pre": {}}}


def machine_stub(records):
    return SimpleNamespace(
        workers=SimpleNamespace(records=lambda: records, attempts={}),
        faults=[], ledger=SimpleNamespace(counts={}),
        main=SimpleNamespace(stats={"timeline": {"analysis_final_gate_ns": 1, "eqclass_final_gate_ns": 1},
                                    "reserves": [], "inflight_peak": 0}))

def make_lane(tmp):
    tools = mock_plan.binaries()
    lane = Lane("neg-lane", Path(tmp) / "l", Path(tmp) / "l" / "w", tools, 2, 4)
    (Path(tmp) / "l").mkdir(parents=True, exist_ok=True)
    (Path(tmp) / "l" / "logs").mkdir(parents=True, exist_ok=True)
    process = LaneProcess("fsm", ["sleep", "300"], {}, Path(tmp),
                          Path(tmp) / "l" / "logs" / "fsm.out", Path(tmp) / "l" / "logs" / "fsm.err")
    lane.processes["fsm"] = process
    lane.births["fsm"] = {"pid": process.process.pid,
                          "birth": owned_processes.record(Path(tmp) / "l", "fsm", process.process.pid)}
    return lane
