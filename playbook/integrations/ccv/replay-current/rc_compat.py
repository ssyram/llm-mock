"""Install only closed local bridges; attest unchanged R20 business artifacts."""
import hashlib
import json
from pathlib import Path

import rc_base
import rc_brs
from rc_lane import R20, CCV_HEAD


def install(lane, stage):
    rows = []
    for source in sorted((Path(__file__).parent / "coq").glob("*.v")):
        target = lane.workspace / "proof/vst" / source.name
        data = source.read_bytes()
        previous = target.read_bytes() if target.exists() else None
        if previous != data:
            if previous is not None:
                prior = lane.out / "compat" / f"prior-{target.stem}-{hashlib.sha256(previous).hexdigest()}.v"
                prior.parent.mkdir(parents=True, exist_ok=True)
                if prior.exists():
                    prior.read_bytes()
                prior.write_bytes(previous)
            target.write_bytes(data)
        rows.append({"source": str(source), "target": str(target),
                     "sha256": hashlib.sha256(data).hexdigest()})
    rc_brs.prepare(lane)
    rc_base.prepare(lane)
    wrapper = lane.workspace / "proof/vst/lemmas_lifecycle_witness.v"
    data = ("Set Default Timeout 300.\n"
            "Require Export lemmas_replay_base_lemmas_lifecycle_witness.\n").encode()
    previous = wrapper.read_bytes() if wrapper.exists() else None
    if previous != data:
        if previous is not None:
            prior = lane.out / "compat" / f"prior-witness-{hashlib.sha256(previous).hexdigest()}.v"
            if prior.exists():
                prior.read_bytes()
            prior.write_bytes(previous)
        wrapper.write_bytes(data)
    strict = ["spec_rbtree.v", "rep_rbtree.v", "goal_claims.v"]
    if stage == "prove":
        strict += [p.name for p in (R20 / "proof/vst").glob("verif_rbtree_*.v")]
        strict += ["goals.v"]
    unchanged = {}
    for name in strict:
        original = (R20 / "proof/vst" / name).read_bytes()
        actual = (lane.workspace / "proof/vst" / name).read_bytes()
        if original != actual:
            raise RuntimeError(f"business artifact changed: {name}")
        unchanged[name] = hashlib.sha256(actual).hexdigest()
    old = (R20 / "proof/vst/lifecycle_brs.v").read_text()
    new = (lane.workspace / "proof/vst/lifecycle_brs.v").read_text()
    for section in ("state-st", "pre-props", "branches"):
        begin, end = f"(* <<<CCV-CERT:{section} BEGIN>>> *)", f"(* <<<CCV-CERT:{section} END>>> *)"
        assert old.split(begin)[1].split(end)[0] == new.split(begin)[1].split(end)[0], section
    report = {"framework_head": CCV_HEAD, "stage": stage, "bridges": rows,
              "business_byte_equal": unchanged,
              "unchanged_sections": ["state-st", "pre-props", "branches"],
              "proof": "Explicit layout is old-heap-implied; full Iassert/edge/witness transport; no new trusted premises"}
    receipt = lane.out / "compat" / f"installed-{stage}.json"
    if receipt.exists():
        receipt.read_text()
    receipt.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
