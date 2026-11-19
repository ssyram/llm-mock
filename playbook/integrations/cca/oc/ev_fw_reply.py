#!/usr/bin/env python3
"""mock-with-pi reply script for the EV framework adapter (Unified contract).

stdin : {"api","keyId","model","sessionSignal","request"} with request.context.messages
        as the decoded unified transcript (same input the bench mock_reply.py receives).
stdout: one JSON object -- an AssistantMessage or {"error":{...}} -- per the
        mock-with-pi script contract (scripts/mock-scripts/round-counter.mjs shape).

Unlike the bench's mock_reply.py (which reduces the transcript to a summary
payload), this script forwards the FULL raw request to the loopback controller,
so the reused CampaignScenario sees the same body the native RealOcLane provider
saw. Controller URL: $MOCK_CONTROLLER_URL, else the file mock_controller.url
beside this script (same resolution order as the product reply script).
"""
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path


def controller_url():
    url = os.environ.get("MOCK_CONTROLLER_URL", "").strip()
    if url:
        return url.rstrip("/")
    beside = Path(__file__).resolve().parent / "mock_controller.url"
    return beside.read_text(encoding="utf-8").strip().rstrip("/") if beside.is_file() else None


def assistant_message(raw, content, stop_reason):
    messages = len(((raw.get("request") or {}).get("context") or {}).get("messages") or [])
    return {"content": content, "api": raw.get("api"), "provider": "ev-fw-adapter",
            "model": raw.get("model"),
            "usage": {"input": messages, "output": 1, "cacheRead": 0, "cacheWrite": 0,
                      "totalTokens": messages + 1,
                      "cost": {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0, "total": 0}},
            "stopReason": stop_reason, "timestamp": 0}


def fail(code, kind, detail):
    print(json.dumps({"error": {"status": code, "code": kind, "message": detail}}))
    sys.exit(0)


def main():
    body = sys.stdin.read()
    try:
        raw = json.loads(body)
    except ValueError as exc:
        fail(500, "bad_input", str(exc))
    url = controller_url()
    if not url:
        fail(500, "no_controller", "MOCK_CONTROLLER_URL unset and no mock_controller.url file")
    request = urllib.request.Request(url + "/decide", method="POST",
                                     data=json.dumps({"payload": raw}).encode(),
                                     headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            decision = json.loads(response.read())
    except urllib.error.HTTPError as exc:
        fail(exc.code, "controller_error", exc.read().decode(errors="replace")[:500])
    except OSError as exc:
        fail(502, "controller_unreachable", f"{type(exc).__name__}: {exc}")
    action = decision.get("action")
    if action == "tool":
        out = assistant_message(raw, [{"type": "toolCall", "id": decision.get("id"),
                                       "name": decision.get("name"),
                                       "arguments": decision.get("arguments") or {}}], "toolUse")
    elif action == "text":
        text = decision.get("text")
        if not isinstance(text, str) or not text.strip():
            fail(500, "empty_text_decision", "text decision carried empty text")
        out = assistant_message(raw, [{"type": "text", "text": text}], "stop")
    elif action == "error":
        out = {"error": {"status": decision.get("status", 500), "code": decision.get("code", "mock_error"),
                         "message": decision.get("message", "")}}
    else:
        out = {"error": {"status": 500, "code": "unknown_action", "message": repr(action)}}
    print(json.dumps(out))


if __name__ == "__main__":
    main()
