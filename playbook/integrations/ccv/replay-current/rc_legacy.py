"""Preserve the archived lifecycle Qed closure as namespaced proof helpers."""
import hashlib
import json
import re
from pathlib import Path

from rc_lane import R20

LEGACY = ("lifecycle_core", "lifecycle_roof", "lifecycle_sat", "lifecycle_api",
          "lifecycle_brs", "lifecycle_edges", "lemmas_lifecycle_witness", "lifecycle")
RENAMES = {name: "lemmas_replay_old_" + name for name in LEGACY}


def prepare(lane):
    source = R20 / "proof/vst"
    target = lane.workspace / "proof/vst"
    pattern = re.compile(r"\b(" + "|".join(sorted(RENAMES, key=len, reverse=True)) + r")\b")
    records = []
    for name in LEGACY:
        original = (source / f"{name}.v").read_text()
        adapted = pattern.sub(lambda match: RENAMES[match.group()], original)
        destination = target / f"{RENAMES[name]}.v"
        previous = destination.read_text() if destination.exists() else None
        if previous != adapted:
            destination.write_text(adapted)
        records.append({"source": str(source / f"{name}.v"),
                        "target": str(destination),
                        "source_sha256": hashlib.sha256(original.encode()).hexdigest(),
                        "target_sha256": hashlib.sha256(adapted.encode()).hexdigest(),
                        "adaptation": "module identifier renaming only; all statements and Qed retained"})
    receipt = lane.out / "compat/legacy-module-map.json"
    receipt.parent.mkdir(parents=True, exist_ok=True)
    if receipt.exists():
        receipt.read_text()
    receipt.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n")
    return [f"{RENAMES[name]}.v" for name in LEGACY]


if __name__ == "__main__":
    import sys
    from rc_lane import Lane, SNAPSHOT_DIR
    lane = Lane(sys.argv[1], "R20 lifecycle compatibility proofs")
    files = prepare(lane)
    result = lane.cli(["bash", str(SNAPSHOT_DIR / "scripts/checks/formal/coq_make.sh"),
                       "proof/vst", "--incr", *files], timeout=14400, check=False)
    receipt = lane.out / "compat/legacy-compile.json"
    if receipt.exists():
        receipt.read_text()
    receipt.write_text(json.dumps({"files": files, "rc": result.returncode,
                                   "stdout": result.stdout, "stderr": result.stderr},
                                  ensure_ascii=False, indent=2) + "\n")
    raise SystemExit(result.returncode)
