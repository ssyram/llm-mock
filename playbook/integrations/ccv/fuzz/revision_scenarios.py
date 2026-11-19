"""Live graph mutation, request claim/closure, and stale writer recovery."""
import json


def demand(target, role, seed):
    return {"target": target, "target-type": role, "content": f"seed-{seed}-{role}-revision",
            "evidence": "input/src/f01.c:1"}


def graph(lane):
    receipts = lane.graph()["metadata"]["runtime"]["receipts"]
    lane.check("graph:initial-scc", any(row["kind"] == "SCC" and row.get("completed") for row in receipts))
    first, second = lane.plan["choices"]["merge_pair"]
    proposal = {"owner": second, "contribution": {"extra_callees": [first],
                "registered_keys": [], "triggered_keys": []},
                "evidence": "seeded callback closes real cycle",
                "callsite": {"file": "input/src/f03.c", "function": second, "call": "callback"}}
    lane.direct(first, proposals=[proposal])
    lane.check("graph:added-edge", first in lane.nodes()[second]["callees"], owner=second, callee=first)
    tasks = lane.ready()
    lane.check("graph:new-scc", any(row["kind"] == "SCC" and
               {first, second}.issubset(row["targets"]) for row in tasks), tasks=tasks)


def requests(lane):
    source, target = "f01::f01", "f03::f03"
    before = lane.nodes()[target]["submitted"]["receipt_id"]
    roles = lane.plan["choices"]["roles"]
    demands = [demand(target, role, lane.plan["seed"]) for role in roles]
    lane.direct(source, requests=demands)
    rows = list(lane.nodes()[target]["requests"].values())
    lane.check("requests:registered", {r["target_type"] for r in rows} == set(roles) and
               {r["content"] for r in rows} == {r["content"] for r in demands}, requests=rows)
    kind = "SP-TD" if roles[0] == "callee" else "WP-BU"
    tasks = lane.ready()
    chosen = next(row for row in tasks if row["kind"] == kind and target in row["targets"])
    info = lane.reserve("revision", [chosen["task_id"]])
    entry = next(e for e in info["context"]["targets"] if e["target"] == target)
    lane.check("requests:claimed", len(entry["requests"]) == 1 and
               entry["requests"][0]["claimed_by"] == info["batch"], context=entry)
    lane.submit("revision")
    lane.finish("revision")
    node = lane.nodes()[target]
    lane.check("requests:revised", node["submitted"]["receipt_id"] != before and
               len(node["requests"]) == 1, before=before, node=node)


def versions(lane, host):
    target = lane.plan["choices"]["revision_target"]
    prior = lane.nodes()[target]["submitted"]["receipt_id"]
    lane.direct(target, requests=[demand(target, "callee", lane.plan["seed"])])
    task = next(row["task_id"] for row in lane.ready() if target in row["targets"])
    old = lane.reserve("stale-old", [task])
    lane.submit("stale-old")
    host.statuses["stale-old"] = {"type": "idle"}
    lane.state("recover", old["batch"], lane.session)
    new = lane.reserve("fresh-new", [task])
    lane.submit("fresh-new")
    path = lane.ws / lane.nodes()[target]["output"]
    text = path.read_bytes()
    index = lane.git("ls-files", "-s")
    result = lane.finish("stale-old", unchanged=True)
    lane.check("versions:old-noop", "任务已重新派遣，请停止" in result.stdout and
               path.read_bytes() == text and lane.git("ls-files", "-s") == index, stdout=result.stdout)
    lane.check("versions:new-writer", lane.nodes()[target]["writer"]["batch_id"] == new["batch"], target=target)
    lane.finish("fresh-new")
    lane.check("versions:new-accepted", lane.nodes()[target]["submitted"]["receipt_id"] != prior,
               prior=prior, current=lane.nodes()[target]["submitted"])
