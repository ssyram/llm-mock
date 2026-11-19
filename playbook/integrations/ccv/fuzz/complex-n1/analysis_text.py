"""N1 model text from the actual inventory; no graph edits or synthetic call proposals."""
from collections import Counter


def intent(functions):
    from _analysis_intent_format import frame_manual, parse_manual
    rows = functions["functions"]
    public = [row for row in rows if row["visibility"] == "public"]
    modules = Counter(row["module_id"] for row in rows)
    scope = f"SCOPE: fn={len(rows)} | public={len(public)} | static={len(rows)-len(public)}"
    scope += "".join(f" | {name}={count}" for name, count in sorted(modules.items()))
    text = "## 程序意图\nN1 unsigned fixture: branch/diamond, descending recursion and external boundaries.\n" + scope
    text += "\n## 入口与理由\n"
    for row in rows:
        decision = "include" if row["visibility"] == "public" else "exclude"
        text += f"| ENTRY | {row['id']} | {decision} | input/src/{row['module_id']}.i | {row['visibility']} definition |\n"
    text += "## 公开输入域\nDOMAIN-SCOPE: api unsigned char 0..255, including zero and both branch parities\n"
    for row in public:
        text += f"| INPUT | {row['id']} | initial | uchar 0..255 | input/src/{row['module_id']}.i | full declared scalar domain |\n"
    text += "## 补边裁决\nNONE\n## 自检\n"
    text += "".join(f"{name}: checked against current typed inventory; mechanical Mock only\n"
                    for name in parse_manual(frame_manual("intent-check-manual.md").read_text()))
    return text


def goal(functions, metrics):
    identities = ", ".join(row["id"] for row in functions["functions"])
    return f"""# N1 mechanical Analysis synthesis (not a semantic proof)

## 架构与调用图
唯一图源 proof/nl-analysis/callgraph.db；input/src/ext_b50.i 为真实输入。
定义函数 {metrics['fn_count']}，总节点 {metrics['node_count']}，唯一边 {metrics['edge_count']}。
函数：{identities}。
dispatch 的两个分支分别经 left/right 汇合到 merge；rec_even/rec_odd 为下降互递归 SCC。

## 抽象数据模型
unsigned 算术和 uchar 参数；alloc_path 的一字节分配在本次调用中创建并释放；NULL 分支不解引用。
CLIENT-LIB-SEPARATION: 客户窗口位于库私有对象之外
| LIB-PRIVATE | alloc_path-byte | successful malloc(1) object, freed before return |
HANDOVER: NONE

## 功能不变量
候选递归度量 n：零分支结束，否则以 unsigned char(n-1U) 调同伴；本剧本只验机械路径，不宣称 NL 结论已证明。

## 验证目标分解
memory_safety：按当前16份函数稿及 provider 稿覆盖标量、分支、SCC与分配访问。
leak_freedom：alloc_path 的成功分配分支经 free，失败分支无对象；实际稿件/回执以本轮接受版本为准。

## 候选外部前提
provider 为普通 external，候选边界见 external-provider.md；malloc/free 使用固定框架合同 §8，不生成可变 external 稿。
"""


def external_draft(target):
    return f"""## 最终候选合同
{target} 的输入为 unsigned char，返回 unsigned；本稿是边界协议机械Mock，不是语义证明。

## 调用方校准
provider_path 的实际调用点将结果用于 unsigned 加法；调用位置以当前 typed Scall 和 accepted caller 稿为准。

## 依据
input/src/ext_b50.i 的 provider 声明与 proof/vst/ext_b50.v 当前机械事实。
"""


def member(target, entry):
    return {"target": target, "summary": "N1 current-context mechanical draft", "requests": [],
            "edge_proposals": [], "entry_domain_facts": []}
