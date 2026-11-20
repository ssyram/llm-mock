"""Local Mock wire checks; never counted as canonical business-run evidence."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


class MockReviewerWireTests(unittest.TestCase):
    def test_echoes_only_the_supplied_judge_session(self):
        with tempfile.TemporaryDirectory(prefix=".tmp-mock-review-", dir=HERE) as directory:
            env = dict(os.environ, CCV_FIXED_MOCK_REVIEW_DIR=directory)
            result = subprocess.run([sys.executable, str(HERE / "mock_reviewer.py"),
                                     "--session-id", "unit-only-session"],
                input="Explicit unit fixture, not business-run evidence.", env=env,
                capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)
            output = json.loads(result.stdout)
            self.assertEqual(output["session_id"], "unit-only-session")
            self.assertTrue(output["structured_output"]["overall_passed"])
            files = list(Path(directory).glob("*.json"))
            self.assertEqual(len(files), 1)
            capture = json.loads(files[0].read_text())
            self.assertTrue(capture["mock"])
            self.assertFalse(capture["historical_tool_result_replayed"])
            self.assertIn("not human", output["structured_output"]["summary"])

    def test_missing_canonical_session_fails_closed(self):
        result = subprocess.run([sys.executable, str(HERE / "mock_reviewer.py")], input="unit fixture",
                                capture_output=True, text=True, timeout=15)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("did not provide", result.stderr)
        self.assertFalse(result.stdout)

    def test_all_shell_entrypoints_parse(self):
        for script in HERE.glob("*.sh"):
            result = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
