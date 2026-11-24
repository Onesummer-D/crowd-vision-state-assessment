# -*- coding: utf-8 -*-
"""B0 官方 AP 评测链路（第二轮复审指令 一.3/一.4）。

对固定开发清单（各 200 张）运行预训练 YOLOv8n，按官方协议计算 AP：
- COCO 侧：GT 为 instances_val2017.json 子集（200 张图、person 类、剔除 crowd），
  pycocotools COCOeval 标准协议（IoU 0.50:0.05:0.95，maxDets=100）。
- CrowdHuman 侧：GT 由 odgt fbox 构造 COCO 格式（剔除 ignore/非 person），
  使用同一 COCOeval 协议（CrowdHuman 官方工具不可用时的等价实现，记录在案）。
- 检出框保存**完整精度**（不四舍五入），conf=0.001 收集全量候选，
  避免历史 0.1px 舍入造成的口径差异（复审 2.1 细节）。

范围声明：固定 200 张子集上的标准协议结果属于**子集实验**，
不与全量数据集排行榜混用（复审 2.3）。

用法（code/ 目录下）:
    .venv/Scripts/python scripts/official_ap_eval.py coco
    .venv/Scripts/python scripts/official_ap_eval.py crowdhuman
输出 outputs/exp_20261125_b0_official_ap/：
    dets_<dataset>.json   COCO 格式检出（完整精度）
    gt_<dataset>.json     COCO 格式 GT 子集
    ap_metrics_<dataset>.csv
"""
import csv
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np
from pycocotools.coco import COCO
from pycocotools.cocoeval import COCOeval
from ultralytics import YOLO

REPO = Path(__file__).resolve().parent.parent
DATA = REPO.parent / "data"
OUT = REPO / "outputs" / "exp_20261125_b0_official_ap"
DEV_COCO = REPO / "outputs" / "exp_20260918_coco_baseline" / "baseline_ids.csv"
DEV_CH = REPO / "outputs" / "exp_20260918_crowdhuman_baseline" / "baseline_ids.csv"
PERSON_CAT = 1
CONF_COLLECT = 0.001


def load_ids(path):
    with open(path, encoding="utf-8") as f:
        return [r["image_id"] for r in csv.DictReader(f)]


def run_inference(image_paths, model):
    """返回 COCO 格式检出列表（完整精度）。image_paths: {ext_id: (path, w, h)}"""
    dets = []
    t_all = []
    for k, (ext_id, (p, w, h)) in enumerate(image_paths.items()):
        img = cv2.imread(str(p))
        if img is None:
            print(f"警告: 读图失败 {p}")
            continue
        t0 = time.perf_counter()
        r = model.predict(img, imgsz=1280, conf=CONF_COLLECT, iou=0.7,
                          classes=[0], verbose=False, device=0)[0]
        t_all.append((time.perf_counter() - t0) * 1000)
        boxes = r.boxes.xyxy.cpu().numpy() if len(r.boxes) else np.zeros((0, 4))
        confs = r.boxes.conf.cpu().numpy() if len(r.boxes) else np.zeros(0)
        for box, c in zip(boxes, confs):
            x1, y1, x2, y2 = [float(v) for v in box]
            dets.append({
                "image_id": ext_id, "category_id": PERSON_CAT,
                "bbox": [x1, y1, x2 - x1, y2 - y1],   # xywh 完整精度
                "score": float(c),
            })
        if (k + 1) % 50 == 0:
            print(f"推理进度 {k + 1}/{len(image_paths)}")
    return dets, t_all


def coco_eval_and_save(gt_json, dets, tag, ms_all):
    gt_path = OUT / f"gt_{tag}.json"
    det_path = OUT / f"dets_{tag}.json"
    gt_json_path = gt_path
    with open(gt_json_path, "w", encoding="utf-8") as f:
        json.dump(gt_json, f)
    with open(det_path, "w", encoding="utf-8") as f:
        json.dump(dets, f)

    coco_gt = COCO(str(gt_json_path))
    coco_dt = coco_gt.loadRes(str(det_path))
    ev = COCOeval(coco_gt, coco_dt, "bbox")
    ev.evaluate()
    ev.accumulate()
    ev.summarize()
    stats = ev.stats  # [AP, AP50, AP75, APs, APm, APl, AR1, AR10, AR100, ...]
    rows = [
        ("AP_mAP50_95", round(float(stats[0]), 4), "COCO标准协议 IoU 0.50:0.05:0.95"),
        ("AP50", round(float(stats[1]), 4), ""),
        ("AP75", round(float(stats[2]), 4), ""),
        ("AP_small", round(float(stats[3]), 4), "area<32^2"),
        ("AP_medium", round(float(stats[4]), 4), "32^2<=area<96^2"),
        ("AP_large", round(float(stats[5]), 4), "area>=96^2"),
        ("AR100", round(float(stats[8]), 4), ""),
        ("time_mean_ms", round(float(np.mean(ms_all)), 1) if ms_all else "",
         "端到端单图, imgsz=1280, RTX 5060"),
        ("n_detections", len(dets), f"conf>={CONF_COLLECT} 全量候选"),
    ]
    with open(OUT / f"ap_metrics_{tag}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["指标", "数值", "说明"])
        w.writerows(rows)
    print(f"输出: {OUT}/ap_metrics_{tag}.csv (AP={stats[0]:.4f} AP50={stats[1]:.4f})")


def eval_coco():
    with open(DATA / "coco" / "annotations" / "instances_val2017.json", encoding="utf-8") as f:
        coco = json.load(f)
    ids200 = [int(x) for x in load_ids(DEV_COCO)]
    idset = set(ids200)
    images = [im for im in coco["images"] if im["id"] in idset]
    anns = [a for a in coco["annotations"]
            if a["image_id"] in idset and a["category_id"] == PERSON_CAT and a.get("iscrowd", 0) == 0]
    gt_json = {"images": images, "annotations": anns,
               "categories": [{"id": PERSON_CAT, "name": "person"}]}
    paths = {im["id"]: (DATA / "coco" / "val2017" / im["file_name"], im["width"], im["height"])
             for im in images}
    model = YOLO(str(REPO / "weights" / "yolov8n.pt"))
    dets, ms_all = run_inference(paths, model)
    coco_eval_and_save(gt_json, dets, "coco200", ms_all)


def eval_crowdhuman():
    ids200 = load_ids(DEV_CH)
    anns_odgt = {}
    with open(DATA / "crowdhuman" / "annotation_val.odgt", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                r = json.loads(line)
                anns_odgt[r["ID"]] = r["gtboxes"]
    # int id 映射（COCO 格式要求 int image_id）
    idmap = {iid: k + 1 for k, iid in enumerate(ids200)}
    images, annotations = [], []
    paths = {}
    for iid in ids200:
        img_path = DATA / "crowdhuman" / "Images" / (iid + ".jpg")
        img = cv2.imread(str(img_path))
        if img is None:
            print(f"警告: 读图失败 {img_path}")
            continue
        h, w = img.shape[:2]
        ext = idmap[iid]
        images.append({"id": ext, "width": w, "height": h, "file_name": iid + ".jpg"})
        paths[ext] = (img_path, w, h)
        for g in anns_odgt.get(iid, []):
            if g.get("tag") != "person" or g.get("extra", {}).get("ignore", 0) == 1:
                continue
            x, y, bw, bh = [float(v) for v in g["fbox"]]
            annotations.append({
                "id": len(annotations) + 1, "image_id": ext, "category_id": PERSON_CAT,
                "bbox": [x, y, bw, bh], "area": bw * bh, "iscrowd": 0,
            })
    gt_json = {"images": images, "annotations": annotations,
               "categories": [{"id": PERSON_CAT, "name": "person"}]}
    model = YOLO(str(REPO / "weights" / "yolov8n.pt"))
    dets, ms_all = run_inference(paths, model)
    coco_eval_and_save(gt_json, dets, "crowdhuman200", ms_all)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    which = sys.argv[1] if len(sys.argv) > 1 else "coco"
    if which == "coco":
        eval_coco()
    elif which == "crowdhuman":
        eval_crowdhuman()
    else:
        print("用法: official_ap_eval.py [coco|crowdhuman]")
        sys.exit(1)
