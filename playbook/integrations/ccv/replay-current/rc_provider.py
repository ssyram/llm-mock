"""Loopback-only deterministic model responses for real OpenCode reviewers."""
import argparse
import hashlib
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import threading


def canonical_directive(request, names):
    messages = request.get("messages", [])
    marker = "RC_REPLAY_CANONICAL_TOOL: "
    for index in range(len(messages) - 1, -1, -1):
        message = messages[index]
        content = message.get("content", "")
        text = content if isinstance(content, str) else "\n".join(
            part.get("text", "") for part in (content or []) if isinstance(part, dict))
        if message.get("role") != "user" or not text.strip().startswith(marker):
            continue
        directive = json.loads(text.strip()[len(marker):].split("\n", 1)[0])
        name = directive["tool"]
        if name not in names:
            raise ValueError(f"canonical host tool is unavailable: {name}")
        invoked = any(call["function"]["name"] == name for row in messages[index + 1:]
                      for call in row.get("tool_calls", []))
        return (None, None) if invoked else (name, directive["arguments"])
    return None


class Provider(BaseHTTPRequestHandler):
    lock = threading.Lock()
    counter = 0

    def log_message(self, *_args):
        pass

    def do_GET(self):
        body = json.dumps({"object": "list", "data": [{"id": "r20-fixed-mock", "object": "model"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        request = json.loads(raw)
        with self.lock:
            type(self).counter += 1
            index = type(self).counter
        request_hash = hashlib.sha256(raw).hexdigest()
        self.server.output.mkdir(parents=True, exist_ok=True)
        (self.server.output / f"request-{index:05d}.json").write_bytes(raw)
        names = {tool["function"]["name"] for tool in request.get("tools", [])}
        called = {call["function"]["name"] for message in request.get("messages", [])
                  for call in message.get("tool_calls", [])}
        tool, arguments = None, None
        directive = canonical_directive(request, names)
        if directive is not None:
            tool, arguments = directive
        elif "StructuredOutput" in names and "StructuredOutput" not in called:
            if "read" in names and "read" not in called:
                source = self.server.workspace / "proof/nl-analysis/intent.md"
                if not source.exists():
                    source = self.server.workspace / "input/targets.yaml"
                tool, arguments = "read", {"filePath": str(source)}
            else:
                tool = "StructuredOutput"
                arguments = {"checks": [{"criterion": "Fixed R20 replay Mock semantic verdict",
                                           "passed": True,
                                           "reason": "Simulated reviewer; real artifact/tool/kernel gates are not mocked."}],
                             "overall_passed": True, "blocking_issues": [],
                             "summary": f"Mock simulation, not human approval; current request sha256={request_hash}"}
        delta = {"role": "assistant"}
        if tool:
            delta["tool_calls"] = [{"index": 0, "id": f"r20-mock-call-{index}", "type": "function",
                                    "function": {"name": tool, "arguments": json.dumps(arguments)}}]
        else:
            delta["content"] = "Fixed command-layer R20 Mock response; no human approval or semantic quality claim."
        record = {"request": index, "sha256": request_hash, "tool": tool,
                  "mock_simulation": True, "path": self.path}
        with self.lock:
            with (self.server.output / "calls.jsonl").open("a") as stream:
                stream.write(json.dumps(record) + "\n")
        if request.get("stream"):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Connection", "close")
            self.end_headers()
            for fragment, reason in ((delta, None), ({}, "tool_calls" if tool else "stop")):
                chunk = {"id": f"r20-fixed-{index}", "object": "chat.completion.chunk", "created": index,
                         "model": "r20-fixed-mock", "choices": [{"index": 0, "delta": fragment,
                                                                      "finish_reason": reason}]}
                self.wfile.write(("data: " + json.dumps(chunk) + "\n\n").encode())
            self.wfile.write(b"data: [DONE]\n\n")
            self.wfile.flush()
        else:
            message = dict(delta)
            for call in message.get("tool_calls", []):
                call.pop("index", None)
            body = json.dumps({"id": f"r20-fixed-{index}", "object": "chat.completion", "created": index,
                               "model": "r20-fixed-mock", "choices": [{"index": 0, "message": message,
                                  "finish_reason": "tool_calls" if tool else "stop"}],
                               "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    Provider.counter = max((int(path.stem.split("-")[1])
                            for path in args.output.glob("request-*.json")), default=0)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Provider)
    server.output, server.workspace = args.output, args.workspace
    server.serve_forever()
