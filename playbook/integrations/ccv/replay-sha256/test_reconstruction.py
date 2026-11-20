"""Checks of archival fidelity, current source binding, and fixed-scene adapters."""
import hashlib
import json
import re
import unittest
from pathlib import Path

import rc_content
import union_content
from rc_lane import ARCHIVE, CCV_HEAD, SNAPSHOT_DIR
from sha_analysis import lifecycle
from sha_sources import APIS, FUNCTIONS, PROOF
from union_contract import ARGUMENTS
from union_sources import ARCHIVE as UNION, PROPERTY, REQUEST_HASH, spec
from union_summary import extra_goal, goal, intent

HERE = Path(__file__).resolve().parent


class ReconstructionTests(unittest.TestCase):
    def test_current_candidate_not_old_c7(self):
        self.assertEqual(CCV_HEAD, "469d9982e0ffa6e5b8dfbc7c20ba7d9aff692a01")
        self.assertEqual((SNAPSHOT_DIR / "scripts/checks/formal/gen_lifecycle.py").read_bytes(),
                         (ARCHIVE.parents[1] / "scripts/checks/formal/gen_lifecycle.py").read_bytes())

    def test_sha_archival_exact_sets(self):
        self.assertEqual(len(FUNCTIONS), 25)
        self.assertEqual(len(APIS), 21)
        text = lifecycle()
        for target in APIS:
            self.assertIn("| API | " + target.split("::")[-1] + " |", text)
        self.assertIn("LIFECYCLE-PRE: NONE", text)
        self.assertIn("EXCLUDE: NONE", text)

    def test_sha_specs_are_not_rewritten(self):
        for target, original in APIS.items():
            text = rc_content.fn_refill(target)
            self.assertIn(original, text)
            self.assertIn("从已证明原件重建，非旧原文", text)
        for name in ("BSL_SAL_Calloc", "BSL_SAL_ClearFree", "CRYPT_MdCommonGetParam"):
            self.assertIn((PROOF / f"contract_extern/{name}.v").read_text(), rc_content.ext_refill(name))

    def test_union_original_goal_hash(self):
        self.assertEqual(REQUEST_HASH, hashlib.sha256(PROPERTY.encode()).hexdigest())
        self.assertEqual(REQUEST_HASH, "6583cb08835430a16d012edf4bc2724c21891a34ac788102ef3fb5dba1ec5237")
        self.assertIn(PROPERTY, extra_goal())
        self.assertIn(REQUEST_HASH, intent())
        self.assertIn("main", goal())

    def test_union_spec_and_body_are_verbatim(self):
        original = (UNION / "proof/vst/spec_word_view.v").read_text()
        for name in ("main", "word_view_update", "word_view_store_low"):
            self.assertIn(spec(name), original)
            draft = union_content.fn_refill("word_view::" + name)
            self.assertIn(spec(name), draft)
            self.assertIn((UNION / f"proof/vst/verif_word_view_{name}.v").read_text(), draft)
            self.assertTrue(ARGUMENTS[name])
        self.assertIn("p->whole", (UNION / "source-chain/run/input/src/word_view.c").read_text())
        self.assertIn("return p->low", (UNION / "source-chain/run/input/src/word_view.c").read_text())

    def test_counterexample_is_bound_to_actual_protocol(self):
        core = (SNAPSHOT_DIR / "scripts/checks/formal/coqlib/lifecycle_core.v").read_text()
        self.assertIn("malloc_compatible (ad_size a) (ad_ptr a)", core)
        old = (PROOF / "lifecycle.v").read_text()
        self.assertIn("| Sobj p ORaw => ctx_raw Ews p", old)
        self.assertIn("| Cfg x y m => sepcon (slot_res x) (sepcon (slot_res y) (mb_res m))", old)
        counter = (HERE / "compat/borrow_alignment.v").read_text()
        self.assertNotRegex(counter, r"\b(?:Admitted|admit|Axiom|Parameter)\b")
        self.assertIn("no_pointer_preserving_borrow_encoding", counter)
        self.assertIn("archived_raw_configuration_is_satisfiable", counter)
        self.assertTrue((HERE / "compat/kernel/borrow_alignment.vo").is_file())
        self.assertIn("Closed under the global context", (HERE / "compat/assumptions.log").read_text())

    def test_authored_sources_bounded(self):
        for path in HERE.glob("*.py"):
            code = [line for line in path.read_text().splitlines() if line.strip() and not line.lstrip().startswith("#")]
            self.assertLessEqual(len(code), 200, str(path))
        counter = HERE / "compat/borrow_alignment.v"
        self.assertLessEqual(len(counter.read_text().splitlines()), 200)


if __name__ == "__main__":
    unittest.main()
