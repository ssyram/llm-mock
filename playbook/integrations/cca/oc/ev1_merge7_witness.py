"""EV1 独立 merge7 SCC witness（从 ev1_task_targets 按责任拆出）。

"""


def merge7_witness(results, seven_ids):
    """Independent SCC witness from real query rows (callgraph/edge outputs).

    Builds a directed graph over seven_ids from any result rows carrying
    caller/callee edges, then checks the seven ids form ONE SCC via
    reachability. Returns {"scc_size": n, "one_scc": bool, "edges": m} or
    {"one_scc": False, "reason": ...} when the rows carry insufficient edge
    evidence -- never a fabricated pass."""
    edges = set()
    for row in results if isinstance(results, list) else []:
        if not isinstance(row, dict):
            continue
        for key in ("edges", "callers", "callees", "caller_edges", "callee_edges"):
            for edge in row.get(key) or []:
                if isinstance(edge, dict):
                    pair = (edge.get("caller"), edge.get("callee"))
                    if all(pair):
                        edges.add(pair)
                elif isinstance(edge, str) and "->" in edge:
                    a, _, b = edge.partition("->")
                    edges.add((a.strip(), b.strip()))
    graph = {i: set() for i in seven_ids}
    internal = [(a, b) for a, b in edges if a in graph and b in graph]
    for a, b in internal:
        graph[a].add(b)
    if not internal:
        return {"one_scc": False, "reason": "no internal edges among the seven ids in query rows", "edges": len(edges)}

    def reach(start):
        seen, stack = set(), [start]
        while stack:
            node = stack.pop()
            for nxt in graph.get(node, ()):
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        return seen

    forward, backward = reach(seven_ids[0]), reach(seven_ids[0])
    reverse = {i: set() for i in seven_ids}
    for a, bs in graph.items():
        for b in bs:
            reverse[b].add(a)
    state = {"rev": reverse}
    def reach_rev(start):
        seen, stack = set(), [start]
        while stack:
            node = stack.pop()
            for nxt in state["rev"].get(node, ()):
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        return seen
    scc = forward & reach_rev(seven_ids[0]) | {seven_ids[0]}
    return {"one_scc": scc == set(seven_ids), "scc_size": len(scc),
            "scc_members": sorted(scc), "edges": len(edges), "internal_edges": len(internal)}
