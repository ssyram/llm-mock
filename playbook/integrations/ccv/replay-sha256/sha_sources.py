"""Exact archival sources for the independent, non-random SHA256 replay."""
import hashlib
import json
import re
from pathlib import Path

from rc_lane import ARCHIVE

WARNING = "> 从已证明原件重建，非旧原文。Mock 固定场景；不冒充历史发言或真人批准。\n"
PROOF = ARCHIVE / "proof/vst"
CERT = json.loads((ARCHIVE / "original-delivery/cert.json").read_text())
FUNCTIONS = CERT["scope"]["functions_verified"]
APIS = {s["function_id"]: s["funspec_coq"] for s in CERT["scope"]["api_funspecs"]["specs"]}
DECL = re.compile(r"^(?:Definition|Lemma|Theorem|Example|Corollary|Inductive|Record|Fixpoint)\s+", re.M)


def declaration(path, name):
    text = path.read_text()
    match = re.search(r"^(?:Definition|Lemma|Theorem|Example)\s+" + re.escape(name) + r"\b", text, re.M)
    if not match:
        raise ValueError(f"missing declaration {path}:{name}")
    following = DECL.search(text, match.end())
    return text[match.start():following.start() if following else len(text)].strip()


def spec(target):
    if target in APIS:
        return APIS[target]
    module, name = target.split("::")
    return declaration(PROOF / f"spec_{module}.v", name + "_spec")


def citations(target):
    module, name = target.split("::")
    return [f"proof/vst/spec_{module}.v#{name}_spec",
            f"proof/vst/verif_{module}_{name}.v",
            f"source-chain/run/input/src/{module}.i"]


def inventory(destination):
    paths = [ARCHIVE / "original-delivery/cert.json",
             ARCHIVE / "original-delivery/assumptions-justification.md",
             ARCHIVE / "source-chain/run/input/targets.yaml"]
    paths += sorted(PROOF.rglob("*.v"))
    paths += sorted((ARCHIVE / "source-chain/run/input/src").glob("*.i"))
    rows = []
    for path in paths:
        data = path.read_bytes()
        rows.append({"source": str(path), "sha256": hashlib.sha256(data).hexdigest(),
                     "bytes": len(data)})
    comparisons = []
    for module in ("sha2_256", "noasm_sha256"):
        archived = ARCHIVE / f"source-chain/run/input/src/{module}.i"
        current = ARCHIVE.parents[1] / f"tests/sha256/{module}.i"
        comparisons.append({"archive": str(archived), "tests": str(current),
                            "equal": archived.read_bytes() == current.read_bytes()})
    if not all(row["equal"] for row in comparisons):
        raise ValueError("historical/test input bytes differ")
    result = {"historical_deliver": "b7b86d2f81705016373edf71e9a1566c387933aa",
              "reconstruction": "从已证明原件重建，非旧原文", "sources": rows,
              "input_comparisons": comparisons, "functions": FUNCTIONS,
              "api_functions": list(APIS), "historical_results_are_current_results": False}
    Path(destination).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return result
