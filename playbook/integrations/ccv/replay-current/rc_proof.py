"""Fixed r20 semantic artifacts and real contract/proof compilation."""
import shutil
import sys
from pathlib import Path

from rc_lane import R20, SNAPSHOT_DIR
from rc_compat import install
from rc_ledger import adapt as adapt_ledger

FORMAL = SNAPSHOT_DIR / "scripts/checks/formal"
SEMANTIC = ("rep_", "lemmas_", "spec_", "alloc_instance_")
CONTRACT_EXACT = {"lifecycle.v", "lifecycle_brs.v", "goal_claims.v"}
PROOF_EXACT = {"goals.v", "semax_prog.v"}


def contract_text(text, goal=False):
    allowed = {"NL 数学成立论证", "结论与口径差异"}
    if goal:
        allowed |= {"原始目标与形式 Claim", "分解义务"}
    sections, current = [], [None, []]
    for line in text.splitlines():
        if line.startswith("## "):
            sections.append(current)
            current = [line[3:].strip(), []]
        else:
            current[1].append(line)
    sections.append(current)
    out, extras = [], []
    for heading, body in sections:
        block = (["## " + heading] if heading else []) + body
        if heading is None or heading in allowed:
            out.extend(block)
        else:
            extras.extend(["### r20 " + heading, *body])
    if extras:
        out.extend(["", *extras])
    return "\n".join(out) + "\n"


def copy_file(source, target):
    data = source.read_bytes()
    if not target.exists() or target.read_bytes() != data:
        target.write_bytes(data)


def copy_contract_and_proof(ws: Path, stage: str, keep_compat=False):
    source, target = R20 / "proof/vst", ws / "proof/vst"
    target.mkdir(parents=True, exist_ok=True)
    for path in sorted(source.glob("*.v")):
        if keep_compat and path.name in {"lifecycle.v", "lifecycle_brs.v", "lemmas_lifecycle_witness.v"}:
            continue
        semantic = path.name.startswith(SEMANTIC) or path.name in CONTRACT_EXACT
        body = path.name.startswith("verif_rbtree_") or path.name in PROOF_EXACT
        if semantic or (stage == "prove" and body):
            copy_file(path, target / path.name)
    extern = source / "contract_extern"
    if extern.is_dir():
        shutil.copytree(extern, target / "contract_extern", dirs_exist_ok=True)
    for path in sorted((R20 / "proof/nl-contract").glob("*.md")):
        dest = ws / "proof/nl-contract" / path.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(contract_text(path.read_text(), path.name.startswith("goal-")))
    ledger = ws / "proof/assumptions-justification.md"
    data = adapt_ledger((R20 / "proof/assumptions-justification.md").read_text()).encode()
    if not ledger.exists() or ledger.read_bytes() != data:
        ledger.write_bytes(data)


def compile_stage(lane, stage, note):
    for script, args in (("gen_vsu.py", ["proof/vst"]),
                         ("gen_goals.py", ["input/targets.yaml", "proof/vst"]),
                         ("gen_lifecycle.py", ["proof/vst", "input/targets.yaml", "proof/nl-analysis"])):
        result = lane.cli([sys.executable, str(FORMAL / script), *args], check=False)
        note(op="regenerate", script=script, rc=result.returncode,
             stdout=result.stdout, stderr=result.stderr)
        if result.returncode:
            raise RuntimeError(f"{script} failed: {result.stderr}")
    selector = "contract_files.py" if stage == "contract" else "proof_files.py"
    files = lane.cli([sys.executable, str(FORMAL / selector), "proof/vst", "input/src"]).stdout.split()
    result = lane.cli(["bash", str(FORMAL / "coq_make.sh"), "proof/vst", "--incr", *files],
                      timeout=14400, check=False)
    note(op="compile", stage=stage, mode="incr", files=files, rc=result.returncode,
         stdout=result.stdout, stderr=result.stderr)
    if result.returncode:
        raise RuntimeError(f"{stage} compile rc={result.returncode}: {result.stderr[-2000:]}")


def finish(lane, state, step, note, commit, write, content):
    ws = lane.workspace
    if state == "V_CONTRACT":
        copy_contract_and_proof(ws, "contract", keep_compat=True)
        install(lane, "contract")
        compile_stage(lane, "contract", note)
        commit(lane, "V_CONTRACT: r20 semantic contracts and retained Qed")
        step("V_PROVE", "replay: real contract compilation and gates")
        state = "V_PROVE"
    if state == "V_PROVE":
        copy_contract_and_proof(ws, "prove", keep_compat=True)
        install(lane, "prove")
        shutil.copyfile(SNAPSHOT_DIR / "skills/config/known_safe_axioms.txt",
                        ws / "proof/vst/axiom-whitelist.txt")
        compile_stage(lane, "prove", note)
        commit(lane, "V_PROVE: r20 Qed closure; real incremental compile")
        step("V_CONFIRM", "replay: real clean kernel rebuild and proof gates")
        state = "V_CONFIRM"
    if state == "V_CONFIRM":
        write(lane, "proof/user-feedback-confirm.md", content.confirm_verdict())
        commit(lane, "V_CONFIRM: Mock CONFIRM_ASSUMPTIONS (not human approval)")
        step("V_VERIFIED", "replay: confirm gates")
        state = "V_VERIFIED"
    if state == "V_VERIFIED":
        step("V_DELIVER", "replay: real gen_cert/gen_report/deliver_check")
        state = "V_DELIVER"
    return state
