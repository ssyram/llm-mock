"""Pilot 纯规格构造：pilot_level / pilot_budgets / reply 挂载命令（从
case_body 按责任拆出，无运行副作用）。"""
from dataclasses import replace

from cca_bench.scenarios import LEVELS

GIB = 1 << 30


def pilot_level(workers, batch, max_new_nodes):
    return replace(LEVELS["mock-0"], name="pilot-148", para=workers, max_in_one_batch=batch,
                   delta_p=0.5, new_node_cap=1, new_edge_cap=1, retract_edge_cap=0,
                   node_budget_frac=1.0, edge_budget_frac=1.0)


def pilot_budgets(level, nodes, edges, deadline_s, max_new_nodes, max_new_facts):
    tasks = 2 * (nodes // level.max_in_one_batch + 8) + max_new_nodes + 16
    return {"deadline_s": deadline_s, "max_requests": tasks * 40 + 400, "max_worker_steps": tasks * 40 + 400,
            "max_new_nodes": max_new_nodes, "max_new_facts": max_new_facts,
            "memory_budget_bytes": 12 * GIB, "artifact_budget_bytes": max(2 * GIB, nodes * 2 * (1 << 20)),
            "min_free_disk_bytes": 5 * GIB, "sample_interval_ns": 2_000_000_000}
