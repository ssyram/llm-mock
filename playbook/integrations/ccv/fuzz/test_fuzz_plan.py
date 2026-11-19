"""Generator guarantees: reproducible decisions, meaningful sizes, reachable checks."""
import json
from pathlib import Path
import unittest
from fuzz_plan import AXES, plan_for


class PlanTests(unittest.TestCase):
    def test_seed_binds_graph_choices_and_events_not_wall_clock(self):
        for axis in AXES:
            first = json.dumps(plan_for(axis, 17, 16), sort_keys=True)
            self.assertEqual(first, json.dumps(plan_for(axis, 17, 16), sort_keys=True))
            self.assertNotEqual(first, json.dumps(plan_for(axis, 18, 16), sort_keys=True))
            self.assertNotIn('"created"', first)

    def test_sizes_and_required_assertions(self):
        for axis in AXES:
            for size in (8, 16, 32):
                plan = plan_for(axis, 3, size)
                graph = plan["graph"]
                self.assertEqual(graph["node_count"], size + len(graph["externals"]))
                self.assertEqual(graph["edge_count"], sum(map(len, graph["edges"].values())))
                self.assertGreaterEqual(graph["edge_count"], size - 2)
                self.assertGreater(len(plan["required_assertions"]), 2)
                self.assertIn(axis, [e["op"] for e in plan["events"]])
                self.assertEqual(plan["events"][-1]["op"], "final")
                self.assertFalse(any(e.get("mode") == "observe" for e in plan["events"]))

    def test_migration_units_account_for_all_29_files(self):
        plan = json.loads(Path(__file__).with_name("transfer-scenarios.json").read_text())
        files = [f for unit in plan["units"] for f in unit["files"]]
        self.assertEqual(len(files), 29)
        self.assertEqual(len(set(files)), 29)
        self.assertEqual(set(files), set(plan["source_sha256"]))
        self.assertEqual(len(plan["units"]), 5)

    def test_source_size_limit(self):
        for path in Path(__file__).parent.glob("*.py"):
            lines = [l for l in path.read_text().splitlines() if l.strip() and not l.lstrip().startswith("#")]
            self.assertLessEqual(len(lines), 200, str(path))


if __name__ == "__main__":
    unittest.main()
