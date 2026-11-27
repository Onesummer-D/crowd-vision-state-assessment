# -*- coding: utf-8 -*-
"""RQ3 真实图像三端对照：PyTorch / ONNXRuntime / RKNN 模拟器（2026-11-26 复审 二）。

在 Windows 训练 venv 运行（torch + ultralytics 8.4.150 + onnxruntime）。
RKNN 原始输出由 WSL 侧 `rq3_rknn_convert.py --dump` 预先导出（npz）。

后处理一致性（复审 P0-4/5）：三端统一使用 ultralytics 官方入口——
- PyTorch 端：`YOLO.predict(imgsz=1280, conf=0.25, iou=0.7, max_det=300)`
- ONNX/RKNN 端：原始输出 → `ultralytics.utils.ops.non_max_suppression`
  （与 predictor 内部同一函数、同参数）→ `ops.scale_boxes` 坐标还原
  （输入图像为 RGB，letterbox 元数据来自 rq3_preprocess，与 predict 内部
  letterbox 数值一致，parity 测试把关）

报告：检出数量、配对率、配对 IoU、坐标误差、置信度差异、典型失败案例。
"""
import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np
import torch

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
from rq3_preprocess import (  # noqa: E402
    CONF_MAIN, MAX_DET_MAIN, NMS_IOU_MAIN,
    guard_manifest, guard_output, onnx_input, preprocess,
)

OUT = REPO / "outputs" / "exp_rq3_real32"


def nms_and_scale(raw, prep, nc):
    """原始输出 (1,4+C,A) → 原图坐标检出 (N,5) x1y1x2y2,conf。
    使用 ultralytics 官方 ops（与 predict 内部一致）。"""
    from ultralytics.utils import ops
    from ultralytics.utils.nms import non_max_suppression  # 8.4.150 已迁出 ops
    pred = non_max_suppression(
        torch.from_numpy(np.ascontiguousarray(raw)),
        CONF_MAIN, NMS_IOU_MAIN, None, False,
        max_det=MAX_DET_MAIN, nc=nc)[0]
    if pred is None or len(pred) == 0:
        return np.zeros((0, 5))
    boxes = ops.scale_boxes((prep["rgb_u8"].shape[0], prep["rgb_u8"].shape[1]),
                            pred[:, :4], (prep["orig_h"], prep["orig_w"]))
    return torch.cat([boxes, pred[:, 4:5]], dim=1).numpy()


def greedy_match(dr, do, iou_thr=0.5):
    """贪心 IoU 配对（reference=PT 端）。返回 (pairs, unmatched_r, unmatched_o)。"""
    pairs, used_o = [], set()
    for i in range(len(dr)):
        best_j, best_iou = -1, iou_thr
        for j in range(len(do)):
            if j in used_o:
                continue
            xx1, yy1 = max(dr[i, 0], do[j, 0]), max(dr[i, 1], do[j, 1])
            xx2, yy2 = min(dr[i, 2], do[j, 2]), min(dr[i, 3], do[j, 3])
            inter = max(0, xx2 - xx1) * max(0, yy2 - yy1)
            a1 = (dr[i, 2] - dr[i, 0]) * (dr[i, 3] - dr[i, 1])
            a2 = (do[j, 2] - do[j, 0]) * (do[j, 3] - do[j, 1])
            iou = inter / max(a1 + a2 - inter, 1e-9)
            if iou >= best_iou:
                best_iou, best_j = iou, j
        if best_j >= 0:
            used_o.add(best_j)
            pairs.append((i, best_j, best_iou))
    return (pairs, [i for i in range(len(dr)) if i not in {p[0] for p in pairs}],
            [j for j in range(len(do)) if j not in used_o])


def compare_leg(d_leg, d_pt):
    """以 PT 为参照配对。返回指标 dict。"""
    pairs, unr, uno = greedy_match(d_leg, d_pt)
    ious = [p[2] for p in pairs]
    coord_err = [float(np.abs(d_leg[i, :4] - d_pt[j, :4]).mean())
                 for i, j, _ in pairs]
    conf_diff = [abs(float(d_leg[i, 4]) - float(d_pt[j, 4]))
                 for i, j, _ in pairs]
    return {
        "n_leg": int(len(d_leg)), "n_pt": int(len(d_pt)),
        "pairs": len(pairs), "unmatched_leg": len(unr),
        "unmatched_pt": len(uno),
        "pair_rate": len(pairs) / max(len(d_pt), 1),
        "pair_iou_min": min(ious) if ious else None,
        "pair_iou_mean": float(np.mean(ious)) if ious else None,
        "coord_err_mean_px": float(np.mean(coord_err)) if coord_err else None,
        "coord_err_max_px": float(np.max(coord_err)) if coord_err else None,
        "conf_diff_max": max(conf_diff) if conf_diff else None,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", required=True, help="PyTorch 权重 best.pt")
    ap.add_argument("--onnx", required=True)
    ap.add_argument("--rknn-npz", required=True, help="WSL 导出的原始输出 npz")
    ap.add_argument("--manifest", default=str(OUT / "manifest_32.csv"))
    ap.add_argument("--imgsz", type=int, default=1280)
    ap.add_argument("--nc", type=int, default=1, help="类别数（E4-a=1）")
    ap.add_argument("--tag", default="E4a_1280")
    args = ap.parse_args()

    rows = list(csv.DictReader(open(args.manifest, encoding="utf-8")))
    guard_manifest(rows, 32, REPO.parent)
    print(f"清单硬校验通过：{len(rows)} 张")

    rknn_raw = np.load(args.rknn_npz)

    import onnxruntime as ort
    from ultralytics import YOLO
    sess = ort.InferenceSession(args.onnx, providers=["CPUExecutionProvider"])
    in_name = sess.get_inputs()[0].name
    model = YOLO(args.weights)

    per_image, failures = [], []
    sum_onnx = sum_rknn = 0
    pair_rates = {"onnx": [], "rknn": []}
    conf_max = {"onnx": 0.0, "rknn": 0.0}
    coord_max = {"onnx": 0.0, "rknn": 0.0}
    iou_min = {"onnx": 1.0, "rknn": 1.0}

    for idx, r in enumerate(rows):
        p = REPO.parent / r["img_path"]
        prep = preprocess(p, args.imgsz)
        key = r["image_id"]

        # PT 端（ultralytics 全入口：内部 BGR→RGB、letterbox、NMS 0.7）
        res = model.predict(str(p), imgsz=args.imgsz, conf=CONF_MAIN,
                            iou=NMS_IOU_MAIN, max_det=MAX_DET_MAIN,
                            verbose=False)[0]
        d_pt = res.boxes.xyxy.cpu().numpy()
        c_pt = res.boxes.conf.cpu().numpy()
        d_pt = np.concatenate([d_pt, c_pt[:, None]], axis=1) \
            if len(d_pt) else np.zeros((0, 5))

        # ONNX 端（同一 preprocess → onnxruntime → 官方 NMS）
        raw_o = sess.run(None, {in_name: onnx_input(prep["rgb_u8"])})[0]
        guard_output(raw_o, name=f"onnx[{key}]")
        d_onnx = nms_and_scale(raw_o, prep, args.nc)

        # RKNN 端（WSL 导出原始输出 → 同一官方 NMS）
        raw_r = rknn_raw[f"raw_{key}"]
        meta = rknn_raw[f"meta_{key}"]
        guard_output(raw_r, name=f"rknn[{key}]")
        prep_r = {"rgb_u8": np.zeros((args.imgsz, args.imgsz, 3), np.uint8),
                  "orig_h": int(meta[3]), "orig_w": int(meta[4])}
        d_rknn = nms_and_scale(raw_r, prep_r, args.nc)

        m_onnx = compare_leg(d_onnx, d_pt)
        m_rknn = compare_leg(d_rknn, d_pt)
        per_image.append({"image_id": key, "source": r["source"],
                          "n_pt": int(len(d_pt)), "onnx": m_onnx,
                          "rknn": m_rknn})
        sum_onnx += m_onnx["pairs"]
        sum_rknn += m_rknn["pairs"]
        for leg, m in (("onnx", m_onnx), ("rknn", m_rknn)):
            pair_rates[leg].append(m["pair_rate"])
            if m["conf_diff_max"] is not None:
                conf_max[leg] = max(conf_max[leg], m["conf_diff_max"])
            if m["coord_err_max_px"] is not None:
                coord_max[leg] = max(coord_max[leg], m["coord_err_max_px"])
            if m["pair_iou_min"] is not None:
                iou_min[leg] = min(iou_min[leg], m["pair_iou_min"])
        if m_onnx["unmatched_leg"] or m_onnx["unmatched_pt"] or \
           m_rknn["unmatched_leg"] or m_rknn["unmatched_pt"]:
            failures.append({"image_id": key, "source": r["source"],
                             "onnx": {k: m_onnx[k] for k in
                                      ("n_leg", "n_pt", "pairs",
                                       "unmatched_leg", "unmatched_pt")},
                             "rknn": {k: m_rknn[k] for k in
                                      ("n_leg", "n_pt", "pairs",
                                       "unmatched_leg", "unmatched_pt")}})
        print(f"[{idx+1}/32] {key} pt={len(d_pt)} "
              f"onnx={m_onnx['pairs']}/{m_onnx['n_leg']} "
              f"rknn={m_rknn['pairs']}/{m_rknn['n_leg']}")

    report = {
        "tag": args.tag,
        "contract": {"imgsz": args.imgsz, "conf": CONF_MAIN,
                     "nms_iou": NMS_IOU_MAIN, "max_det": MAX_DET_MAIN,
                     "color": "RGB（唯一一次 BGR→RGB）",
                     "postprocess": "ultralytics ops.non_max_suppression "
                                    "+ ops.scale_boxes（三端统一）"},
        "weights": args.weights, "onnx": args.onnx,
        "rknn_npz": args.rknn_npz, "manifest": args.manifest,
        "n_images": len(rows),
        "summary": {
            "pt_total_dets": int(sum(x["n_pt"] for x in per_image)),
            "onnx_total_pairs": sum_onnx, "rknn_total_pairs": sum_rknn,
            "onnx_pair_rate_mean": float(np.mean(pair_rates["onnx"])),
            "rknn_pair_rate_mean": float(np.mean(pair_rates["rknn"])),
            "onnx_conf_diff_max": conf_max["onnx"],
            "rknn_conf_diff_max": conf_max["rknn"],
            "onnx_coord_err_max_px": coord_max["onnx"],
            "rknn_coord_err_max_px": coord_max["rknn"],
            "onnx_pair_iou_min": iou_min["onnx"],
            "rknn_pair_iou_min": iou_min["rknn"],
            "n_failure_images": len(failures),
        },
        "failures": failures,
        "per_image": per_image,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    rp = OUT / f"compare32_{args.tag}_report.json"
    rp.write_text(json.dumps(report, ensure_ascii=False, indent=1,
                             default=lambda o: float(o)),  # np.float32 兜底
                  encoding="utf-8")
    print(f"报告: {rp}")
    print(json.dumps(report["summary"], ensure_ascii=False, indent=1,
                     default=lambda o: float(o)))


if __name__ == "__main__":
    main()
