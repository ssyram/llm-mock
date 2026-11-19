"""Process-local N1 adaptation of the committed controller and read-only N0 renderer."""
import json
import os
from pathlib import Path

import analysis_text
from graph_facts import require_graph
from n1_entry import MAIN_PROMPT


def install():
    import checker
    import integration_probe as probe
    import integration_commands as commands
    import normal_segment
    import normal_worker
    import public_contract_review_path as review_path
    import scenario_callgraph_integration as scenario

    plan = json.loads(Path(os.environ["CCV_N1_PLAN"]).read_text())
    original_draft = normal_worker.original.draft
    original_complete = scenario._complete
    original_main = scenario.main_actions
    original_tail = review_path.actions

    def draft(target, node):
        return analysis_text.external_draft(target) if node["kind"] == "external" else original_draft(target, node)

    def record_graph(stage):
        actual = require_graph(checker.graph(), plan)
        path = checker.out() / "n1-graph-evidence.json"
        data = json.loads(path.read_text()) if path.exists() else {}
        data[stage] = actual
        path.write_text(json.dumps(data, indent=2) + "\n")
        return actual

    def complete(view):
        original_complete(view)
        actual = record_graph("completed")
        nodes = probe.nodes()
        for target, node in nodes.items():
            expected = node.get("contract_baseline") is None
            checker.expect(bool(node.get("submitted")) == expected, "N1", "publication", expected,
                           node.get("submitted"), target)
        receipts = checker.graph()["metadata"]["runtime"]["receipts"]
        checker.expect(any(r["kind"] == "external" and r["completed"] for r in receipts),
                       "N1", "ordinary-external", "completed external receipt", receipts, "real provider worker")
        checker.note("n1-complete", {"facts": actual, "accepted_batches": len(receipts)})

    def tail():
        rows = [row for row in original_tail() if row["id"] != "write_review_trigger"]
        for row in rows:
            if row["id"] == "write_goal":
                row["emit"] = lambda view: [("write", {"filePath": str(checker.ws() / "proof/nl-analysis/goal.md"),
                    "content": analysis_text.goal(checker.functions(), record_graph("synthesis"))})]
            elif row["id"] == "tr_transform":
                def exit_check(view):
                    review_path._check_transform(view)
                    root = checker.memo("root")
                    receipt = {"scenario": "N1-real-source", "source": "current-native-oc-fsm",
                        "root": root, "state": "V_TRANSFORM", "transition": checker.has_success(
                            root, "main", "V_A_SYNTH", "V_TRANSFORM"), "graph": record_graph("exit"),
                        "soft_reviews": review_path._soft_review_count(), "generator": plan["generator"],
                        "seed": plan["seed"], "source_sha256": plan["source_sha256"]}
                    (checker.out() / "analysis-exit.json").write_text(json.dumps(receipt, indent=2) + "\n")
                    checker.set_status(phase="endpoint", t="N1", detail="real representative graph SYNTH exit accepted")

                row["check"] = exit_check
        return rows

    def main_actions(view):
        rows = original_main(view)
        for row in rows:
            if row["id"] == "read_products":
                row["emit"] = lambda view: [
                    ("read", {"filePath": str(checker.ws() / "proof/nl-analysis/functions.json")}),
                    ("bash", {"command": commands.state("get-callgraph-info")})]
            elif row["id"] == "tr_loop":
                row["check"] = lambda view: record_graph("initialized")
        return rows

    scenario.MAIN_PROMPT = MAIN_PROMPT
    scenario.prior._intent_text = lambda: analysis_text.intent(checker.functions())
    normal_worker.original.member = analysis_text.member
    normal_worker.original.draft = draft
    scenario._complete = complete
    scenario.main_actions = main_actions
    review_path.actions = tail
