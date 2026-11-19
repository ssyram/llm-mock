"""Illegal submission, concurrent completion, call-kind and real git failure stories."""
import json


def order(lane):
    a, b = "order-a", "order-b"
    tasks = lane.ready()
    lane.check("order:two-ready", len(tasks) >= 2, tasks=tasks)
    first = lane.reserve(a, [tasks[0]["task_id"]])
    second = lane.reserve(b, [tasks[1]["task_id"]])
    left = {row["target"] for row in first["context"]["targets"]}
    right = {row["target"] for row in second["context"]["targets"]}
    lane.check("order:disjoint", not left & right, first=sorted(left), second=sorted(right))
    lane.submit(a)
    lane.submit(b)
    lane.state("complete", expect=1, unchanged=True, name="order:pending")
    sequence = lane.plan["choices"]["finish_order"]
    for actor in sequence:
        lane.finish(actor)
        lane.finish(actor, unchanged=True)
    lane.check("order:finish-order", True, actual=sequence)


def illegal(lane):
    actor = "illegal"
    info = lane.reserve(actor)
    lane.submit(actor)
    members = [{"target": e["target"]} for e in info["context"]["targets"]]
    path = lane.ws / "proof/analysis-state/tasks" / info["batch"] / "submission.json"
    for variant in lane.plan["choices"]["illegal_order"]:
        if variant == "no-submission":
            path.unlink()
        else:
            rows = [] if variant == "empty" else [{"target": "outside::outside"}] if variant == "outside" else [
                {**members[0], "requests": [{"target": "unknown::unknown", "target-type": "callee",
                 "content": "seeded invalid request", "evidence": "input/src/f01.c:1"}]}]
            lane.fixture.write_submission(lane.ws, info["batch"], rows)
        lane.run(lane.commands.child("finish", info["context"]["cwd"]), 1, actor,
                 unchanged=True, name="illegal:" + variant)
        lane.submit(actor)
    lane.run(lane.commands.child("finish", info["context"]["cwd"]), 1, "unbound-actor",
             unchanged=True, name="illegal:identity")
    lane.finish(actor)
    lane.check("illegal:legal-recovery", all(lane.nodes()[e["target"]]["submitted"]
               for e in info["context"]["targets"]), batch=info["batch"])


def callkind(lane):
    actor = "callkind"
    info = lane.reserve(actor, ['SP-TD:["f01::f01"]'])
    entry = info["context"]["targets"][0]
    fixed = entry.get("fixed_callees", [])
    lane.check("callkind:fixed-context", any(r["target"] == "external::malloc" for r in fixed), context=entry)
    lane.submit(actor, requests=[{"target": "external::malloc", "target-type": "callee",
                "content": "cannot revise immutable model", "evidence": "input/src/f01.c:1"}])
    lane.run(lane.commands.child("finish", info["context"]["cwd"]), 1, actor,
             unchanged=True, name="fixed-request")
    lane.submit(actor)
    lane.finish(actor)


def worker(lane, host):
    actor = "worker-failure"
    info = lane.reserve(actor)
    lane.submit(actor)
    hook = lane.ws / ".git/hooks/pre-commit"
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o700)
    lane.finish(actor, expect=1)
    raw = json.loads((lane.ws / "proof/analysis-state/receipts/r001.json").read_text())
    lane.check("worker:raw-not-completed", not raw.get("completed"), raw=raw)
    hook.write_text("#!/bin/sh\nexit 0\n")
    lane.finish(actor)
    lane.check("worker:retry-accepted", all(lane.nodes()[r["target"]]["submitted"]
               for r in info["context"]["targets"]), batch=info["batch"])
    rec = lane.reserve("worker-busy")
    lane.submit("worker-busy")
    host.statuses["worker-busy"] = {"type": "busy"}
    host.confirm = False
    lane.state("recover", rec["batch"], lane.session, expect=1, unchanged=True,
               name="worker:abort-rejected")
    host.confirm = True
    result = json.loads(lane.state("recover", rec["batch"], lane.session).stdout)
    lane.check("worker:abort-confirmed", result.get("dispatch_consumed") is True and
               any(r["method"] == "POST" and r["confirmed"] for r in host.events), result=result)
    lane.check("worker:released", all(not lane.nodes()[e["target"]]["writer"]
               for e in rec["context"]["targets"]), batch=rec["batch"])
