"""Control-only test of child environment selection, not a typed-helper semantic run."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
SELECTED = ("test_analysis_scc_typed_probe.py", "test_analysis_external_call_sites.py",
            "test_analysis_publish_final_read.py")


class HelperSelection(unittest.TestCase):
    def test_three_children_receive_the_explicit_required_helper(self):
        spec = importlib.util.spec_from_file_location("transfer_runner", HERE / "run-transfer.py")
        runner = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(runner)
        native_run = subprocess.run
        observed = []

        def child(command, **kwargs):
            if len(command) > 1 and command[1] == str(HERE / "transfer_fixture_entry.py"):
                env = kwargs["env"]
                self.assertEqual(env["CCV_CLIGHT_INSPECTOR"], "/Users/ssyram/.local/bin/ccv-clight-inspector")
                self.assertEqual(env["CCV_REQUIRE_CLIGHT_HELPER"], "1")
                self.assertEqual(env["OPAMROOT"], "configured-x86-opamroot")
                observed.append(Path(command[command.index("--test") + 1]).name)
                return subprocess.CompletedProcess(command, 0, "Ran 1 test in 0s\nOK\n", "")
            return native_run(command, **kwargs)

        with tempfile.TemporaryDirectory(dir=HERE / "results", prefix="helper-env-control-") as temp:
            output = Path(temp) / "output"
            snapshot = Path.home() / ".ccv-mock/snap-c7f8feab9dab020cf447b257f820a349a7e60ce1"
            args = ["run-transfer.py", "--snapshot", str(snapshot), "--fsm-bin", "/unused/control-fsm",
                    "--output", str(output), "--jobs", "1", "--only", *SELECTED]
            with patch.object(sys, "argv", args), patch.dict(os.environ, {
                    "OPAMROOT": "configured-x86-opamroot", "CCV_CLIGHT_INSPECTOR": "/incorrect/inherited/helper"}), \
                    patch.object(runner.subprocess, "run", side_effect=child):
                self.assertEqual(runner.main(), 0)
            summary = json.loads((output / "summary.json").read_text())
            self.assertEqual(set(observed), set(SELECTED))
            self.assertEqual(summary["planned"], 3)
            path = HERE / "results/helper-env-control-probe.json"
            if path.exists():
                path.read_text()
            path.write_text(json.dumps({"control_only_not_native_pass": True,
                "selected": observed, "helper": summary["helper"], "child_environment_assertions_passed": True}, indent=2) + "\n")


if __name__ == "__main__":
    unittest.main()
