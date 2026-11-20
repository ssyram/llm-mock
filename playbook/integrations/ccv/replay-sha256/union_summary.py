"""Current-format intent and goals, preserving the original full-domain request."""
import re

from rc_lane import SNAPSHOT_DIR
from union_sources import PROPERTY, REQUEST_HASH, WARNING


def intent():
    rows = ["# Union word-view重建意图\n", WARNING, "## 程序意图\n",
            "原三目标memory_safety/leak_freedom/lifecycle及原extra_goal_1原样保留；有main故lifecycle原本N/A。",
            "执行语义依当前toolchain.lock：x86_64小端、CompCert/VST fusion。C没有malloc/free/external调用或callback。",
            "input/src/word_view.c:3静态startup_word由main持有；c:7宽写，c:8同址窄读，不能改写为cast/算术。",
            "完整8B可写所有权由rep_word_view.wv_data/POST wv_exact保持；类型/位宽依word_view.h:4-9与真实CompSpecs。",
            "SCOPE: fn=3 | public=3 | static=0 | word_view=3", "\n## 入口与理由\n",
            "| ENTRY | word_view::main | include | 原cert.scope.api_funspecs；word_view.c:17 | 原整程序唯一入口 |",
            "| ENTRY | word_view::word_view_update | exclude | 原cert main-only面；word_view.c:11/19 | 有main的整程序helper，仍全域证明且extra_goal覆盖，不另造外部库入口 |",
            "| ENTRY | word_view::word_view_store_low | exclude | 原cert main-only面；word_view.c:5/13 | 有main的整程序helper，仍全域证明且extra_goal覆盖，不另造外部库入口 |",
            "\n## 公开输入域\n",
            "DOMAIN-SCOPE: 原main程序域与extra_goal对两helper任意64位value及初始whole的完整域保留；新情形沿真图分析，不以候选PRE或时序前提预剪；NULL、失活、错齐、非完整权限情形先分析再依原目标明确对象前提归责。",
            "| INPUT | word_view::main | CompCert标准main初始化 | 静态startup_word初值0且调用给定样例 | word_view.c:3/19 | case：整程序 |",
            "| INPUT | word_view::word_view_store_low | 任意仍存活对齐且完整可写的union对象，初值任意 | 任意uint64 value，不限main样例；病态对象须分析 | 原extra_goal与spec_word_view.v | case：全域目标 |",
            "| INPUT | word_view::word_view_update | 与store_low相同对象域 | 任意uint64 value与任意初始whole | 原extra_goal与spec_word_view.v | case：全域目标 |",
            f"| GOAL | extra_goal_1 | {REQUEST_HASH} | 原targets.yaml原文逐字保留，非从main样例弱化 |",
            "\n## 补边裁决\n", "NONE", "\n## 自检\n"]
    answers = {
        "PublicWithInternalCaller": "word_view.c:5/11两个public helper有内部caller；原cert是main-only整程序面，故不另造独立入口，但原extra_goal仍对两函数全域证明。",
        "RootIsNotEntry": "word_view.c:17 main为原唯一入口，两个helper的caller在c:13/19，均真实纳入3函数清单；未以零caller声称dead。",
        "CallbackOrIndirect": "完整读取21行C与15行header；仅c:13/19两个直接调用，无callback、注册或间接调用。",
        "FactAnchor": "静态对象c:3、宽写c:7、窄读c:8、调用c:13/19、return c:8/14/20；类型h:4-9，与原spec/rep一致。",
        "SelfConsistency": "原cert/current functions清单均3定义、3public、0static，唯一ENTRY include为main；goal和函数稿不把两helper全域性质缩成样例。",
        "ReadingCoverage": "已读完整C21/21行、header15/15行、spec47/47行、rep29/29行、桥引理187/187行和三个body证明；覆盖全部初始化/读写/返回，无未读业务分支。",
    }
    manual = (SNAPSHOT_DIR / "skills/ccodeverify/intent-check-manual.md").read_text()
    for key in re.findall(r"^##\s+([A-Za-z_][A-Za-z0-9_]*)\s*$", manual, re.M):
        rows.append(f"{key}: {answers[key]}")
    return "\n".join(rows) + "\n"


def goal():
    return ("# Union word-view目标重建\n\n" + WARNING + "\n## 架构与调用图\n\n"
        "唯一当前图源proof/nl-analysis/callgraph.db；原C word_view.c:3-21有main及两helper，共3函数；"
        "main→update→store_low实际调用仍保留；原cert为main-only程序面，extra_goal另对两helper全域。\n\n"
        "## 抽象数据模型\n\nCLIENT-LIB-SEPARATION: 客户窗口位于库私有对象之外\n"
        "| LIB-PRIVATE | startup_word | word_view.c:3的static全局8B对象，仅main取得地址；没有给客户内部地址 |\n"
        "HANDOVER: NONE\n"
        "rep_word_view.v的wv_data与wv_exact为同一8B union的初始typed资源和精确写入表示；不是两个分离对象。\n\n"
        "## 功能不变量\n\n"
        "任意初值c0及任意int64 x；Ews完整8B可写所有权、field_compatible；宽写后以exact_mapsto保存字节，"
        "FusionViews64派生whole与low32读视图。来源：原rep/lemmas/spec与原extra_goal。\n\n"
        "## 验证目标分解\n\n"
        "memory_safety和leak_freedom由原3个body Qed及本轮VSU链接承载；本C无堆分配，输入8B归还。"
        "lifecycle保留原targets但因main为N/A；不是删除失败目标。extra_goal_1原文与Claim逐项见对应独立文档。"
        "不声称整包完整功能、并发、终止或汇编层保证；main_post不加强为返回0。\n\n"
        "## 候选外部前提\n\n无被调用external；AllocatorModel/AllocAPD仅统一VSU接口，本C不分配。"
        "来源：原cert和原assumptions账本，不增环境假设。\n\n"
        "## 顶层 API 前条件\n\n"
        "| API-PRE | main | TRUE | NONE | N/A | N/A | N/A | N/A | N/A | N/A | N/A |\n")


def extra_goal():
    return ("# 原用户额外目标：当前重建\n\n" + WARNING +
        f"\nREQUEST-SHA256: {REQUEST_HASH}\n\n## 用户原始目标\n\n{PROPERTY}\n\n"
        "## 语义解释与范围\n\n完整uint64输入和任意初始whole对象；不是main一个样例。要求完整8B表示保持及whole读回x，禁止消除宽写后重叠窄读。\n\n"
        "## 分解义务\n\n原goal_claims.v包含低32位模等式、精确写表示、whole/low两个读视图和两合同键；程序行为另由原3body与wholeVSU穿透，不能只交模算术。\n\n"
        "## 覆盖映射\n\nword_view::word_view_store_low和word_view::word_view_update的原spec以WITH c0/x全域量化；原body的真实store/load与wrapper证明，原goals.goal_extra_goal_1兑现Claim。\n\n"
        "## 反例尝试\n\nvalue=0、2^32、2^64-1及初值不等于value；原普遍量化覆盖；NULL/错齐/不完整所有权不满足原目标的明确对象前提，不新加域限制。仅算术返回会违反冻结C与原宽写窄读要求，不采用。\n\n"
        "## 未闭合项\n\n历史原件闭合；当前本轮kernel/FSM是否交付以实际命令回执判定，不预先声明通过。\n")
