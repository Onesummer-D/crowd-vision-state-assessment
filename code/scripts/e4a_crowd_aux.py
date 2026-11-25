# -*- coding: utf-8 -*-
"""包含群体框的 GT 口径敏感性分析（独立报告，不替换历史主表）。

背景：E4-a COCO 训练标签剔除了 iscrowd=1 标注（prepare_e4a_data.py 明示的
简化策略），主口径（coco_eval.py）GT 也剔除 iscrowd。本脚本做口径敏感性分析：
GT 含 iscrowd person，用与主口径相同的检出（conf=0.25）与匹配（IoU≥0.5
匈牙利一对一）重算 P/R/MAE，并单列 crowd 子集召回。
用于检验"主口径剔除群体框"这一选择对结论（E4-a 相对基线的差距排序）的影响。

注意：detections_coco.csv 的框坐标为 4 位小数（主口径同源文件），
IoU≥0.5 匹配下该舍入影响可忽略，口径差异已在报告注明。

输出：outputs/exp_e4a_eval_coco/crowd_aux_report.json

用法（code/ 目录下）：
    .venv/Scripts/python.exe scripts/e4a_crowd_aux.py
"""
import csv
import json
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
ROOT = REPO.parent
ANN = ROOT / "data" / "coco" / "annotations" / "instances_val2017.json"
IDS = REPO / "outputs" / "exp_rq1_data_prep" / "dev_ids_coco200.csv"
OUT = REPO / "outputs" / "exp_e4a_eval_coco" / "crowd_aux_report.json"
IOU_THR = 0.5

MODELS = {  # tag: (eval_dir, detections_csv)
    "B0": ("exp_20260918_coco_baseline", "detections_coco.csv"),
    "E0": ("exp_e0_eval_coco", "detections_coco.csv"),
    "E2": ("exp_e2_eval_coco", "detections_coco.csv"),
    "E1": ("exp_e1_eval_coco", "detections_coco.csv"),
    "E4a": ("exp_e4a_eval_coco", "detections_coco.csv"),
}


def main():
    sys.path.insert(0, str(REPO / "scripts"))
    from match_utils import hungarian_match

    ids = [int(r["image_id"]) for r in csv.DictReader(open(IDS, encoding="utf-8"))]
    idset = set(ids)
    coco = json.loads(ANN.read_text(encoding="utf-8"))
    fn = {im["id"]: im["file_name"] for im in coco["images"] if im["id"] in idset}

    gt_all, gt_crowd = {}, {}
    for a in coco["annotations"]:
        if a["image_id"] not in idset or a["category_id"] != 1:
            continue
        x, y, w, h = a["bbox"]
        gt_all.setdefault(a["image_id"], []).append([x, y, x + w, y + h])
        if a.get("iscrowd", 0) == 1:
            gt_crowd.setdefault(a["image_id"], []).append([x, y, x + w, y + h])

    report = {"分析名称": "包含群体框的 GT 口径敏感性分析",
              "口径": "GT 含 iscrowd person（主口径剔除）；"
                     "检出 conf=0.25 与主口径同源；IoU>=0.5 匈牙利一对一",
              "note": "detections 框为 4 位小数（主口径同源），影响可忽略",
              "models": {}}
    for tag, (d, csvname) in MODELS.items():
        path = REPO / "outputs" / d / csvname
        dets = {}
        with open(path, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                iid = int(r["image_id"])
                dets.setdefault(iid, []).append(
                    [float(r["x1"]), float(r["y1"]),
                     float(r["x2"]), float(r["y2"])])
        tp = fp = fn_n = 0
        crowd_gt = crowd_matched = 0
        mae_num, n_img = 0, 0
        for iid in ids:
            g = gt_all.get(iid, [])
            g_arr = np.array(g, dtype=float).reshape(-1, 4)
            d = dets.get(iid, [])
            matched_gt, pairs = hungarian_match(
                np.array(d, dtype=float), g_arr, IOU_THR)
            n_match = len(matched_gt)
            tp += n_match
            fp += len(d) - n_match
            fn_n += len(g) - n_match
            mae_num += abs(len(d) - len(g))
            n_img += 1
            cg = gt_crowd.get(iid, [])
            if cg:
                crowd_gt += len(cg)
                cs = {tuple(v) for v in cg}
                crowd_matched += sum(1 for j in matched_gt
                                     if tuple(g_arr[j]) in cs)
        p = tp / (tp + fp) if tp + fp else 0.0
        r = tp / (tp + fn_n) if tp + fn_n else 0.0
        report["models"][tag] = {
            "precision": round(p, 4), "recall": round(r, 4),
            "count_MAE": round(mae_num / n_img, 4),
            "TP": tp, "FP": fp, "FN": fn_n,
            "crowd_recall": round(crowd_matched / crowd_gt, 4) if crowd_gt else None,
            "crowd_matched/total": f"{crowd_matched}/{crowd_gt}",
        }
        print(tag, report["models"][tag])
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    print("报告:", OUT)


if __name__ == "__main__":
    sys.exit(main())
