#!/usr/bin/env python3
"""Seeded decisions only: no wall clock or host-derived random choices."""
import argparse
import json
import random
import sys

VERSION = "ccv-fuzz/2"
AXES = ("graph", "order", "requests", "versions", "callkind", "illegal", "worker")


def target(name):
    return f"{name}::{name}"


def plan_for(axis, seed, nodes=16):
    rng = random.Random(f"{VERSION}:{axis}:{seed}:{nodes}")
    names = [f"f{i:02}" for i in range(1, nodes + 1)]
    edges = {name: set() for name in names}
    for i, name in enumerate(names):
        if i + 2 < nodes:
            edges[name].add(names[i + 2])
        for j in range(i + 3, min(nodes, i + 7)):
            if rng.random() < 0.28:
                edges[name].add(names[j])
    pair = rng.choice([(nodes - 4, nodes - 2), (nodes - 3, nodes - 1)])
    if axis == "graph":
        edges[names[pair[0]]].add(names[pair[1]])
        edges[names[pair[1]]].add(names[pair[0]])
    externals = ["provider", "malloc"] if axis == "callkind" else []
    if externals:
        edges[names[0]].update(externals)
    graph = {"targets": names, "externals": externals,
             "edges": {k: sorted(v) for k, v in edges.items() if v},
             "node_count": nodes + len(externals), "edge_count": sum(map(len, edges.values()))}
    events = [{"op": "build"}, {"op": "premature"}]
    if axis in ("order", "illegal", "worker", "callkind"):
        events.append({"op": axis})
    events.append({"op": "drain"})
    if axis in ("graph", "requests", "versions"):
        events += [{"op": axis}, {"op": "drain"}]
    events.append({"op": "final"})
    for i, event in enumerate(events):
        event["id"] = f"e{i:02}-{event['op']}"
    required = {"graph": ["graph:initial-scc", "graph:added-edge", "graph:new-scc"],
                "order": ["order:disjoint", "order:finish-order", "finish:unpolluted"],
                "requests": ["requests:registered", "requests:claimed", "requests:revised"],
                "versions": ["versions:old-noop", "versions:new-writer", "versions:new-accepted"],
                "callkind": ["callkind:fixed-context", "fixed-request:unpolluted", "callkind:external"],
                "illegal": ["illegal:empty:unpolluted", "illegal:outside:unpolluted",
                            "illegal:unknown-request:unpolluted", "illegal:no-submission:unpolluted",
                            "illegal:identity:unpolluted", "illegal:legal-recovery"],
                "worker": ["worker:raw-not-completed", "worker:retry-accepted",
                           "worker:abort-rejected:unpolluted", "worker:abort-confirmed", "worker:released"]}
    return {"generator": VERSION, "axis": axis, "seed": seed, "graph": graph,
            "choices": {"finish_order": rng.sample(["order-a", "order-b"], 2),
                        "illegal_order": rng.sample(["empty", "outside", "unknown-request", "no-submission"], 4),
                        "roles": rng.sample(["caller", "callee"], 2),
                        "revision_target": target(names[rng.choice((0, 1))]),
                        "merge_pair": [target(names[0]), target(names[2])]},
            "required_assertions": required[axis] + ["terminal:complete", "terminal:no-writers:exit"],
            "budgets": {"max_batches": nodes * 4 + 16, "wall_s": 1200}, "events": events}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--axis", choices=AXES, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--nodes", type=int, choices=(8, 16, 32), default=16)
    parser.add_argument("--out", default="-")
    args = parser.parse_args()
    text = json.dumps(plan_for(args.axis, args.seed, args.nodes), ensure_ascii=False, indent=2) + "\n"
    if args.out == "-":
        sys.stdout.write(text)
    else:
        with open(args.out, "x", encoding="utf-8") as stream:
            stream.write(text)


if __name__ == "__main__":
    main()
