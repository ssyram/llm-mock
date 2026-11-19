"""Direct checks of local model decisions and unchanged-source receipt reuse."""
import hashlib
import json
from pathlib import Path
import sys
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from normal_reply import cache_arguments

HERE = Path(__file__).resolve().parent
SNAPSHOT = Path.home() / ".ccv-mock/snap-c7f8feab9dab020cf447b257f820a349a7e60ce1"


class WiringTests(unittest.TestCase):
    def test_auxiliary_model_calls_never_use_prefix_cache(self):
        for kind in ("judge:intake", "judge:reasoning", "stop-gate", "watcher", "meta"):
            self.assertEqual(cache_arguments(kind, Path("private")), ["--no-cache"])
        for kind in ("main", "worker"):
            self.assertEqual(cache_arguments(kind, Path("private")), ["--cache-dir", "private/mock2-cache"])

    def test_normal_worker_has_no_deliberate_rejection_actions(self):
        sys.path.insert(0, str(SNAPSHOT / "tests/mocker"))
        import normal_worker as worker
        entry = {"target": "f::f", "output": "proof/nl-analysis/fn-f--f.md", "callers": []}
        context = {"kind": "WP-BU", "targets": [entry]}
        with patch.object(worker.base, "_common_prefix", return_value=({}, {})), \
             patch.object(worker.base, "_worker_identity", return_value=("ccv-analysis-wp-bu", "W_ANALYZE", "root", "actor", {"target": "f::f"})), \
             patch.object(worker.base, "_context", return_value=context), \
             patch.object(worker.base, "_batch_id", return_value="b1"), \
             patch.object(worker.base, "_task_dir", return_value=Path("task")), \
             patch.object(worker.checker, "memo"), \
             patch.object(worker.checker, "ws", return_value=Path("ws")), \
             patch.object(worker.probe, "nodes", return_value={"f::f": {"callees": []}}), \
             patch.object(worker.base, "worker_walk") as walk:
            worker.run(object(), {})
        steps, done, emit = walk.call_args.args[2:5]
        self.assertFalse(any("bad" in key or "terminal" in key for key in steps))
        self.assertEqual(steps[-3:], ["submission", "self-check", "finish"])
        self.assertEqual(json.loads(emit["submission"][0][1]["content"])["members"][0]["target"], "f::f")
        self.assertTrue(callable(done["finish"]))

    def test_29_pinned_sources_and_publish_only_budget_adaptation(self):
        plan = json.loads((HERE / "transfer-scenarios.json").read_text())
        for name, expected in plan["source_sha256"].items():
            self.assertEqual(hashlib.sha256((SNAPSHOT / "scripts/checks/tests" / name).read_bytes()).hexdigest(), expected)
        adaptation = plan["adaptations"]["test_analysis_publish_final_read.py"]
        raw = (SNAPSHOT / "scripts/checks/tests/test_analysis_publish_final_read.py").read_bytes()
        old = b"capture_output=True, text=True, timeout=60)"
        self.assertEqual(raw.count(old), 1)
        executed = raw.replace(old, b"capture_output=True, text=True, timeout=180)")
        self.assertEqual(hashlib.sha256(executed).hexdigest(), adaptation["executed_sha256"])
        compile(executed, "publish-budget-adapted", "exec")

    def test_fixture_entry_discovers_tests_preserves_failure_and_connects_daemons(self):
        with tempfile.TemporaryDirectory(dir=HERE / "results", prefix="fixture-entry-probe-") as temp:
            root = Path(temp)
            probe = root / "test_probe.py"
            source = "import unittest\nclass Probe(unittest.TestCase):\n def test_real(self):\n  self.assertTrue({value})\nif __name__ == '__main__': unittest.main()\n"
            for label, value, expected in (("pass", "True", 0), ("fail", "False", 1)):
                probe.write_text(source.format(value=value))
                result = subprocess.run([sys.executable, str(HERE / "transfer_fixture_entry.py"),
                    "--test", str(probe), "--snapshot", str(SNAPSHOT), "--output", str(root / label)],
                    capture_output=True, text=True)
                self.assertEqual(result.returncode, expected, result.stderr)
                self.assertIn("Ran 1 test", result.stderr)
            probe.write_text("""import socket,tempfile,unittest
from pathlib import Path
from _proof_spawn_engine import FsmLab
class Probe(unittest.TestCase):
 def test_connect_ready_after_each_restart(self):
  binary=Path('/Users/ssyram/workspace/work-fv/c-code-verify/.pi/01a1e92d-d955-7243-865d-871702e1c484/rebase-x86-runtime-ready/oi/bin/mcp-server-fsm')
  with tempfile.TemporaryDirectory(dir='/private/tmp',prefix='ccv-wire-') as tmp:
   lab=FsmLab(binary,Path(tmp)/'lab')
   try:
    for _ in range(3):
     lab.start()
     with socket.socket(socket.AF_UNIX) as stream:
      self.assertEqual(stream.connect_ex(str(lab.data_dir/'server.sock')),0)
     lab.stop()
   finally: lab.stop()
if __name__ == '__main__': unittest.main()
""")
            result = subprocess.run([sys.executable, str(HERE / "transfer_fixture_entry.py"),
                "--test", str(probe), "--snapshot", str(SNAPSHOT), "--output", str(root / "native")],
                capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            daemons = json.loads((root / "native/owned-daemons.json").read_text())
            self.assertEqual(len(daemons), 3)
            self.assertTrue(all(row["ready_after_s"] >= 0 and row["exit_code"] is not None for row in daemons))
            for row in daemons:
                row["log_text"] = Path(row["log"]).read_text()
            report = HERE / "results/fixture-entry-probe.json"
            if report.exists():
                report.read_text()
            report.write_text(json.dumps({
                "unittest_pass_exit": 0, "unittest_failure_exit": 1,
                "owned_daemon_restarts": daemons}, indent=2) + "\n")

    def test_passed_wave_execution_sources_are_still_identical(self):
        from merge_transfer_receipts import WAVE_SOURCES
        wave = HERE / "results/acceptance-v2-a/wave"
        summary = json.loads((wave / "wave.json").read_text())
        self.assertEqual((summary["planned"], summary["passed"], summary["skipped"]), (21, 21, 0))
        for row in summary["runs"]:
            verdict = json.loads(Path(row["verdict"]).read_text())
            for name in WAVE_SOURCES:
                self.assertEqual(verdict["source"]["source_sha256"][str(HERE / name)],
                                 hashlib.sha256((HERE / name).read_bytes()).hexdigest())


if __name__ == "__main__":
    unittest.main()
