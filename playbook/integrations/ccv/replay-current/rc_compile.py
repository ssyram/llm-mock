"""Bounded direct Coq compatibility probes with append-only receipts."""
import hashlib
import json
import sys
import subprocess
import time
from pathlib import Path

from rc_lane import Lane


def main(run_id, names):
    lane = Lane(run_id, "R20 bounded compatibility probe")
    for name in names:
        source = Path(__file__).parent / "coq" / name
        data = source.read_bytes()
        target = lane.workspace / "proof/vst" / name
        if target.exists():
            previous = target.read_bytes()
            if previous != data:
                prior = lane.out / "compat" / f"prior-{target.stem}-{hashlib.sha256(previous).hexdigest()}.v"
                prior.parent.mkdir(parents=True, exist_ok=True)
                if prior.exists():
                    prior.read_bytes()
                prior.write_bytes(previous)
        target.write_bytes(data)
        args = ["coqc", "-R", str(target.parent), "", str(target)]
        start = time.time()
        try:
            result = lane.cli(args, timeout=90, check=False)
        except subprocess.TimeoutExpired as exc:
            receipt = lane.out / "compat" / f"compile-{source.stem}-{time.time_ns()}.json"
            receipt.parent.mkdir(parents=True, exist_ok=True)
            receipt.write_text(json.dumps({"command": args, "rc": None, "outcome": "timeout",
                                           "timeout_seconds": 90,
                                           "stdout_hex": (exc.stdout or b"").hex(),
                                           "stderr_hex": (exc.stderr or b"").hex()}, indent=2) + "\n")
            print(f"bounded probe timeout, no inner exit code: {receipt}", flush=True)
            return 124
        receipt = lane.out / "compat" / f"compile-{source.stem}-{time.time_ns()}.json"
        receipt.parent.mkdir(parents=True, exist_ok=True)
        receipt.write_text(json.dumps({"source_sha256": hashlib.sha256(data).hexdigest(),
                                       "command": args, "rc": result.returncode,
                                       "seconds": time.time() - start,
                                       "stdout": result.stdout, "stderr": result.stderr},
                                      ensure_ascii=False, indent=2) + "\n")
        print(json.dumps({"file": name, "rc": result.returncode, "receipt": str(receipt)}), flush=True)
        print(result.stdout + result.stderr, flush=True)
        if result.returncode:
            return result.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], sys.argv[2:]))
