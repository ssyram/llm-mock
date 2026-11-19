"""测试引导：冻结源 scripts 与本域路径入 sys.path（先本域后冻结，测试域优先）。

外部冻结 CCA 产品是显式输入：必须设 CCA_FROZEN_HOME（含 scripts/cca_state.py
的冻结 home 绝对路径），缺失即拒——不做任何相对位置/默认路径猜测。
"""
import os
import sys
from pathlib import Path

DOMAIN = Path(__file__).resolve().parents[1]
_env = os.environ.get("CCA_FROZEN_HOME")
if not _env:
    raise SystemExit(
        "frozen_env: CCA_FROZEN_HOME 未设置（外部冻结 CCA 产品必须显式指定，"
        "旧实验域位置见迁移报告；缺该目录测试无法导入 cca_bench）"
    )
FROZEN = Path(_env).resolve()


def bootstrap():
    for entry in (str(DOMAIN), str(DOMAIN / "tools"), str(DOMAIN / "pilot"), str(FROZEN / "scripts")):
        if entry not in sys.path:
            sys.path.insert(0, entry)
    return FROZEN


FROZEN_HOME = bootstrap()
