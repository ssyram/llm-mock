#!/usr/bin/env python3
"""Independent merge-SCC witness from REAL callgraph receipts.

Consumes receipts exactly as the scripted provider saw them: result_ref
envelopes are followed with sha256 verification; caller/callee pages are
aggregated per (function, direction) and coverage is proven against each
response's reported total before any SCC claim. Missing or partial evidence
yields coverage_complete=false -- never a fabricated pass.
"""
import hashlib
import json
from pathlib import Path


def resolve_documents(rows):
    """Follow result_ref envelopes (sha256-verified) to their full documents."""
    out = []
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        ref = row.get("result_ref")
        if isinstance(ref, dict) and ref.get("path"):
            data = Path(ref["path"]).read_bytes()
            if hashlib.sha256(data).hexdigest() != ref.get("sha256"):
                raise ValueError(f"result_ref sha256 mismatch: {ref['path']}")
            out.append(json.loads(data))
        else:
            out.append(row)
    return out


def collect_edges(documents):
    """Aggregate callgraph edges; complete only when every queried subject's
    pages cover its reported *_total (pagination followed to the end)."""
    edges, subjects, incomplete = set(), {}, []
    for row in documents:
        if not (isinstance(row, dict) and row.get("direction") in ("callers", "callees")
                and isinstance(row.get("function"), dict) and row["function"].get("id")):
            continue
        key = (row["function"]["id"], row["direction"])
        state = subjects.setdefault(key, {"total": None, "seen": set()})
        state["total"] = row.get(row["direction"] + "_total", state["total"])
        for edge in row.get("caller_edges" if row["direction"] == "callers" else "callee_edges") or []:
            pair = (edge.get("caller"), edge.get("callee"))
            if all(pair):
                edges.add(pair)
                state["seen"].add(pair[0] if row["direction"] == "callers" else pair[1])
    for (fid, direction), state in sorted(subjects.items()):
        if state["total"] is None or len(state["seen"]) < state["total"]:
            incomplete.append({"function": fid, "direction": direction,
                               "seen": len(state["seen"]), "total": state["total"]})
    return edges, subjects, incomplete


def scc_sizes(edges, ids):
    """Independent SCC partition sizes over ids (forward/backward reachability)."""
    graph = {i: set() for i in ids}
    for a, b in edges:
        if a in graph and b in graph:
            graph[a].add(b)
    reverse = {i: set() for i in ids}
    for a, targets in graph.items():
        for b in targets:
            reverse[b].add(a)

    def reach(adjacency, start):
        seen, stack = set(), [start]
        while stack:
            node = stack.pop()
            for nxt in adjacency.get(node, ()):
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        return seen

    left, sizes = set(ids), []
    while left:
        start = next(iter(left))
        component = (reach(graph, start) & reach(reverse, start)) | {start}
        sizes.append(len(component))
        left -= component
    return sorted(sizes)


def segment_documents(rows, boundary_ops):
    """Split ordered receipts at operation receipts (the two update boundaries);
    a document with no boundary seen yet belongs to the FIRST segment."""
    segments = [[] for _ in boundary_ops] + [[]]
    index = 0
    for document in resolve_documents(rows):
        for position, operation in enumerate(boundary_ops):
            if isinstance(document, dict) and document.get("operation") == operation:
                index = position + 1
        segments[index].append(document)
    return segments


def _segment_edges(documents):
    edges, subjects, incomplete = collect_edges(documents)
    source = "callgraph-queries" if subjects else None
    if not subjects:
        for document in documents:
            raw = document.get("raw_edges") if isinstance(document, dict) else None
            if isinstance(raw, list) and raw and all(isinstance(e, dict) and e.get("caller") and e.get("callee") for e in raw):
                edges = {(e["caller"], e["callee"]) for e in raw}
                source = "init-raw-edges"
                break
    return edges, source, subjects, incomplete


def progression(rows, seven_ids, boundary_ops=("ev1-add-a", "ev1-add-b")):
    """t0/t1/t2 merge witness; the final segment must be ONE covered 7-member SCC."""
    report = {"seven_ids": sorted(seven_ids), "segments": []}
    for documents in segment_documents(rows, boundary_ops):
        edges, source, subjects, incomplete = _segment_edges(documents)
        report["segments"].append({
            "source": source, "edges": len(edges),
            "scc_sizes": scc_sizes(edges, seven_ids) if edges else [],
            "coverage_complete": bool(subjects) and not incomplete,
            "incomplete": incomplete})
    final = report["segments"][-1]
    report["one_scc_seven_at_merge"] = final["scc_sizes"] == [7] and final["coverage_complete"]
    return report
