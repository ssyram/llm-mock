#!/usr/bin/env python3
"""Real c transcripts/ledger plus read-only stable-engine positive and negative replay."""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent
SNAPSHOT = Path.home() / ".ccv-mock/snap-c7f8feab9dab020cf447b257f820a349a7e60ce1"
sys.path.insert(0, str(SNAPSHOT / "tests/mocker"))
import checker
import integration_playbook_receipts as legacy
from integration_playbook_segment import completion_notifications as legacy_notices
import dated_receipts
import owned_notifications

RUN = HERE / "results/native-lane/n1-s17-c"
INPUTS = json.loads((HERE / "results/protocol-cause-c/captured-script-inputs.json").read_text())
OUTPUT = None


def changed_date(inp, date):
    messages = inp["request"]["context"]["messages"]
    _, (left, right) = dated_receipts.host_date(messages)
    text = messages[0]["content"]
    messages[0]["content"] = text[:left] + date + text[right:]


class ProtocolCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.previous = os.environ.get("CCV_SMOKE_OUT")
        os.environ["CCV_SMOKE_OUT"] = str(RUN)
        cls.ledger_hash = hashlib.sha256((RUN / "rounds.jsonl").read_bytes()).hexdigest()

    @classmethod
    def tearDownClass(cls):
        if cls.previous is None:
            os.environ.pop("CCV_SMOKE_OUT", None)
        else:
            os.environ["CCV_SMOKE_OUT"] = cls.previous
        if cls.ledger_hash != hashlib.sha256((RUN / "rounds.jsonl").read_bytes()).hexdigest():
            raise AssertionError("read-only test changed the original live ledger")

    def test_pre_rollover_real_receipts_match_unchanged(self):
        inp = INPUTS["130"]
        for pointer in (2, 4):
            self.assertEqual(dated_receipts.historical(inp, pointer), legacy.historical(inp, pointer))

    def test_actual_rollover_recovers_only_three_real_issued_replies(self):
        inp = INPUTS["131"]
        self.assertEqual(dated_receipts.host_date(INPUTS["130"]["request"]["context"]["messages"])[0], "Thu Nov 19 2026")
        self.assertEqual(dated_receipts.host_date(inp["request"]["context"]["messages"])[0], "Fri Nov 20 2026")
        for pointer in (2, 4, 6):
            with self.assertRaisesRegex(ValueError, "no matching live emission"):
                legacy.historical(inp, pointer)
            old = copy.deepcopy(inp)
            changed_date(old, "Thu Nov 19 2026")
            self.assertEqual(dated_receipts.historical(inp, pointer), legacy.historical(old, pointer))
        (OUTPUT / "accepted-real-prefixes.json").write_text(json.dumps([
            {"pointer": p, "raw_echo_key": legacy.prefix_key(inp, p),
             "issued_prefix": legacy.prefix_key(old, p)} for p in (2, 4, 6)], indent=2) + "\n")

    def test_unissued_reply_and_mutated_prior_tool_result_fail(self):
        bad = copy.deepcopy(INPUTS["131"])
        bad["request"]["context"]["messages"][6]["content"][0]["id"] = "unissued-tool-id"
        with self.assertRaisesRegex(ValueError, "no matching live emission"):
            dated_receipts.historical(bad, 6)
        bad = copy.deepcopy(INPUTS["131"])
        bad["request"]["context"]["messages"][3]["content"] = [{"type": "text", "text": "damaged negative-case receipt"}]
        with self.assertRaisesRegex(ValueError, "no matching live emission"):
            dated_receipts.historical(bad, 4)

    def test_anchor_model_session_and_unobserved_or_bad_dates_fail(self):
        mutations = [lambda i: i["request"]["context"]["messages"][0].update(content=i["request"]["context"]["messages"][0]["content"] + "\nchanged FSM anchor"),
                     lambda i: i.update(model="other-model"),
                     lambda i: i["request"]["options"].update(sessionId="other-session"),
                     lambda i: changed_date(i, "Sat Nov 21 2026"),
                     lambda i: changed_date(i, "Thu Nov 20 2026")]
        for mutate in mutations:
            bad = copy.deepcopy(INPUTS["131"])
            mutate(bad)
            with self.assertRaisesRegex(ValueError, "no matching live emission"):
                dated_receipts.historical(bad, 2)

    def test_legitimate_late_worker6_notice_is_not_a_duplicate(self):
        messages = INPUTS["132"]["request"]["context"]["messages"][:-1]
        self.assertEqual(len(legacy_notices(messages)), 6)
        self.assertEqual(owned_notifications.completion_notifications(messages), legacy_notices(messages))
        bad = copy.deepcopy(messages)
        bad.append(copy.deepcopy(messages[75]))
        with self.assertRaisesRegex(ValueError, "unknown, duplicate or malformed"):
            owned_notifications.completion_notifications(bad)

    def test_owned_error_is_fatal_and_unknown_or_damaged_notices_stay_rejected(self):
        messages = INPUTS["132"]["request"]["context"]["messages"]
        with self.assertRaisesRegex(ValueError, "owned worker failed: ses_e0b76c63"):
            owned_notifications.completion_notifications(messages)
        with self.assertRaisesRegex(ValueError, "unknown, duplicate or malformed"):
            legacy_notices(messages)
        text = checker.text_of(messages[-1]["content"])
        sid = "ses_e0b76c63affez05cuwejxdoXeq"
        for damaged in (text.replace(sid, "unknown-session"), text.replace("Agent failed:", "Agent completed:"),
                        text.replace(f"session_id: {sid}", "session_id: wrong-payload-owner"),
                        text.replace(f"{sid}  (general)  idle", f"{sid}  (general)  busy")):
            bad = copy.deepcopy(messages)
            bad[-1]["content"] = damaged
            with self.assertRaisesRegex(ValueError, "unknown, duplicate or malformed"):
                owned_notifications.completion_notifications(bad)

    def test_real_n1_segment_cold_historical_bindings(self):
        transcript = OUTPUT / "real-wrapper-transcript.json"
        transcript.write_text(json.dumps(INPUTS["131"]))
        env = {**os.environ, "CCV_FUZZ_SNAPSHOT": str(SNAPSHOT),
               "CCV_N1_PLAN": str(RUN / "n1-source-plan.json"),
               "CCV_SMOKE_WS": "/Users/ssyram/.ccv-mock/lanes/n1-s17-c/workspaces/n1-s17-c"}
        rows = []
        for pointer, expected in ((2, 4), (4, 6), (6, 8)):
            envelope = {"with": {"scenario": "callgraph"}, "transcript": str(transcript), "pointer": pointer}
            result = subprocess.run([sys.executable, str(HERE / "n1_segment.py")], input=json.dumps(envelope),
                                    capture_output=True, text=True, env=env, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), {"pointer": expected, "result": "advance"})
            rows.append({"actual_wrapper": "n1_segment.py", "pointer": pointer, "advanced_to": expected})
        (OUTPUT / "real-wrapper-history.json").write_text(json.dumps(rows, indent=2) + "\n")

    def test_cold_stable_engine_real_capture_and_negatives(self):
        engine = HERE.parents[4] / "target/cca-prefix-checkpoint/playbook/mock2.mjs"
        cases = [("legacy-date", False, INPUTS["131"], False), ("fixed-date", True, INPUTS["131"], True)]
        damaged = copy.deepcopy(INPUTS["131"])
        damaged["request"]["context"]["messages"][6]["content"][0]["arguments"]["command"] += " altered"
        cases += [("unissued", True, damaged, False), ("owned-error", True, INPUTS["132"], False)]
        evidence = []
        for label, fixed, inp, passed in cases:
            env = {**os.environ, "CCV_FUZZ_SNAPSHOT": str(SNAPSHOT), "N1_PROTOCOL_FIXED": "1" if fixed else "0"}
            result = subprocess.run(["node", str(engine), "--playbook", str(HERE / "protocol-probe.md"), "--no-cache"],
                                    input=json.dumps(inp), capture_output=True, text=True, env=env, timeout=90)
            result.check_returncode()
            value = json.loads(result.stdout)
            (OUTPUT / (label + ".json")).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
            if passed:
                self.assertEqual(value["content"][0]["text"], "READ_ONLY_REPLAY_EOF")
            else:
                self.assertEqual(value["error"]["status"], 422)
                self.assertIn("owned worker failed" if label == "owned-error" else "no matching live emission", value["error"]["message"])
            evidence.append({"case": label, "read_only_replay_accepted": "error" not in value})
        (OUTPUT / "cold-replay.json").write_text(json.dumps(evidence, indent=2) + "\n")


def main():
    global OUTPUT
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    OUTPUT = args.output.resolve()
    OUTPUT.mkdir(parents=True, exist_ok=False)
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(ProtocolCases))
    report = {"passed": result.wasSuccessful(), "tests": result.testsRun, "failures": len(result.failures),
              "errors": len(result.errors), "native_exit_passed": False, "original_run_read_only": str(RUN),
              "ledger_sha256": hashlib.sha256((RUN / "rounds.jsonl").read_bytes()).hexdigest(),
              "sources": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in HERE.iterdir() if p.suffix in (".py", ".md")}}
    (OUTPUT / "result.json").write_text(json.dumps(report, indent=2) + "\n")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
