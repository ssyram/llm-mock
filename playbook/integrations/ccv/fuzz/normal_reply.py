#!/usr/bin/env python3
"""Stable prefix cache for main/workers only; state-sensitive auxiliary gates stay live."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


def cache_arguments(kind, out):
    return ["--cache-dir", str(out / "mock2-cache")] if kind in ("main", "worker") else ["--no-cache"]


def main():
    raw = sys.stdin.buffer.read()
    inp = json.loads(raw)
    snapshot = Path(os.environ["CCV_FUZZ_SNAPSHOT"])
    sys.path.insert(0, str(snapshot / "tests/mocker"))
    import scenario
    kind = scenario.classify(inp["request"]["context"]["messages"])
    here = Path(__file__).resolve().parent
    engine = Path(sys.argv[1]).resolve() / "mock2.mjs"
    argv = [shutil.which("node"), str(engine), "--playbook", str(here / "normal-playbook.md")]
    out = Path(os.environ["CCV_SMOKE_OUT"])
    cache = kind in ("main", "worker")
    argv += cache_arguments(kind, out)
    deps = [here / name for name in ("normal_segment.py", "normal_worker.py", "normal_reply.py")]
    env = {**os.environ, "PLAYBOOK2_DEPS": json.dumps({str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in deps})}
    with (out / "reply-dispatch.jsonl").open("a") as stream:
        stream.write(json.dumps({"kind": kind, "cache": cache, "argv": argv}) + "\n")
    result = subprocess.run(argv, input=raw, stdout=sys.stdout.buffer, stderr=sys.stderr.buffer, env=env)
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
