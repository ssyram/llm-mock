"""Use the native hook and daemon PID authority for the owned deterministic Mock host."""
import json
import subprocess
import time
from pathlib import Path

HOOK = "/Users/ssyram/workspace/work-fv/c-code-verify/.local/fsm-runtime-caller-callee-closure-v1/oi/bin/mcp-server-fsm-hook"


def transcript_path(fsm):
    return fsm.log_path.parent / "canonical-host-transcript.jsonl"


def append(fsm, row):
    path = transcript_path(fsm)
    with path.open("a") as stream:
        stream.write(json.dumps(row, ensure_ascii=False) + "\n")


def register(fsm, session, cwd, env):
    path = transcript_path(fsm)
    if not path.exists():
        append(fsm, {"type": "user", "sessionId": session, "timestamp": time.time(),
            "message": {"role": "user", "content": "固定Mock场景：回放历史union word-view原C与原目标；工具、门、kernel和交付真实；不是真人或真实业务模型。"}})
    payload = {"session_id": session, "cwd": str(cwd), "transcript_path": str(path)}
    hook_env = dict(env)
    hook_env.pop("OPENCODE_SERVER_URL", None)
    result = subprocess.run([HOOK, "session-start"], input=json.dumps(payload), env=hook_env,
                             cwd=cwd, capture_output=True, text=True, timeout=30)
    fsm._note(op="canonical-native-session-hook", rc=result.returncode,
              stdout=result.stdout, stderr=result.stderr)
    if result.returncode or result.stderr:
        raise RuntimeError(f"native session hook failed: {result.stderr}")


def identity(fsm, session, agent, tool, cwd, env):
    payload = {"session_id": session, "agent_id": agent, "tool_name": tool,
               "cwd": str(cwd), "hook_event_name": "PreToolUse"}
    hook_env = dict(env)
    hook_env.pop("OPENCODE_SERVER_URL", None)
    result = subprocess.run([HOOK, "identity-acquire"], input=json.dumps(payload), env=hook_env,
                             cwd=cwd, capture_output=True, text=True, timeout=30)
    fsm._note(op="canonical-native-identity-hook", session=session, agent=agent,
              tool=tool, rc=result.returncode, stdout=result.stdout, stderr=result.stderr)
    if result.returncode or result.stderr:
        raise RuntimeError(f"native identity hook failed: {result.stderr}")


def tool(fsm, transport, session, agent, name, arguments, cwd, env):
    identity(fsm, session, agent, name, cwd, env)
    call_id = "actual-canonical-" + str(time.time_ns())
    append(fsm, {"type": "assistant", "sessionId": session, "agentId": agent,
        "message": {"role": "assistant", "content": [{"type": "tool_use", "id": call_id,
                     "name": name, "input": arguments}]}})
    result = transport.tool(name, arguments)
    append(fsm, {"type": "user", "sessionId": session, "agentId": agent,
        "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": call_id,
                     "content": json.dumps(result, ensure_ascii=False)}]}})
    return result
