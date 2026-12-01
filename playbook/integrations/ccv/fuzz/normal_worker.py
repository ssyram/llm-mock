"""Legal-only worker decisions; committed harness helpers still execute every tool."""
import json
import re
import checker
import integration_probe as probe
import integration_worker as original
import scenario as base


def run(view, inp):
    done, emit = base._common_prefix(view)
    fsm, _, root, actor, first = base._worker_identity(view)
    if not first.get("target"):
        key = next((k for k in ("get_state", "task_id", "context") if not done[k](view)), None)
        return base.tool_reply(inp, emit[key], view.messages) if key else base.text_reply(inp, "任务上下文尚未就绪")
    context, batch = base._context(view), base._batch_id(view)
    checker.memo("integration_actor:" + batch, actor)
    entries, nodes = context["targets"], probe.nodes()
    steps = ["get_state", "task_id", "context", "read_intent", "git_show"]
    checks = {}
    if fsm == "ccv-analysis-sp-td":
        callers = [(row["path"], "真实submitted引用") for entry in entries for row in entry["callers"]]
        extra, cdone, cemit, cchecks = base._collection_step(view, callers)
        steps += extra
        done.update(cdone)
        emit.update(cemit)
        checks.update(cchecks)
    if context["kind"] == "SCC":
        scc_rows = [(entry["scc"]["path"], "整体Mock SCC联合共享稿") for entry in entries if entry.get("scc")]
        extra, cdone, cemit, cchecks = base._collection_step(view, [], scc_rows=scc_rows)
        steps += extra
        done.update(cdone)
        emit.update(cemit)
        checks.update(cchecks)
    joint = context["kind"] == "SCC"
    analysis_state, done_state = probe.STATES[context["kind"]]
    outputs = [(context["shared_output"], "\n".join(f"## {heading}\n整体Mock联合过程稿。\n"
        for heading in ("组件入口", "同伴假设", "不变量", "出口保证")))] if joint else [
        (entry["output"], original.draft(entry["target"], nodes[entry["target"]])) for entry in entries]
    for index, (path, text) in enumerate(outputs):
        key = f"draft-{index}"
        steps.append(key)
        done[key] = lambda v, p=path: bool(v.calls("write", re.escape(p.rsplit("/", 1)[-1])))
        emit[key] = [("write", {"filePath": str(checker.ws() / path), "content": text})]
    members = [{"target": entry["target"], "summary": "整体Mock SCC", "requests": [],
                "edge_proposals": [], "entry_domain_facts": []} if joint else
               original.member(entry["target"], entry) for entry in entries]
    steps += ["submission", "self-check", "finish"]
    done.update(submission=lambda v: bool(v.calls("write", r"submission\.json")),
        **{"self-check": lambda v: base.fsm_status(v, "fsm_fsm_submit_self_check", done_state)[0] == "ready",
           "finish": lambda v: checker.has_success(root, actor, analysis_state, done_state) is not None})
    emit.update(submission=[("write", {"filePath": str(base._task_dir(view) / "submission.json"),
                                      "content": json.dumps({"members": members}, ensure_ascii=False)})],
        **{"self-check": [("fsm_fsm_submit_self_check", {"target": done_state, "checks": []})],
           "finish": [("fsm_fsm_try_transition", {"target": done_state, "evidence": "normal native worker"})]})
    return base.worker_walk(view, inp, steps, done, emit, checks, "整体Mock worker退出")
