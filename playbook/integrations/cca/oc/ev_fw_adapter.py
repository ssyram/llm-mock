#!/usr/bin/env python3
"""EV framework adapter: Scenario decisions through the mock-with-pi binary.

RealOcLane (SUT) serves the model provider from an in-lane Python SSE handler --
self-provider evidence. This adapter replaces that endpoint with the framework:
mock-llm-server (Unified reply-script mount) -> ev_fw_reply.py -> loopback
controller (product mock_protocol.start_controller, read-only import) ->
ScenarioMachine wrapping the SAME Ev1Scenario/Ev3Scenario the native lanes use.
Product/OC/FSM are imported, never modified; only this package writes.
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
MOUNT = "evfw"
MOCK_BIN = os.environ.get("MOCK_LLM_SERVER") or str(
    Path(__file__).resolve().parents[4] / "target" / "debug" / "mock-llm-server")


def _text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(block.get("text", "") for block in content if isinstance(block, dict)
                         and block.get("type", "text") == "text" and isinstance(block.get("text"), str))
    return ""


def translate(raw):
    """Unified transcript -> the OpenAI-shaped body CampaignScenario consumes
    (role toolResult -> tool with text content; system toolsAdded -> tools)."""
    request = raw.get("request") or {}
    messages, names = [], []
    for message in (request.get("context") or {}).get("messages") or []:
        role = message.get("role")
        content = _text(message.get("content"))
        if role == "toolResult":
            messages.append({"role": "tool", "content": content})
            continue
        if role == "system":
            names.extend(tool.get("name") for tool in message.get("toolsAdded") or [] if isinstance(tool, dict))
        messages.append({"role": role, "content": content})
    body = {"messages": messages}
    if names:
        body["tools"] = [{"name": name} for name in names]
    return body


class ScenarioMachine:
    """Controller machine (decide/faults/resume) reusing a CampaignScenario."""
    def __init__(self, scenario, audit_dir=None, recorder=None):
        self.scenario, self.faults = scenario, []
        self.calls = 0
        self.recorder = recorder
        self.audit = Path(audit_dir) / "decisions.jsonl" if audit_dir else None

    def resume(self, records):
        return None

    def decide(self, raw):
        body = translate(raw)
        if self.recorder is not None:
            # translated body fills lane.calls so the runners' tool_results()/
            # by_operation() evidence extraction works on the framework pipe too
            self.recorder.append(body)
        value = self.scenario(body)
        self.calls += 1
        if isinstance(value, dict):
            decision = {"action": "tool", "id": f"call-{self.calls}",
                        "name": value["tool"], "arguments": value.get("arguments") or {}}
        else:
            decision = {"action": "text", "text": str(value) or "done", "terminal": True}
        if self.audit is not None:
            tool_tail = [m["content"][:200] for m in body["messages"] if m["role"] == "tool"][-1:]
            with self.audit.open("a") as stream:
                stream.write(json.dumps({"ts": time.time_ns(), "call": self.calls,
                                         "decision": decision.get("action"),
                                         "tool": decision.get("name"),
                                         "tools_present": bool(body.get("tools")),
                                         "last_tool_content": tool_tail[0] if tool_tail else None}) + "\n")
        return decision


def _free_port():
    import socket
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def start_framework(ctrl, scenario, recorder=None):
    """Start controller + mock-llm-server + reply-script mount (no OC/FSM).

    Returns (handle, server_process, chat_url, controller_url). Caller owns the
    server process lifecycle; the controller thread is daemon and stop()able."""
    from cca_bench.mock_protocol import start_controller
    ctrl = Path(ctrl)
    ctrl.mkdir(parents=True, exist_ok=True)
    handle = start_controller(run_dir=str(ctrl),
                              machine_factory=lambda ledger: ScenarioMachine(scenario, ctrl, recorder))
    (ctrl / "controller.url").write_text(handle.url + "\n")
    if not os.path.isfile(MOCK_BIN):
        raise RuntimeError(f"mock-llm-server binary missing: {MOCK_BIN}")
    port = _free_port()
    mounts = ctrl / "mounts.json"
    log = (ctrl / "mock-server.log").open("w")
    env = {**os.environ, "MOCK_CONTROLLER_URL": handle.url}
    process = subprocess.Popen([MOCK_BIN, "--port", str(port), "--mounts-file", str(mounts)],
                               env=env, cwd=str(ctrl), stdout=log, stderr=log)
    base = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(base + "/__admin/entries", timeout=2):
                break
        except OSError:
            if process.poll() is not None:
                raise RuntimeError(f"mock-llm-server exited rc={process.returncode}: see {ctrl / 'mock-server.log'}")
            time.sleep(0.1)
    else:
        raise RuntimeError("mock-llm-server not ready within 15s")
    added = subprocess.run([MOCK_BIN, "add", str(HERE / "ev_fw_reply.py"), "--name", MOUNT,
                            "--server-url", base], env=env, cwd=str(ctrl), capture_output=True, text=True, timeout=30)
    if added.returncode:
        raise RuntimeError("mock mount failed: " + (added.stdout + added.stderr)[-600:])
    (ctrl / "mount-entry.json").write_text(added.stdout)
    return handle, process, f"{base}/{MOUNT}/v1", handle.url


def framework_lane(output, scenario, ctrl):
    """RealOcLane subclass whose provider is the framework mount."""
    from cca_v2_real_oc import RealOcLane

    class FrameworkOcLane(RealOcLane):
        def __init__(self):
            super().__init__(output, scenario)
            self.ctrl = Path(ctrl)

        def _start_provider(self):
            self.handle, self.mock_server, self.framework_url, _ = start_framework(self.ctrl, scenario, recorder=self.calls)

        def _start_oc(self):
            from cca_v2_real_oc import HOME, OC_BINARY
            import shlex
            import shutil
            port = self._port()
            setup = [sys.executable, str(HOME / "scripts/setup_cca_v2.py"), "--workspace", str(self.workspace),
                     "--source-root", str(self.source), "--capacity", "1", "--prefix", "oc-mock-" + str(time.time_ns()),
                     "--fsm-data-dir", str(self.data), "--server-url", f"http://127.0.0.1:{port}",
                     "--opencode", str(OC_BINARY), "--register"]
            result = subprocess.run(setup, env=self.env, capture_output=True, text=True, timeout=30)
            if result.returncode:
                raise RuntimeError(result.stdout + result.stderr)
            self.deployment = json.loads(result.stdout)
            config = self.workspace / ("opencode.cca-v2-" + self.deployment["prefix"] + ".json")
            settings = json.loads(config.read_text())
            hook = self.root / "hook-wrapper.sh"
            calls = shlex.quote(str(self.output / "hook-calls.log"))
            payloads = shlex.quote(str(self.output / "hook-payloads.jsonl"))
            stderrs = shlex.quote(str(self.output / "hook-stderr.log"))
            binary = shlex.quote(shutil.which("mcp-server-fsm-hook"))
            hook.write_text("#!/bin/sh\ntmp=$(mktemp)\nerr=$(mktemp)\ncat > \"$tmp\"\nprintf '%s ' \"$1\" >> " + calls + "\ncat \"$tmp\" >> " + payloads + "\nprintf '\\n' >> " + payloads + "\n" + binary + " \"$@\" < \"$tmp\" 2> \"$err\"\nstatus=$?\nprintf 'pid=%s %s\\n' \"$$\" \"$status\" >> " + calls + "\ndate -u +%FT%TZ >> " + calls + "\nif [ -s \"$err\" ]; then printf '[[pid=%s %s]]\\n' \"$$\" \"$1\" >> " + stderrs + "\nfi\nrm -f \"$tmp\" \"$err\"\nexit \"$status\"\n")
            hook.chmod(0o700)
            settings["plugin"][0][1]["hookBin"] = str(hook)
            settings.update(permission="allow", model="probe/no-llm", small_model="probe/no-llm",
                            provider={"probe": {"npm": "@ai-sdk/openai-compatible",
                                                "options": {"baseURL": self.framework_url, "apiKey": "unused"},
                                                "models": {"no-llm": {"name": "no-llm"}}}})
            config.write_text(json.dumps(settings))
            self.port = port
            log = (self.output / "oc.log").open("w")
            self.logs.append(log)
            process = subprocess.Popen(self.deployment["launch_command"] + ["serve", "--hostname", "127.0.0.1", "--port", str(port)],
                                       env=self.env, cwd=str(self.workspace), stdout=log, stderr=log)
            self.processes.append(process)
            for _ in range(200):
                try:
                    self.request("GET", "/global/health")
                    return
                except OSError:
                    if process.poll() is not None:
                        raise RuntimeError("OpenCode exited: " + str(process.returncode))
                    time.sleep(0.1)
            raise RuntimeError("isolated OpenCode did not become ready")

        def __exit__(self, *exc):
            if exc[0] is not None:
                from ev_fw_incident import capture_incident
                capture_incident(self, self.ctrl, "exit-on-exception", exc[1] or exc[0])
            outcome = super().__exit__(*exc)
            if getattr(self, "mock_server", None) is not None and self.mock_server.poll() is None:
                self.mock_server.terminate()
                self.mock_server.wait(timeout=15)
            if getattr(self, "handle", None) is not None:
                self.handle.stop()
            return outcome

    return FrameworkOcLane()
