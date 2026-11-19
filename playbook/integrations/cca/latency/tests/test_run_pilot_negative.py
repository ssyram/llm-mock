"""run_pilot.main 启动/收尾契约负测（全部走真实 main()，不启动完整 OC pilot）。

注入面：未知 flag、freshOUT 冲突零副作用、冻结源 manifest 篡改/缺失拒启（exit 2 且
不建 OUT）、外部 binary 缺失（exit 3）、关联器异常→不可绿且保留原 case 结果与
collection_errors。case 体在关联器注入用例中以桩替身运行（main 的验证/收尾路径为真）。
"""
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen_env import bootstrap, FROZEN_HOME  # noqa: E402

bootstrap()
from pilot import run_pilot  # noqa: E402
from pilot import source_verify  # noqa: E402


def base_argv(out):
    return ["--home", str(FROZEN_HOME), "--out", str(out), "--mode", "fullset",
            "--workers", "2", "--graph-n", "8", "--deadline-s", "60"]


def test_unknown_flag_exits_2():
    try:
        run_pilot.main(base_argv(tempfile.mkdtemp()) + ["--bogus-flag"])
    except SystemExit as exit_code:
        assert exit_code.code == 2
        return
    raise AssertionError("argparse must exit 2 on unknown flag")


def test_freshout_conflict_refuses_untouched():
    with tempfile.TemporaryDirectory(prefix="neg-fresh-") as tmp:
        out = Path(tmp) / "out"
        out.mkdir()
        marker = out / "marker.txt"
        marker.write_text("keep", encoding="utf-8")
        code = run_pilot.main(base_argv(out))
        assert code == 2 and marker.read_text(encoding="utf-8") == "keep"
        assert not list(out.iterdir()) or list(out.iterdir()) == [marker]


def test_tampered_source_manifest_refuses_without_out():
    with tempfile.TemporaryDirectory(prefix="neg-manifest-") as tmp:
        declared = json.loads((Path(__file__).resolve().parents[1] / "frozen-source-manifest.json")
                              .read_text(encoding="utf-8"))
        first = sorted(declared["files"])[0]
        declared["files"][first] = "0" * 64
        tampered = Path(tmp) / "tampered.json"
        tampered.write_text(json.dumps(declared), encoding="utf-8")
        out = Path(tmp) / "out"
        code = run_pilot.main(base_argv(out) + ["--source-manifest", str(tampered)])
        assert code == 2 and not out.exists(), "源身份不符必须响亮拒且不建 OUT"
        code = run_pilot.main(base_argv(out) + ["--source-manifest", str(Path(tmp) / "absent.json")])
        assert code == 2 and not out.exists()


def test_missing_binary_exits_3_without_out():
    with tempfile.TemporaryDirectory(prefix="neg-bin-") as tmp:
        previous = os.environ.get("MOCK_LLM_SERVER")
        os.environ["MOCK_LLM_SERVER"] = str(Path(tmp) / "nonexistent-mock-server")
        try:
            out = Path(tmp) / "out"
            code = run_pilot.main(base_argv(out))
            assert code == 3 and not out.exists(), "缺 binary 必须 exit 3 且不建 OUT"
        finally:
            if previous is None:
                os.environ.pop("MOCK_LLM_SERVER", None)
            else:
                os.environ["MOCK_LLM_SERVER"] = previous


def _install_case_stub(out_root, case_status):
    from pilot import case_body, attempt_associate

    def stub(home, out, spec, workers, batch, deadline_s, max_new_nodes, max_new_facts):
        run_dir = Path(out) / "run"
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "worker-records.json").write_text("[]", encoding="utf-8")
        problems = [] if case_status == "ok" else [{"original_case_failure": "kept"}]
        return {"status": case_status, "problems": problems, "counts": {"stub": True},
                "wall_s": 0.0, "binaries": {}}

    def broken_timing(run_dir):
        raise RuntimeError("injected associator failure")

    case_body.run_pilot_case, attempt_associate.write_timing = stub, broken_timing
    return case_body.run_pilot_case, attempt_associate.write_timing


def test_associator_failure_independent_and_not_green():
    with tempfile.TemporaryDirectory(prefix="neg-assoc-") as tmp:
        import pilot.case_body as case_body
        import pilot.attempt_associate as associate
        original_case, original_timing = case_body.run_pilot_case, associate.write_timing
        try:
            _install_case_stub(Path(tmp), "ok")
            out = Path(tmp) / "out-ok-case"
            code = run_pilot.main(base_argv(out))
            summary = json.loads((out / "pilot-summary.json").read_text(encoding="utf-8"))
            assert code == 1, "采集失败不可绿"
            assert summary["case_status"] == "ok" and summary["status"] == "failed"
            assert summary["collection_errors"] and "injected associator failure" in summary["collection_errors"][0]
            case_body.run_pilot_case, associate.write_timing = original_case, original_timing
            _install_case_stub(Path(tmp), "failed")
            out2 = Path(tmp) / "out-failed-case"
            code2 = run_pilot.main(base_argv(out2))
            summary2 = json.loads((out2 / "pilot-summary.json").read_text(encoding="utf-8"))
            assert code2 == 1
            assert {"original_case_failure": "kept"} in (summary2["problems"] or []), "原 case 失败不得被抹"
            assert summary2["collection_errors"], "采集错误独立计数"
        finally:
            case_body.run_pilot_case, associate.write_timing = original_case, original_timing


def test_real_source_manifest_verifies_clean():
    problems = source_verify.verify(FROZEN_HOME, json.loads(
        (Path(__file__).resolve().parents[1] / "frozen-source-manifest.json").read_text(encoding="utf-8")))
    assert problems == [], problems[:3]


def run():
    for name, case in sorted({key: value for key, value in globals().items() if key.startswith("test_")}.items()):
        case()
        print("PASS %s" % name)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
