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
        self.expect("POST", "/identity/acquire",
                    {"session_id": session, "agent_id": agent, "tool_name": tool, "cwd": str(cwd)})

    def enter(self, session, cwd, variables):
        self.identity(session, "main", "enter_fsm", cwd)
        return self.expect("POST", "/enter", {"name": "CCodeVerify", "vars": variables})

    def state(self, session, agent="main"):
        return self.expect("GET", "/state")

    def transition(self, session, agent, target, evidence, tool="fsm_try_transition", cwd=None):
        """Real prepare/hard checks/commit; reviewer text is an explicit fixed Mock.
        No historical result is returned as a current tool result.
        """
        self.identity(session, agent, "fsm_submit_self_check", cwd)
        status, data = self.api("POST", "/self-check", {"target": target, "checks": []})
        if status != 200:
            return {"stage": "self-check", "status": status, "response": data[-2000:]}
        self.identity(session, agent, tool, cwd)
        status, data = self.api("POST", "/transition/prepare", {"target": target})
        if status != 200:
            return {"stage": "prepare", "status": status, "response": data[-2000:]}
        plan = json.loads(data)
        results = self.run_hard_checks(plan, agent, cwd)
        self._log.write(json.dumps({"t": time.time(), "op": "hard-checks", "target": target,
                                    "results": results}, ensure_ascii=False, default=str) + "\n")
        self._log.flush()
        if any(not row["passed"] for row in results):
            return {"stage": "hard-check", "status": 422, "response": json.dumps(results[-2:])}
        if plan.get("soft_checks"):
            self._log.write(json.dumps({"t": time.time(), "op": "soft-checks-fixed-mock",
                "target": target, "checks": plan["soft_checks"],
                "mock_verdict": "PROCEED: fixed reconstructed historical scenario; not human or live LLM review",
                "historical_results_replayed": False}, ensure_ascii=False) + "\n")
            self._log.flush()
        self.identity(session, agent, tool, cwd)
        status, data = self.api("POST", "/transition/commit", {"target": target, "evidence": evidence})
        if status != 200:
            return {"stage": "commit", "status": status, "response": data[-2000:]}
        return {"stage": "done", "status": status, "response": data[-2000:], "plan": plan}

    def run_hard_checks(self, plan, agent, cwd):
        import subprocess as sp
        results = []
        guard_dir = plan.get("guard_dir")
        for check in plan.get("hard_checks", []):
            command = check.get("run", "")
            if "{{ guard_dir }}" in command:
                if not guard_dir:
                    results.append({"check": command, "passed": False,
                                    "detail": "guard_dir missing on plan"})
                    break
                command = command.replace("{{ guard_dir }}", guard_dir)
            env = dict(self.check_env or os.environ)
            env.update(FSM_DATA_DIR=str(self.data_dir),
                       FSM_SESSION_ID=str(plan.get("vars_committed", {}).get("session_id", "")),
                       FSM_AGENT_ID=str(plan.get("vars_committed", {}).get("agent_id", agent)))
            process = sp.run(["sh", "-c", command], cwd=cwd, env=env,
                             capture_output=True, text=True, timeout=self.timeout)
            results.append({"check": command[:300], "passed": process.returncode == 0,
                            "rc": process.returncode,
                            "detail": (process.stderr or process.stdout)[-1200:]})
            if process.returncode != 0:
                break
        return results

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
        self.identity(session, agent, "exit_fsm", cwd)
        return self.expect("POST", "/exit", {})

    def api_call_raw(self, method, path, payload=None):
        return self.api(method, path, payload)
