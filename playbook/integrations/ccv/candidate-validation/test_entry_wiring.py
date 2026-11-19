"""Cheap self-test: ccv-env candidate override, run-transfer binding modes, aggregation.

Wiring-level only; no 29 matrix / 21 wave / N1 execution. A passing run here does NOT
count as testing any future fix candidate.
"""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
CCV_ENV = HERE.parent / "ccv-env.sh"
CCV_REPO = "/Users/ssyram/workspace/work-fv/c-code-verify/.local/MAIN-cca-to-ccv"
FSM = ("/Users/ssyram/workspace/work-fv/c-code-verify/.pi/01a1e92d-d955-7243-865d-871702e1c484"
       "/rebase-x86-runtime-ready/oi/bin/mcp-server-fsm")
CANDIDATE = os.environ.get("CCV_SELFCHECK_CANDIDATE", "cb855d477cdecfdcc3e09eb5366ccbe8fa99d3a0")
C7 = "c7f8feab9dab020cf447b257f820a349a7e60ce1"
C7_SNAP = Path.home() / ".ccv-mock" / f"snap-{C7}"
RUN_TRANSFER = HERE.parent / "fuzz/run-transfer.py"


def sh(*command, env=None, cwd=None):
    return subprocess.run([str(part) for part in command], capture_output=True, text=True, env=env,
                          cwd=cwd)


def bash_env(script, candidate=None):
    env = {k: v for k, v in os.environ.items()}
    if candidate:
        env["CCV_MOCK_CANDIDATE"] = candidate
    return sh("bash", "-c", f'source "{CCV_ENV}"; {script}', env=env)


class CandidateEnvSelection(unittest.TestCase):
    def test_default_stays_c7(self):
        result = bash_env('printf "%s %s" "$CCV_HEAD" "${CCV_MOCK_CANDIDATE:-}"')
        self.assertEqual(result.stdout, f"{C7} ")

    def test_candidate_override_rebinds_head_and_snapshot(self):
        result = bash_env('printf "%s %s" "$CCV_HEAD" "$SNAPSHOT_DIR"', candidate=CANDIDATE)
        self.assertEqual(result.stdout, f"{CANDIDATE} {Path.home()}/.ccv-mock/snap-{CANDIDATE}")

    def test_candidate_snapshot_ensure_records_actual_package(self):
        result = bash_env('snapshot_ensure && printf "%s %s" "$(git -C "$SNAPSHOT_DIR" rev-parse HEAD)"'
                          ' "$CCV_CALLGRAPH_PACKAGE_ACTUAL"', candidate=CANDIDATE)
        self.assertEqual(result.returncode, 0, result.stderr)
        head, package = result.stdout.split()
        self.assertEqual(head, CANDIDATE)
        upstream = json.loads(sh("git", "-C", CCV_REPO, "show",
                                 f"{CANDIDATE}:third_party/callgraph/UPSTREAM.json").stdout)
        self.assertEqual(package, upstream["commit"])


class TransferBindingModes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.work = Path(tempfile.mkdtemp(dir="/private/tmp", prefix="ccv-candval-wire-"))
        cls.overlay = cls.work / "overlay"
        cls.report = cls.work / "overlay-report.json"
        result = sh("python3", HERE / "overlay_build.py", "--ccv-repo", CCV_REPO,
                    "--candidate", CANDIDATE, "--overlay-dir", cls.overlay, "--report", cls.report)
        assert result.returncode == 0, result.stderr

    def validate(self, *extra, snapshot=None):
        return sh("python3", RUN_TRANSFER, "--snapshot", snapshot or self.overlay,
                  "--fsm-bin", FSM, "--validate-only", *extra)

    def test_legacy_validate_passes_on_c7_snapshot(self):
        if not C7_SNAP.is_dir():
            self.skipTest(f"legacy snapshot absent: {C7_SNAP}")
        result = self.validate(snapshot=C7_SNAP)
        self.assertEqual(result.returncode, 0, result.stderr)
        binding = json.loads(result.stdout)
        self.assertEqual(binding["mode"], "legacy-c7")
        self.assertEqual(binding["production_commit"], C7)

    def test_candidate_validate_passes_on_overlay(self):
        result = self.validate("--production-commit", CANDIDATE, "--overlay-report", self.report)
        self.assertEqual(result.returncode, 0, result.stderr)
        binding = json.loads(result.stdout)
        self.assertEqual(binding["mode"], "candidate-overlay")
        self.assertEqual(binding["production_commit"], CANDIDATE)
        self.assertEqual(binding["material_commit"], C7)

    def test_candidate_mode_rejects_wrong_production(self):
        result = self.validate("--production-commit", C7, "--overlay-report", self.report)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("production commit mismatch", result.stderr)

    def test_candidate_mode_rejects_dirty_overlay(self):
        dirty = self.overlay / "scripts/checks/tests/zz-dirty-probe.txt"
        dirty.write_text("x")
        try:
            result = self.validate("--production-commit", CANDIDATE, "--overlay-report", self.report)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("dirty", result.stderr)
        finally:
            dirty.unlink()

    def test_legacy_guard_rejects_overlay_without_candidate_mode(self):
        result = self.validate()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("pinned source commit", result.stderr)


class BindingAggregation(unittest.TestCase):
    def setUp(self):
        self.work = Path(tempfile.mkdtemp(dir="/private/tmp", prefix="ccv-candval-bind-"))
        (self.work / "wave").mkdir()
        verdict = {"source": {"commit": CANDIDATE, "snapshot": "/nowhere"}}
        (self.work / "wave/case.json").write_text(json.dumps(verdict))
        (self.work / "wave/wave.json").write_text(json.dumps(
            {"mode": "execute", "runs": [{"run": "graph-s1-n8", "state": "passed",
                                          "verdict": str(self.work / "wave/case.json")}]}))
        (self.work / "transfer").mkdir()
        (self.work / "transfer/summary.json").write_text(json.dumps(
            {"binding": {"mode": "candidate-overlay", "production_commit": CANDIDATE,
                         "material_commit": C7}}))
        n1 = self.work / "n1d/run/n1-graph-evidence.json"
        n1.parent.mkdir(parents=True)
        n1.write_text(json.dumps({"completed": {"fn_count": 16, "node_count": 19,
                                                "edge_count": 28, "scc": [["rec_even", "rec_odd"]]}}))
        (self.work / "overlay-report.json").write_text(json.dumps(
            {"production_commit": CANDIDATE, "material_commit": C7, "restored_files": [],
             "overlay_commit": "x"}))

    def aggregate(self):
        return sh("python3", HERE / "collect_binding.py", "--results", self.work,
                  "--candidate", CANDIDATE, "--fsm-bin", FSM)

    def test_clean_binding_aggregates_without_mismatch(self):
        result = self.aggregate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout)["mismatches"], [])

    def test_stale_c7_verdict_is_contamination(self):
        verdict = json.loads((self.work / "wave/case.json").read_text())
        verdict["source"]["commit"] = C7
        (self.work / "wave/case.json").write_text(json.dumps(verdict))
        result = self.aggregate()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("!= candidate", result.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
