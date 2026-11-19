#!/usr/bin/env python3
"""Zero-OC wiring smoke for the EV framework adapter.

Proves the Unified pipe without any OC/FSM/product process: mock-llm-server
mount -> ev-fw-reply.py -> loopback controller -> ScenarioMachine translate ->
decision back through SSE. A stub scenario stands in for Ev1Scenario; the
assertions check (1) the tool decision survives the round trip, (2) unified
role=toolResult is translated to role=tool with content intact, (3) system
toolsAdded becomes request["tools"]. Real-OC framework runs stay lock-gated.
"""
import json
import os
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
SUT = os.environ.get("OC_MOCK_PRODUCT", "/tmp/oc-ev5829-sut/current-sut")
sys.path.insert(0, str(Path(SUT) / "scripts"))


class StubScenario:
    def __init__(self):
        self.bodies = []

    def __call__(self, request):
        self.bodies.append(request)
        if request.get("tools"):
            return {"tool": "bash", "arguments": {"command": "echo FW-ADAPTER-OK"}}
        return "FW-ADAPTER-NO-TOOLS"


def post(url, payload):
    request = urllib.request.Request(url + "/chat/completions", method="POST",
                                     data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json", "Authorization": "Bearer evfw"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.status, response.headers.get("Content-Type", ""), response.read().decode(errors="replace")


def main():
    work = Path(os.environ.get("EV_FW_SMOKE_OUT", "/tmp/ev-fw-smoke"))
    if work.exists():
        print(f"ev-fw-smoke: refusing existing out: {work}", file=sys.stderr)
        return 2
    stub = StubScenario()
    from ev_fw_adapter import start_framework
    handle, server, chat_url, controller_url = start_framework(work, stub)
    results = {}
    try:
        tools = [{"type": "function", "function": {"name": "bash", "description": "run bash"}}]
        body1 = {"model": "no-llm", "tools": tools, "messages": [{"role": "user", "content": "FW-SMOKE round1"}]}
        status, ctype, text1 = post(chat_url, body1)
        results["round1"] = {"status": status, "content_type": ctype,
                             "tool_call_seen": "FW-ADAPTER-OK" in text1, "sse_frames": "data:" in text1}
        body2 = {"model": "no-llm", "tools": tools,
                 "messages": [{"role": "user", "content": "FW-SMOKE round2"},
                              {"role": "assistant", "content": "",
                               "tool_calls": [{"id": "c1", "type": "function",
                                               "function": {"name": "bash", "arguments": "{}"}}]},
                              {"role": "tool", "tool_call_id": "c1", "content": "{\"session_id\": \"fw-smoke-sid\"}"},
                              {"role": "user", "content": "FW-SMOKE round2-go"}]}
        status2, _, text2 = post(chat_url, body2)
        tool_messages = [m for body in stub.bodies for m in body["messages"] if m["role"] == "tool"]
        results["round2"] = {"status": status2, "tool_call_seen": "FW-ADAPTER-OK" in text2,
                             "toolresult_translated_to_tool_role":
                                 any("fw-smoke-sid" in str(m.get("content")) for m in tool_messages),
                             "tools_present": bool(stub.bodies[-1].get("tools"))}
        results["controller_decisions"] = len(stub.bodies)
    finally:
        if server.poll() is None:
            server.terminate()
            server.wait(timeout=15)
        handle.stop()
    ok = (results["round1"]["status"] == 200 and results["round1"]["tool_call_seen"]
          and results["round2"]["status"] == 200 and results["round2"]["tool_call_seen"]
          and results["round2"]["toolresult_translated_to_tool_role"]
          and results["round2"]["tools_present"] and results["controller_decisions"] == 2)
    (work / "smoke-result.json").write_text(json.dumps(
        {"ok": ok, "results": results, "chat_url": chat_url, "controller_url": controller_url}, indent=1) + "\n")
    print(json.dumps({"ok": ok, "results": results}))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
