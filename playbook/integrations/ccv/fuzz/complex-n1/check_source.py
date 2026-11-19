#!/usr/bin/env python3
"""Direct C execution, real CompCert/typed graph, production intent and one Git submission."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import traceback

from source_graph import generate
from graph_facts import require_graph
from host_execution import run_host
import analysis_text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=17)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    snapshot = args.snapshot.resolve(strict=True)
    sys.path[:0] = [str(snapshot / "scripts/checks/formal"), str(snapshot / "scripts/checks/tests"),
                   str(snapshot / "tests/mocker")]
    os.environ.pop("CCV_HOME", None)
    from _toolchain import activate
    activate()
    from _analysis_graph import write_graph, read_graph
    from _analysis_package import runtime_nodes, query
    from _clight_ir import load_translation_units
    from _function_identity import inventory, manifest_value
    from gen_callgraph import build_initial_graph
    from _analysis_draft import record_sections, contract_shape_lint
    from _analysis_records import environment_premise_errors, ownership_rows, separation_errors
    from _analysis_context import context
    from _analysis_test_workspace import reserve_batch, write_submission, settle_batch
    import analysis_intent
    import integration_worker
    ws = out / "ws"
    for folder in ("input/src", "proof/vst", "proof/nl-analysis"):
        (ws / folder).mkdir(parents=True, exist_ok=True)
    source, plan = generate(args.seed)
    (ws / "input/src/ext_b50.c").write_text(source)
    (out / "source-plan.json").write_text(json.dumps(plan, indent=2) + "\n")
    report = {"passed": False, "level": "direct-source-and-packet-check", "native_exit_passed": False,
              "source_sha256": plan["source_sha256"], "seed": args.seed}
    try:
        report["host"] = run_host(out, plan)
        commands = [["cc", "-E", "-P", str(ws / "input/src/ext_b50.c"), "-o", str(ws / "input/src/ext_b50.i")],
            ["clightgen", "-normalize", "-o", str(ws / "proof/vst/ext_b50.v"), str(ws / "input/src/ext_b50.i")]]
        for index, command in enumerate(commands):
            result = subprocess.run(command, capture_output=True, text=True, timeout=120)
            (out / f"compiler-{index}.log").write_text(result.stdout + result.stderr)
            result.check_returncode()
        functions = manifest_value(inventory(load_translation_units(ws / "proof/vst")))
        (ws / "proof/nl-analysis/functions.json").write_text(json.dumps(functions, indent=2) + "\n")
        (ws / "input/targets.yaml").write_text("targets: [memory_safety, leak_freedom]\narch: x86_64\n")
        graph = build_initial_graph(ws)
        report["actual_graph"] = require_graph(graph, plan)
        write_graph(ws, graph)
        (ws / "proof/nl-analysis/intent.md").write_text(analysis_text.intent(functions))
        analysis_intent.initialize(ws)
        analysis_intent.load_inputs(ws, expect_proposals=True)
        errors, count = [], 0
        for target, node in runtime_nodes(read_graph(ws)).items():
            if node.get("contract_baseline"):
                continue
            kind = "external" if node["kind"] == "external" else "SP-TD"
            path = ws / node["output"]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(analysis_text.external_draft(target) if kind == "external" else integration_worker.draft(target, node))
            record_sections(path, kind, bool(node["callees"]))
            contract_shape_lint(ws, node["output"], kind, target, errors)
            count += 1
        goal = analysis_text.goal(functions, report["actual_graph"])
        errors += environment_premise_errors(goal) + separation_errors(goal) + ownership_rows(goal)[2]
        if errors:
            raise AssertionError(errors)
        (ws / "proof/nl-analysis/goal.md").write_text(goal)
        (ws / ".gitignore").write_bytes((snapshot / "skills/config/gitignore").read_bytes())
        for command in (["git", "init", "-q"], ["git", "config", "user.name", "N1 local fixture"],
                        ["git", "config", "user.email", "n1@localhost"], ["git", "add", "-A"],
                        ["git", "commit", "-qm", "N1 real source fixture"]):
            subprocess.run(command, cwd=ws, check=True, capture_output=True)
        api = next(row["id"] for row in functions["functions"] if row["baseline_ident"] == "api")
        batch = reserve_batch(ws, [[f'SP-TD:["{api}"]']])[0]["batches"][0]["batch_id"]
        packet = context(ws, batch)
        write_submission(ws, batch, [analysis_text.member(entry["target"], entry) for entry in packet["targets"]])
        settled = settle_batch(ws, batch)
        if not runtime_nodes(read_graph(ws))[api]["submitted"]:
            raise AssertionError("actual N1 packet did not settle")
        if query(read_graph(ws), "complete")["complete"]:
            raise AssertionError("one packet must not falsely complete the representative graph")
        report.update(passed=True, rendered_and_validated_drafts=count, actual_packet=packet,
                      settled_receipt=settled, partial_submit_only=True)
    except Exception as exc:
        report["failure"] = f"{type(exc).__name__}: {exc}"
        (out / "failure.txt").write_text(traceback.format_exc())
    finally:
        from _analysis_rpc import control, read_record, registry
        if read_record(registry(ws)) is not None:
            (out / "owned-resident.json").write_text(json.dumps(control(ws, "metrics"), indent=2) + "\n")
            control(ws, "stop")
        report["source_commit"] = subprocess.check_output(["git", "-C", str(snapshot), "rev-parse", "HEAD"], text=True).strip()
        report["helper"] = os.environ.get("CCV_CLIGHT_INSPECTOR")
        report["sources"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                             for p in Path(__file__).parent.iterdir() if p.suffix in (".py", ".md", ".sh")}
        (out / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({k: report[k] for k in ("passed", "level", "native_exit_passed", "actual_graph", "failure") if k in report}))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
