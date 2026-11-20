"""Sources for the autonomous alternate complete successful business scenario."""
import hashlib
import json
import re
import shutil

from rc_lane import CCV_REPO

ARCHIVE = CCV_REPO / "verifications/union-word-view-memory_safety_leak_freedom_lifecycle-2026-09-11"
PROOF = ARCHIVE / "proof/vst"
CERT = json.loads((ARCHIVE / "original-delivery/cert.json").read_text())
PROPERTY = CERT["scope"]["goals"][0]["property"]
REQUEST_HASH = hashlib.sha256(PROPERTY.encode()).hexdigest()
FUNCTIONS = CERT["scope"]["functions_verified"]
WARNING = "> 从已证明原件重建，非旧原文。固定Mock仿真，不是历史发言或真人签字。\n"


def spec(name):
    text = (PROOF / "spec_word_view.v").read_text()
    start = re.search(r"^Definition " + re.escape(name) + r"_spec\b", text, re.M)
    if start is None:
        raise ValueError(name)
    following = re.search(r"^Definition ", text[start.end():], re.M)
    end = start.end() + following.start() if following else len(text)
    return text[start.start():end].strip()


def fill_input(ws):
    source = ARCHIVE / "source-chain/run/input"
    for path in sorted(source.rglob("*")):
        if path.is_file() and path.name != "toolchain.lock":
            target = ws / "input" / path.relative_to(source)
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                target.read_bytes()
            shutil.copyfile(path, target)


def inventory(out):
    paths = sorted(PROOF.glob("*.v"))
    paths += sorted((ARCHIVE / "source-chain/run/input").rglob("*"))
    paths += [ARCHIVE / "original-delivery/cert.json", ARCHIVE / "original-delivery/assumptions-justification.md"]
    rows = [{"path": str(p), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
            for p in paths if p.is_file()]
    result = {"scenario": "union word-view historical run2", "sources": rows,
              "requested_targets": CERT["scope"]["requested_targets"],
              "original_lifecycle_status": CERT["scope"]["not_applicable"],
              "original_property_verbatim": PROPERTY, "request_sha256": REQUEST_HASH,
              "functions": FUNCTIONS, "current_results_not_historical_results": True}
    (out / "union-source-inventory.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
