#!/usr/bin/env python3
"""EV3 real-OC scenario: organic >24576B init receipt, envelope-only stdout,
consumer reads the referenced page and verifies sha256 over actual bytes.

The in-OC consumer step is a real bash read (`shasum -a 256` + `wc -c`) issued
by the real Main agent; the standalone verifier is result-ref-verify.py.
"""
import json
import os
import sys
import threading
from pathlib import Path

_SUT = os.environ.get("OC_MOCK_PRODUCT", "/tmp/oc-ev5829-sut/current-sut")
sys.path.insert(0, str(Path(_SUT) / "scripts" / "tests"))
sys.path.insert(0, str(Path(_SUT) / "scripts"))
from cca_v2_oc_scenario import CampaignScenario  # noqa: E402


def _envelope(request):
    for result in reversed([r for message in request.get("messages", []) if message.get("role") == "tool"
                            for r in _parse(message.get("content", ""))]):
        if isinstance(result, dict) and "result_ref" in result:
            return result
    return None


def _parse(content):
    candidates = []
    try:
        candidates = [json.loads(content)]
    except (json.JSONDecodeError, TypeError):
        for line in str(content).splitlines():
            try:
                candidates.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return [value for value in candidates if isinstance(value, dict)]


class Ev3Scenario(CampaignScenario):
    def __init__(self):
        super().__init__()
        self.done["CCA_EV3_START"] = threading.Event()

    def _steps(self, label, request):
        if label != "CCA_EV3_START":
            return super()._steps(label, request)
        identity = None
        state = self._state(request) if self._json_results(request) else None
        if state:
            const = state["const_vars"]
            identity = f"--session {const['session_id']} --agent main --workspace {self.lane.workspace}"
        def init_step():
            if not identity:
                return {"tool": "bash", "arguments": {"command": "echo EV3-WAITING-FOR-IDENTITY"}}
            return self._state_command(f"init {identity} --source-root {self.lane.source} --operation ev3-init")
        def consumer_read():
            envelope = _envelope(request)
            if not envelope:
                return {"tool": "bash", "arguments": {"command": "echo EV3-NO-ENVELOPE"}}
            ref = envelope["result_ref"]
            command = f"shasum -a 256 {ref['path']} && wc -c {ref['path']}"
            return {"tool": "bash", "arguments": {"command": command}}
        return [self._enter("analysis"),
                self._tool("fsm_fsm_get_state", {}),
                init_step,
                consumer_read]
