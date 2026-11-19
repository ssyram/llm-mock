#!/usr/bin/env python3
"""N1-only wrapper; shared N0 files and the CCV snapshot stay read-only."""
import hashlib
import json
import os
from pathlib import Path
import shlex
import sys

from source_graph import generate

MAIN_PROMPT = ("CCV-SMOKE-ANALYSIS-MOCK N1: 真实16定义函数，分支汇合、下降互递归SCC、provider、固定malloc/free。"
               "先读AGENTS与工具链，使用当前库存/上下文完成Analyze；真SYNTH出口到V_TRANSFORM后即停。模型文字为机械Mock，不是语义证明。")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import normal_entry

base_describe = normal_entry.describe


def describe(playbook, snapshot):
    value = base_describe(playbook, snapshot)
    value["argv"][1] = str(HERE / "n1_reply.py")
    value["command"] = shlex.join(value["argv"])
    source, plan = generate(int(os.environ.get("CCV_N1_SEED", "17")))
    value["n1"] = {"generator": plan["generator"], "seed": plan["seed"],
                   "source_sha256": plan["source_sha256"], "expected_batches": 18, "max_batches": 24}
    value["sources"] += [{"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
                         for path in HERE.iterdir() if path.suffix in (".py", ".md", ".sh")]
    return value


def main():
    snapshot = Path(sys.argv[sys.argv.index("--snapshot") + 1]).resolve(strict=True)
    sys.path.insert(0, str(snapshot / "tests/mocker"))
    sys.path.insert(0, str(snapshot / "scripts/checks/formal"))
    import harness as h
    import harness_ext2 as ext
    import scenario_callgraph_integration as scenario
    scenario.MAIN_PROMPT = MAIN_PROMPT
    from integration_native_lane import Lane
    prepare, preprocess = Lane.prepare, ext.preprocess

    def prepare_n1(self):
        prepare(self)
        source, plan = generate(int(os.environ.get("CCV_N1_SEED", "17")))
        (h.OUT / "ext_b50.c").write_text(source)
        path = h.OUT / "n1-source-plan.json"
        path.write_text(json.dumps(plan, indent=2) + "\n")
        self.env["CCV_N1_PLAN"] = str(path)
        os.environ["CCV_N1_PLAN"] = str(path)

    Lane.prepare = prepare_n1
    ext.preprocess = lambda ignored: preprocess(h.OUT / "ext_b50.c")
    normal_entry.describe = describe
    return normal_entry.main()


if __name__ == "__main__":
    raise SystemExit(main())
