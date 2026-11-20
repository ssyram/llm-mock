import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import rc_proof

ROOT = Path(__file__).resolve().parent


class ProofRefillTests(unittest.TestCase):
    def test_semantic_copy_preserves_generated_files_and_qed(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "results") as directory:
            base = Path(directory)
            source, ws = base / "r20", base / "workspace"
            vst, dest = source / "proof/vst", ws / "proof/vst"
            vst.mkdir(parents=True)
            dest.mkdir(parents=True)
            (source / "proof/nl-contract").mkdir()
            (source / "proof/assumptions-justification.md").write_text("unchanged assumptions")
            for name in ("rbtree.v", "cs_rbtree.v", "spec_rbtree.v", "rep_rbtree.v",
                         "lifecycle_brs.v", "goal_claims.v", "goals.v",
                         "verif_rbtree.v", "verif_rbtree_tree_new.v"):
                (vst / name).write_text("historical Qed.")
                (dest / name).write_text("current generated")
            (vst / "spec_extern").mkdir()
            (vst / "spec_extern/free.v").write_text("historical generated free")
            (dest / "spec_extern").mkdir()
            (dest / "spec_extern/free.v").write_text("current free")
            with patch.object(rc_proof, "R20", source):
                rc_proof.copy_contract_and_proof(ws, "contract")
                self.assertEqual((dest / "lifecycle_brs.v").read_text(), "historical Qed.")
                self.assertEqual((dest / "goal_claims.v").read_text(), "historical Qed.")
                self.assertEqual((dest / "rbtree.v").read_text(), "current generated")
                self.assertEqual((dest / "spec_extern/free.v").read_text(), "current free")
                self.assertEqual((dest / "verif_rbtree_tree_new.v").read_text(), "current generated")
                rc_proof.copy_contract_and_proof(ws, "prove")
                self.assertEqual((dest / "verif_rbtree_tree_new.v").read_text(), "historical Qed.")
                self.assertEqual((dest / "verif_rbtree.v").read_text(), "current generated")
                self.assertEqual((dest / "goals.v").read_text(), "historical Qed.")

    def test_contract_format_preserves_content_without_cancelled_h2(self):
        text = "## 形式契约映射\noriginal mapping\n## NL 数学成立论证\nmath\n## 反例构造尝试\ncounterexample\n"
        adapted = rc_proof.contract_text(text)
        self.assertIn("## NL 数学成立论证", adapted)
        self.assertNotIn("\n## 形式契约映射", adapted)
        self.assertIn("original mapping", adapted)
        self.assertIn("counterexample", adapted)
        self.assertEqual(adapted, rc_proof.contract_text(text))


if __name__ == "__main__":
    unittest.main()
