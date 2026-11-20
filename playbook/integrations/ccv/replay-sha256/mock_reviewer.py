#!/usr/bin/env python3
"""Explicit local Mock reviewer process for the real canonical Claude judge backend."""
import hashlib
import json
import os
import sys
import time
from pathlib import Path


def main():
    prompt = sys.stdin.read()
    session = None
    for index, value in enumerate(sys.argv[:-1]):
        if value in {"--session-id", "--resume"}:
            session = sys.argv[index + 1]
    if not session:
        raise SystemExit("canonical judge did not provide a real session id")
    directory = Path(os.environ["CCV_FIXED_MOCK_REVIEW_DIR"])
    directory.mkdir(parents=True, exist_ok=True)
    stamp = str(time.time_ns()) + "-" + str(os.getpid())
    verdict = {"checks": [{"criterion": "Fixed historical union scenario (Mock)", "passed": True,
        "reason": "显式固定Mock裁决；实际canonical review协议执行，不冒充语义验证或真人批准。"}],
        "overall_passed": True, "blocking_issues": [],
        "summary": "Mock simulated reviewer: original union scene; not human or live business-model verification."}
    capture = {"mock": True, "pid": os.getpid(), "argv": sys.argv[1:],
               "canonical_judge_session_id": session,
               "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(), "prompt": prompt,
               "verdict": verdict, "historical_tool_result_replayed": False}
    (directory / (stamp + ".json")).write_text(json.dumps(capture, ensure_ascii=False, indent=2) + "\n")
    wrapper = {"type": "result", "subtype": "success", "is_error": False, "result": "",
               "structured_output": verdict, "session_id": session}
    print(json.dumps(wrapper, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
