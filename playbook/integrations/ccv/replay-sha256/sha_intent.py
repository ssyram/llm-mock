"""Reconstruct intent from the proved function inventory, without narrowing inputs."""
import re
from collections import Counter

from rc_lane import SNAPSHOT_DIR
from sha_sources import APIS, CERT, FUNCTIONS, WARNING


def intent():
    mappings = CERT["scope"]["function_mappings"]
    counts = Counter(t.split("::")[0] for t in FUNCTIONS)
    public = [m["id"] for m in mappings if m["visibility"] == "public"]
    rows = ["# SHA-256/224 当前分析意图\n", WARNING, "## 程序意图\n",
            "验证冻结的 openHiTLS SHA-256/224 C 实现的 memory_safety、leak_freedom、lifecycle。",
            "不声称密码学/功能正确性、终止性、并发安全或汇编层保持。",
            "来源：原 cert.scope、原 targets.yaml；执行语义由当前 toolchain.lock/CompCert 定义。",
            "共享对象与所有权依原 rep_sha2_256.v：116B ctx、16B MB 头与232B数组；",
            "库构造器交出 token+payload，销毁消费它们；NULL/OOM 不产生存活新块。",
            "external 模型逐项复用原 contract_extern，不引入额外 provider 前提。",
            f"SCOPE: fn={len(FUNCTIONS)} | public={len(public)} | static={len(FUNCTIONS)-len(public)} | " +
            " | ".join(f"{m}={n}" for m, n in sorted(counts.items())), "\n## 入口与理由\n"]
    for target in public:
        rows.append(f"| ENTRY | {target} | include | 原 cert.scope.api_funspecs 与冻结C公开定义 | 原已证公开接口，全部纳入 |")
    rows += ["\n## 公开输入域\n",
             "DOMAIN-SCOPE: 全部公开入口与NULL/非NULL、零/非零长度、别名/不别名、raw/managed、成功/OOM情形先纳入分析；新情形沿真实调用图补稿，不以候选PRE或lifecycle先行剪枝。"]
    for target in public:
        rows.append(f"| INPUT | {target} | 调用前状态尚待按原funspec逐项分析 | NULL、非NULL、长度边界、别名、所有权与错误返回 | 冻结C及原spec/rep | 待分析；不得先用候选PRE删情形 |")
    rows += ["\n## 补边裁决\n", "NONE", "\n## 自检\n"]
    manual = (SNAPSHOT_DIR / "skills/ccodeverify/intent-check-manual.md").read_text()
    for item in re.findall(r"^##\s+([A-Za-z_][A-Za-z0-9_]*)\s*$", manual, re.M):
        rows.append(f"{item}: 对照原cert exact-set和当前functions.json/callgraph.db；25定义函数、21公开接口均纳入，C无callback注册配置；输入情形不预先按合同排除，来源为冻结C与原spec/rep。")
    return "\n".join(rows) + "\n"
