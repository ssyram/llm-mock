"""Keep completed-notice checks; classify a genuine owned worker error as failure."""
import re
import checker
import integration_mock_adapter as adapter
from integration_playbook_segment import completion_notifications as completed_notifications

ERROR = re.compile(
    r'<agent id="(?P<sid>[^"\s]+)" state="error">\n'
    r'<summary>Agent failed: 整体Mock真实worker</summary>\n'
    r'<agent_error>\nSubagent failed \(session_id: (?P=sid)\): (?P<reason>.+)\n'
    r'</agent_error>\n</agent>\n<!-- opencode:subagents -->\n'
    r'Your subagents at this point:\n(?P<roster>.*)', re.S)


def started_workers(messages):
    calls, started = {}, set()
    for message in messages:
        if message["role"] == "assistant":
            calls.update({b["id"]: b for b in message["content"] if b.get("type") == "toolCall"})
        elif message["role"] == "toolResult" and not message.get("isError"):
            call = calls.get(message.get("toolCallId"), {})
            arguments = call.get("arguments", {})
            text = checker.text_of(message.get("content"))
            if (adapter.canonical(call.get("name", "")) == "agent" and
                    arguments.get("description") == "整体Mock真实worker" and
                    arguments.get("subagent_type") == "general" and text.startswith("Started ")):
                match = re.search(r"(?m)^session_id: (\S+)$", text)
                if match:
                    started.add(match[1])
    return started


def completion_notifications(messages):
    for index, message in enumerate(messages):
        if message["role"] != "user":
            continue
        text = checker.text_of(message.get("content"))
        match = ERROR.fullmatch(text)
        if not match:
            continue
        prefix = messages[:index]
        completed = completed_notifications(prefix)
        completed_ids = {re.match(r'<agent id="([^"\s]+)"',
                         checker.text_of(messages[p]["content"]))[1] for p in completed}
        sid = match["sid"]
        if (sid not in started_workers(prefix) or sid in completed_ids or
                not re.search(r"(?m)^  " + re.escape(sid) + r"  \(general\)  idle$", match["roster"])):
            raise ValueError("unknown, duplicate or malformed worker completion notification")
        raise ValueError(f"owned worker failed: {sid}: {match['reason']}")
    return completed_notifications(messages)
