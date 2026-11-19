#!/usr/bin/env python3
"""Deterministic fence check for the shared controller decide-fence (no HTTP/OC).

Dual-mode, driven by the shipped mock_protocol.py source:
- OLD defect (ledger.record on CountLedger): reproduces the attempt2 fence
  failure deterministically on a fresh CountLedger built exactly as
  start_controller builds it (evidence/mock-fence-ledger-repro.json).
- FIXED fence (ledger._ingest + import time, commit 944a5a46): executes the
  exact new fence expression on a fresh CountLedger and verifies no exception,
  a machine_fault line appended to mock-ledger.jsonl, and the 500 reply path
  present in source (evidence/mock-fence-ledger-fixed-944a5a46.json).
Neither mode modifies the SUT or adds any alias.
"""
import hashlib
import json
import os
import sys
import tempfile
import traceback
from pathlib import Path

SUT = Path(os.environ.get("OC_MOCK_PRODUCT", "/tmp/oc-ev5829-sut/current-sut"))
sys.path.insert(0, str(SUT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cca_bench.mock_protocol import start_controller  # noqa: E402
from cca_bench.mock_steps import CountLedger  # noqa: E402
from ev_fw_adapter import ScenarioMachine  # noqa: E402

FENCE_LINES = (92, 106)


def sha16(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]


class RaisingScenario:
    """Stand-in replaying the attempt2 failure class inside decide."""

    def __call__(self, request):
        raise NameError("name 'request' is not defined")


def main():
    out = {"repro": "mock-fence-ledger-repro (offline, deterministic, no HTTP/no OC)",
           "sut": {"root": str(SUT),
                   "mock_protocol_sha16": sha16(SUT / "scripts/cca_bench/mock_protocol.py"),
                   "mock_steps_sha16": sha16(SUT / "scripts/cca_bench/mock_steps.py")}}
    source = (SUT / "scripts/cca_bench/mock_protocol.py").read_text().splitlines()
    out["fence_source_verbatim"] = [f"L{i+1}: {source[i]}" for i in range(FENCE_LINES[0] - 1, FENCE_LINES[1])]
    factory_doc = [line.strip() for line in source if "machine_factory" in line or "replaces the" in line]
    out["machine_factory_contract_lines"] = factory_doc

    run_dir = Path(tempfile.mkdtemp(prefix="fence-repro-"))
    # exactly how start_controller builds it: CountLedger(run_dir/mock-ledger.jsonl)
    ledger = CountLedger(run_dir / "mock-ledger.jsonl")
    out["ledger"] = {"constructed_by": "product mock_protocol.start_controller (adapter never constructs/injects a ledger)",
                     "construction_call": "CountLedger(Path(run_dir) / 'mock-ledger.jsonl')",
                     "type": f"{CountLedger.__module__}.{CountLedger.__name__}",
                     "public_methods": sorted(m for m in dir(ledger) if not m.startswith("__")),
                     "has_record": hasattr(ledger, "record")}

    machine = ScenarioMachine(RaisingScenario(), audit_dir=run_dir)
    out["adapter_machine"] = {"type": type(machine).__name__,
                              "exposes": sorted(m for m in ("decide", "faults", "resume") if hasattr(machine, m)),
                              "touches_ledger": False}

    raised = {}
    source_text = "\n".join(source)
    fixed = "ledger._ingest(" in source_text
    if fixed:
        ledger_path = run_dir / "mock-ledger.jsonl"
        try:
            # the exact expression the fixed fence executes (do_POST except-branch)
            ledger._ingest({"event": "machine_fault", "type": "NameError",
                            "error": "name 'request' is not defined",
                            "path": "/decide", "payload": {}, "ts": 0.0})
            raised["fence_expression"] = "NO ERROR (fixed fence _ingest accepted)"
        except Exception as exc:  # noqa: BLE001
            raised["fence_expression"] = f"{type(exc).__name__}: {exc}"
        lines = ledger_path.read_text().splitlines() if ledger_path.exists() else []
        raised["machine_fault_in_ledger"] = any('"machine_fault"' in line for line in lines)
        raised["reply_500_path_present"] = 'self._reply(500,' in source_text
        raised["import_time_present"] = "import time" in source_text
    else:
        try:
            machine.decide({"request": {"context": {"messages": []}}})
        except NameError:
            raised["machine_decide"] = "NameError: name 'request' is not defined (as in attempt2)"
            raised["machine_decide_traceback"] = traceback.format_exc().splitlines()[-4:]
        try:
            # the exact expression the old fence executed (mock_protocol.py do_POST except-branch)
            ledger.record("machine_fault", {"type": "NameError", "error": "name 'request' is not defined",
                                            "path": "/decide", "payload": {}})
            raised["fence_expression"] = "NO ERROR (unexpected)"
        except AttributeError as exc:
            raised["fence_expression"] = f"AttributeError: {exc}"
            raised["fence_traceback_tail"] = traceback.format_exc().splitlines()[-3:]
    out["deterministic_calls"] = raised

    if fixed:
        verdict = (raised["fence_expression"].startswith("NO ERROR")
                   and raised["machine_fault_in_ledger"] and raised["reply_500_path_present"]
                   and raised["import_time_present"])
        out["conclusion"] = ("Fixed fence (commit 944a5a46): the shipped _ingest expression runs clean on a "
                              "product-constructed CountLedger, appends machine_fault to mock-ledger.jsonl, and the "
                              "protocol-visible 500 reply path is present. Deterministic offline verification only; "
                              "the main lane's real-HTTP exception test remains the authoritative proof.")
    else:
        verdict = (not out["ledger"]["has_record"]
                   and "NameError" in raised.get("machine_decide", "")
                   and "AttributeError" in raised.get("fence_expression", ""))
        out["conclusion"] = ("On a product-constructed CountLedger, the fence expression "
                             "ledger.record(...) raises AttributeError before any HTTP layer is involved; "
                             "decide-side NameError was fenced-intent but never reached the protocol-visible 500 path. "
                             "Production-defect vs adapter-injection-contract question is left to the owner; "
                             "this repro modifies nothing in the SUT and adds no alias.")
    out["repro_confirms"] = verdict
    name = "mock-fence-ledger-fixed-944a5a46.json" if fixed else "mock-fence-ledger-repro.json"
    evidence = Path(__file__).resolve().parent / "evidence" / name
    evidence.parent.mkdir(exist_ok=True)
    evidence.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps({"mode": "fixed" if fixed else "old-defect", "repro_confirms": verdict,
                      "has_record": out["ledger"]["has_record"],
                      "fence_expression": raised.get("fence_expression"),
                      "evidence": str(evidence)}, indent=1))
    return 0 if verdict else 1


if __name__ == "__main__":
    sys.exit(main())
