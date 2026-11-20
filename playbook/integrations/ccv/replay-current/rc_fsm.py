#!/usr/bin/env python3
"""replay-current 的私有 FSM HTTP 客户端：identity/enter/transition/var，全部真实调用。

不做任何门禁模拟；guard 由真实 mcp-server-fsm 引擎执行。每次调用记入 events.jsonl。
"""
import json
import os
import socket
import time
from http.client import HTTPConnection
from pathlib import Path


class FsmClient:
    def __init__(self, data_dir: Path, log_path: Path, timeout=600, check_env=None):
        self.data_dir = Path(data_dir)
        self.token = (self.data_dir / "auth.token").read_text(encoding="utf-8").strip()
        self.log_path = log_path
        self.timeout = timeout
        self.check_env = check_env
        self._log = log_path.open("a", encoding="utf-8")

    def _note(self, **row):
        row["t"] = time.time()
        self._log.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
        self._log.flush()

    def api(self, method, path, payload=None):
        connection = HTTPConnection("localhost", timeout=self.timeout)

        def connect():
            connection.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            connection.sock.settimeout(self.timeout)
            connection.sock.connect(str(self.data_dir / "server.sock"))

        connection.connect = connect
        headers = {"X-FSM-Auth": self.token}
        body = None
        if payload is not None:
            body = json.dumps(payload, ensure_ascii=False)
            headers["Content-Type"] = "application/json"
        connection.request(method, path, body=body, headers=headers)
        result = connection.getresponse()
        data = result.read().decode("utf-8", "replace")
        connection.close()
        self._note(op="api", method=method, path=path, status=result.status,
                   payload=payload, response=data[-2000:] if data else "")
        return result.status, data

    def expect(self, method, path, payload=None):
        status, data = self.api(method, path, payload)
        if status != 200:
            raise AssertionError(f"FSM {method} {path}: HTTP {status}: {data[:600]!r}")
        return json.loads(data)

    def identity(self, session, agent, tool, cwd):
        url = (self.check_env or {}).get("OPENCODE_SERVER_URL")
        self.expect("POST", "/session/register", {"session_id": session, "cwd": str(cwd),
                                                   "opencode_server_url": url})
        self.expect("POST", "/identity/acquire", {
            "session_id": session, "agent_id": agent, "tool_name": tool, "cwd": str(cwd),
            "agent_cli": "opencode", "opencode_server_url": url})

    def enter(self, session, cwd, variables):
        self.identity(session, "main", "enter_fsm", cwd)
        return self.expect("POST", "/enter", {"name": "CCodeVerify", "vars": variables})

    def state(self, session, agent="main"):
        return self.expect("GET", "/state")

    def transition(self, session, agent, target, evidence, tool="fsm_try_transition", cwd=None):
        from rc_native import transition
        self.identity(session, agent, "fsm_submit_self_check", cwd)
        status, data = self.api("POST", "/self-check", {"target": target, "checks": []})
        if status != 200:
            return {"stage": "self-check", "status": status, "response": data}
        return transition(self, session, agent, target, evidence, cwd)

    def transition_ok(self, session, agent, target, evidence, tool="fsm_try_transition", cwd=None):
        result = self.transition(session, agent, target, evidence, tool, cwd)
        if result["status"] != 200:
            raise AssertionError(f"transition to {target} failed at {result['stage']}: "
                                 f"{result['response'][:1200]}")
        return result

    def self_check(self, session, agent, target, cwd):
        self.identity(session, agent, "fsm_submit_self_check", cwd)
        return self.expect("POST", "/self-check", {"target": target, "checks": []})

    def exit(self, session, agent, cwd):
        return self.transition_ok(session, agent, "_fsm_exit", "fixed Mock task complete", cwd=cwd)

    def api_call_raw(self, method, path, payload=None):
        return self.api(method, path, payload)
