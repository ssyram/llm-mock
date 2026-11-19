#!/usr/bin/env python3
"""Keep current workers/gates; stop immediately after the genuine SYNTH exit."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(os.environ["CCV_FUZZ_SNAPSHOT"]) / "tests/mocker"))
import checker
import integration_playbook_segment as segment
import public_contract_review_path as review_path
import scenario_callgraph_integration as scenario
import normal_worker

original_actions = review_path.actions


def actions():
    rows = original_actions()
    end = next(i for i, row in enumerate(rows) if row["id"] == "tr_transform")
    rows = rows[:end + 1]
    check = rows[-1]["check"]

    def analysis_exit(view):
        check(view)
        root = checker.memo("root")
        event = checker.has_success(root, "main", "V_A_SYNTH", "V_TRANSFORM")
        receipt = {"source": "current-native-oc-fsm", "root": root,
                   "state": "V_TRANSFORM", "transition": event,
                   "soft_reviews": review_path._soft_review_count()}
        (checker.out() / "analysis-exit.json").write_text(json.dumps(receipt, indent=2) + "\n")
        checker.set_status(phase="endpoint", t="CG", detail="genuine SYNTH exit accepted; no downstream work")

    rows[-1]["check"] = analysis_exit
    return rows


review_path.actions = actions
scenario.integration_worker.run = normal_worker.run
scenario.recovery.actions = lambda reserve: []
scenario.MAIN_PROMPT = scenario.prior.MAIN_PROMPT
if __name__ == "__main__":
    raise SystemExit(segment.main())
