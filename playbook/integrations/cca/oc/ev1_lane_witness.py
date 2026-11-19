"""EV1 lane run 的 witness 面：运行头 verdict 构造 + 独立 merge7 witness 记录
（真实 callgraph 回执计算、任何子 gate finish/kill S 前落盘）。"""
import hashlib
import json
import time

from ev1_merge_witness import progression


def base_verdict(verdict_cls, a, sut, framework):
    return verdict_cls({"case": "EV1-S3-INFLIGHT-MERGE7-KILL", "variant": a.variant, "sut": str(sut),
                        "sut_version": (sut / ".version").read_text(encoding="utf-8").strip(),
                        "sut_manifest_sha256": hashlib.sha256(
                            (sut.parent / "source-manifest.json").read_bytes()).hexdigest(),
                        "provider": "framework(mock-with-pi mount)" if framework else "self(RealOcLane SSE)",
                        "wait_s": a.wait_s, "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})


def record_merge_witness(verdict, ctrl, lane, init_ids):
    merge_witness = progression(lane_tool_results(lane), sorted(init_ids))
    (ctrl / "merge7-witness.json").write_text(json.dumps(merge_witness, indent=1), encoding="utf-8")
    verdict.meta["merge_witness"] = merge_witness
    sizes = [seg["scc_sizes"] for seg in merge_witness["segments"]]
    verdict.check("merge-witness-init-3-2-2", len(sizes) > 0 and sizes[0] == [2, 2, 3], sizes[0] if sizes else "missing")
    verdict.check("merge-witness-after-first-update-2-and-5",
                  len(sizes) > 1 and sizes[1] == [2, 5] and merge_witness["segments"][1]["coverage_complete"],
                  sizes[1] if len(sizes) > 1 else "missing")
    verdict.check("merge-witness-one-scc-seven-before-s-kill", merge_witness["one_scc_seven_at_merge"],
                  merge_witness["segments"][-1] if merge_witness["segments"] else "missing")


def lane_tool_results(lane):
    from ev_lane_common import tool_results
    return tool_results(lane)
