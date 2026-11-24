# -*- coding: utf-8 -*-
"""9月18日任务卡: CrowdHuman val 遮挡边界评测(与 coco_eval.py 同一套口径框架)。

前置: 人工用百度网盘下载 CrowdHuman_val.zip 与 annotation_val.odgt 放入 data/crowdhuman/
      并解压出 Images/ 目录(链接见 data/crowdhuman/download_attempt.log)。

用法(在 code/ 目录下):
    .venv/Scripts/python scripts/crowdhuman_eval.py configs/config_eval_crowdhuman.yaml

口径要点(与任务卡要求一致):
- GT用 full body 框(fbox), 同时记录 visible 框(vbox)用于遮挡分层分析
- extra.ignore=1 或 tag!=person 的 GT 不计入(对应任务卡的 ignore 标记)
- precision/recall/count_MAE/耗时 与 COCO 部分分开报告, 两套口径不混用
"""
import csv
import json
import random
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import yaml
from scipy.optimize import linear_sum_assignment
from ultralytics import YOLO

REPO = Path(__file__).resolve().parent.parent


def iou_matrix(a, b):
    if len(a) == 0 or len(b) == 0:
        return np.zeros((len(a), len(b)))
    x1 = np.maximum(a[:, None, 0], b[None, :, 0])
    y1 = np.maximum(a[:, None, 1], b[None, :, 1])
    x2 = np.minimum(a[:, None, 2], b[None, :, 2])
    y2 = np.minimum(a[:, None, 3], b[None, :, 3])
    inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    area_a = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1])
    area_b = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    union = area_a[:, None] + area_b[None, :] - inter
    return np.where(union > 0, inter / union, 0.0)


def main() -> None:
    cfg_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("configs/config_eval_crowdhuman.yaml")
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    exp_id = cfg["run"]["experiment_id"]
    out_dir = REPO / "outputs" / exp_id
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = out_dir / "run_log.txt"

    def log(msg: str) -> None:
        line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
        print(line)
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(line + "\n")

    images_dir = (REPO / cfg["data"]["images_dir"]).resolve()
    odgt_file = (REPO / cfg["data"]["annotation_file"]).resolve()
    if not odgt_file.exists():
        log(f"错误: 标注不存在 {odgt_file} —— 请先按 data/crowdhuman/download_attempt.log "
            f"用百度网盘人工下载 annotation_val.odgt 与 CrowdHuman_val.zip 并解压")
        sys.exit(1)

    # ---- 1. 固定抽样清单 ----
    records = []
    with open(odgt_file, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    records = [r for r in records if len(r.get("gtboxes", [])) >= cfg["data"]["min_person_count"]]
    records.sort(key=lambda r: r["ID"])
    rng = random.Random(cfg["run"]["seed"])
    sample = sorted(rng.sample(records, min(cfg["data"]["n_samples"], len(records))),
                    key=lambda r: r["ID"])
    ids_csv = out_dir / "baseline_ids.csv"
    with open(ids_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["image_id", "file_name", "gt_person_count_fullbox"])
        for r in sample:
            n = sum(1 for g in r["gtboxes"]
                    if g.get("tag") == "person" and g.get("extra", {}).get("ignore", 0) == 0)
            w.writerow([r["ID"], r["ID"] + ".jpg", n])
    log(f"固定清单(seed={cfg['run']['seed']}, {len(sample)}张): {ids_csv}")

    # ---- 2. 推理 ----
    model = YOLO(str(REPO / cfg["model"]["weights"]))
    det_csv = out_dir / "detections_crowdhuman.csv"
    per_image = {}
    with open(det_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["image_id", "x1", "y1", "x2", "y2", "conf"])
        for k, r in enumerate(sample):
            img = cv2.imread(str(images_dir / (r["ID"] + ".jpg")))
            if img is None:
                log(f"警告: 读图失败 {r['ID']}.jpg, 跳过")
                per_image[r["ID"]] = {"boxes": np.zeros((0, 4)), "confs": np.zeros(0), "ms": float("nan")}
                continue
            t0 = time.perf_counter()
            results = model.predict(
                img, imgsz=cfg["model"]["imgsz"], conf=cfg["model"]["conf"],
                iou=cfg["model"]["iou"], classes=cfg["model"]["classes"],
                verbose=False, device=0,
            )
            ms = (time.perf_counter() - t0) * 1000
            b = results[0].boxes
            boxes = b.xyxy.cpu().numpy() if len(b) else np.zeros((0, 4))
            confs = b.conf.cpu().numpy() if len(b) else np.zeros(0)
            for box, c in zip(boxes, confs):
                w.writerow([r["ID"], *[round(float(v), 1) for v in box], round(float(c), 4)])
            per_image[r["ID"]] = {"boxes": boxes, "confs": confs, "ms": ms}
            if (k + 1) % 50 == 0:
                log(f"推理进度 {k + 1}/{len(sample)}")

    # ---- 3. 指标 ----
    iou_thr = cfg["eval"]["iou_match"]
    tp = fp = fn = 0
    abs_errors, ms_all, occ_rows = [], [], []
    for r in sample:
        full, visible, occluded = [], [], []
        for g in r["gtboxes"]:
            if g.get("tag") != "person" or g.get("extra", {}).get("ignore", 0) == 1:
                continue
            fb = g["fbox"]
            full.append([fb[0], fb[1], fb[0] + fb[2], fb[1] + fb[3]])
            vb = g.get("vbox") or fb
            visible.append([vb[0], vb[1], vb[0] + vb[2], vb[1] + vb[3]])
            if g.get("extra", {}).get("occ", 0) == 1:
                occluded.append(len(full) - 1)
        gt = np.array(full).reshape(-1, 4)
        dets = per_image[r["ID"]]["boxes"]
        confs = per_image[r["ID"]]["confs"]
        det_count = int((confs >= cfg["model"]["conf"]).sum())
        n_tp = 0
        if len(gt) and len(dets):
            m = iou_matrix(dets, gt)
            rows, cols = linear_sum_assignment(-m)
            n_tp = int(sum(1 for i, j in zip(rows, cols) if m[i, j] >= iou_thr))
        tp += n_tp
        fp += len(dets) - n_tp
        fn += len(gt) - n_tp
        abs_errors.append(abs(det_count - len(gt)))
        ms_all.append(per_image[r["ID"]]["ms"])
        # 遮挡分层: 被遮挡GT的召回
        if occluded:
            occ_gt = gt[occluded]
            m2 = iou_matrix(dets, occ_gt)
            occ_tp = int(sum(1 for j in range(len(occ_gt)) if m2[:, j].max() >= iou_thr))
            occ_rows.append([r["ID"], len(occ_gt), occ_tp, len(dets), det_count])

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    mae = float(np.mean(abs_errors))
    metrics_csv = out_dir / "metrics.csv"
    with open(metrics_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["experiment_id", "指标", "数值", "单位", "样本数", "口径说明"])
        w.writerow([exp_id, "precision", round(precision, 4), "ratio", len(sample),
                    f"IoU>={iou_thr}匈牙利匹配, conf>={cfg['model']['conf']}, GT=fbox非ignore person"])
        w.writerow([exp_id, "recall", round(recall, 4), "ratio", len(sample), "同上"])
        w.writerow([exp_id, "count_MAE", round(mae, 3), "人/图", len(sample), "|det_count-gt_count|均值"])
        w.writerow([exp_id, "time_mean", round(float(np.nanmean(ms_all)), 1), "ms/图", len(sample),
                    f"端到端, imgsz={cfg['model']['imgsz']}, RTX 5060"])
        w.writerow([exp_id, "time_p95", round(float(np.nanpercentile(ms_all, 95)), 1), "ms/图",
                    len(sample), "P95"])
        w.writerow([exp_id, "TP", tp, "个", len(sample), ""])
        w.writerow([exp_id, "FP", fp, "个", len(sample), ""])
        w.writerow([exp_id, "FN", fn, "个", len(sample), ""])

    with open(out_dir / "occlusion_recall_detail.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["image_id", "occluded_gt_count", "occluded_matched", "det_count_raw", "det_count_final"])
        w.writerows(occ_rows)

    log(f"结果: precision={precision:.4f} recall={recall:.4f} count_MAE={mae:.3f} "
        f"(遮挡分层见 occlusion_recall_detail.csv)")
    log(f"输出: {metrics_csv}")


if __name__ == "__main__":
    main()
