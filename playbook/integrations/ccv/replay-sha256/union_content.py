"""Current function drafts for the exact original union word-view implementation."""
from union_sources import ARCHIVE, PROOF, WARNING, spec

SP = {
    "word_view_store_low": [
        ("word_view.c:7 p->whole=value", "wv_data Ews c0 p，任意c0/x", "wv_store_ramify供给宽写权限、对齐/8B边界；实际semax_store", "wv_exact Ews x p"),
        ("word_view.c:8 return p->low", "同一8B对象的exact表示", "wv_load_low32_exact借出重叠low32视图，不拆成不相交资源", "返回Int64.loword x且wv_exact原样，whole仍读回x"),
    ],
    "word_view_update": [
        ("word_view.c:13 store_low(p,value)", "wv_data Ews c0 p", "原callee PRE完整供给；forward_call全域实例(c0,x,p)", "返回loword x且wv_exact Ews x p"),
        ("word_view.c:14 return result", "callee返回的loword x与完整资源", "无额外内存访问，原body forward", "同一返回值与资源"),
    ],
    "main": [
        ("word_view.c:19 update(&startup_word,0x10000002a)", "main_pre、真实全局Init_int64 0", "wv_initializer桥提供wv_data Ews (repr0)；原forward_call", "loword(0x10000002a)=42与原全局8B的wv_exact"),
        ("word_view.c:20 result==42?0:1", "调用后精确返回与内存", "原forward_if/forward覆盖两个返回分支；不加强main_post为返回0", "原main_post prog gv"),
    ],
}


def fn_refill(target, entry=None):
    name = target.split("::")[-1]
    rows = [f"# {target}\n", WARNING, "\n## 候选合同\n",
            "逐项来源：原proof/vst/spec_word_view.v#" + name + "_spec；rep_word_view.v；原cert。",
            "```coq\n" + spec(name) + "\n```"]
    if name == "main":
        rows.append("Requires = True")
    rows += ["\n## 逐语句 SP\n",
             "来源：原source-chain/run/input/src/word_view.c；原verif_word_view_" + name + ".v（闭合Qed）。",
             "| 源位置 | 前事实与资源 | definedness/tc义务及供给者 | 后事实与资源 |"]
    rows += ["| " + " | ".join(row) + " |" for row in SP[name]]
    rows += ["\n```coq\n" + (PROOF / f"verif_word_view_{name}.v").read_text() + "\n```",
             "\n## Callee Expectations\n"]
    if name == "main":
        rows += ["word_view::word_view_update @ word_view.c:19：以startup_word完整初始化8B资源供给任意初值PRE，消费其精确写表示和loword返回。"]
    elif name == "word_view_update":
        rows += ["word_view::word_view_store_low @ word_view.c:13：供给同一(c0,x,p)的wv_data完整资源，要求POST保留wv_exact与loword返回；原forward_call闭合。"]
    else:
        rows += ["原C无callee；宽写和重叠窄读必须保留，由原fusion引理与body证明承担。"]
    return "\n".join(rows) + "\n"


def ensure_requires_true(text, target):
    return text


def ext_refill(target):
    raise ValueError(f"unexpected external in exact union scenario: {target}")


def scc_refill():
    raise ValueError("unexpected SCC in exact union scenario")
