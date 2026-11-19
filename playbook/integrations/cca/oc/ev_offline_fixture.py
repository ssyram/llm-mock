#!/usr/bin/env python3
"""Shared offline fixtures for EV scenario-construction tests (no OC/model).

Shapes mirror the preserved attempt2 raw evidence, desensitized:
- INIT_RESPONSE node fields mirror /tmp/ev1v1-raw-init-response.json
  (top-level file/line/name/kind/id/lang/classification).
- FSM_STATE mirrors controller decisions.jsonl last_tool_content
  (available_transitions + const_vars incl. session_id/task_dir).
- BATCH mirrors the reserve/get-next tool results CampaignScenario._batch reads.
- ENVELOPE mirrors the EV3 result_ref contract (manifest envelope keys).
OfflineLane supplies exactly what _steps construction touches:
workspace/source/deployment names+initial_vars (RealOcLane attributes).
"""
import json
from pathlib import Path

INIT_NAMES = ["s1", "s2", "s3", "a1", "a2", "b1", "b2"]
INIT_RESPONSE = {"nodes": [
    {"file": "input.c", "line": index + 1, "name": name, "kind": "function", "lang": "c",
     "id": f"input.c:L{index + 1}::{name}", "classification": "active",
     "reason": "Definition discovered in the selected source scope."}
    for index, name in enumerate(INIT_NAMES)]}
FSM_STATE = {"available_transitions": ["A_LOOP", "FAILURE"],
             "const_vars": {"agent_cli": "opencode", "agent_id": "main",
                            "session_id": "ses-OFFLINE-0001", "task_dir": "/ws-offline/tasks/t-0001",
                            "cca_analysis_batch_fsm": "oc-mock-offline-0001-analysis"}}
BATCH = {"batches": [{"task_id": "task-offline-1", "cwd": "/ws-offline",
                      "targets": ["input.c:L1::s1"]}]}
ENVELOPE = {"command": "init", "revision": 3, "replayed": False,
            "result_ref": {"path": "/ws-offline/pages/p-0001.json",
                           "sha256": "ab" * 32, "bytes": 31457280},
            "summary": "offlined fixture envelope"}


class OfflineLane:
    """Minimal stand-in exposing the RealOcLane attributes construction reads."""

    def __init__(self, root):
        root = Path(root)
        self.workspace = root / "workspace"
        self.source = self.workspace / "src"
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.source.mkdir(parents=True, exist_ok=True)
        self.deployment = {
            "names": {"CCodeAnalyze-decoupled": "fsm-an-offline",
                      "CCodeEqClass-decoupled": "fsm-eq-offline",
                      "analyze-batch-decoupled": "fsm-ab-offline"},
            "initial_vars": {"workspace": str(self.workspace)}}


def request_for(label, tools=True, payloads=(FSM_STATE, INIT_RESPONSE, BATCH), envelope=False):
    """OpenAI-shaped body exactly as the provider/adapter hands CampaignScenario."""
    messages = [{"role": "system", "content": "offline construction test"},
                {"role": "user", "content": f"{label} proceed"}]
    items = list(payloads) + ([ENVELOPE] if envelope else [])
    for payload in items:
        messages.append({"role": "assistant", "content": ""})
        messages.append({"role": "tool", "content": json.dumps(payload)})
    body = {"messages": messages}
    if tools:
        body["tools"] = [{"name": "bash"}, {"name": "write"}]
    return body


def materialize(steps):
    """Call every lazy entry so the whole construction surface really executes."""
    out = []
    for step in steps:
        out.append(step() if callable(step) else step)
    return out


def assert_step_shape(step, failures, where):
    ok = (isinstance(step, dict) and isinstance(step.get("tool"), str)
          and isinstance(step.get("arguments"), dict) and set(step) == {"tool", "arguments"})
    if not ok:
        failures.append(f"{where}: bad step shape {type(step)}: {str(step)[:120]}")
    return ok
