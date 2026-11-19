"""Actual CLI calls, graph snapshots, bounded dispatch and receipt assertions."""
import hashlib
import json
import os
from pathlib import Path
import subprocess


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


class LaneRuntime:
    def __init__(self, native, plan, out, fixture, commands):
        self.native, self.plan, self.out = native, plan, out
        self.fixture, self.commands = fixture, commands
        self.ws = out / "ws"
        self.ws.mkdir()
        self.session = f"fz-{plan['axis']}-{plan['seed']}"
        self.native.enter(self.session)
        self.log = (out / "events.jsonl").open("x")
        self.ctx, self.assertions, self.calls = {}, [], []
        self.event, self.batches = None, 0

    def note(self, **row):
        self.log.write(json.dumps({"event": self.event, **row}, ensure_ascii=False, default=str) + "\n")
        self.log.flush()

    def check(self, name, ok, **detail):
        row = {"id": name, "passed": bool(ok), "event": self.event, **detail}
        self.assertions.append(row)
        self.note(assertion=row)
        if not ok:
            raise AssertionError(f"{name}: {detail}")

    def graph(self):
        return self.fixture.load(self.ws)

    def nodes(self):
        return self.fixture.runtime_nodes(self.graph())

    def business(self):
        receipts = self.ws / "proof/analysis-state/receipts"
        return {"graph": digest(self.graph()), "head": self.git("rev-parse", "HEAD"),
                "receipts": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in receipts.glob("*.json")}}

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.ws, text=True).strip()

    def run(self, command, expect, actor="main", unchanged=False, name="cli"):
        before = self.business() if unchanged else None
        result = self.native.execute(command, self.ws, self.session, actor)
        self.calls.append({"event": self.event, "command": command, "expect": expect,
                           "actual": result.returncode})
        self.note(command=command, actor=actor, expect=expect, rc=result.returncode,
                  stdout=result.stdout, stderr=result.stderr)
        if expect is not None:
            self.check(name + ":exit", result.returncode == expect, expected=expect, actual=result.returncode)
        if unchanged:
            self.check(name + ":unpolluted", self.business() == before, before=before, after=self.business())
        return result

    def state(self, *args, expect=0, **kwargs):
        return self.run(self.commands.state(*args), expect, **kwargs)

    def ready(self):
        return json.loads(self.state("get-next", self.session, "main").stdout)["tasks"]

    def reserve(self, actor, tasks=None, consume=True):
        tasks = tasks or [self.ready()[0]["task_id"]]
        value = json.loads(self.state("get-next", "--reserve", json.dumps([tasks]), self.session, "main").stdout)
        self.check("dispatch:one-batch", len(value["batches"]) == 1, batches=value["batches"])
        batch = value["batches"][0]["batch_id"]
        if consume:
            self.check("dispatch:bound", self.native.consume(self.session, actor) == batch, actor=actor, batch=batch)
        context = json.loads(self.state("get-task-context", batch).stdout)
        self.ctx[actor] = {"batch": batch, "context": context}
        self.batches += 1
        self.note(dispatch={"actor": actor, "batch": batch, "kind": context["kind"],
                            "targets": context["targets"]})
        return self.ctx[actor]

    def submit(self, actor, requests=(), proposals=()):
        info = self.ctx[actor]
        context = info["context"]
        if context["kind"] == "SCC":
            path = self.ws / context["shared_output"]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(self.fixture.scc_draft())
        else:
            for entry in context["targets"]:
                self.fixture.write_draft(self.ws, entry["target"])
        members = [{"target": e["target"], "requests": list(requests) if i == 0 else [],
                    "edge_proposals": list(proposals) if i == 0 else []}
                   for i, e in enumerate(context["targets"])]
        self.fixture.write_submission(self.ws, info["batch"], members)
        self.note(submission={"actor": actor, "members": members})

    def finish(self, actor, expect=0, unchanged=False):
        info = self.ctx[actor]
        return self.run(self.commands.child("finish", info["context"]["cwd"]), expect,
                        actor=actor, unchanged=unchanged, name="finish")

    def direct(self, source, requests=(), proposals=(), expect=0, unchanged=False):
        self.fixture.write_draft(self.ws, source)
        self.fixture.write_submission_main(self.ws, [{"target": source, "requests": list(requests),
                                                      "edge_proposals": list(proposals)}])
        return self.state("submit-direct", "--submit", self.session, "main", source,
                          expect=expect, unchanged=unchanged, name="direct")

    def drain(self):
        for index in range(self.plan["budgets"]["max_batches"]):
            payload = json.loads(self.state("get-next", self.session, "main").stdout)
            if payload.get("complete"):
                self.check("drain:complete", True, batches=index)
                return
            self.check("drain:ready", bool(payload["tasks"]), payload=payload)
            actor = f"drain-{self.event}-{index}"
            self.reserve(actor, [payload["tasks"][0]["task_id"]])
            self.submit(actor)
            self.finish(actor)
        raise TimeoutError("drain batch budget exhausted")

    def final(self):
        result = json.loads(self.state("complete").stdout)
        self.check("terminal:complete", result.get("complete") is True, result=result)
        self.state("no-live-writers", name="terminal:no-writers")
        graph = self.graph()
        receipts = graph["metadata"]["runtime"]["receipts"]
        completed = [row for row in receipts if row.get("completed")]
        self.check("terminal:receipts", bool(completed), count=len(completed))
        for row in completed:
            self.state("query-receipt", row["receipt_id"], name="receipt:query")
        for target, node in self.nodes().items():
            if node.get("contract_baseline"):
                self.check("fixed:no-publication", node.get("submitted") is None, target=target)
            else:
                self.check("terminal:submitted", bool(node.get("submitted")), target=target)
            self.check("terminal:no-requests", not node.get("requests"), target=target)
