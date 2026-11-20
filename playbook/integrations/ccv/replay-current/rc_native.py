"""Actual OpenCode tool call, hook identity and installed canonical FSM client."""
import json
from pathlib import Path
import time
import urllib.parse
import urllib.request

MARKER = "RC_REPLAY_CANONICAL_TOOL: "


def request(url, payload=None, timeout=90):
    body = None if payload is None else json.dumps(payload).encode()
    query = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(query, timeout=timeout) as response:
        data = response.read()
        return json.loads(data) if data else None


def transition(fsm, session, agent, target, evidence, cwd):
    workspace = Path(cwd)
    host_session = session if agent == "main" else agent
    url = fsm.check_env["OPENCODE_SERVER_URL"] + f"/session/{host_session}/message?" + \
        urllib.parse.urlencode({"directory": str(workspace)})
    before = request(url)
    old_ids = {part["id"] for message in before for part in message.get("parts", [])}
    directive = {"tool": "fsm_fsm_try_transition", "arguments": {"target": target, "evidence": evidence}}
    payload = {"parts": [{"type": "text", "text": MARKER + json.dumps(directive) +
        "\nFixed Mock command: issue exactly this real production tool call once, then stop. "
        "Do not change files, goals, PRE, axioms or evidence."}]}
    base = fsm.check_env["OPENCODE_SERVER_URL"]
    query = urllib.parse.urlencode({"directory": str(workspace)})
    event_request = urllib.request.Request(base + "/event?" + query, headers={"Accept": "text/event-stream"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(event_request, timeout=fsm.timeout) as events:
        request(base + f"/session/{host_session}/prompt_async?" + query, payload)
        fsm._note(op="canonical-host-prompt", host_session=host_session, target=target, directive=directive)
        for line in events:
            if not line.startswith(b"data:"):
                continue
            event = json.loads(line[5:])
            part = event.get("properties", {}).get("part", {})
            state = part.get("state", {})
            if (part.get("sessionID") == host_session and part.get("type") == "tool"
                    and part.get("id") not in old_ids and part.get("tool", "").endswith("fsm_try_transition")
                    and state.get("input", {}).get("target") == target
                    and state.get("status") in ("completed", "error")):
                break
        else:
            raise RuntimeError("canonical host event stream closed before its tool result")
    reply = request(base + f"/session/{host_session}/abort?" + query, {})
    fsm._note(op="canonical-host-boundary-abort", host_session=host_session, target=target,
              reason="external fixed driver owns the next phase", response=reply)
    messages = request(url)
    candidates = [part for message in messages for part in message.get("parts", [])
                  if part.get("id") not in old_ids and part.get("type") == "tool"
                  and part.get("tool", "").endswith("fsm_try_transition")
                  and part.get("state", {}).get("input", {}).get("target") == target]
    receipt = fsm.log_path.parent / f"canonical-host-{target}-{time.time_ns()}.json"
    receipt.write_text(json.dumps({"directive": directive, "session": host_session,
                                   "new_tool_parts": candidates, "reply": reply},
                                  ensure_ascii=False, indent=2) + "\n")
    if len(candidates) != 1:
        raise RuntimeError(f"expected one fresh real transition call, got {len(candidates)}; {receipt}")
    state = candidates[0]["state"]
    text = state.get("output") or state.get("error") or ""
    try:
        verdict = json.loads(text)
    except json.JSONDecodeError:
        verdict = {"error": text}
    fsm._note(op="canonical-transition", target=target, result=verdict,
              host_session=host_session, tool_part=candidates[0]["id"], receipt=str(receipt),
              mock_boundary="local fixed model; real host/tool hook/client/hard/soft execution")
    accepted = state.get("status") == "completed" and verdict.get("status") == "accept"
    return {"stage": "done" if accepted else "canonical-host", "status": 200 if accepted else 422,
            "response": text, "native_result": verdict}
