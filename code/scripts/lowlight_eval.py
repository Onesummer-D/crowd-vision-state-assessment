# -*- coding: utf-8 -*-
"""低亮度子集评价：冻结清单驱动 + 硬校验（E2结果复审 二.5）。

与 crowdhuman_eval.py 的本质区别：
- **禁止随机抽样**：图像清单直接读冻结的 lowlight_ids_a.csv（E1 训练前基线评价
  的法定输入），行数与内容必须与生成时的统计一致；
- **硬校验，缺图/缺标注即报错退出**，不得静默跳过：
  ① 清单 image_id 必须存在于 annotation_val.odgt；
  ② 清单 n_gt 必须与 odgt 中"person 且非 ignore"的 fbox 数一致；
  ③ 清单 n_occluded 必须与其中 occ=1 的数量一致；
  ④ 图像文件必须存在于磁盘；
- 指标口径与 crowdhuman_eval.py / official_ap_eval.py 完全一致：
  P/R/MAE（conf=0.25，IoU≥0.5 匈牙利一对一匹配，GT=fbox 非 ignore person）
  + 遮挡分层召回（同一匹配结果提取，见 match_utils.py 头注）
  + COCOeval 协议 AP（GT 由 odgt fbox 构造，conf=0.001 全量候选，完整精度）。

用法（code/ 目录下）：
    .venv/Scripts/python.exe scripts/lowlight_eval.py configs/config_eval_lowlight_<exp>.yaml
"""
import csv
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import yaml
from pycocotools.coco import COCO
from pycocotools.cocoeval import COCOeval
from ultralytics import YOLO

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
from match_utils import hungarian_match, occluded_matched_count  # noqa: E402

PERSON_CAT = 1
CONF_COLLECT = 0.001


def fail(log, msg):
    log(f"ERROR: {msg}")
    raise SystemExit(1)


def load_manifest(path, log):
    """读冻结清单并做字段/结构校验。"""
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    if not rows:
        fail(log, f"清单为空: {path}")
    need = {"image_id", "brightness_mean", "n_gt", "n_occluded"}
    if set(rows[0].keys()) & need != need:
        fail(log, f"清单字段缺失，需要 {need}，实际 {set(rows[0].keys())}")
    return rows


def main():
    cfg_path = Path(sys.argv[1]) if len(sys.argv) > 1 else fail(
        lambda m: print(m), "必须指定配置文件")
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    exp_id = cfg["run"]["experiment_id"]
    out_dir = REPO / "outputs" / exp_id
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = out_dir / "run_log.txt"

    def log(msg):
        line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
        print(line)
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(line + "\n")

    images_dir = (REPO / cfg["data"]["images_dir"]).resolve()
    odgt_file = (REPO / cfg["data"]["annotation_file"]).resolve()
    manifest = (REPO / cfg["data"]["manifest"]).resolve()
    if not odgt_file.exists():
        fail(log, f"标注不存在 {odgt_file}")

    # ---- 1. 冻结清单 + 硬校验 ----
    rows = load_manifest(manifest, log)
    odgt = {}
    with open(odgt_file, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                r = json.loads(line)
                odgt[r["ID"]] = r["gtboxes"]
    for r in rows:
        iid = r["image_id"]
        if iid not in odgt:
            fail(log, f"清单 ID 不在 odgt 中: {iid}")
        valid = [g for g in odgt[iid]
                 if g.get("tag") == "person" and g.get("extra", {}).get("ignore", 0) == 0]
        n_occ = sum(1 for g in valid if g.get("extra", {}).get("occ", 0) == 1)
        if int(r["n_gt"]) != len(valid):
            fail(log, f"{iid}: 清单 n_gt={r['n_gt']} 与 odgt 实际 {len(valid)} 不一致")
        if int(r["n_occluded"]) != n_occ:
            fail(log, f"{iid}: 清单 n_occluded={r['n_occluded']} 与 odgt 实际 {n_occ} 不一致")
        if not (images_dir / (iid + ".jpg")).exists():
            fail(log, f"缺图: {images_dir / (iid + '.jpg')}")
    total_gt = sum(int(r["n_gt"]) for r in rows)
    total_occ = sum(int(r["n_occluded"]) for r in rows)
    log(f"清单校验 PASS: {len(rows)} 张, GT={total_gt}, 遮挡GT={total_occ} "
        f"(冻结于 {manifest})")

    # ---- 2. 推理（P/R 口径 conf + AP 口径全量候选，一次 predict 取两者）----
    model = YOLO(str(REPO / cfg["model"]["weights"]))
    conf_eval = float(cfg["model"]["conf"])
    det_csv = out_dir / "detections_lowlight149.csv"
    per_image = {}
    coco_dets = []
    ms_all = []
    idmap = {r["image_id"]: k + 1 for k, r in enumerate(rows)}  # COCO 格式 int id
    with open(det_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["image_id", "x1", "y1", "x2", "y2", "conf"])
        for k, r in enumerate(rows):
            iid = r["image_id"]
            img = cv2.imread(str(images_dir / (iid + ".jpg")))
            t0 = time.perf_counter()
            res = model.predict(img, imgsz=cfg["model"]["imgsz"], conf=CONF_COLLECT,
                                iou=cfg["model"]["iou"], classes=cfg["model"]["classes"],
                                verbose=False, device=0)[0]
            ms = (time.perf_counter() - t0) * 1000
            ms_all.append(ms)
            boxes = res.boxes.xyxy.cpu().numpy() if len(res.boxes) else np.zeros((0, 4))
            confs = res.boxes.conf.cpu().numpy() if len(res.boxes) else np.zeros(0)
            keep = confs >= conf_eval
            for box, c in zip(boxes, confs):
                x1, y1, x2, y2 = [float(v) for v in box]
                coco_dets.append({"image_id": idmap[iid], "category_id": PERSON_CAT,
                                  "bbox": [x1, y1, x2 - x1, y2 - y1], "score": float(c)})
                if c >= conf_eval:
                    w.writerow([iid, *[round(float(v), 1) for v in box], round(float(c), 4)])
            per_image[iid] = {"boxes": boxes[keep], "confs": confs[keep],
                            "n_raw": int(len(confs)), "ms": ms}
            if (k + 1) % 50 == 0:
                log(f"推理进度 {k + 1}/{len(rows)}")

    # ---- 3. P/R/MAE + 遮挡分层（与 crowdhuman_eval.py 同口径）----
    iou_thr = cfg["eval"]["iou_match"]
    tp = fp = fn = 0
    abs_errors, occ_rows = [], []
    for r in rows:
        iid = r["image_id"]
        gt, occluded = [], []
        for g in odgt[iid]:
            if g.get("tag") != "person" or g.get("extra", {}).get("ignore", 0) == 1:
                continue
            fb = g["fbox"]
            gt.append([fb[0], fb[1], fb[0] + fb[2], fb[1] + fb[3]])
            if g.get("extra", {}).get("occ", 0) == 1:
                occluded.append(len(gt) - 1)
        gt = np.array(gt).reshape(-1, 4)
        dets = per_image[iid]["boxes"]
        matched_gt, _ = hungarian_match(dets, gt, iou_thr)
        n_tp = len(matched_gt)
        tp, fp, fn = tp + n_tp, fp + len(dets) - n_tp, fn + len(gt) - n_tp
        abs_errors.append(abs(len(dets) - len(gt)))
        if occluded:
            occ_rows.append([iid, len(occluded),
                             occluded_matched_count(matched_gt, occluded), len(dets)])
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    mae = float(np.mean(abs_errors))
    occ_tp = sum(r[2] for r in occ_rows)
    occ_gt = sum(r[1] for r in occ_rows)

    # ---- 4. COCOeval AP（与 official_ap_eval.py crowdhuman 模式同协议）----
    images_meta, annotations = [], []
    for r in rows:
        iid = r["image_id"]
        img = cv2.imread(str(images_dir / (iid + ".jpg")))
        h, w = img.shape[:2]
        images_meta.append({"id": idmap[iid], "width": w, "height": h,
                            "file_name": iid + ".jpg"})
        for g in odgt[iid]:
            if g.get("tag") != "person" or g.get("extra", {}).get("ignore", 0) == 1:
                continue
            x, y, bw, bh = [float(v) for v in g["fbox"]]
            annotations.append({"id": len(annotations) + 1, "image_id": idmap[iid],
                                "category_id": PERSON_CAT, "bbox": [x, y, bw, bh],
                                "area": bw * bh, "iscrowd": 0})
    gt_json = {"images": images_meta, "annotations": annotations,
               "categories": [{"id": PERSON_CAT, "name": "person"}]}
    gt_path, det_path = out_dir / "gt_lowlight149.json", out_dir / "dets_lowlight149.json"
    with open(gt_path, "w", encoding="utf-8") as f:
        json.dump(gt_json, f)
    with open(det_path, "w", encoding="utf-8") as f:
        json.dump(coco_dets, f)
    coco_gt = COCO(str(gt_path))
    ev = COCOeval(coco_gt, coco_gt.loadRes(str(det_path)), "bbox")
    ev.evaluate(); ev.accumulate(); ev.summarize()
    ap, ap50, ap75 = (float(ev.stats[0]), float(ev.stats[1]), float(ev.stats[2]))

    # ---- 5. 落盘 ----
    with open(out_dir / "metrics.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["experiment_id", "指标", "数值", "单位", "样本数", "口径说明"])
        w.writerow([exp_id, "precision", round(precision, 4), "ratio", len(rows),
                    f"IoU>={iou_thr}匈牙利匹配, conf>={conf_eval}, GT=fbox非ignore person"])
        w.writerow([exp_id, "recall", round(recall, 4), "ratio", len(rows), "同上"])
        w.writerow([exp_id, "occluded_recall", round(occ_tp / occ_gt, 4) if occ_gt else "",
                    "ratio", len(rows), f"遮挡GT匹配数/遮挡GT总数={occ_tp}/{occ_gt}"])
        w.writerow([exp_id, "count_MAE", round(mae, 3), "人/图", len(rows), "|det-gt|均值"])
        w.writerow([exp_id, "AP_mAP50_95", round(ap, 4), "ratio", len(rows),
                    "COCOeval协议(固定149张子集, GT=odgt fbox)"])
        w.writerow([exp_id, "AP50", round(ap50, 4), "ratio", len(rows), ""])
        w.writerow([exp_id, "AP75", round(ap75, 4), "ratio", len(rows), ""])
        w.writerow([exp_id, "time_mean", round(float(np.mean(ms_all)), 1), "ms/图", len(rows),
                    f"imgsz={cfg['model']['imgsz']}, RTX 5060"])
        w.writerow([exp_id, "TP", tp, "个", len(rows), ""])
        w.writerow([exp_id, "FP", fp, "个", len(rows), ""])
        w.writerow([exp_id, "FN", fn, "个", len(rows), ""])
    with open(out_dir / "occlusion_recall_detail.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["image_id", "occluded_gt_count", "occluded_matched", "det_count_final"])
        w.writerows(occ_rows)
    log(f"结果: P={precision:.4f} R={recall:.4f} occR={occ_tp}/{occ_gt}="
        f"{occ_tp / occ_gt:.4f} MAE={mae:.3f} AP={ap:.4f} AP50={ap50:.4f}")
    log(f"输出: {out_dir}/metrics.csv, occlusion_recall_detail.csv, ap(gt/dets json)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
