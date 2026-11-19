"""EV1 场景纯辅助：门禁拒判标记/声明拒绝面、真实请求取末条 tool 文本、
live-edge 证据构造（从 ev1_merge_kill_scenario 按责任拆出，无状态）。"""

GATE_REJECTION_MARKS = ("FSM 门禁", "不允许使用", "not in whitelist")
DECLARED_REFUSALS = ("--operation ev1-blocked-x", "--operation blocked-a", "--operation blocked-e")


def _last_tool_text(request):
    for message in reversed(request.get("messages", [])):
        if message.get("role") == "tool":
            return str(message.get("content", ""))
    return None


def edge_input(edge_id, caller, callee):
    return {"raw_edges": [{"edge_id": edge_id, "caller": caller, "callee": callee,
                           "reason": "EV1 live-SCC merge evidence", "evidence": [{"file": "input.c", "line": 1}]}]}


class StepRejected(Exception):
    """First verbatim unexpected rejection/error; the scenario stops permanently."""


def scenario_identity(scenario, request):
    const = scenario._state(request)["const_vars"]
    return f"--session {const['session_id']} --agent main --workspace {scenario.lane.workspace}"


def witness_queries(scenario, request):
    """Callgraph observation for the runner's independent SCC witness: one
    first page per (role, direction) at --limit 2, each followed by a
    continuation slot that follows the real response's next_after token."""
    steps = []
    for function in scenario.roles["S"] + scenario.roles["A"] + scenario.roles["B"]:
        for direction in ("callers", "callees"):
            steps.append(scenario._state_command(
                f"callgraph {scenario._identity(request)} --function {function} --direction {direction} --limit 2"))
            steps.append(lambda r=request, f=function, d=direction: scenario._continuation(r, f, d))
    return steps
