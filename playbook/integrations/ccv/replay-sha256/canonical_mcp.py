"""Thin stdio transport to the already installed, unmodified canonical FSM client."""
import json
import queue
import subprocess
import threading
import time

CLIENT = "/Users/ssyram/workspace/work-fv/c-code-verify/.local/fsm-runtime-caller-callee-closure-v1/oi/bin/mcp-server-fsm-client"


class CanonicalMcp:
    def __init__(self, cwd, env, log):
        self.cwd = cwd
        self.events = queue.Queue()
        self.sequence = 0
        self.stderr = log.open("ab")
        self.process = subprocess.Popen([CLIENT], cwd=cwd, env=env, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=self.stderr, text=True, bufsize=1)
        threading.Thread(target=self._read, daemon=True).start()
        self.call("initialize", {"protocolVersion": "2024-11-05", "capabilities": {"roots": {}},
                  "clientInfo": {"name": "fixed-historical-Mock-transport", "version": "1"}}, 30)
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def _read(self):
        try:
            for line in self.process.stdout:
                self.events.put(json.loads(line))
        except BaseException as error:
            self.events.put(error)
        finally:
            self.events.put(None)

    def send(self, payload):
        self.process.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
        self.process.stdin.flush()

    def call(self, method, params, timeout=14400):
        self.sequence += 1
        request_id = self.sequence
        self.send({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params})
        deadline = time.monotonic() + timeout
        while True:
            row = self.events.get(timeout=max(0.01, deadline-time.monotonic()))
            if row is None:
                raise RuntimeError(f"canonical client exited rc={self.process.poll()}")
            if isinstance(row, BaseException):
                raise row
            if "method" in row and "id" in row:
                if row["method"] == "roots/list":
                    result = {"roots": [{"uri": self.cwd.as_uri(), "name": "owned historical replay"}]}
                    self.send({"jsonrpc": "2.0", "id": row["id"], "result": result})
                else:
                    self.send({"jsonrpc": "2.0", "id": row["id"],
                               "error": {"code": -32601, "message": "host capability not configured"}})
            elif row.get("id") == request_id:
                if "error" in row:
                    raise RuntimeError(str(row["error"]))
                return row["result"]

    def tool(self, name, arguments):
        result = self.call("tools/call", {"name": name, "arguments": arguments})
        if result.get("isError"):
            raise RuntimeError("canonical tool error: " + json.dumps(result, ensure_ascii=False))
        text = "\n".join(item.get("text", "") for item in result.get("content", []) if item.get("type") == "text")
        return json.loads(text)

    def close(self):
        self.process.stdin.close()
        try:
            self.process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.process.terminate()
            self.process.wait(timeout=10)
        self.stderr.close()
