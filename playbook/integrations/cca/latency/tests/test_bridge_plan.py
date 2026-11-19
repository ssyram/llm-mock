"""桥边计划：确定性、恰好一次、预算不足显式 refused、非指定任务不受桥影响。

桥不靠随机碰撞：PilotDeltaBook 把桥边写入首个含桥 caller 的合法 analysis 任务 findings
并计数预算；未触发/预算拒绝都以状态暴露，case body 判违规。
"""
import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen_env import bootstrap  # noqa: E402

bootstrap()
from pilot.graph_spec import build_graph  # noqa: E402
from pilot.worker_wait import PilotDeltaBook  # noqa: E402
from cca_bench.scenarios import LEVELS  # noqa: E402

LEVEL = replace(LEVELS["mock-0"], delta_p=0.0, new_node_cap=0, new_edge_cap=0, retract_edge_cap=0,
                node_budget_frac=1.0, edge_budget_frac=1.0)


def book(bridge, budget_facts=4, seed=1, nodes=None, edges=None):
    spec = build_graph("entries", seed, 12)
    return PilotDeltaBook(LEVEL, seed, len(nodes or spec["artifact"].nodes),
                          len(edges or spec["artifact"].edges),
                          {"max_new_nodes": 2, "max_new_facts": budget_facts}, bridge=bridge), spec


def package(target_ids, analysis_type="normal", phase="analysis"):
    return {"phase": phase, "analysis_type": analysis_type, "is_cycle": False,
            "targets": [{"id": key, "draft_file": "fn.md"} for key in target_ids], "target_inputs": {}}


BRIDGE = {"caller_id": "p0/g0.c:L9::c2", "callee_id": "p0/g0.c:L21::u0",
          "reason": "pilot bridge: closure member -> initially unreachable same-scope subgraph"}


def test_bridge_fires_exactly_once_on_first_eligible():
    flights, spec = book(BRIDGE)
    other = flights.draw(package(["zz-other"]))
    assert flights.bridge_state == "pending" and not other["findings"]["edges"]
    hit = flights.draw(package(["p0/g0.c:L9::c2", "another"]))
    edges = hit["findings"]["edges"]
    assert any(edge["caller"] == BRIDGE["caller_id"] and edge["callee"] == BRIDGE["callee_id"] for edge in edges)
    assert flights.bridge_state == "fired" and len(flights.bridge_records) == 1
    again = flights.draw(package(["p0/g0.c:L9::c2"]))
    assert not any(edge["callee"] == BRIDGE["callee_id"] for edge in again["findings"]["edges"]), "桥只许一次"
    assert len(flights.bridge_records) == 1


def test_bridge_order_independent_and_seed_stable():
    for seed in (1, 2, 3):
        first, _ = book(BRIDGE, seed=seed)
        second, _ = book(BRIDGE, seed=seed)
        sequence = [package(["noise%d" % index]) for index in range(3)] + [package([BRIDGE["caller_id"]])]
        for a, b in zip(sequence, sequence):
            first.draw(a), second.draw(b)
        assert first.bridge_state == second.bridge_state == "fired"
        assert [row["label"] for row in first.bridge_records] == [row["label"] for row in second.bridge_records]


def test_bridge_budget_refusal_is_explicit():
    starved, _ = book(BRIDGE, budget_facts=0)
    outcome = starved.draw(package([BRIDGE["caller_id"]]))
    assert starved.bridge_state == "refused-no-budget"
    assert not outcome["findings"]["edges"], "预算不足不得静默塞边"
    assert starved.bridge_records[0]["granted"] is False


def test_bridge_ignores_ineligible_packages():
    flights, _ = book(BRIDGE)
    assert flights.draw(package([BRIDGE["caller_id"]], analysis_type="extern"))["record"]["triggered"] is False
    assert flights.draw(package([BRIDGE["caller_id"]], phase="eqclass"))["record"]["triggered"] is False
    assert flights.bridge_state == "pending", "非 normal/非 analysis 不得触发桥"
    final = flights.draw(package([BRIDGE["caller_id"]]))
    assert flights.bridge_state == "fired", "合法 normal analysis 任务仍要触发桥"
    assert any(edge["callee"] == BRIDGE["callee_id"] for edge in final["findings"]["edges"])


def run():
    for name, case in sorted({key: value for key, value in globals().items() if key.startswith("test_")}.items()):
        case()
        print("PASS %s" % name)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
