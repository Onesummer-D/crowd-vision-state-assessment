# -*- coding: utf-8 -*-
"""RKNN↔ONNX 直接配对核验（32 张，E4-a 1280 FP16，RGB+NMS0.7）。

不复用 PT 参照，直接对 ONNX 与 RKNN 模拟器两端的最终检出做贪心 IoU 配对，
回答"转换一致性"问题（RKNN 输出与 ONNX 参考的接近程度）。
本脚本不入库，仅生成中间核验指标供记录文档引用。
"""
import csv
import json
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
from rq3_preprocess import guard_manifest, guard_output, onnx_input, preprocess  # noqa: E402
from rq3_ref_compare32 import greedy_match, nms_and_scale  # noqa: E402

OUT = REPO / "outputs" / "exp_rq3_real32"


def main():
    manifest = OUT / "manifest_32.csv"
    rows = list(csv.DictReader(open(manifest, encoding="utf-8")))
    guard_manifest(rows, 32, REPO.parent)

    rknn_raw = np.load(OUT / "rknn_raw_32.npz")
    import onnxruntime as ort
    sess = ort.InferenceSession(
        str(REPO / "outputs" / "exp_rq3_rknn_pc" / "e4a_best_1280.onnx"),
        providers=["CPUExecutionProvider"])
    in_name = sess.get_inputs()[0].name

    imgsz = 1280
    same_count = 0
    tot_pairs = 0
    unmatched_conf = []
    ious, coord_errs, conf_diffs = [], [], []
    worst = []

    for r in rows:
        p = REPO.parent / r["img_path"]
        prep = preprocess(p, imgsz)
        key = r["image_id"]
        raw_o = sess.run(None, {in_name: onnx_input(prep["rgb_u8"])})[0]
        guard_output(raw_o, name=f"onnx[{key}]")
        d_o = nms_and_scale(raw_o, prep, 1)
        raw_r = rknn_raw[f"raw_{key}"]
        meta = rknn_raw[f"meta_{key}"]
        guard_output(raw_r, name=f"rknn[{key}]")
        prep_r = {"rgb_u8": np.zeros((imgsz, imgsz, 3), np.uint8),
                  "orig_h": int(meta[3]), "orig_w": int(meta[4])}
        d_r = nms_and_scale(raw_r, prep_r, 1)

        if len(d_o) == len(d_r):
            same_count += 1
        pairs, unr_o, unr_r = greedy_match(d_o, d_r)
        tot_pairs += len(pairs)
        for i in unr_o:
            unmatched_conf.append(float(d_o[i, 4]))
        for j in unr_r:
            unmatched_conf.append(float(d_r[j, 4]))
        ce = [float(np.abs(d_o[i, :4] - d_r[j, :4]).mean())
              for i, j, _ in pairs]
        cd = [abs(float(d_o[i, 4]) - float(d_r[j, 4]))
              for i, j, _ in pairs]
        ious += [p2 for _, _, p2 in pairs]
        coord_errs += ce
        conf_diffs += cd
        worst.append((max(ce) if ce else 0.0, key, len(d_o), len(d_r)))

    coord_errs = np.array(coord_errs)
    conf_diffs = np.array(conf_diffs)
    ious = np.array(ious)
    summary = {
        "n_images": len(rows),
        "same_det_count_images": same_count,
        "total_pairs": tot_pairs,
        "unpaired_dets": len(unmatched_conf),
        "unpaired_conf": sorted(unmatched_conf),
        "pair_iou_mean": float(ious.mean()),
        "pair_iou_min": float(ious.min()),
        "coord_err_mean_px": float(coord_errs.mean()),
        "coord_err_p99_px": float(np.percentile(coord_errs, 99)),
        "coord_err_max_px": float(coord_errs.max()),
        "conf_diff_mean": float(conf_diffs.mean()),
        "conf_diff_max": float(conf_diffs.max()),
        "worst_coord_images": sorted(worst, reverse=True)[:5],
    }
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    (OUT / "cross_onnx_rknn_32.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print("written:", OUT / "cross_onnx_rknn_32.json")


if __name__ == "__main__":
    main()
