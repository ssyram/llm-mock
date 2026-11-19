"""Measure the production graph and compare it to calls actually emitted into N1 C."""
from collections import Counter


def short(target):
    return target.rsplit("::", 1)[-1]


def facts(graph):
    from _analysis_graph import components
    from _analysis_package import runtime_nodes
    nodes = runtime_nodes(graph)
    internal = sorted(short(t) for t, n in nodes.items() if n["kind"] == "fn")
    external = sorted(short(t) for t, n in nodes.items() if n["kind"] == "external")
    fixed = sorted(short(t) for t, n in nodes.items() if n.get("contract_baseline"))
    edges = sorted([short(t), short(c)] for t, n in nodes.items() for c in n["callees"])
    kinds = Counter("internal" if nodes[c]["kind"] == "fn" else
                    "fixed" if nodes[c].get("contract_baseline") else "external"
                    for n in nodes.values() for c in n["callees"])
    return {"functions": internal, "externals": external, "fixed": fixed, "edges": edges,
            "fn_count": len(internal), "node_count": len(nodes), "edge_count": len(edges),
            "callkind_edges": dict(kinds),
            "scc": sorted(sorted(short(t) for t in component) for component in components(graph) if len(component) > 1)}


def require_graph(graph, plan):
    actual = facts(graph)
    for key in ("functions", "externals", "fixed", "edges", "scc"):
        if actual[key] != plan[key]:
            raise AssertionError(f"real Clight graph {key} mismatch: actual={actual[key]} expected={plan[key]}")
    return actual
