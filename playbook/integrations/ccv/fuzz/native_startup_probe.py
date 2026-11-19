"""Stop after the first real OC request and matching live model emission, not Analysis."""
import json
import time


def watch_first_request(timeout):
    import checker
    import harness as h
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if h.read_status().get("phase") == "failed":
            return 2
        captures = sorted((h.OUT / "captures").glob("req-*-openai-completions.json"))
        rounds = h.OUT / "rounds.jsonl"
        rows = [json.loads(line) for line in rounds.read_text().splitlines()] if rounds.exists() else []
        emission = next((r for r in rows if r.get("kind") == "playbook-emission"), None)
        main = next((r for r in rows if r.get("kind") == "main-step"), None)
        if captures and emission and main:
            request = json.loads(captures[0].read_text())
            calls = [b for b in emission["assistant"]["content"] if b.get("type") == "toolCall"]
            if request["request"]["model"] != "mock-model" or not calls:
                raise AssertionError("first native request/emission does not match the Mock tool path")
            receipt = {"passed": True, "level": "native-oc-first-mock-request",
                       "not_analysis_exit": True, "request": str(captures[0]),
                       "api": request["api"], "model": request["request"]["model"],
                       "main_action": main["action"], "emission_prefix": emission["prefix"],
                       "tools": [call["name"] for call in calls]}
            (h.OUT / "startup-probe.json").write_text(json.dumps(receipt, indent=2) + "\n")
            checker.set_status(phase="startup-probe-stop", t="CG", detail="first real Mock request/emission; no Analysis exit claimed")
            return 0
        time.sleep(0.2)
    checker.set_status(phase="failed", t="CG", detail="startup probe budget exhausted before live model emission")
    return 4
