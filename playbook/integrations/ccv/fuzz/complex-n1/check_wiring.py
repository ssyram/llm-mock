#!/usr/bin/env python3
"""Actual Mock HTTP transport plus N1 controller text from a real prepared Clight graph."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from types import SimpleNamespace
import urllib.request

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from n1_entry import describe, MAIN_PROMPT


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", required=True, type=Path)
    parser.add_argument("--direct", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--playbook", required=True, type=Path)
    parser.add_argument("--mock-server", required=True, type=Path)
    parser.add_argument("--fsm-bin", required=True, type=Path)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    direct = args.direct.resolve()
    snapshot = args.snapshot.resolve(strict=True)
    sys.path[:0] = [str(snapshot / "tests/mocker"), str(snapshot / "scripts/checks/formal")]
    from integration_native_lane import Lane
    from integration_native_process import Processes
    from integration_mock_adapter import canonical
    env = {k: v for k, v in os.environ.items() if k.lower() not in ("http_proxy", "https_proxy", "all_proxy")}
    os.environ.pop("CCV_HOME", None)
    env.pop("CCV_HOME", None)
    env.update(CCV_N1_SEED=str(json.loads((direct / "source-plan.json").read_text())["seed"]),
        CCV_FUZZ_SNAPSHOT=str(snapshot), CCV_N1_PLAN=str(direct / "source-plan.json"),
        CCV_SMOKE_WS=str(direct / "ws"), CCV_SMOKE_OUT=str(out), FSM_DATA_DIR=str(out / "unused-fsm"),
        CCV_SMOKE_FSM_DATA=str(out / "unused-fsm"), CCV_SMOKE_FSM_BIN=str(args.fsm_bin),
        CCV_SMOKE_ANALYSIS_STATE=str(snapshot / "scripts/checks/formal/analysis_state.py"))
    os.environ.update(env)
    with socket.socket() as stream:
        stream.bind(("127.0.0.1", 0))
        port = stream.getsockname()[1]
    reply = describe(args.playbook, snapshot)
    reply.update(url=f"http://127.0.0.1:{port}/n1-direct")
    lane = object.__new__(Lane)
    lane.env = env
    lane.h = SimpleNamespace(OUT=out, MOCK_PORT=port, MOCK_REPLY=reply, MOCK_MOUNT="n1-direct",
                              MOCK_SERVER=args.mock_server, no_proxy_env=lambda: env)
    lane.processes = Processes(out, env)
    report = {"passed": False, "level": "direct-n1-model-transport-and-controller", "native_exit_passed": False}
    try:
        lane.start_mock()
        capture = HERE.parent / "results/native-lane/startup-v2-c-probe1/captures/req-000001-openai-completions.json"
        prior = json.loads(capture.read_text())["request"]["context"]["messages"]
        tools = [tool for message in prior for tool in message.get("toolsAdded", [])
                 if canonical(tool["name"]) in ("read", "fsm_fsm_get_state")]
        responses = []
        for kind, prompt in (("main", MAIN_PROMPT), ("worker", "CCV-SMOKE-WORKER current N1 packet")):
            body = {"model": "mock-model", "stream": True, "messages": [{"role": "user", "content": prompt}],
                    "tools": [{"type": "function", "function": tool} for tool in tools]}
            request = urllib.request.Request(reply["url"] + "/v1/chat/completions", method="POST",
                data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=60) as response:
                wire = response.read().decode()
            (out / (kind + "-response.sse")).write_text(wire)
            if "data: [DONE]" not in wire:
                raise AssertionError("incomplete Mock SSE response")
            chunks = [json.loads(line[6:]) for line in wire.splitlines()
                      if line.startswith("data: ") and line != "data: [DONE]"]
            calls = [call for chunk in chunks for choice in chunk.get("choices", [])
                     for call in choice.get("delta", {}).get("tool_calls", [])]
            names = [canonical(call["function"]["name"]) for call in calls]
            expected = ["read", "read"] if kind == "main" else ["fsm_fsm_get_state"]
            if names != expected:
                raise AssertionError((kind, names, expected))
            responses.append({"kind": kind, "tools": names})
        import checker
        import scenario_callgraph_integration as scenario
        import normal_worker
        from n1_adapter import install
        install()
        view = scenario.base.View([])
        rows = {row["id"]: row for row in scenario.main_actions(view)}
        product_actions = rows["read_products"]["emit"](view)
        command = next(arguments["command"] for tool, arguments in product_actions if tool == "bash")
        queried = subprocess.run(["bash", "-c", command], cwd=direct / "ws", env=env,
                                 capture_output=True, text=True, timeout=60)
        queried.check_returncode()
        info = json.loads(queried.stdout)
        if info["complete"] or not info["tasks"]:
            raise AssertionError("real get-callgraph-info lost the remaining N1 work")
        (out / "graph-info.json").write_text(queried.stdout)
        intent = rows["write_intent"]["emit"](view)[0][1]["content"]
        goal = rows["write_goal"]["emit"](view)[0][1]["content"]
        functions = checker.functions()["functions"]
        if not all(row["id"] in intent and row["id"] in goal for row in functions):
            raise AssertionError("N1 actual inventory missing from model-produced text")
        packet = json.loads((direct / "result.json").read_text())["actual_packet"]
        members = [normal_worker.original.member(entry["target"], entry) for entry in packet["targets"]]
        if any(row["edge_proposals"] or row["requests"] for row in members):
            raise AssertionError("N0 api/inc synthetic edge/request leaked into N1")
        from _analysis_draft import record_sections
        from _analysis_package import runtime_nodes
        nodes = runtime_nodes(checker.graph())
        provider = next(t for t in nodes if t == "external::provider")
        path = out / "rendered-provider.md"
        path.write_text(normal_worker.original.draft(provider, nodes[provider]))
        record_sections(path, "external")
        (out / "rendered-intent.md").write_text(intent)
        (out / "rendered-goal.md").write_text(goal)
        report.update(passed=True, actual_http_responses=responses, rendered_fn_count=len(functions),
                      no_synthetic_edges_or_requests=True, ordinary_external_production_validator=True,
                      production_graph_info_cli=True,
                      source_sha256=json.loads((direct / "source-plan.json").read_text())["source_sha256"])
    finally:
        report["stop"] = lane.processes.stop((port,))
        from _analysis_rpc import control, read_record, registry
        if read_record(registry(direct / "ws")) is not None:
            control(direct / "ws", "stop")
        report["sources"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in HERE.iterdir()
                             if p.suffix in (".py", ".md", ".sh")}
        (out / "result.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k not in ("sources", "stop")}))
    return 0 if report["passed"] and report["stop"]["stopped"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
