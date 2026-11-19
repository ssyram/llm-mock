#!/usr/bin/env python3
"""Hermetic checks for the extracted offline runner prompt transaction."""
import json
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace

from ev1_runner_loop_prompt import make_runner_prompt
from ev1_scenario_helpers import StepRejected


class PromptTransactionTest(unittest.TestCase):
    def setUp(self):
        self.fixture = SimpleNamespace(workspace=Path("/isolated/workspace"), consume=lambda sid: "task-a")
        self.observed = {"events": [], "gates": [], "claims": [], "agents": [], "calls": [{
            "messages": [{"role": "tool", "content": json.dumps({"batches": [{
                "task_id": "task-a", "task_dir": "/isolated/task-a", "cwd": "/isolated/workspace"
            }]})}], "tools": []
        }]}
        self.child_tx, self.child_task, self.completed = {}, {}, set()
        self.lane = SimpleNamespace(request=lambda *args: {"id": "child-1"})
        self.prompt = make_runner_prompt(self.fixture, self.observed, self.child_tx, self.child_task,
                                         self.completed, (), {}, {}, [], [], {"gate_runs": 0}, {}, {})

    def test_child_cold_start_has_own_transcript_and_task_identity(self):
        class Scenario:
            def __init__(self):
                self.done = {"START": threading.Event()}
                self.child_state = None

            def __call__(self, request):
                messages = request["messages"]
                if messages[-1]["content"].startswith("CCA_ANALYSIS_CHILD_WRITE"):
                    receipts = [m for m in messages if m["role"] == "tool"]
                    if not receipts:
                        return {"tool": "fsm_fsm_get_state", "arguments": {}}
                    self.child_state = json.loads(receipts[-1]["content"])["const_vars"]
                    return "no scripted CCA action"
                if not self.child_state:
                    return {"tool": "agent", "arguments": {
                        "description": "work", "prompt": "CCA_ANALYSIS_CHILD_WRITE task=task-a",
                        "subagent_type": "general", "cwd": "/isolated/workspace"
                    }}
                return "phase script complete"

        scenario = Scenario()
        self.assertEqual(self.prompt(self.lane, scenario, "root", "START", 1), (True, None))
        self.assertTrue(scenario.done["START"].is_set())
        self.assertEqual(scenario.child_state["agent_id"], "child-1")
        self.assertEqual(scenario.child_state["task_dir"], "/isolated/task-a")
        self.assertEqual(self.child_tx["child-1"][0]["messages"][0]["content"],
                         "CCA_ANALYSIS_CHILD_WRITE task=task-a")
        self.assertEqual(self.observed["claims"], [{"session": "child-1", "task_id": "task-a"}])

    def test_completed_child_is_nudged_without_invoking_scenario(self):
        self.completed.add("child-1")
        self.child_tx["child-1"] = []
        scenario = SimpleNamespace(done={"START": threading.Event()})
        self.assertEqual(self.prompt(self.lane, scenario, "child-1", "START", 1),
                         (False, "nudge-no-tools"))
        self.assertFalse(scenario.done["START"].is_set())
        self.assertEqual(self.child_tx["child-1"][0]["tools"], [])

    def test_step_rejection_propagates_as_first_failure(self):
        class Scenario:
            done = {"START": threading.Event()}

            def __call__(self, request):
                raise StepRejected("injected rejection")

        self.assertEqual(self.prompt(self.lane, Scenario(), "root", "START", 1),
                         (False, "injected rejection"))


if __name__ == "__main__":
    unittest.main()
