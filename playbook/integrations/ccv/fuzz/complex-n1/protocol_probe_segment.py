#!/usr/bin/env python3
"""Read-only cold replay probe: authenticate real history, then acknowledge current EOF."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(os.environ["CCV_FUZZ_SNAPSHOT"]) / "tests/mocker"))
import checker
import integration_playbook_segment as segment

if os.environ.get("N1_PROTOCOL_FIXED") == "1":
    import dated_receipts
    import owned_notifications
    segment.receipts.historical = dated_receipts.historical
    segment.completion_notifications = owned_notifications.completion_notifications


def main():
    try:
        envelope = json.load(sys.stdin)
        inp = json.loads(Path(envelope["transcript"]).read_text())
        messages = inp["request"]["context"]["messages"]
        segment.adapter.bind_request(inp)
        segment.completion_notifications(messages)
        if envelope["pointer"] == len(messages):
            result = {"pointer": len(messages), "assistant": {
                "content": [{"type": "text", "text": "READ_ONLY_REPLAY_EOF"}]}}
        else:
            result = segment.step(envelope)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
