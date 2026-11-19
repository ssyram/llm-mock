"""Cheap self-test: overlay construction mechanics and cold-path source resolution.

Not run here: 29 slow matrix, 21-wave, N1 full chain. Uses a committed pseudo-candidate
(default cb855d477) only to prove the rebind wiring; it proves nothing about future fixes.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
CCV_REPO = "/Users/ssyram/workspace/work-fv/c-code-verify/.local/MAIN-cca-to-ccv"
CANDIDATE = os.environ.get("CCV_SELFCHECK_CANDIDATE", "cb855d477cdecfdcc3e09eb5366ccbe8fa99d3a0")
PLAN = json.loads((HERE.parent / "fuzz/transfer-scenarios.json").read_text())
MATERIALS = sorted({name for unit in PLAN["units"] for name in unit["files"]})
C7 = PLAN["source_commit"]
C7_SNAP = Path.home() / ".ccv-mock" / f"snap-{C7}"
PROBE = """
import importlib.util, json, subprocess, sys
root = sys.argv[1]
sys.path[:0] = [root + "/tests/mocker", root + "/scripts/checks/tests"]
out = {"toplevel": subprocess.run(["git", "-C", root, "rev-parse", "--show-toplevel"],
      capture_output=True, text=True).stdout.strip(), "origins": {}}
for name in ("integration_commands", "_analysis_test_workspace", "integration_native_fsm",
             "_analysis_fixed_contract_fixture", "_analysis_reentry_fixture"):
    spec = importlib.util.find_spec(name)
    out["origins"][name] = spec.origin if spec else None
print(json.dumps(out))
"""


def sh(*command, **kwargs):
    return subprocess.run([str(part) for part in command], capture_output=True, text=True, **kwargs)


class OverlayMechanics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.work = Path(tempfile.mkdtemp(dir="/private/tmp", prefix="ccv-candval-"))
        cls.overlay = cls.work / "overlay"
        cls.report_path = cls.work / "overlay-report.json"
        result = sh("python3", HERE / "overlay_build.py", "--ccv-repo", CCV_REPO,
                    "--candidate", CANDIDATE, "--overlay-dir", cls.overlay, "--report", cls.report_path)
        assert result.returncode == 0, result.stderr
        cls.report = json.loads(cls.report_path.read_text())

    def test_three_identities_are_distinct_and_true(self):
        git = lambda *parts: sh("git", "-C", CCV_REPO, *parts).stdout.strip()
        self.assertEqual(self.report["production_commit"], git("rev-parse", CANDIDATE + "^{commit}"))
        self.assertEqual(self.report["material_commit"], C7)
        self.assertNotEqual(self.report["overlay_commit"], self.report["production_commit"])
        self.assertEqual(sh("git", "-C", self.overlay, "rev-parse", "HEAD").stdout.strip(),
                         self.report["overlay_commit"])
        self.assertEqual(sh("git", "-C", self.overlay, "rev-parse", "HEAD^").stdout.strip(),
                         self.report["production_commit"])

    def test_diff_touches_only_restored_test_materials(self):
        diff = sh("git", "-C", self.overlay, "diff", "--name-only", CANDIDATE).stdout.split()
        self.assertEqual(sorted(diff), sorted(self.report["restored_files"]))
        for path in diff:
            self.assertTrue(path.startswith("scripts/checks/tests/"), path)
        self.assertEqual(sh("git", "-C", self.overlay, "status", "--porcelain").stdout.strip(), "")
        restored_names = {Path(p).name for p in self.report["restored_files"]}
        self.assertEqual(restored_names - set(MATERIALS), set(self.report["closure_files"]))
        self.assertEqual(set(self.report["closure_files"]),
                         {"_analysis_fixed_contract_fixture.py", "_analysis_reentry_fixture.py"})
        self.assertFalse(self.report["closure_matches_known4"])
        self.assertEqual(self.report["known4_unreferenced"],
                         ["_scc_e2e_host_run.py", "_scc_private_runtime_probe.py"])
        self.assertNotIn("test_analysis_present_count.py", restored_names)

    def test_material_hashes_still_pinned_to_c7_plan(self):
        for name in MATERIALS:
            blob = (self.overlay / "scripts/checks/tests" / name).read_bytes()
            self.assertEqual(hashlib.sha256(blob).hexdigest(), PLAN["source_sha256"][name], name)

    def test_retained_current_helpers_not_overridden(self):
        for row in self.report["retained_current"]:
            path = self.overlay / "scripts/checks/tests" / row["file"]
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), row["candidate_sha256"])

    def test_cold_path_child_resolves_overlay_not_c7(self):
        result = sh("python3", "-c", PROBE, self.overlay, cwd=self.overlay,
                    env={k: v for k, v in os.environ.items() if k != "PYTHONPATH"})
        self.assertEqual(result.returncode, 0, result.stderr)
        probe = json.loads(result.stdout)
        self.assertEqual(probe["toplevel"], str(self.overlay))
        for name, origin in probe["origins"].items():
            self.assertTrue(origin and origin.startswith(str(self.overlay)), (name, origin))
            self.assertNotIn(C7_SNAP.name, origin)

    def test_cold_path_probe_discriminates_c7_snapshot(self):
        if not C7_SNAP.is_dir():
            self.skipTest(f"legacy snapshot absent: {C7_SNAP}")
        result = sh("python3", "-c", PROBE, C7_SNAP, cwd=C7_SNAP,
                    env={k: v for k, v in os.environ.items() if k != "PYTHONPATH"})
        probe = json.loads(result.stdout)
        for name, origin in probe["origins"].items():
            self.assertTrue(origin.startswith(str(C7_SNAP)), (name, origin))


if __name__ == "__main__":
    unittest.main(verbosity=2)
