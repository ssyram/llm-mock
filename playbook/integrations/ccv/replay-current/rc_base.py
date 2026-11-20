"""Archived lifecycle Qed on the shared current API/state types."""
import hashlib
import json
import re
import sys
import time
from pathlib import Path

from rc_lane import Lane, R20, SNAPSHOT_DIR

BASE = ("lifecycle_edges", "lemmas_lifecycle_witness", "lifecycle")
RENAMES = {name: "lemmas_replay_base_" + name for name in BASE}


def prepare(lane):
    records = []
    pattern = re.compile(r"\b(" + "|".join(sorted(RENAMES, key=len, reverse=True)) + r")\b")
    for name in BASE:
        source = R20 / "proof/vst" / f"{name}.v"
        original = source.read_text()
        text = pattern.sub(lambda match: RENAMES[match.group()], original)
        text = text.replace("lifecycle_brs.lib_pure", "lifecycle_brs.lib_pure_legacy")
        text = text.replace("lifecycle_brs.node_rep", "lifecycle_brs.legacy_node_rep")
        text = text.replace("lifecycle_brs.legacy_node_rep,",
                            "lifecycle_brs.legacy_node_rep, lifecycle_brs.node_rep,")
        target = lane.workspace / "proof/vst" / f"{RENAMES[name]}.v"
        previous = target.read_bytes() if target.exists() else None
        if previous != text.encode():
            if previous is not None:
                prior = lane.out / "compat" / f"prior-{target.stem}-{hashlib.sha256(previous).hexdigest()}.v"
                if prior.exists():
                    prior.read_bytes()
                prior.write_bytes(previous)
            target.write_text(text)
        records.append({"source": str(source), "target": str(target),
                        "source_sha256": hashlib.sha256(original.encode()).hexdigest(),
                        "target_sha256": hashlib.sha256(text.encode()).hexdigest(),
                        "adaptation": "module names and legacy arity/pure aliases only; public specs and Qed retained"})
    receipt = lane.out / "compat/base-module-map.json"
    receipt.parent.mkdir(parents=True, exist_ok=True)
    if receipt.exists():
        receipt.read_text()
    receipt.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n")
    return [f"{RENAMES[name]}.v" for name in BASE]


if __name__ == "__main__":
    lane = Lane(sys.argv[1], "R20 shared-type lifecycle Qed base")
    files = prepare(lane)
    result = lane.cli(["bash", str(SNAPSHOT_DIR / "scripts/checks/formal/coq_make.sh"),
                       "proof/vst", "--incr", *files], timeout=14400, check=False)
    receipt = lane.out / "compat/base-compile.json"
    if receipt.exists():
        previous = receipt.read_bytes()
        (receipt.parent / f"base-compile-prior-{time.time_ns()}.json").write_bytes(previous)
    receipt.write_text(json.dumps({"files": files, "rc": result.returncode,
                                   "stdout": result.stdout, "stderr": result.stderr},
                                  ensure_ascii=False, indent=2) + "\n")
    raise SystemExit(result.returncode)
