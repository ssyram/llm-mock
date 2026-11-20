"""Current-format aggregate drafts, each fact sourced to the successful originals."""
from rc_content import PUBLIC_CONDITIONS, pre_id
from sha_sources import APIS, WARNING


def lifecycle():
    rows = ["# SHA256生命周期（重建）\n", WARNING, "## API 面\n",
            "来源：原cert.scope.api_funspecs、原lifecycle.v Action/edge_of；完整21项不缩小。"]
    rows += [f"| API | {target.split('::')[-1]} | 原已证公开接口；角色见原edge_of |" for target in APIS]
    rows += ["\n## 顶层 API 前条件\n",
             "分类沿用原original-delivery/assumptions-justification.md的两条NORMAL_USE；",
             "实际形式PRE（包括typed资源、数值界与表示限制）全部逐字列在函数稿，不将TRUE解释为无资源调用。"]
    for target in APIS:
        name, key = target.split("::")[-1], pre_id(target)
        if key == "TRUE":
            rows.append(f"| API-PRE | {name} | TRUE | NONE | N/A | N/A | N/A | N/A | N/A | N/A | N/A |")
        else:
            requirement = PUBLIC_CONDITIONS[name]
            rows.append(f"| API-PRE | {name} | {key} | NORMAL_USE_API_PRE | {requirement} | 无法供给原callee的资源且可能越界或重叠UB | 对同一ctx作CopyCtx或借入与ctx重叠的Update数据 | 无新增排除；保留原资源域；原未覆盖的别名形态另见B-1/B-2披露 | 原assumptions-justification.md及对应spec | N/A | N/A |")
    rows += ["\n## 抽象状态与初始配置\n",
             "原lifecycle.v: ObjSt=ORaw/OLive/OHeap/OHeapRaw；Cfg两个Slot及MBSt。初态空槽。",
             "原rep_sha2_256.v: CtxSt的lNum/hNum/blocklen/outlen/errorCode及ctx_inv；",
             "ctx116B；MB头16B与ctx数组232B；存活堆块携带原AllocatorModel token。",
             "\n## API 转移\n",
             "原lifecycle.v step的全部构造子为权威：NewCtx/NewCtxEx零块、NULL/OOM、Init/Deinit、",
             "Copy/Dup保真、Update/Final、GetParam、MB成功失败及NOT_SUPPORT、Free消费与NULL无操作。",
             "本轮须兑现当前机械lifecycle协议并保持原可满足Inv及PRE，不以本段文字代替Coq证明。",
             "\n## 候选调用序前提\n", "LIFECYCLE-PRE: NONE",
             "依据：原assumptions-justification.md。非法use-before-init/UAF/double-free由原typestate/资源排除，不新增调用者外部前提。",
             "\n## 排除项\n",
             "EXCLUDE: NONE",
             "公开API全部纳入。范围非功能/密码学正确性、终止性、并发性；",
             "原B-1 CopyCtx重叠缺陷与B-2表示域限制保留，不把未证明域改称已证。"]
    return "\n".join(rows) + "\n"


def goal():
    return ("# SHA256验证目标（重建）\n\n" + WARNING + "\n## 架构与调用图\n\n"
            "两TU、25定义函数，唯一当前图源proof/nl-analysis/callgraph.db。来源：原cert.scope及冻结C。\n"
            "公开面为21接口，原wholeVSU和各body证明；不声称功能/密码学正确性、终止性或并发安全。\n\n"
            "## 抽象数据模型\n\nCLIENT-LIB-SEPARATION: 客户窗口位于库私有对象之外\n"
            "| LIB-PRIVATE | CRYPT_SHA2_256_Ctx | 库构造器分配并交出opaque句柄；内部116B字段由原ctxrep/ctx_inv描述，客户不得破坏表示 |\n"
            "| LIB-PRIVATE | CRYPT_SHA2_256_MB_Ctx | 库分配16B头和232B数组；内部布局见原MB_rep与mb_ctxs_arr |\n"
            "| HANDOVER | NewCtx/NewCtxEx/DupCtx/MBNewCtx | 成功交出原token及payload；失败不遗留新块 |\n"
            "| HANDOVER | FreeCtx/MBFreeCtx | 消费相应活token及payload，NULL无操作 |\n\n"
            "## 功能不变量\n\n"
            "原rep_sha2_256.v ctx_inv逐项：lNum/hNum在uint32域，blocklen在0..63，outlen为0/28/32，"
            "errorCode为0或CRYPT_SHA2_INPUT_OVERFLOW；h和block为EX的Z-pinned数据。"
            "仅列已证表示不变量，不新增摘要正确性断言。\n\n"
            "## 验证目标分解\n\n"
            "memory_safety由原25个semax_body与VSU链接承担；leak_freedom依原token+payload转移/消费；"
            "lifecycle保留原Action/step/Iassert覆盖并要求本轮当前协议的真实kernel与FSM终点。"
            "原B-1 CopyCtx自别名/重叠与B-2 compress/update/final别名表示限制依原findings/limitations公开，"
            "不扩大历史覆盖，不添加extra goal。来源：原targets、cert、lifecycle与final-report。\n\n"
            "## 候选外部前提\n\n"
            "只接受原contract_extern的八个body前提和原AllocatorModel法则；"
            "BSL_ERR_PushError、BSL_SAL_Calloc/Free/ClearFree/CleanseData、CRYPT_MdCommonGetParam、memcpy、memset。"
            "逐项PRE/POST与最小性来源original-delivery/assumptions-justification.md；无外部provider运行期pin，"
            "不新增环境假设；标准公理依当前Print Assumptions实测，不能复用旧PASS。\n")
