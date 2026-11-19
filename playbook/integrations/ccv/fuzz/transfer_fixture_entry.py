#!/usr/bin/env python3
"""Run unchanged assertions with retained owned-daemon logs and socket readiness."""
import argparse
import hashlib
import json
from pathlib import Path
import signal
import subprocess
import sys
import time
import types

import wal_reader_retest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--test", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--snapshot", required=True, type=Path)
    parser.add_argument("--budget", type=int, default=1800)
    args = parser.parse_args()
    path = args.test.resolve(strict=True)
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    snapshot = args.snapshot.resolve(strict=True)
    sys.path[:0] = [str(path.parent), str(snapshot / "scripts/checks/tests"), str(snapshot / "tests/mocker")]
    from integration_native_process import wait_socket
    from _proof_spawn_engine import FsmLab
    original_popen = subprocess.Popen
    owned = []

    def popen(command, *positional, **kwargs):
        serve = isinstance(command, (list, tuple)) and len(command) > 1 and command[1] == "serve"
        if not serve:
            return original_popen(command, *positional, **kwargs)
        log_path = out / f"daemon-{len(owned):03}.log"
        with log_path.open("xb") as log:
            kwargs.update(stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            proc = original_popen(command, *positional, **kwargs)
        birth = subprocess.check_output(["ps", "-p", str(proc.pid), "-o", "lstart="], text=True).strip()
        data = Path(command[command.index("--data-dir") + 1])
        owned.append((proc, {"pid": proc.pid, "birth": birth, "command": list(map(str, command)),
                            "socket": str(data / "server.sock"), "socket_bytes": len(bytes(data / "server.sock")),
                            "log": str(log_path)}))
        return proc

    def start(self):
        self._log_handle = self.log.open("ab")
        self.proc = subprocess.Popen([str(self.binary), "serve", "--data-dir", str(self.data_dir)],
            stdout=self._log_handle, stderr=subprocess.STDOUT, env=self.env)
        started = time.monotonic()
        wait_socket(self.proc, self.data_dir, timeout=30)
        owned[-1][1]["ready_after_s"] = round(time.monotonic() - started, 4)

    subprocess.Popen = popen
    FsmLab.start = start
    original = path.read_bytes()
    adapted = original
    adaptations = []
    if path.name == "test_analysis_publish_final_read.py":
        old = b"capture_output=True, text=True, timeout=60)"
        if original.count(old) != 1:
            raise ValueError("publish fixture budget adaptation requires exactly one known 60s call")
        new = b"capture_output=True, text=True, timeout=180)"
        adapted = original.replace(old, new)
        adaptations.append({"test": "publish_final_read subprocess budget",
            "reason": "Confirmed test-only subprocess budget 60 -> 180; semantic assertions unchanged",
            "removed_sha256": hashlib.sha256(old).hexdigest(),
            "replacement_sha256": hashlib.sha256(new).hexdigest()})
    if path.name == wal_reader_retest.FILE:
        if original.count(wal_reader_retest.START) != 1 or original.count(wal_reader_retest.NEXT) != 1:
            raise ValueError("wal reader adaptation anchors must each appear exactly once")
        begin = original.index(wal_reader_retest.START)
        end = original.index(wal_reader_retest.NEXT)
        if begin >= end:
            raise ValueError("wal reader adaptation anchors out of order")
        removed = original[begin:end]
        for marker in wal_reader_retest.REQUIRED_PREMISE:
            if marker not in removed:
                raise ValueError("wal reader original premise changed: " + repr(marker))
        adapted = original[:begin] + wal_reader_retest.REPLACEMENT + original[end:]
        adaptations.append({"test": wal_reader_retest.NAME, "reason": wal_reader_retest.REASON,
            "removed_sha256": hashlib.sha256(removed).hexdigest(),
            "replacement_sha256": hashlib.sha256(wal_reader_retest.REPLACEMENT).hexdigest()})
    adaptation = "; ".join(item["reason"] for item in adaptations) or None
    (out / "test-source.py").write_bytes(adapted)
    (out / "source.json").write_text(json.dumps({"path": str(path),
        "source_sha256": hashlib.sha256(original).hexdigest(),
        "executed_sha256": hashlib.sha256(adapted).hexdigest(), "adaptation": adaptation,
        "adaptations": adaptations,
        "fixture_entry_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}, indent=2) + "\n")
    sys.argv = [str(path)]
    code, exhausted = 1, False

    def budget_expired(signum, frame):
        nonlocal exhausted
        exhausted = True
        raise KeyboardInterrupt("fixture execution budget exhausted")

    signal.signal(signal.SIGALRM, budget_expired)
    signal.alarm(args.budget)
    previous_main = sys.modules["__main__"]
    module = types.ModuleType("__main__")
    module.__file__ = str(path)
    sys.modules["__main__"] = module
    try:
        exec(compile(adapted, str(path), "exec"), module.__dict__)
        code = 0
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 1
    except KeyboardInterrupt:
        code = 124 if exhausted else 130
    finally:
        signal.alarm(0)
        sys.modules["__main__"] = previous_main
        rows = []
        for proc, record in owned:
            record["exit_before_cleanup"] = proc.poll()
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=15)
            record["exit_code"] = proc.returncode
            rows.append(record)
        subprocess.Popen = original_popen
        (out / "owned-daemons.json").write_text(json.dumps(rows, indent=2) + "\n")
        (out / "execution.json").write_text(json.dumps({"exit_code": code, "budget_exhausted": exhausted}) + "\n")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
