#!/usr/bin/env python3
"""N1 mount using the stable cache policy and its own playbook/dependency closure."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from normal_reply import cache_arguments


def main():
    raw = sys.stdin.buffer.read()
    inp = json.loads(raw)
    sys.path.insert(0, str(Path(os.environ["CCV_FUZZ_SNAPSHOT"]) / "tests/mocker"))
    import scenario
    kind = scenario.classify(inp["request"]["context"]["messages"])
    argv = [shutil.which("node"), str(Path(sys.argv[1]).resolve() / "mock2.mjs"),
            "--playbook", str(HERE / "n1-playbook.md")]
    out = Path(os.environ["CCV_SMOKE_OUT"])
    argv += cache_arguments(kind, out)
    deps = [p for p in HERE.iterdir() if p.suffix in (".py", ".md")]
    deps += [Path(os.environ["CCV_N1_PLAN"]), HERE.parent / "normal_worker.py", HERE.parent / "normal_segment.py"]
    env = {**os.environ, "PLAYBOOK2_DEPS": json.dumps({str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in deps})}
    with (out / "reply-dispatch.jsonl").open("a") as stream:
        stream.write(json.dumps({"kind": kind, "cache": kind in ("main", "worker"), "argv": argv}) + "\n")
    return subprocess.run(argv, input=raw, stdout=sys.stdout.buffer, stderr=sys.stderr.buffer, env=env).returncode


if __name__ == "__main__":
    raise SystemExit(main())
