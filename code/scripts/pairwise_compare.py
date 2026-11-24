# -*- coding: utf-8 -*-
"""9月28日任务卡: 同源对照(原图/Gamma/CLAHE, 只改一个因素) + ONNX导出验证。

用法(在 code/ 目录下):
    .venv/Scripts/python scripts/pairwise_compare.py configs/config_pairwise.yaml

输出(outputs/exp_20260928_pairwise/):
    paired_results_crowdhuman.csv   三组变体 x 200张 的定量结果表(P/R/人数MAE/耗时)
    paired_results_video.csv        三组变体 x 30个夜间帧 的检出数对照
    export_log.txt                  ONNX导出日志
    onnx_diff.csv                   PC(PyTorch)与ONNX导出模型逐图输出差异
    per_image_pairs.csv             定量集逐图三组检出数(供翻查失败案例)
    run_log.txt
"""
import csv
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import yaml
from ultralytics import YOLO

REPO = Path(__file__).resolve().parent.parent


def log_fn(log_path):
    def log(msg):
        line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
        print(line)
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    return log


def apply_gamma(img, gamma):
    lut = np.array([((i / 255.0) ** gamma) * 255 for i in range(256)],
                   dtype=np.uint8)
    return cv2.LUT(img, lut)


def clahe_l(img):
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    l2 = clahe.apply(l)
    return cv2.cvtColor(cv2.merge([l2, a, b]), cv2.COLOR_LAB2BGR)


def preprocess(img, variant):
    if variant.get("gamma"):
        img = apply_gamma(img, variant["gamma"])
    if variant.get("clahe"):
        img = clahe_l(img)
    return img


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


def match_tp(dets, gt, thr=0.5):
    if len(gt) and len(dets):
        m = iou_matrix(dets, gt)
        from scipy.optimize import linear_sum_assignment
        rows, cols = linear_sum_assignment(-m)
        return int(sum(1 for i, j in zip(rows, cols) if m[i, j] >= thr))
    return 0


def main() -> None:
    cfg_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("configs/config_pairwise.yaml")
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    out_dir = (REPO / cfg["outputs"]["root"]).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    log = log_fn(out_dir / "run_log.txt")

    model = YOLO(str(REPO / cfg["model"]["weights"]))
    infer_kw = dict(imgsz=cfg["model"]["imgsz"], conf=cfg["model"]["conf"],
                    iou=cfg["model"]["iou"], classes=cfg["model"]["classes"],
                    verbose=False, device=0)

    # ---------- 数据集A: CrowdHuman 固定200张(同源, 有GT) ----------
    ids_csv = (REPO / cfg["data"]["crowdhuman"]["baseline_ids"]).resolve()
    sample = list(csv.DictReader(open(ids_csv, encoding="utf-8")))[: cfg["data"]["crowdhuman"]["n_images"]]
    gt_all = {}
    with open((REPO / cfg["data"]["crowdhuman"]["annotation_file"]).resolve(), encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            if r["ID"] in {s["image_id"] for s in sample}:
                boxes = []
                for g in r["gtboxes"]:
                    if g.get("tag") != "person" or g.get("extra", {}).get("ignore", 0) == 1:
                        continue
                    fb = g["fbox"]
                    boxes.append([fb[0], fb[1], fb[0] + fb[2], fb[1] + fb[3]])
                gt_all[r["ID"]] = np.array(boxes).reshape(-1, 4)
    log(f"定量对照: {len(sample)}张(CrowdHuman固定清单), 变体{list(cfg['variants'])}")

    # ---------- 数据集B: 夜间视频帧 ----------
    video_path = (REPO / cfg["data"]["video_frames"]["video"]).resolve()
    cap = cv2.VideoCapture(str(video_path))
    video_frames = []
    i = 0
    while len(video_frames) < cfg["data"]["video_frames"]["max_frames"]:
        ok, frame = cap.read()
        if not ok:
            break
        if i % cfg["data"]["video_frames"]["stride"] == 0:
            video_frames.append((i, frame))
        i += 1
    cap.release()
    log(f"夜间对照: {len(video_frames)}帧(视频每{cfg['data']['video_frames']['stride']}帧抽1)")

    # ---------- 三组对照推理 ----------
    per_image_rows = []
    results = {}
    for vname, variant in cfg["variants"].items():
        tp = fp = fn = 0
        ms_all, abs_err = [], []
        for s in sample:
            img = cv2.imread(str((REPO / cfg["data"]["crowdhuman"]["images_dir"]).resolve() / (s["image_id"] + ".jpg")))
            if img is None:
                continue
            img_v = preprocess(img, variant)
            t0 = time.perf_counter()
            r = model.predict(img_v, **infer_kw)[0]
            ms = (time.perf_counter() - t0) * 1000
            boxes = r.boxes.xyxy.cpu().numpy() if len(r.boxes) else np.zeros((0, 4))
            gt = gt_all.get(s["image_id"], np.zeros((0, 4)))
            n_tp = match_tp(boxes, gt)
            n_det = len(boxes)
            tp += n_tp; fp += n_det - n_tp; fn += len(gt) - n_tp
            ms_all.append(ms); abs_err.append(abs(n_det - len(gt)))
            per_image_rows.append([vname, s["image_id"], len(gt), n_det, n_tp,
                                   round(ms, 1)])
        vid_rows = []
        for fi, frame in video_frames:
            img_v = preprocess(frame, variant)
            r = model.predict(img_v, **infer_kw)[0]
            n_det = len(r.boxes)
            vid_rows.append(n_det)
            if vname == "original":
                pass
        results[vname] = {
            "crowd": (tp, fp, fn, float(np.mean(abs_err)), float(np.mean(ms_all))),
            "video_counts": vid_rows,
        }
        p = tp / (tp + fp) if tp + fp else 0
        rc = tp / (tp + fn) if tp + fn else 0
        log(f"[{vname}] CrowdHuman: P={p:.4f} R={rc:.4f} MAE={np.mean(abs_err):.3f} "
            f"ms={np.mean(ms_all):.1f} | 夜间帧: 检出总数={sum(vid_rows)} 均值={np.mean(vid_rows):.2f}/帧")

    # 成对结果表
    with open(out_dir / "paired_results_crowdhuman.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["variant", "precision", "recall", "count_MAE", "time_ms", "TP", "FP", "FN", "n_images"])
        for vname, res in results.items():
            tp, fp, fn, mae, ms = res["crowd"]
            p = tp / (tp + fp) if tp + fp else 0
            rc = tp / (tp + fn) if tp + fn else 0
            w.writerow([vname, round(p, 4), round(rc, 4), round(mae, 3), round(ms, 1),
                        tp, fp, fn, len(sample)])
    with open(out_dir / "paired_results_video.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["frame_index"] + [f"det_count_{v}" for v in cfg["variants"]])
        for k in range(len(video_frames)):
            w.writerow([video_frames[k][0]] + [results[v]["video_counts"][k] for v in cfg["variants"]])
    with open(out_dir / "per_image_pairs.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["variant", "image_id", "gt_count", "det_count", "tp", "ms"])
        w.writerows(per_image_rows)

    # ---------- ONNX 导出与验证 ----------
    if cfg["onnx"]["export"]:
        log("开始导出 ONNX (opset=%s, imgsz=%s)..." % (cfg["onnx"]["opset"], cfg["model"]["imgsz"]))
        t0 = time.time()
        onnx_path = model.export(format="onnx", opset=cfg["onnx"]["opset"],
                                 imgsz=cfg["model"]["imgsz"], simplify=True)
        export_s = time.time() - t0
        model_onnx = YOLO(str(onnx_path))
        log(f"导出完成({export_s:.1f}s): {onnx_path}")

        diff_rows = []
        n_c = cfg["onnx"]["verify_n_crowdhuman"]
        n_v = cfg["onnx"]["verify_n_video"]
        for s in sample[:n_c]:
            img = cv2.imread(str((REPO / cfg["data"]["crowdhuman"]["images_dir"]).resolve() / (s["image_id"] + ".jpg")))
            r_pt = model.predict(img, **infer_kw)[0]
            r_on = model_onnx.predict(img, imgsz=cfg["model"]["imgsz"], conf=cfg["model"]["conf"],
                                      iou=cfg["model"]["iou"], classes=cfg["model"]["classes"],
                                      verbose=False)[0]
            b1 = r_pt.boxes.xyxy.cpu().numpy(); b2 = r_on.boxes.xyxy.cpu().numpy()
            ious = iou_matrix(b1, b2)
            matched = float(ious.max(axis=1).mean()) if len(b1) and len(b2) else 0.0
            diff_rows.append([s["image_id"], len(b1), len(b2), round(matched, 4)])
        for fi, frame in video_frames[:n_v]:
            r_pt = model.predict(frame, **infer_kw)[0]
            r_on = model_onnx.predict(frame, imgsz=cfg["model"]["imgsz"], conf=cfg["model"]["conf"],
                                      iou=cfg["model"]["iou"], classes=cfg["model"]["classes"],
                                      verbose=False)[0]
            b1 = r_pt.boxes.xyxy.cpu().numpy(); b2 = r_on.boxes.xyxy.cpu().numpy()
            ious = iou_matrix(b1, b2)
            matched = float(ious.max(axis=1).mean()) if len(b1) and len(b2) else 0.0
            diff_rows.append([f"video_f{fi}", len(b1), len(b2), round(matched, 4)])
        with open(out_dir / "onnx_diff.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["image", "pytorch_det_count", "onnx_det_count", "mean_bestIoU_pt_vs_onnx"])
            w.writerows(diff_rows)
        n_diff = sum(1 for r in diff_rows if r[1] != r[2])
        mean_iou = float(np.mean([r[3] for r in diff_rows]))
        with open(out_dir / "export_log.txt", "w", encoding="utf-8") as f:
            f.write(f"export_time_s: {export_s:.1f}\n")
            f.write(f"opset: {cfg['onnx']['opset']}\nimgsz: {cfg['model']['imgsz']}\n")
            f.write(f"onnx_path: {onnx_path}\n")
            f.write(f"verify_images: {len(diff_rows)} (CrowdHuman {n_c} + video {n_v})\n")
            f.write(f"count_mismatch_images: {n_diff}\n")
            f.write(f"mean_bestIoU_pt_vs_onnx: {mean_iou:.4f}\n")
        log(f"ONNX验证: {len(diff_rows)}张中检出数不一致{n_diff}张, 平均最优IoU={mean_iou:.4f}")

    log("全部完成")


if __name__ == "__main__":
    main()
