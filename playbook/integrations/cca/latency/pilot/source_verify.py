"""启动期源身份核验：冻结源逐文件 SHA 与外部 binary 身份；核不过即拒，不启动 case。

声明面＝冻结 scripts 的全部 Python 模块（cca_e2e99_v3、cca_bench 及其 scenarios/
suites、cca_runtime、入口脚本），不含 tests/third_party/skills/文档——如实标注，不声
称全仓。同 (mode,seed,N) 的两次 argv 在启动期对同一 manifest 逐一核对，N/C 同源保证
由此前置成立，不依赖运行后 hash。唯一核验点在 run_pilot.main（case_body 只消费结果，
不重复核）。
"""
import hashlib
import json
from pathlib import Path

MODULE_DIRS = ("scripts/cca_e2e99_v3", "scripts/cca_bench", "scripts/cca_bench/scenarios",
               "scripts/cca_bench/suites", "scripts/cca_runtime")
ENTRY_FILES = ("scripts/cca_state.py", "scripts/cca_service.py", "scripts/cca_gate.py",
               "scripts/setup_cca_v2.py", "scripts/cca_v2_entry.py")
SCOPE_NOTE = ("冻结 scripts 全部 Python 模块面（cca_e2e99_v3 / cca_bench(+scenarios,suites) / "
              "cca_runtime / 入口脚本）；不含 tests、third_party、skills、文档，不声称全仓。")


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def declared_files(home):
    home = Path(home)
    files = []
    for directory in MODULE_DIRS:
        files += sorted(str(item.relative_to(home)) for item in (home / directory).glob("*.py"))
    files += [name for name in ENTRY_FILES if (home / name).is_file()]
    return sorted(set(files))


def build_source_manifest(home):
    home = Path(home)
    return {"scope": SCOPE_NOTE, "frozen_home": str(home.resolve()),
            "files": {relative: _sha256(home / relative) for relative in declared_files(home)}}


def write_source_manifest(home, path):
    document = build_source_manifest(home)
    Path(path).write_text(json.dumps(document, ensure_ascii=False, indent=1), encoding="utf-8")
    return document


def verify(home, manifest):
    """逐文件核对已声明 SHA；返回问题清单（空即通过）。缺文件/内容漂移都算不符。"""
    home = Path(home)
    problems = []
    declared = manifest.get("files") if isinstance(manifest, dict) else None
    if not declared:
        return [{"manifest": "declares no files"}]
    for relative, digest in sorted(declared.items()):
        candidate = home / relative
        actual = _sha256(candidate) if candidate.is_file() else None
        if actual != digest:
            problems.append({"file": relative, "declared": str(digest)[:16], "actual": str(actual)[:16]})
    return problems


def binary_digests(tools):
    """外部 binary 身份：路径＋SHA（存在者）；供 run manifest 观测面留档。"""
    return {name: {"path": str(path), "sha256": _sha256(path)}
            for name, path in sorted(tools.items()) if Path(path).is_file()}
