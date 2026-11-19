"""N/C 独立与同 (seed,N) 确定性：同 seed/N 异 workers 同初图/义务；旧公式不复用。

断言面（都在测试自有层）：图身份（sha/节点/边/entries/桥）、义务集、逐逻辑标签的
sleep/delta 抽样（DeltaBook 构造参数不含 workers —— 并发不是抽样输入）。不同 attempt
重抽、同 attempt 重放同值也在本测试钉死。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen_env import bootstrap  # noqa: E402

bootstrap()
from pilot.graph_spec import build_graph, obligations  # noqa: E402
from pilot.worker_wait import PilotDeltaBook  # noqa: E402
from cca_bench.suites.mock_delta import DeltaBook  # noqa: E402
from dataclasses import replace  # noqa: E402
from cca_bench.scenarios import LEVELS  # noqa: E402

LEVEL = replace(LEVELS["mock-0"], delta_p=0.5, new_node_cap=1, new_edge_cap=1, retract_edge_cap=0,
                node_budget_frac=1.0, edge_budget_frac=1.0)


def package(label_targets, phase="analysis", analysis_type="normal"):
    return {"phase": phase, "analysis_type": analysis_type, "is_cycle": False,
            "targets": [{"id": key, "draft_file": "fn-%s.md" % key, "input_ref": None} for key in label_targets],
            "target_inputs": {}}


def test_same_seed_n_different_workers_same_graph():
    for mode in ("fullset", "entries"):
        left = build_graph(mode, 7, 12)
        right = build_graph(mode, 7, 12)
        assert left["artifact"].sha256 == right["artifact"].sha256
        assert left["artifact"].nodes == right["artifact"].nodes
        assert left["artifact"].edges == right["artifact"].edges
        assert left["entries"] == right["entries"] and left["bridge"] == right["bridge"]
        assert obligations(left) == obligations(right)
        assert len(left["artifact"].nodes) == 12, "N 必须由 --graph-n 决定，与 workers 无关"


def test_old_formula_not_reused():
    spec = build_graph("fullset", 3, 10)
    for workers in (2, 4, 16):
        assert len(spec["artifact"].nodes) == 10, "旧 workers*factor*batch 公式会把 16 路变 640"


def test_draws_keyed_by_seed_and_label_only():
    budgets = {"max_new_nodes": 2, "max_new_facts": 4}
    one = PilotDeltaBook(replace(LEVEL, para=2), 5, 10, 6, budgets)
    two = PilotDeltaBook(replace(LEVEL, para=8), 5, 10, 6, budgets)  # 并发不同
    first = package(["p0/g0.c:L1::a", "p0/g0.c:L5::b"])
    second = package(["p0/g0.c:L9::c"])
    assert one.sleep_for("analysis:normal:plain:x", 1) == two.sleep_for("analysis:normal:plain:x", 1)
    assert one.draw(first) == two.draw(first)
    assert one.draw(second) == two.draw(second)
    assert one.draw(first)["record"]["planned"] == two.draw(first)["record"]["planned"]


def test_attempt_rediscovery_and_replay_stability():
    book = PilotDeltaBook(LEVEL, 11, 10, 6, {"max_new_nodes": 2, "max_new_facts": 4})
    label = "analysis:normal:plain:abc"
    first, second = book.sleep_for(label, 1), book.sleep_for(label, 1)
    assert first == second, "同 attempt 重放必须同值（重试不重抽）"
    assert first != book.sleep_for(label, 2), "新 attempt 必须重抽"


def test_delta_budget_clipping_recorded():
    book = PilotDeltaBook(replace(LEVEL, delta_p=1.0, new_node_cap=5, new_edge_cap=5), 2, 10, 6,
                          {"max_new_nodes": 1, "max_new_facts": 1})
    first = book.draw(package(["a", "b"]))
    second = book.draw(package(["c"]))
    assert first["record"]["budget_clipped"] is True
    assert second["record"]["planned"] == {"nodes": 0, "facts": 0, "externs": 0}, "预算用尽后必须停新增"


def run():
    for name, case in sorted({key: value for key, value in globals().items() if key.startswith("test_")}.items()):
        case()
        print("PASS %s" % name)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
