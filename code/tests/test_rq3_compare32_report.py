# -*- coding: utf-8 -*-
"""compare32 最终对照报告回归测试（stdlib only，CI 直跑）。

背景（2026-11-28 交付核验任务 1）：main 曾出现"最终对照 JSON 已入库、但生成
它的源码仍是旧版"的证据链断裂。本测试把证据链钉死：
1. 生成脚本必须包含 rect=False 与 NMS 输入 .clone() 修复；
2. 入库报告必须与修复后口径自洽（配对总数、rect 合同、raw 同张量小差异）；
3. 报告指纹字段齐全（64 位十六进制 SHA-256）。

只读仓库内文件，无需数据集/GPU/第三方依赖。
"""
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
REPORT = REPO / "outputs" / "exp_rq3_real32" / "compare32_E4a_1280_final_report.json"
SOURCE = REPO / "scripts" / "rq3_ref_compare32.py"

failures = []


def check(name, cond, detail=""):
    if cond:
        print(f"[PASS] {name}")
    else:
        failures.append(f"{name} {detail}")
        print(f"[FAIL] {name} {detail}")


def main():
    src = SOURCE.read_text(encoding="utf-8")
    check("源码含 rect=False（PT 参照链路整改）",
          "rect=False" in src)
    check("源码含 NMS 输入 .clone()（共享缓冲区原地改写修复）",
          ".clone()" in src and "non_max_suppression" in src)
    check("源码记录 PT 实际输入 shape（forward pre-hook）",
          "register_forward_pre_hook" in src)
    check("源码含同张量原始输出对照", "raw_same_tensor" in src)
    check("源码绑定制品指纹", "fingerprints" in src)

    if not REPORT.exists():
        check("最终报告存在", False, str(REPORT))
        return finish()
    r = json.loads(REPORT.read_text(encoding="utf-8"))

    check("合同 pt_rect=False", r["contract"].get("pt_rect") is False,
          f"实际 {r['contract'].get('pt_rect')!r}")
    check("合同记录 PT 输入 shape", "(1, 3, 1280, 1280)"
          in str(r["contract"].get("pt_input_shapes")))

    s = r["summary"]
    pi = r["per_image"]
    check("onnx 配对总数=per_image 求和",
          s["onnx_total_pairs"] == sum(x["onnx"]["pairs"] for x in pi))
    check("rknn 配对总数=per_image 求和",
          s["rknn_total_pairs"] == sum(x["rknn"]["pairs"] for x in pi))
    check("PT 总检出=per_image 求和",
          s["pt_total_dets"] == sum(x["n_pt"] for x in pi))
    check("PT↔ONNX 全配对（1.0）", s["onnx_pair_rate_mean"] == 1.0)
    check("RKNN 严格等价未通过（保留 2 个真实差异对的事实）",
          s["rknn_coord_err_max_px"] > 5.0)

    raw = r["raw_same_tensor"]
    check("raw 同张量条目=32", len(raw) == 32, f"实际 {len(raw)}")
    worst = max(x["max_abs_diff"] for x in raw if "max_abs_diff" in x)
    check("raw 同张量 maxdiff < 0.1px（非旧版 1274px 假差异）",
          worst < 0.1, f"实际 {worst}")
    worst_cos = min(x["cosine"] for x in raw if "cosine" in x)
    check("raw 同张量 cosine > 0.9999", worst_cos > 0.9999,
          f"实际 {worst_cos}")

    fp = r.get("fingerprints", {})
    hexa = re.compile(r"^[0-9a-f]{64}$")
    check("指纹字段齐全且为 64 位十六进制",
          sorted(fp) == ["manifest_sha256", "onnx_sha256", "rknn_npz_sha256",
                         "weights_sha256"] and all(hexa.match(v) for v in fp.values()),
          f"实际 {sorted(fp)}")

    check("失败图数量=failures 长度",
          s["n_failure_images"] == len(r["failures"]))
    finish()


def finish():
    if failures:
        print(f"{len(failures)} FAILED")
        sys.exit(1)
    print("ALL PASS")


if __name__ == "__main__":
    main()
