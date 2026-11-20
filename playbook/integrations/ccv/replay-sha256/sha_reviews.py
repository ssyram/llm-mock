"""Explicit simulated human/reviewer decisions, never historical quotations."""
from sha_sources import WARNING


def analysis_review(ws):
    rows = ["# 当前分析审查：Mock仿真，非真人批准\n", WARNING,
            "本轮固定Mock按原已证合同与覆盖限制模拟PROCEED；不称历史人审原文或新真人签字。"]
    lifecycle = (ws / "proof/nl-analysis/lifecycle.md").read_text()
    for line in lifecycle.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells and cells[0] == "API-PRE" and cells[2] != "TRUE":
            rows.append(f"API-PRE-CONFIRM: {cells[2]} {cells[3]}")
    for path in sorted((ws / "proof/nl-analysis").glob("external-*.md")):
        rows.append(f"EXTERNAL-CONFIRM: EXTERNAL-{path.stem[len('external-'):]} EXTERNAL_ASSUMPTION")
    rows += ["REASON: 当前重建材料保留原三目标、原funSpec与ownership及B-1/B-2披露；无新业务前提。",
             "DECISION: PROCEED"]
    return "\n".join(rows) + "\n"


def confirm_review():
    return ("# V_CONFIRM：Mock仿真，非真人批准\n\n" + WARNING +
            "本轮固定场景模拟确认当前证据披露的原external、allocator与API/资源表示范围；"
            "不声明未执行的真实人审，不把历史PASS当当前结果。\n\nCONFIRM_ASSUMPTIONS\n")
