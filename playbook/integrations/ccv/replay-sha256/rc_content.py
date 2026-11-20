"""Fixed SHA256 drafts reconstructed from actual closed archival proof sources."""
import re
import shutil
from pathlib import Path

from rc_lane import ARCHIVE
from sha_sources import APIS, PROOF, WARNING, citations, declaration, spec


def fill_input(ws):
    source = ARCHIVE / "source-chain/run/input"
    target = ws / "input"
    (target / "src").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source / "targets.yaml", target / "targets.yaml")
    for path in sorted((source / "src").glob("*.i")):
        shutil.copyfile(path, target / "src" / path.name)


PUBLIC_CONDITIONS = {
    "CRYPT_SHA2_256_CopyCtx": "dst与src的116字节区域不重叠（两侧完整分离资源承载，NULL支依原spec）",
    "CRYPT_SHA2_256_Update": "data=NULL或nbytes=0或data的所需字节可读且与ctx分离（原upv_data与ctxrep的SEP承载）",
}


def pre_id(target):
    name = target.split("::")[-1]
    return "API-PRE-" + name + "-1" if name in PUBLIC_CONDITIONS else "TRUE"


def public_pre(target):
    source = spec(target)
    return source[source.index("  PRE ["):source.index("  POST [")].strip()


def ensure_requires_true(text, target):
    return text


def fn_refill(target, entry=None):
    module, name = target.split("::")
    contract = spec(target)
    sources = "; ".join(citations(target))
    rows = [f"# {target}\n", WARNING, "来源（逐项）：" + sources,
            "\n## 候选合同\n", "候选合同直接取已证funspec；纯前提、SEP、所有权及每个POST分支均保留：",
            "```coq\n" + contract + "\n```"]
    if target in APIS:
        key = pre_id(target)
        rows += [f"{key}: {PUBLIC_CONDITIONS[name]}" if key != "TRUE" else "Requires = True"]
    rows += ["\n## 逐语句 SP\n",
             "对应逐语句资源演算的原件如下；这是已闭合semax_body的证明脚本，不是新造执行日志。",
             f"C语句定位：source-chain/run/input/src/{module}.i 中 {name} 函数定义。",
             f"| 源位置 | 前事实与资源 | definedness/tc义务及供给者 | 后事实与资源 |",
             f"| {module}.i::{name} 全函数含全部return | 上述PRE | 以下body证明的forward/forward_call/分支/循环步骤逐项兑现，依赖原rep/lemmas/callee规格 | 上述POST的各出口 |"]
    body = PROOF / f"verif_{module}_{name}.v"
    if not body.is_file():
        raise ValueError(f"missing closed body proof: {body}")
    rows += ["```coq\n" + body.read_text() + "\n```", "\n## Callee Expectations\n"]
    entry = entry or {}
    for edge in (*entry.get("callees", []), *entry.get("fixed_callees", [])):
        callee = edge.get("target", edge) if isinstance(edge, dict) else edge
        rows.append(f"{target} → {callee}：由上述原body中的forward_call实例供给实际callee PRE并消费POST；external依原contract_extern，不增加假设。")
    if not (entry.get("callees") or entry.get("fixed_callees")):
        rows.append("当前上下文无已知出边；若存在源码调用，按上列body的forward_call及真实图节点核对，不凭空补边。")
    return "\n".join(rows) + "\n"


def ext_refill(target):
    name = target.split("::")[-1]
    path = PROOF / "contract_extern" / (name + ".v")
    if not path.is_file():
        raise ValueError(f"external not in proved archive: {name}")
    return (f"# {target}\n\n{WARNING}\n## 最终候选合同\n\n"
            f"以下原件中的funspec为唯一外部PRE/成功失败POST及ownership定义，不作强化。\n"
            f"```coq\n{path.read_text()}\n```\n\n## 调用方校准\n\n"
            f"按当前callgraph.db中{target}的真实调用点与caller原body的forward_call逐项实例化；"
            "调用方只供给原件所需资源，获得原件所给返回与资源。\n\n## 依据\n\n"
            f"proof/vst/contract_extern/{name}.v；original-delivery/assumptions-justification.md对应EXTERNAL行。"
            "provider实现未归档/runtime pin，不声称新增provider事实。\n")


def scc_refill():
    raise ValueError("unexpected recursive SCC in fixed SHA256 scenario")
