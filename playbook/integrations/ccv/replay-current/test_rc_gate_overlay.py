import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import rc_gate_overlay as overlay

ROOT = Path(__file__).resolve().parent


class CommittedOverlayTests(unittest.TestCase):
    def fixture(self, root):
        snapshot, repo = root / "snapshot", root / "repository"
        lane = SimpleNamespace(workspace=root / "workspace", out=root / "output")
        lane.workspace.mkdir()
        old, new = {}, {}
        for relative in overlay.FILES:
            target = snapshot / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            old[relative] = b"VALUE = 1\n"
            new[relative] = b"VALUE = 2\n"
            target.write_bytes(old[relative])
        commit = "f" * 40

        def git(_repo, *args):
            if args == ("rev-parse", "HEAD"):
                return (overlay.PREFIX + "\n").encode()
            if args == ("rev-parse", commit + "^{commit}"):
                return (commit + "\n").encode()
            if args[:1] == ("rev-parse",):
                ref, relative = args[1].split(":", 1)
                data = old[relative] if ref == overlay.PREFIX else new[relative]
                return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest().encode()
            if args[:1] == ("show",):
                ref, relative = args[1].split(":", 1)
                return old[relative] if ref == overlay.PREFIX else new[relative]
            if args == ("diff", "--name-only", "HEAD"):
                return "\n".join(relative for relative in overlay.FILES
                                 if (snapshot / relative).read_bytes() != old[relative]).encode()
            raise AssertionError(args)

        return lane, snapshot, repo, commit, old, new, git

    def test_exact_file_overlay_and_dual_source_receipt(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "results") as directory:
            lane, snapshot, repo, commit, old, new, git = self.fixture(Path(directory))
            with patch.object(overlay, "git", side_effect=git), \
                 patch.object(overlay, "consumers", return_value=[]), \
                 patch.object(overlay.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)):
                result = overlay.apply(lane, snapshot, repo, commit)
            self.assertEqual(result["snapshot_git_head"], overlay.PREFIX)
            self.assertEqual(result["delivery_suffix_commit"], commit)
            self.assertEqual(set(result["snapshot_tracked_diff"]), set(overlay.FILES))
            for relative in overlay.FILES:
                self.assertEqual((snapshot / relative).read_bytes(), new[relative])
            receipt = json.loads((lane.out / "delivery-overlay" / f"committed-{commit}.json").read_text())
            self.assertTrue(receipt["snapshot_directory_is_not_full_source_identity"])
            self.assertEqual(len(receipt["overlay_files"]), len(overlay.FILES))

    def test_existing_committed_two_file_lineage(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "results") as directory:
            lane, snapshot, repo, prior, old, current, base_git = self.fixture(Path(directory))
            commit = "e" * 40
            def blob(data):
                return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
            rows = []
            for relative in overlay.FILES[:2]:
                (snapshot / relative).write_bytes(current[relative])
                rows.append({"path": relative, "after_sha256": hashlib.sha256(current[relative]).hexdigest(),
                             "committed_suffix_blob": blob(current[relative])})
            receipt = lane.out / "delivery-overlay" / f"committed-{prior}.json"
            receipt.parent.mkdir(parents=True)
            receipt.write_text(json.dumps({"delivery_suffix_commit": prior, "overlay_files": rows}))
            def git(repository, *args):
                if args == ("rev-parse", commit + "^{commit}"):
                    return commit.encode()
                if args[0] in ("show", "rev-parse") and args[1].startswith(commit + ":"):
                    return b"VALUE = 3\n" if args[0] == "show" else blob(b"VALUE = 3\n").encode()
                return base_git(repository, *args)
            with patch.object(overlay, "git", side_effect=git), \
                 patch.object(overlay, "consumers", return_value=[]), \
                 patch.object(overlay.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)):
                result = overlay.apply(lane, snapshot, repo, commit)
            for row in result["overlay_files"][:2]:
                self.assertEqual(row["prior_committed_source"]["commit"], prior)
            self.assertIsNone(result["overlay_files"][2]["prior_committed_source"])
            for relative in overlay.FILES:
                self.assertEqual((snapshot / relative).read_bytes(), b"VALUE = 3\n")

    def test_busy_snapshot_refused_without_writes(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "results") as directory:
            lane, snapshot, repo, commit, old, _new, git = self.fixture(Path(directory))
            with patch.object(overlay, "git", side_effect=git), \
                 patch.object(overlay, "consumers", return_value=[{"pid": 123}]), \
                 patch.object(overlay.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)):
                with self.assertRaisesRegex(RuntimeError, "in use"):
                    overlay.apply(lane, snapshot, repo, commit)
            for relative in overlay.FILES:
                self.assertEqual((snapshot / relative).read_bytes(), old[relative])

    def test_uncommitted_reference_refused(self):
        with self.assertRaisesRegex(RuntimeError, "committed 40-hex"):
            overlay.apply(None, None, None, "working-tree")


if __name__ == "__main__":
    unittest.main()
