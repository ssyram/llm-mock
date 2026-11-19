#!/usr/bin/env python3
"""Reuse the committed CCV harness; local-only bootstrap timeout and Analysis stop."""
import hashlib
import json
import os
from pathlib import Path
import shlex
import sys
import time
import urllib.parse
import urllib.request

HERE = Path(__file__).resolve().parent


def api(method, path, payload=None):
    import harness as h
    query = urllib.parse.urlencode({"directory": str(h.WORKSPACE)})
    separator = "&" if "?" in path else "?"
    request = urllib.request.Request(
        f"http://127.0.0.1:{h.OC_PORT}{path}{separator}{query}", method=method,
        data=None if payload is None else json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
            request, timeout=240 if path == "/agent" else 30) as response:
        body = response.read()
        return response.status, json.loads(body) if body else None


def describe(playbook, snapshot):
    import integration_playbook_mount
    value = integration_playbook_mount.describe(playbook, snapshot)
    interpreter = str(Path(sys.executable).resolve(strict=True))
    argv = [interpreter, str(HERE / "normal_reply.py"), str(Path(playbook).resolve())]
    value.update(argv=argv, command=shlex.join(argv), requested_interpreter=sys.executable,
                 interpreter_sha256=hashlib.sha256(Path(interpreter).read_bytes()).hexdigest(),
                 cache_policy="private prefix cache for main/worker; auxiliary --no-cache")
    value["sources"] += [{"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        for path in (HERE / "normal-playbook.md", HERE / "normal_segment.py", HERE / "normal_worker.py",
                     HERE / "normal_reply.py", Path(__file__))]
    return value


def watch(timeout):
    import checker
    import harness as h
    deadline = time.monotonic() + timeout
    root = json.loads((h.OUT / "run.json").read_text())["root"]
    while time.monotonic() < deadline:
        status = h.read_status()
        if status.get("phase") == "endpoint":
            receipt = json.loads((h.OUT / "analysis-exit.json").read_text())
            if not receipt["transition"] or checker.current_state(root, "main")[1] != "V_TRANSFORM":
                raise AssertionError("Analysis exit receipt/state mismatch")
            return 0
        if status.get("phase") == "failed":
            return 2
        _, messages = h.api("GET", f"/session/{root}/message?limit=1")
        for message in messages:
            error = message.get("info", {}).get("error")
            if error:
                (h.OUT / "host-error.json").write_text(json.dumps(error, indent=2) + "\n")
                checker.set_status(phase="failed", t="CG", detail="native host model request failed")
                return 3
        time.sleep(2)
    checker.set_status(phase="failed", t="CG", detail="budget exhausted before Analysis exit")
    return 4


def main():
    snapshot = Path(sys.argv[sys.argv.index("--snapshot") + 1]).resolve(strict=True)
    sys.path.insert(0, str(snapshot / "tests/mocker"))
    import harness_callgraph_integration as native
    import harness as h
    from integration_native_lane import Lane
    prepare = Lane.prepare

    def prepare_lane(self):
        prepare(self)
        self.env["CCV_FUZZ_SNAPSHOT"] = str(snapshot)
        os.environ["CCV_FUZZ_SNAPSHOT"] = str(snapshot)

    Lane.prepare = prepare_lane
    h.api = api
    native.describe = describe
    if os.environ.get("CCV_NATIVE_STARTUP_PROBE") == "1":
        from native_startup_probe import watch_first_request
        native.watch = watch_first_request
    else:
        native.watch = watch
    return native.main()


if __name__ == "__main__":
    raise SystemExit(main())
