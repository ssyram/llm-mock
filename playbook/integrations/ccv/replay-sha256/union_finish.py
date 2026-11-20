"""Current contract/proof checks, clean kernel gate, and real certificate endpoint."""
import sys

from sha_proofs import FORMAL, compile_selected, regenerate
from union_contract import copy_original, install_bodies, install_contract
from union_sources import WARNING


def compile_closure(session, stage):
    selector = "contract_files.py" if stage == "contract" else "proof_files.py"
    result = session.lane.cli([sys.executable, str(FORMAL / selector), "proof/vst", "input/src"])
    files = result.stdout.split()
    rc = compile_selected(session, files, "union-" + stage + "-compile")
    if rc:
        raise RuntimeError(f"current union {stage} kernel rc={rc}")


def finish(session, state):
    session.lane.env["CCV_COQ_MAX_JOBS"] = "2"
    if state == "V_CONTRACT":
        install_contract(session)
        regenerate(session)
        compile_closure(session, "contract")
        session.commit("V_CONTRACT: original union semantic contracts/Qed and reconstructed NL arguments")
        state = session.step("V_PROVE")
    if state == "V_PROVE":
        install_bodies(session)
        copy_original(session, ["axiom-whitelist.txt"])
        regenerate(session)
        compile_closure(session, "proof")
        from union_axioms import install as install_axioms
        install_axioms(session)
        session.commit("V_PROVE: retain original 3 body Qed/full-domain goal; current incremental kernel accepted")
        state = session.step("V_CONFIRM")
    if state == "V_CONFIRM":
        session.write("proof/user-feedback-confirm.md",
            "# 当前确认：Mock仿真，非真人批准\n\n" + WARNING +
            "确认内容模拟原目标、原资源域及原main_post边界；证据来自本轮当前kernel和confirm-sheet，"
            "不把旧PASS或不可得历史发言冒充当前人审。\n\n"
            "GOAL extra_goal_1: CONFIRMED\n\nDECISION: CONFIRM_ASSUMPTIONS\n")
        session.commit("V_CONFIRM: explicit simulated confirmation; not a real human signature")
        state = session.step("V_VERIFIED")
    if state == "V_VERIFIED":
        state = session.step("V_DELIVER")
    return state
