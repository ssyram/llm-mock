#!/usr/bin/env python3
"""RC1(rbtree r20) 的业务内容回填：稿件信封用当前格式，正文取 r20 真实分析。

Mock 边界：worker 稿件/人审裁决是剧本固定文本（LLM 仿真）；门与结算全部真实。
人审裁决文件均显式标注 Mock 仿真、非真实人批准。
"""
import json
import re
import shutil
from pathlib import Path

from rc_lane import R20

FN_HEADINGS = ("候选合同", "逐语句 SP", "Callee Expectations", "未闭合项")
EXT_HEADINGS = ("最终候选合同", "调用方校准", "依据")
SCC_HEADINGS = ("组件入口", "同伴假设", "不变量", "出口保证")
R20_NL = R20 / "proof/nl-analysis"
R20_VST = R20 / "proof/vst"
GENERATED_VST = ("lifecycle_", "memcpy_leaves", "goal_claims", "goals.", "asi_",
                 "alloc_iface", "ccv_vsu_tactics")


def fill_input(ws: Path):
    dst, src = ws / "input", R20 / "input"
    dst.mkdir(parents=True, exist_ok=True)
    for name in ("targets.yaml", "preprocess-plan.json", "config-rationale.md", "gen_config.sh"):
        shutil.copyfile(src / name, dst / name)
    shutil.copytree(src / "include", dst / "include")
    (dst / "src").mkdir(exist_ok=True)
    shutil.copyfile(src / "src/rbtree.c", dst / "src/rbtree.c")
    if (src / "src/rbtree.i").is_file():
        shutil.copyfile(src / "src/rbtree.i", dst / "src/rbtree.i")


ALLOWED_FN = {"候选合同", "逐语句 SP", "Callee Expectations", "未闭合项"}


def _adapt_headings(text: str, allowed: set) -> str:
    out, seen = [], set()
    for line in text.splitlines():
        if line.startswith("## "):
            heading = line[3:].strip()
            if heading in allowed:
                if heading in seen:
                    out.append(f"### r20 重复节（合并）: {heading}")
                    continue
                seen.add(heading)
                out.append(line)
            else:
                out.append(f"### r20 追加节: {heading}")
        else:
            out.append(line)
    for heading in sorted(h for h in allowed if h not in seen):
        out.append(f"\n## {heading}\n\n（r20 稿无此节；按图事实回填占位。）\n")
    return "\n".join(out) + "\n"


R20_API_PRE_MAP = {3: 7, 4: 3, 5: 5, 6: 6, 7: 8, 8: 4, 9: 9, 10: 10}


GOAL_HEADINGS = ("架构与调用图", "抽象数据模型", "功能不变量", "验证目标分解", "候选外部前提")
LIFECYCLE_HEADINGS_NOW = ("API 面", "顶层 API 前条件", "抽象状态与初始配置", "API 转移",
                          "候选调用序前提", "排除项")


def goal_md_refill() -> str:
    text = nl_doc_refill("goal.md")
    lines, section, patched = [], None, set()
    graph_line = "唯一图源：proof/nl-analysis/callgraph.db（本轮重生成的调用图；r20 时代的 callgraph.json 已被取代）。"
    sep_line = "CLIENT-LIB-SEPARATION: 客户窗口位于库私有对象之外"
    private = ["| LIB-PRIVATE | Node | 库内部节点结构；客户不直接触碰字段（README 客户模型）。 |",
               "| LIB-PRIVATE | RBTree | 库内部树头结构；客户仅持句柄。 |",
               "HANDOVER: NONE"]
    for line in text.splitlines():
        if line.startswith("## "):
            if section == "架构与调用图" and "graph" not in patched:
                lines.append(graph_line)
            if section == "抽象数据模型" and "model" not in patched:
                lines.append("")
                lines.append(sep_line)
                lines.extend(private)
            section = line[3:].strip()
        lines.append(line)
        if section == "架构与调用图" and "proof/nl-analysis/callgraph.db" in line:
            patched.add("graph")
        if section == "抽象数据模型" and (sep_line in line or line.startswith("| LIB-PRIVATE")
                                          or line.startswith("HANDOVER")):
            patched.add("model")
    if section == "架构与调用图" and "graph" not in patched:
        lines.append(graph_line)
    if section == "抽象数据模型" and "model" not in patched:
        lines.append("")
        lines.append(sep_line)
        lines.extend(private)
    return "\n".join(lines) + "\n"


ANALYSIS_HEADINGS = ("用户原始目标", "语义解释与范围", "分解义务", "覆盖映射", "反例尝试", "未闭合项")


def nl_doc_refill(name: str) -> str:
    """r20 nl-analysis 文档当前格式适配：允许二级标题原样，r20 额外节降为三级（内容逐字保留）。"""
    source = R20_NL / name
    if name == "lifecycle.md":
        allowed = set(LIFECYCLE_HEADINGS_NOW)
    elif name.startswith("goal-extra"):
        allowed = set(ANALYSIS_HEADINGS)
    else:
        allowed = set(GOAL_HEADINGS)
    return _adapt_headings(source.read_text(encoding="utf-8"), allowed)


def lifecycle_refill() -> str:
    """r20 lifecycle.md 当前格式适配：API-PRE 行列序重排（r20 分类在第8列，当前在第4列）。
    映射=当前[4]=r20[3](条件)、[5]=r20[5](反例)、[6]=r20[6](效果)、[7]=r20[8](排除说明)、
    [8]=r20[4](来源)、[9..10]=N/A；全部单元格文本逐字保留，记 adaptation.log。"""
    source = R20 / "proof/nl-analysis/lifecycle.md"
    text = nl_doc_refill("lifecycle.md")
    out = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("| API-PRE |") and stripped.endswith("|"):
            cells = [cell.strip() for cell in stripped[1:-1].split("|")]
            if len(cells) == 11:
                new = [cells[0], cells[1], cells[2], cells[7], cells[3], cells[5],
                       cells[6], cells[8], cells[4], "N/A", "N/A"]
                out.append("| " + " | ".join(new) + " |")
                continue
        out.append(line)
    return "\n".join(out) + "\n"


API_FNS = ("tree_new", "rb_insert", "rb_search", "rb_free", "tree_free")


def ensure_requires_true(text: str, target: str) -> str:
    name = target.split("::")[-1]
    if name not in API_FNS or "Requires = True" in text:
        return text
    lines, in_contract = [], False
    marker = "Requires = True（API-PRE 表 TRUE 行；无 C 参数级非平凡前提，状态/调用序前提见 lifecycle）"
    for line in text.splitlines():
        if line.startswith("## "):
            if in_contract:
                lines.append(marker)
            in_contract = line == "## 候选合同"
        lines.append(line)
    if in_contract:
        lines.append(marker)
    return "\n".join(lines) + "\n"


def callee_rows(entry):
    rows = []
    for callee in entry.get("callees", []):
        rows.append(f"{callee.get('target', callee)} @ 已交稿 callee；SuppliedPre/RequiredPost 沿用 r20 契约。")
    for fixed in entry.get("fixed_callees", []):
        rows.append(f"{fixed.get('target', fixed)} @ 固定 external 合同；按 r20 external 候选合同供给。")
    for site in entry.get("call_sites", [])[:6]:
        rows.append(f"{site if isinstance(site, str) else json.dumps(site, ensure_ascii=False)} @ 图登记调用点；期望由 r20 证明闭包承载。")
    return rows


def fn_refill(target: str, entry=None) -> str:
    """r20 fn 稿当前格式适配：允许二级标题原样；额外二级标题降三级（内容逐字保留）。
    当前图有已知调用边而 r20 稿写 NONE 时，按图事实补实质行（契约演进适配，记 adaptation.log）。"""
    name = target.split("::")[-1]
    source = R20_NL / f"fn-rbtree--{name}.md"
    if not source.is_file():
        return "\n".join(f"## {h}\n\nr20 归档无 {name} 单函数稿，按图事实回填。\n" for h in FN_HEADINGS)
    text = _adapt_headings(source.read_text(encoding="utf-8"), set(FN_HEADINGS))
    rows = callee_rows(entry or {})
    if rows:
        lines = []
        for line in text.splitlines():
            if re.sub(r"[\s:：\-－]+", "", line).lower() == "calleeexpectationsnone":
                lines.append("；".join(rows))
            else:
                lines.append(line)
        text = "\n".join(lines)
    return text


def ext_refill(target: str) -> str:
    name = target.split("::")[-1]
    source = R20_NL / f"external-{name}.md"
    if not source.is_file():
        return "".join(f"## {h}\n\n按 r20 external 候选合同回填。\n" for h in EXT_HEADINGS)
    return _adapt_headings(source.read_text(encoding="utf-8"), set(EXT_HEADINGS))


def scc_refill() -> str:
    return "".join(f"## {h}\n\nr20 联合过程稿回填（互递归环联合不动点）。\n" for h in SCC_HEADINGS)


def draft_for(target: str, kind: str) -> str:
    if kind == "external":
        return ext_refill(target)
    if kind == "scc":
        return scc_refill()
    return fn_refill(target)


def analysis_verdict(ws) -> str:
    """Mock 人审裁决（显式标注非真人批准）：确认行按门生成的 review-delta 新增项 +
    lifecycle.md 机器行分类动态生成，不凭空自造。"""
    lines = ["# V_ANALYSIS_REVIEW 裁决（Mock 仿真）", "",
             "> 本文件由 replay-current 固定剧本写入：**Mock 仿真答复，不是真实人类批准**。",
             "> 业务结论回填自 r20 归档同期人审记录；逐项确认行按本轮门生成的 review-delta/lifecycle 机器行生成。", ""]
    delta = ws / "proof/review-delta.md"
    lifecycle = (ws / "proof/nl-analysis/lifecycle.md").read_text(encoding="utf-8")
    classes = {}
    for row in lifecycle.splitlines():
        cells = [cell.strip() for cell in row.strip().strip("|").split("|")] if row.strip().startswith("|") else []
        if len(cells) > 6 and cells[0] == "LIFECYCLE-PRE":
            classes[cells[1]] = cells[6]
    added = []
    if delta.is_file():
        section, inside = None, False
        for line in delta.read_text(encoding="utf-8").splitlines():
            if line.startswith("## "):
                section, inside = line[3:].strip(), section == "新增"
                continue
            if section == "新增":
                item = line.lstrip("- ").strip()
                if item:
                    added.append(item)
    for item in added:
        if item in classes and classes[item] == "NORMAL_USE_SAFETY":
            lines.append(f"LIFECYCLE-CONFIRM: {item} NORMAL_USE_SAFETY")
    lines.append("")
    lines.append("REASON: 沿用 r20 人审结论：无源变换、无 blocker；LC-PRE 前提与 r20 归档一致，"
                 "external 假设由框架固定合同（free/malloc）承担。")
    lines.append("")
    lines.append("DECISION: PROCEED")
    return "\n".join(lines) + "\n"

CONFIRM_VERDICT_TEMPLATE = """# V_CONFIRM 裁决（Mock 仿真）

> 本文件由 replay-current 固定剧本写入：**Mock 仿真答复，不是真实人类批准**。
> 业务内容回填自 r20 归档 user-feedback-confirm.md 同期结论。

{r20_body}

CONFIRM_ASSUMPTIONS
"""


def confirm_verdict() -> str:
    source = R20 / "proof/user-feedback-confirm.md"
    body = source.read_text(encoding="utf-8") if source.is_file() else "全部假设确认（r20 归档）。\n"
    return CONFIRM_VERDICT_TEMPLATE.format(r20_body=body)
