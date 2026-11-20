"""Retain original contracts/Qed and reconstruct their bounded NL arguments."""
import hashlib
import shutil

from union_sources import ARCHIVE, PROOF, PROPERTY, REQUEST_HASH, WARNING

ARGUMENTS = {
    "word_view_store_low": (
        "原PRE的wv_data Ews c0 p给任意初始whole c0的完整8B对象。原lemmas_word_view.wv_store_ramify将其分歧为宽写权限和恢复wand；"
        "原body真实执行p->whole=value，得到wv_exact Ews x p。随后wv_load_low32_exact借出同一对象的low32视图，"
        "x86_64小端使返回Int64.loword x，完整exact_mapsto及兼容性保持。原wv_loword_unsigned对所有x证明模2^32关系；"
        "没有用main样例或直接cast代替源码读。NULL、错齐、悬垂或残缺权限无法满足原明确对象前提；"
        "同一union的宽窄重叠正是被证行为，不作为禁止别名新增PRE。来源：原rep/spec/lemmas与对应body Qed。"),
    "word_view_update": (
        "原PRE与callee store_low的PRE逐字同形，用同一(c0,x,p)实例供给；callee POST给loword x与wv_exact Ews x p，"
        "wrapper仅返回该值，不额外访存或改变所有权，所以原POST直接成立。任意c0/x均在WITH域，不固定到样例；"
        "对极值0/2^32/2^64-1没有额外分支条件。来源：原spec_word_view.v与body_word_view_update的forward_call (c0,x,p)。"),
    "main": (
        "原main_pre给静态startup_word初值0；原wv_initializer将Init_int64资源转换为union whole视图。"
        "以c0=0、x=0x10000002a调用update，得到低32位42及8B精确写表示；真实C的两个return分支均被原body forward_if/forward覆盖。"
        "main_post保持原框架定义，不擅自加强为返回0或终态值保持。来源：原body_main、spec.main_spec与assumptions账本。"),
}


def copy_original(session, names):
    for name in names:
        source, target = PROOF / name, session.ws / "proof/vst" / name
        if target.exists():
            target.read_bytes()
        shutil.copyfile(source, target)
        session.note(op="retain-original-proof-source", source=str(source), destination=str(target),
                     sha256=hashlib.sha256(source.read_bytes()).hexdigest(), byte_equal=target.read_bytes() == source.read_bytes())


def install_contract(session):
    copy_original(session, ["rep_word_view.v", "spec_word_view.v", "lemmas_word_view.v", "goal_claims.v"])
    for name, body in ARGUMENTS.items():
        text = f"# {name}规约数学论证\n\n{WARNING}\n## NL 数学成立论证\n\n{body}\n"
        if name == "main":
            text += ("\n## 结论与口径差异\n\n保留原历史差异：main_post为框架的弱POST，不把NL推导的返回0"
                     "写成新保证；全域helper性质由原extra_goal/两funspec/body承担，不缩成main样例。\n")
        session.write(f"proof/nl-contract/fn-word_view--{name}.md", text)
    text = (f"# extra_goal_1形式合同\n\n{WARNING}\nREQUEST-SHA256: {REQUEST_HASH}\n\n"
            f"## 原始目标与形式 Claim\n\n{PROPERTY}\n\n原goal_claims.goal_extra_goal_1_claim逐字复用。\n\n"
            "## NL 数学成立论证\n\n原wv_loword_unsigned给全域模等式；wv_exact保持exact_mapsto并由fusion引理派生whole/low读视图；"
            "两实际spec的WITH全域c0/x与精确RETURN/SEP，以及原两个body的真实宽写重叠窄读路径共同承载目标，不仅是一条算术恒等式。\n\n"
            "## 分解义务\n\n原Claim六个合取：模等式、精确表示、whole视图、low视图、两spec键；"
            "原goals.v将各项真Qed组合；本轮当前wholeVSU穿透3个实际body，不新增前提/弱化原请求。\n")
    session.write("proof/nl-contract/goal-extra_goal_1.md", text)
    ledger = (ARCHIVE / "original-delivery/assumptions-justification.md").read_text()
    protocol = ("## 调用者协议\n\n### 自动机锚\n\n无：原C有main，原cert的lifecycle即为N/A；不新增库自动机。\n\n"
                "### 客户义务\n\n无新增义务；保留原main_pre初始化及原extra_goal明确的对象前提。\n\n"
                "### 模型覆盖面\n\n保留原main-only程序面与extra_goal对两个helper的完整value/初值域；"
                "不声称任意外部库调用序或更强main_post。")
    ledger = ledger.replace("## 时序前提\n\n无", protocol)
    session.write("proof/assumptions-justification.md", ledger)


def install_bodies(session):
    copy_original(session, ["goals.v", "verif_word_view_main.v", "verif_word_view_word_view_store_low.v",
                            "verif_word_view_word_view_update.v"])
