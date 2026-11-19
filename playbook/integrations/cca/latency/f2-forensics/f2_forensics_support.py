"""f2 取证共用水：按 f2 DB 原文构造第 8 请求的 openai 体与统一形状。"""
import json
from pathlib import Path

SESSION = "ses_e1ce22e1cffe8ua8HuXX7DTD2M"
TOOL_NAMES = ("bash", "read", "write", "agent", "agent_send", "fsm_enter_fsm", "fsm_fsm_get_state",
              "fsm_fsm_submit_self_check", "fsm_fsm_try_transition", "fsm_exit_fsm")


def _rounds(parts):
    return [part for part in parts if part["type"] == "tool"]


def openai_body_for(parts, rounds, title=False):
    system = "You are a title generator for the session." if title else "bench pilot system head"
    messages = [{"role": "system", "content": system}]
    messages.append({"role": "user", "content": parts[0]["text"]})
    for part in _rounds(parts)[:rounds]:
        messages.append({"role": "assistant", "content": "", "tool_calls": [
            {"id": part["callID"], "type": "function", "function": {"name": part["tool"],
                                                                    "arguments": json.dumps(part["input"] or {})}}]})
        messages.append({"role": "tool", "tool_call_id": part["callID"], "content": part["output"] or ""})
    return {"model": "bench-model", "messages": messages,
            "tools": [{"type": "function", "function": {"name": name, "parameters": {}}}
                      for name in TOOL_NAMES]}


def unified_for(parts, rounds):
    chain = [{"role": "system", "content": [{"type": "text", "text": "bench pilot system head"}],
              "toolsAdded": [{"name": name} for name in TOOL_NAMES]},
             {"role": "user", "content": [{"type": "text", "text": parts[0]["text"]}]}]
    for part in _rounds(parts)[:rounds]:
        chain.append({"role": "assistant",
                      "content": [{"type": "toolCall", "id": part["callID"], "name": part["tool"],
                                   "arguments": part["input"] or {}}]})
        chain.append({"role": "toolResult", "toolCallId": part["callID"], "toolName": part["tool"],
                      "isError": False, "content": [{"type": "text", "text": part["output"] or ""}]})
    return {"request": {"context": {"messages": chain}, "options": {"sessionId": SESSION}},
            "api": "openai-compatible", "model": "bench-model"}
