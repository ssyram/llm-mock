import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from rc_compat import install
from rc_lane import R20
from rc_ledger import adapt as adapt_ledger
from rc_proof import copy_contract_and_proof
from rc_provider import canonical_directive

ROOT = Path(__file__).resolve().parent


class CurrentCompatibilityTests(unittest.TestCase):
    def test_install_preserves_business_claims_and_guards(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "results") as directory:
            root = Path(directory)
            lane = SimpleNamespace(workspace=root / "workspace", out=root / "output")
            (lane.out / "compat").mkdir(parents=True)
            copy_contract_and_proof(lane.workspace, "contract")
            install(lane, "contract")
            report = json.loads((lane.out / "compat/installed-contract.json").read_text())
            self.assertEqual(set(report["business_byte_equal"]),
                             {"spec_rbtree.v", "rep_rbtree.v", "goal_claims.v"})
            for name in report["business_byte_equal"]:
                self.assertEqual((lane.workspace / "proof/vst" / name).read_bytes(),
                                 (R20 / "proof/vst" / name).read_bytes())
            wrapper = (lane.workspace / "proof/vst/lifecycle.v").read_text()
            self.assertIn("Theorem node_sat : lifecycle_edges.node_sat_spec.", wrapper)
            self.assertIn("map replay_event ReplayLifecycle.witness_events", wrapper)
            self.assertIn("replay_realized_events", wrapper)
            self.assertIn("replay_run_sat_events", wrapper)
            self.assertEqual(wrapper.count("<<<CCV-CERT:witness BEGIN>>>"), 1)
            self.assertEqual(wrapper.count("<<<CCV-CERT:witness END>>>"), 1)
            brs = (lane.workspace / "proof/vst/lifecycle_brs.v").read_text()
            self.assertIn("(_ga:GA)", brs)
            self.assertIn("Forall replay_node_shape", brs)
            self.assertNotIn("sat (", brs)
            files = list((lane.workspace / "proof/vst").glob("*.v"))
            for path in files:
                os.utime(path, ns=(1200000000000000000, 1200000000000000000))
            timestamps = {path: path.stat().st_mtime_ns for path in files}
            copy_contract_and_proof(lane.workspace, "contract", keep_compat=True)
            install(lane, "contract")
            self.assertEqual(timestamps, {path: path.stat().st_mtime_ns for path in files})

    def test_ledger_six_columns_preserve_all_archived_cells(self):
        original = (R20 / "proof/assumptions-justification.md").read_text()
        adapted = adapt_ledger(original)
        self.assertEqual(adapt_ledger(adapted), adapted)
        old_rows = [line for line in original.splitlines() if line.startswith("| EXTERNAL |")]
        new_rows = [line for line in adapted.splitlines() if line.startswith("| EXTERNAL |")]
        self.assertEqual(len(old_rows), 2)
        for old, new in zip(old_rows, new_rows):
            cells = [cell.strip() for cell in new.strip("|").split("|")]
            self.assertEqual(len(cells), 6)
            self.assertEqual(cells[3], "框架标准合同（手册）")
            for cell in [part.strip() for part in old.strip("|").split("|")]:
                self.assertIn(cell, new)

    def test_canonical_directive_is_one_fresh_tool_call(self):
        tool = "fsm_fsm_try_transition"
        directive = {"tool": tool, "arguments": {"target": "DONE", "evidence": "probe"}}
        message = {"role": "user", "content": "RC_REPLAY_CANONICAL_TOOL: " + json.dumps(directive)}
        request = {"messages": [message]}
        self.assertEqual(canonical_directive(request, {tool}), (tool, directive["arguments"]))
        request["messages"].append({"role": "assistant", "tool_calls": [
            {"function": {"name": tool, "arguments": json.dumps(directive["arguments"])}}]})
        self.assertEqual(canonical_directive(request, {tool}), (None, None))
        request = {"messages": [{"role": "user", "content": "Review transcript:\n" + message["content"]}]}
        self.assertIsNone(canonical_directive(request, {tool}))


if __name__ == "__main__":
    unittest.main()
