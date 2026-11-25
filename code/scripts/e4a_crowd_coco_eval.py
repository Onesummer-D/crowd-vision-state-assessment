# -*- coding: utf-8 -*-
"""保留 iscrowd 属性的 COCOeval 辅助评价 + crowd 区域未匹配检测分析。

背景（审查 3.3）：`e4a_crowd_aux.py` 的"群体框一对一匹配"只是**改变 GT 定义后
的敏感性分析**——17 个 iscrowd 群体框全部匹配失败，不能证明群体中没有人员
被检出（检出单人框与整个看台群体框 IoU 自然很低）。本脚本补两类分析：

1. **COCOeval 原生 crowd 处理**：GT 保留 iscrowd=1（COCOeval 规则：与 crowd GT
   匹配的检出计忽略，不算 FP；crowd GT 自身不进 recall 分母），AP 据此计算；
2. **crowd 区域未匹配检测分析**：落在 crowd 群体框内、但未匹配任何非 crowd GT
   的检出数——这是"看台上其实检出了人"的正面证据通道。

dets 复用 official_ap_eval 的全精度候选（conf=0.001，各实验目录
dets_coco200.json）；GT 由 instances_val2017.json 按 dev_ids_coco200 重建
（保留 iscrowd）。主评价表不动。

输出：outputs/exp_e4a_eval_coco/crowd_coco_eval_report.json

用法（code/ 目录下）：
    .venv/Scripts/python.exe scripts/e4a_crowd_coco_eval.py
"""
import csv
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ROOT = REPO.parent
ANN = ROOT / "data" / "coco" / "annotations" / "instances_val2017.json"
IDS = REPO / "outputs" / "exp_rq1_data_prep" / "dev_ids_coco200.csv"
OUT = REPO / "outputs" / "exp_e4a_eval_coco" / "crowd_coco_eval_report.json"

AP_DIRS = {"B0": "exp_20261125_b0_official_ap", "E0": "exp_e0_formal_official_ap",
           "E2": "exp_e2_formal_official_ap", "E1": "exp_e1_official_ap",
           "E4a": "exp_e4a_official_ap"}


def build_gt(idset, fn):
    coco = json.loads(ANN.read_text(encoding="utf-8"))
    imgs = [im for im in coco["images"] if im["id"] in idset]
    gts, crowd_boxes = [], {}
    for a in coco["annotations"]:
        if a["image_id"] not in idset or a["category_id"] != 1:
            continue
        x, y, w, h = a["bbox"]
        gts.append({"id": a["id"], "image_id": a["image_id"],
                    "category_id": 1, "bbox": [x, y, w, h],
                    "area": a.get("area", w * h),
                    "iscrowd": a.get("iscrowd", 0)})
        if a.get("iscrowd", 0) == 1:
            crowd_boxes.setdefault(a["image_id"], []).append([x, y, x + w, y + h])
    gt_json = {"images": imgs, "annotations": gts,
               "categories": [{"id": 1, "name": "person"}]}
    return gt_json, crowd_boxes, {im["id"]: im["file_name"] for im in imgs}


def iou(a, b):
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    iw, ih = max(0.0, ix2 - ix1), max(0.0, iy2 - iy1)
    inter = iw * ih
    return inter / max(1e-9, (ax2 - ax1) * (ay2 - ay1)
                       + (bx2 - bx1) * (by2 - by1) - inter)


def main():
    from pycocotools.coco import COCO
    from pycocotools.cocoeval import COCOeval

    ids = [int(r["image_id"]) for r in csv.DictReader(open(IDS, encoding="utf-8"))]
    idset = set(ids)
    gt_json, crowd_boxes, fn = build_gt(idset, None)

    report = {"口径": "COCOeval 原生 crowd 处理（GT 保留 iscrowd；"
                     "与 crowd GT 匹配的检出计忽略不计 FP；crowd GT 不进 recall 分母）；"
                     "dets=official_ap_eval 全精度候选 conf=0.001",
              "n_crowd_gt": sum(len(v) for v in crowd_boxes.values()),
              "models": {}}
    tmp_gt = REPO / "outputs" / "exp_e4a_eval_coco" / "_tmp_gt_crowd.json"
    tmp_gt.write_text(json.dumps(gt_json), encoding="utf-8")

    for tag, d in AP_DIRS.items():
        dets_p = REPO / "outputs" / d / "dets_coco200.json"
        if not dets_p.exists():
            report["models"][tag] = {"error": f"缺 dets: {dets_p}"}
            continue
        dets = json.loads(dets_p.read_text(encoding="utf-8"))
        tmp_dt = REPO / "outputs" / "exp_e4a_eval_coco" / "_tmp_dt.json"
        tmp_dt.write_text(json.dumps(dets), encoding="utf-8")
        coco_gt = COCO(str(tmp_gt))
        coco_dt = coco_gt.loadRes(str(tmp_dt))
        ev = COCOeval(coco_gt, coco_dt, "bbox")
        ev.params.imgIds = sorted(idset)
        ev.evaluate()
        ev.accumulate()
        ev.summarize()
        ap = float(ev.stats[0])  # mAP50-95

        # crowd 区域未匹配检测：conf>=0.25 检出中，未匹配任何非 crowd GT
        # （IoU>=0.5 匈牙利一对一），但落在 crowd 群体框内（IoU>=0.3）的检出数——
        # "看台上其实检出了人"的正面证据通道（自实现匹配，不依赖 COCOeval 内部编号）
        sys.path.insert(0, str(REPO / "scripts"))
        from match_utils import hungarian_match
        import numpy as np
        gt_nc = {}
        for a in gt_json["annotations"]:
            if a["iscrowd"] == 0:
                x, y, w, h = a["bbox"]
                gt_nc.setdefault(a["image_id"], []).append([x, y, x + w, y + h])
        det_hi = {}
        for det in dets:
            if det.get("score", 1) < 0.25:
                continue
            x, y, w, h = det["bbox"]
            det_hi.setdefault(det["image_id"], []).append([x, y, x + w, y + h])
        crowd_zone_unmatched = 0
        for iid, dlist in det_hi.items():
            g = gt_nc.get(iid, [])
            g_arr = np.array(g, dtype=float).reshape(-1, 4)
            matched_gt, _ = hungarian_match(
                np.array(dlist, dtype=float), g_arr, 0.5)
            for di, box in enumerate(dlist):
                if di in matched_gt or not crowd_boxes.get(iid):
                    continue
                if any(iou(box, cb) >= 0.3 for cb in crowd_boxes[iid]):
                    crowd_zone_unmatched += 1
        report["models"][tag] = {
            "AP_mAP50_95_with_crowd_handling": round(ap, 4),
            "crowd_zone_unmatched_dets(conf>=0.25)": crowd_zone_unmatched,
        }
        print(tag, report["models"][tag])
    tmp_gt.unlink(missing_ok=True)
    (REPO / "outputs" / "exp_e4a_eval_coco" / "_tmp_dt.json").unlink(missing_ok=True)
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("报告:", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
