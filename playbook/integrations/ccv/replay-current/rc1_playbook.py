#!/usr/bin/env python3
"""RC1：rbtree r20 完整业务路径在当前候选 c7f8feab9 真实 FSM/门/Rocq/交付链上的固定回放。

LLM 侧=固定剧本；门/工具/编译/cert=真实执行；人审=Mock 裁决（显式标注）。
可续跑：FSM 当前态即检查点；重启后 attach 同一 data-dir/workspace 续走。
首败即停保现场；适配记 adaptation.log。
"""
import json
import os
import shutil
import sqlite3
import sys
import time
from pathlib import Path

import rc_content
from rc_proof import finish
from rc_fsm import FsmClient
from rc_lane import Lane, R20, SNAPSHOT_DIR, snapshot_ensure
from rc_worker import LoopDriver

INTENT = "proof/nl-analysis/intent.md"
LIFECYCLE = "proof/nl-analysis/lifecycle.md"


class Log:
    def __init__(self, path):
        self.stream = path.open("a", encoding="utf-8")

    def note(self, **row):
        row["t"] = time.time()
        self.stream.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
        self.stream.flush()


def git(lane, message):
    database = lane.workspace / "proof/nl-analysis/callgraph.db"
    if message.startswith("V_A_") and database.is_file():
        with sqlite3.connect(database) as connection:
            busy, _, _ = connection.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
            if busy:
                raise RuntimeError("analysis WAL still has live readers; do not enter a locked state")
    dirty = lane.cli(["git", "status", "--porcelain"], check=False).stdout.strip()
    if not dirty:
        return
    lane.cli(["git", "add", "-A"])
    lane.cli(["git", "commit", "-m", message])


def write(lane, relative, text):
    path = lane.workspace / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def current_state(fsm, lane, session):
    fsm.identity(session, "main", "fsm_get_state", lane.workspace)
    payload = fsm.expect("GET", "/state")
    info = payload.get("navigation", payload)
    return info.get("fsm_name") or payload.get("fsm_name"), \
        info.get("current_state") or payload.get("state_id"), payload


def walk(run_id):
    if not os.environ.get("CCV_REPLAY_HEAD"):
        raise RuntimeError("Use run_rc1_current.sh; historical c7 evidence is frozen")
    snapshot_ensure()
    lane = Lane(run_id, "RC1-rbtree-r20-full-chain").prepare()
    out = lane.out
    log = Log(out / "events.jsonl")
    fsm = FsmClient(lane.data_dir, out / "events.jsonl", timeout=14400, check_env=lane.env)
    session, ws = lane.env["RC_REPLAY_SESSION"], lane.workspace
    steps = {"resumed_at": time.time()}

    def note(**row):
        log.note(**row)

    def step(target, evidence, **prepare):
        for name, action in prepare.items():
            action()
        result = fsm.transition_ok(session, "main", target, evidence, cwd=ws)
        note(op="transition", target=target, result=result["response"][-400:])
        return result

    try:
        if not (out / "provenance.json").is_file():
            lane.provenance()
            rc_content.fill_input(ws)
            note(op="input-filled", source="r20 input/")
        name, state, payload = current_state(fsm, lane, session)
        if name != "CCodeVerify":
            enter = fsm.enter(session, ws, {"toolchain_switch": "fcil",
                                            "parallel_worker_capacity": "2"})
            name, state, payload = current_state(fsm, lane, session)
            note(op="entered", fsm=name, state=state)
            if (name, state) != ("CCodeVerify", "V_INTAKE"):
                raise RuntimeError(f"entry binding failed: fsm={name} state={state}: {payload}")
            dirty = lane.cli(["git", "status", "--porcelain"], check=False).stdout.strip()
            if dirty:
                negative = fsm.transition(session, "main", "V_A_INTENT",
                                          "negative-receipt: dirty tree probe", cwd=ws)
                note(op="negative-gate", expected="state_integrity dirty-tree rejection",
                     got=negative)
                git(lane, "V_INTAKE: 灌入 r20 受验输入（replay-current 固定剧本）")
        note(op="attach", fsm=name, state=state)

        if state == "V_INTAKE":
            step("V_A_INTENT", "replay: intake finalize (real clightgen)")
            state = "V_A_INTENT"
        if state == "V_A_INTENT":
            (ws / INTENT).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(R20 / "proof/nl-analysis/intent.md", ws / INTENT)
            git(lane, "V_A_INTENT: r20 intent 回填（当前格式）")
            step("V_A_LOOP", "replay: intent check + init finalize")
            state = "V_A_LOOP"
        if state == "V_A_LOOP":
            LoopDriver(lane, fsm, session, log).run_loop()
            git(lane, "V_A_LOOP: 分析循环完成（真实结算）")
            step("V_A_LIFECYCLE", "replay: complete + no-live-writers")
            state = "V_A_LIFECYCLE"
        if state == "V_A_LIFECYCLE":
            (ws / LIFECYCLE).parent.mkdir(parents=True, exist_ok=True)
            (ws / LIFECYCLE).write_text(rc_content.lifecycle_refill(), encoding="utf-8")
            patched = []
            for fn_doc in sorted((ws / "proof/nl-analysis").glob("fn-rbtree--*.md")):
                target = "rbtree::" + fn_doc.name[len("fn-rbtree--"):-3]
                text = fn_doc.read_text(encoding="utf-8")
                updated = rc_content.ensure_requires_true(text, target)
                if updated != text:
                    fn_doc.write_text(updated, encoding="utf-8")
                    patched.append(target)
            if patched:
                args = [sys.executable, str(SNAPSHOT_DIR / "scripts/checks/formal/analysis_state.py"),
                        "submit-direct", "--submit", session, "main", *patched]
                result = lane.cli(args, timeout=600, check=False,
                                  extra_env={"FSM_SESSION_ID": session, "FSM_AGENT_ID": "main"})
                note(op="submit-direct", targets=patched, rc=result.returncode,
                     tail=(result.stdout or result.stderr)[-400:])
                if result.returncode != 0:
                    raise RuntimeError(f"submit-direct failed: {result.stderr[-500:]}")
            git(lane, "V_A_LIFECYCLE: r20 lifecycle 回填")
            step("V_A_SYNTH", "replay: lifecycle stage")
            state = "V_A_SYNTH"
        if state == "V_A_SYNTH":
            nl = ws / "proof/nl-analysis"
            nl.mkdir(parents=True, exist_ok=True)
            (nl / "goal.md").write_text(rc_content.goal_md_refill(), encoding="utf-8")
            (nl / "lifecycle.md").write_text(rc_content.lifecycle_refill(), encoding="utf-8")
            (nl / "goal-extra_goal_1.md").write_text(
                rc_content.nl_doc_refill("goal-extra_goal_1.md"), encoding="utf-8")
            api_targets = ["rbtree::" + name for name in rc_content.API_FNS]
            envelope = ws / "proof/analysis-state/main-submission.json"
            envelope.parent.mkdir(parents=True, exist_ok=True)
            envelope.write_text(json.dumps({"members": [
                {"target": t, "summary": "r20 回填：API 候选合同补 Requires = True 字面行",
                 "requests": [], "edge_proposals": [], "entry_domain_facts": []}
                for t in api_targets]}, ensure_ascii=False), encoding="utf-8")
            args = [sys.executable, str(SNAPSHOT_DIR / "scripts/checks/formal/analysis_state.py"),
                    "submit-direct", "--submit", session, "main", *api_targets]
            result = lane.cli(args, timeout=600, check=False,
                              extra_env={"FSM_SESSION_ID": session, "FSM_AGENT_ID": "main"})
            note(op="submit-direct", targets=api_targets, rc=result.returncode,
                 tail=(result.stdout or result.stderr)[-400:])
            if result.returncode != 0:
                raise RuntimeError(f"submit-direct failed: {result.stderr[-600:]}")
            git(lane, "V_A_SYNTH: submit-direct 补 API 候选合同字面行（真通道回执 r010）")
            step("V_TRANSFORM", "replay: analysis_present")
            state = "V_TRANSFORM"
        if state == "V_ANALYSIS_REVIEW":
            write(lane, "proof/user-feedback-analysis.md", rc_content.analysis_verdict(ws))
            dirty = lane.cli(["git", "status", "--porcelain"], check=False).stdout.strip()
            if dirty:
                lane.cli(["git", "add", "-A"])
                lane.cli(["git", "commit", "-m",
                          "V_ANALYSIS_REVIEW: Mock 裁决 PROCEED（仿真标注，逐项确认行按门生成）"])
            step("V_TRANSFORM", "replay: capture decision")
            state = "V_TRANSFORM"
        if state == "V_TRANSFORM":
            for name in ("function-map.json", "source_transforms.json", "transform.diff"):
                source = R20 / "proof" / name
                if source.is_file():
                    (ws / "proof" / name).write_bytes(source.read_bytes())
            git(lane, "V_TRANSFORM: r20 变换面工件回填（0 变换）")
            try:
                step("V_ANALYSIS_REVIEW", "replay: review-needed route")
            except AssertionError as exc:
                note(op="route", detail=f"review route rejected: {exc}")
                step("V_CONTRACT", "replay: contract-ok route")
            else:
                write(lane, "proof/user-feedback-analysis.md", rc_content.analysis_verdict(ws))
                git(lane, "V_ANALYSIS_REVIEW: Mock 裁决 PROCEED（仿真标注）")
                step("V_TRANSFORM", "replay: capture decision")
                step("V_CONTRACT", "replay: lock_finalize")
            state = "V_CONTRACT"
        state = finish(lane, state, step, note, git, write, rc_content)
        name, state, payload = current_state(fsm, lane, session)
        note(op="final", fsm=name, state=state)
        steps.update(finished=time.time(), delivered=state == "V_DELIVER")
        cert = ws / "proof/vst/cert.json"
        if cert.is_file():
            shutil.copyfile(cert, out / "cert.json")
        (out / "validation.json").write_text(json.dumps(
            {"evidence_level": "command-layer-canonical-hard-soft-kernel-mock-model", "result": state,
             "steps": steps, "human_nodes": "Mock-labeled verdicts", "oc_host": "not covered"},
            indent=2, ensure_ascii=False) + "\n")
        return 0 if state == "V_DELIVER" else 1
    except BaseException as exc:
        (out / "validation.json").write_text(json.dumps(
            {"evidence_level": "command-layer-canonical-hard-soft-kernel-mock-model", "result": "FAILED",
             "steps": {**steps, "error": f"{type(exc).__name__}: {exc}"}}, indent=2,
            ensure_ascii=False) + "\n")
        note(op="failure", error=str(exc)[:2000])
        raise
    finally:
        (out / "workspace-ledger.txt").write_text(
            lane.cli(["git", "log", "--oneline"], check=False).stdout)
        lane.stop()


if __name__ == "__main__":
    raise SystemExit(walk(sys.argv[1]))
