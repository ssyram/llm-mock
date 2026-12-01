#!/usr/bin/env python3
"""RC1/RC2 分析循环驱动：生产 CLI 预约 + worker 身份经真实子 FSM 交稿收口。

LLM 侧=固定剧本（稿件文本来自 rc_content 回填）；调度/结算/门=生产 analysis_state.py
与 analysis_child.py 真实执行。不做任何结算模拟。
"""
import json
import sys
import time
import uuid
from pathlib import Path

import rc_content
from rc_lane import SNAPSHOT_DIR

STATE_SCRIPT = SNAPSHOT_DIR / "scripts/checks/formal/analysis_state.py"
DONE_STATES = {"SP-TD": "B_DONE", "WP-BU": "W_DONE", "SCC": "S_DONE", "external": "E_DONE"}


class LoopDriver:
    def __init__(self, lane, fsm, session, log, content=rc_content):
        self.lane, self.fsm, self.session = lane, fsm, session
        self.content = content
        self.note = log.note
        self.counter = 0

    def cli(self, *args, timeout=600, extra_env=None):
        return self.lane.cli([sys.executable, str(STATE_SCRIPT), *map(str, args)],
                             timeout=timeout, check=False, extra_env=extra_env)

    def get_next(self, reserve=False, timeout=600):
        args = ["get-next"]
        if reserve:
            args.append("--reserve")
        args += [self.session, "main"]
        result = self.cli(*args, timeout=timeout)
        if result.returncode != 0:
            raise RuntimeError(f"get-next rc={result.returncode}: {result.stdout[-800:]} {result.stderr[-800:]}")
        return json.loads(result.stdout)

    def worker_walk(self, index):
        """单个 worker：消费派遣→读上下文→写稿→submission→collect/finish(真门)。"""
        session, ws = self.session, self.lane.workspace
        agent = f"w{index}-{uuid.uuid4().hex[:6]}"
        self.fsm.identity(session, agent, "fsm_get_state", ws)
        self.fsm.expect("GET", "/state")
        task_id = self.engine_var(agent, "task_id")
        result = self.cli("get-task-context", task_id,
                          extra_env={"FSM_SESSION_ID": session, "FSM_AGENT_ID": agent})
        if result.returncode != 0:
            raise RuntimeError(f"get-task-context rc={result.returncode} task={task_id} "
                               f"agent={agent}: {result.stderr[-500:]} {result.stdout[-300:]}")
        context = json.loads(result.stdout)
        batch_id = context.get("batch_id", task_id)
        kind = context["kind"]
        task_dir = ws / "proof/analysis-state/tasks" / batch_id
        task_dir.mkdir(parents=True, exist_ok=True)
        targets = context.get("targets", [])
        if kind == "SCC":
            shared = ws / context["shared_output"]
            shared.parent.mkdir(parents=True, exist_ok=True)
            shared.write_text(self.content.scc_refill(), encoding="utf-8")
            members = [{"target": t["target"], "summary": "已证原件重建（非旧原文） 回填联合稿"} for t in targets]
        else:
            members = []
            for entry in targets:
                target = entry["target"]
                path = ws / entry["output"]
                path.parent.mkdir(parents=True, exist_ok=True)
                if kind == "external":
                    text = self.content.ext_refill(target)
                else:
                    text = self.content.ensure_requires_true(
                        self.content.fn_refill(target, entry), target)
                path.write_text(text, encoding="utf-8")
                members.append({"target": target, "summary": "已证原件重建（非旧原文） 业务回填",
                                "requests": [], "edge_proposals": [], "entry_domain_facts": []})
        submission = task_dir / "submission.json"
        submission.write_text(json.dumps({"members": members}, ensure_ascii=False, indent=1), encoding="utf-8")
        done = DONE_STATES[kind]
        if kind == "SP-TD":
            self.write_collection(task_dir, targets)
            self.fsm.transition_ok(session, agent, "B_ANALYZE", f"collect {batch_id}", cwd=ws)
        self.fsm.transition_ok(session, agent, done, f"finish {batch_id}", cwd=ws)
        try:
            self.fsm.exit(session, agent, ws)
        except AssertionError as exc:
            self.note(op="worker-exit-nonfatal", agent=agent, error=str(exc)[:300])
        self.note(op="worker-finished", agent=agent, batch=batch_id, kind=kind,
                  targets=[t["target"] for t in targets])
        return batch_id

    def write_collection(self, task_dir, targets):
        callers = [c for entry in targets for c in entry.get("callers", [])]
        path = task_dir / "collection.md"
        lines = []
        if callers:
            lines += [f"| CALLER | {c.get('path', c)} | 已证原件重建（非旧原文） 已交稿 caller 引用 |" for c in callers]
        else:
            lines.append("CALLER: NONE")
        if any(not entry.get("callers") for entry in targets):
            lines.append("ENTRY: intent ENTRY 行（已证原件重建的入口来源，见 intent 包）")
        path.write_text("# collection\n\n" + "\n".join(lines) + "\n", encoding="utf-8")

    def engine_var(self, agent, key):
        extra = {"FSM_SESSION_ID": self.session, "FSM_AGENT_ID": agent}
        result = self.lane.cli([str(self.lane.fsm_bin), "var", "get", "committed", key],
                               timeout=60, check=False, extra_env=extra)
        if result.returncode != 0:
            raise RuntimeError(f"var get {key} rc={result.returncode}: {result.stderr[-500:]}")
        return result.stdout.strip()

    def run_loop(self, max_batches=400):
        while True:
            info = json.loads(self.cli("get-callgraph-info").stdout)
            for active in info.get("active", []):
                result = self.cli("recover", active["batch_id"], self.session)
                self.note(op="recover", batch=active["batch_id"], rc=result.returncode,
                          tail=(result.stdout or result.stderr)[-200:])
            nxt = self.get_next()
            self.note(op="get-next", complete=nxt.get("complete"),
                      tasks=len(nxt.get("tasks", [])), requests=len(nxt.get("requests", [])))
            if nxt.get("complete"):
                return nxt
            self.counter += 1
            if self.counter > max_batches:
                raise RuntimeError("analysis loop exceeded batch budget")
            reserved = self.get_next(reserve=True)
            batches = reserved.get("batches") or reserved.get("tasks") or []
            self.note(op="reserve", batches=[b.get("batch_id", b.get("task_id")) for b in batches])
            if not batches:
                time.sleep(1)
                continue
            for index, _batch in enumerate(batches):
                self.worker_walk(f"{self.counter}-{index + 1}")
