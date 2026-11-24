# -*- coding: utf-8 -*-
"""9月18日任务卡: COCO val2017 固定清单抽样 + person 基线评测。

用法(在 code/ 目录下):
    .venv/Scripts/python scripts/coco_eval.py configs/config_eval_coco.yaml

步骤:
1. 从含person的val2017图中按固定种子抽 n_samples 张 -> baseline_ids.csv
2. 逐图推理, 记录检测框与耗时 -> detections_coco.csv / run_log.txt
3. IoU>=0.5 匈牙利匹配算 precision / recall / 人数MAE -> metrics.csv

口径: 见 configs/config_eval_coco.yaml eval 节, 与推理口径分开。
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


def iou_matrix(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """a: [N,4] xyxy, b: [M,4] xyxy -> [N,M] IoU."""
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
    cfg_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("configs/config_eval_coco.yaml")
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
    ann_file = (REPO / cfg["data"]["annotation_file"]).resolve()
    if not ann_file.exists():
        log(f"错误: 标注不存在 {ann_file} (先解压 annotations_trainval2017.zip)")
        sys.exit(1)
    if not images_dir.exists():
        log(f"错误: 图像目录不存在 {images_dir} (先解压 val2017.zip)")
        sys.exit(1)

    # ---- 1. 固定抽样清单 ----
    log("读取COCO标注...")
    with open(ann_file, encoding="utf-8") as f:
        coco = json.load(f)
    cat_ids = {c["id"]: c["name"] for c in coco["categories"]}
    person_cat = next(cid for cid, name in cat_ids.items() if name == "person")
    log(f"person category_id = {person_cat}")

    persons_per_img = {}
    for ann in coco["annotations"]:
        if ann["category_id"] == person_cat and ann.get("iscrowd", 0) == 0:
            persons_per_img.setdefault(ann["image_id"], 0)
            persons_per_img[ann["image_id"]] += 1

    img_info = {im["id"]: im for im in coco["images"]}
    candidates = sorted(i for i, n in persons_per_img.items() if n >= cfg["data"]["min_person_count"])
    log(f"含person图像总数: {len(candidates)}")

    rng = random.Random(cfg["run"]["seed"])
    sample_ids = sorted(rng.sample(candidates, cfg["data"]["n_samples"]))

    ids_csv = out_dir / "baseline_ids.csv"
    with open(ids_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["image_id", "file_name", "gt_person_count"])
        for iid in sample_ids:
            w.writerow([iid, img_info[iid]["file_name"], persons_per_img[iid]])
    log(f"固定清单({cfg['run']['seed']}种子, {len(sample_ids)}张): {ids_csv}")

    # ---- 2. 推理 ----
    model = YOLO(str(REPO / cfg["model"]["weights"]))
    det_csv = out_dir / "detections_coco.csv"
    per_image = {}
    with open(det_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["image_id", "file_name", "x1", "y1", "x2", "y2", "conf"])
        for k, iid in enumerate(sample_ids):
            info = img_info[iid]
            img_path = images_dir / info["file_name"]
            img = cv2.imread(str(img_path))
            if img is None:
                log(f"警告: 读图失败 {img_path}, 跳过")
                per_image[iid] = {"boxes": np.zeros((0, 4)), "confs": np.zeros(0), "ms": float("nan")}
                continue
            t0 = time.perf_counter()
            results = model.predict(
                img, imgsz=cfg["model"]["imgsz"], conf=cfg["model"]["conf"],
                iou=cfg["model"]["iou"], classes=cfg["model"]["classes"],
                verbose=False, device=0,
            )
            ms = (time.perf_counter() - t0) * 1000
            r = results[0]
            boxes = r.boxes.xyxy.cpu().numpy() if len(r.boxes) else np.zeros((0, 4))
            confs = r.boxes.conf.cpu().numpy() if len(r.boxes) else np.zeros(0)
            for box, c in zip(boxes, confs):
                w.writerow([iid, info["file_name"], *[round(float(v), 1) for v in box], round(float(c), 4)])
            per_image[iid] = {"boxes": boxes, "confs": confs, "ms": ms}
            if (k + 1) % 50 == 0:
                log(f"推理进度 {k + 1}/{len(sample_ids)}")

    # ---- 3. 指标 ----
    iou_thr = cfg["eval"]["iou_match"]
    tp = fp = fn = 0
    abs_errors = []
    ms_all = []
    per_img_rows = []
    for iid in sample_ids:
        info = img_info[iid]
        gt = np.array([
            a["bbox"] and [a["bbox"][0], a["bbox"][1],
                           a["bbox"][0] + a["bbox"][2], a["bbox"][1] + a["bbox"][3]]
            for a in coco["annotations"]
            if a["image_id"] == iid and a["category_id"] == person_cat and a.get("iscrowd", 0) == 0
        ]).reshape(-1, 4) if any(
            a["image_id"] == iid and a["category_id"] == person_cat and a.get("iscrowd", 0) == 0
            for a in coco["annotations"]
        ) else np.zeros((0, 4))
        dets = per_image[iid]["boxes"]
        confs = per_image[iid]["confs"]
        det_count = int((confs >= cfg["model"]["conf"]).sum())

        n_tp = 0
        if len(gt) and len(dets):
            m = iou_matrix(dets, gt)
            rows, cols = linear_sum_assignment(-m)
            n_tp = int(sum(1 for r_, c_ in zip(rows, cols) if m[r_, c_] >= iou_thr))
        n_fp = len(dets) - n_tp
        n_fn = len(gt) - n_tp
        tp += n_tp
        fp += n_fp
        fn += n_fn
        abs_errors.append(abs(det_count - len(gt)))
        ms_all.append(per_image[iid]["ms"])
        per_img_rows.append([iid, info["file_name"], len(gt), det_count, n_tp, n_fp, n_fn,
                             round(per_image[iid]["ms"], 1)])

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    mae = float(np.mean(abs_errors))
    ms_mean = float(np.mean(ms_all))
    ms_p95 = float(np.percentile(ms_all, 95))

    metrics_csv = out_dir / "metrics.csv"
    with open(metrics_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["experiment_id", "指标", "数值", "单位", "样本数", "口径说明"])
        w.writerow([exp_id, "precision", round(precision, 4), "ratio", len(sample_ids),
                    f"IoU>={iou_thr}匈牙利匹配, conf>={cfg['model']['conf']}, 非crowd person GT"])
        w.writerow([exp_id, "recall", round(recall, 4), "ratio", len(sample_ids),
                    f"同上, FN=未匹配GT数"])
        w.writerow([exp_id, "count_MAE", round(mae, 3), "人/图", len(sample_ids),
                    f"|det_count - gt_count|均值, det_count=conf>={cfg['model']['conf']}框数"])
        w.writerow([exp_id, "time_mean", round(ms_mean, 1), "ms/图", len(sample_ids),
                    f"端到端(读图+推理+后处理), imgsz={cfg['model']['imgsz']}, RTX 5060"])
        w.writerow([exp_id, "time_p95", round(ms_p95, 1), "ms/图", len(sample_ids), "P95"])
        w.writerow([exp_id, "TP", tp, "个", len(sample_ids), ""])
        w.writerow([exp_id, "FP", fp, "个", len(sample_ids), ""])
        w.writerow([exp_id, "FN", fn, "个", len(sample_ids), ""])

    detail_csv = out_dir / "per_image_detail.csv"
    with open(detail_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["image_id", "file_name", "gt_count", "det_count", "tp", "fp", "fn", "ms"])
        w.writerows(per_img_rows)

    log(f"结果: precision={precision:.4f} recall={recall:.4f} count_MAE={mae:.3f} "
        f"time_mean={ms_mean:.1f}ms time_p95={ms_p95:.1f}ms")
    log(f"输出: {metrics_csv}")
    log(f"输出: {ids_csv}")
    log(f"输出: {det_csv}")
    log(f"输出: {detail_csv}")


if __name__ == "__main__":
    main()
