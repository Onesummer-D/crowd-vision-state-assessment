# -*- coding: utf-8 -*-
"""遮挡基线口径重测（2026-11-24 整改，审查意见 P0）。

不重跑推理、不改动历史目录 exp_20260918_crowdhuman_baseline/：
直接读取该实验存档的 detections_crowdhuman.csv，用整改后的一对一分层口径
重新计算遮挡召回，与历史 occlusion_recall_detail.csv 逐图对照。

用法（code/ 目录下）:
    .venv/Scripts/python scripts/crowdhuman_recheck.py
输出 outputs/exp_20261124_crowdhuman_recheck/:
    occlusion_recall_compare.csv   逐图 旧口径 vs 新口径
    metrics_compare.csv            聚合指标 旧 vs 新
    run_log.txt
"""
import csv
import json
import random
import sys
import time
from pathlib import Path

import numpy as np
import yaml

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
from match_utils import hungarian_match, occluded_matched_count, old_buggy_occluded_count  # noqa: E402

SRC = REPO / "outputs" / "exp_20260918_crowdhuman_baseline"   # 历史存档，只读
OUT = REPO / "outputs" / "exp_20261124_crowdhuman_recheck"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    log_path = OUT / "run_log.txt"

    def log(msg):
        line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
        print(line)
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(line + "\n")

    cfg = yaml.safe_load((REPO / "configs" / "config_eval_crowdhuman.yaml").read_text(encoding="utf-8"))
    iou_thr = cfg["eval"]["iou_match"]

    # 与 9/18 完全相同的固定清单
    records = []
    with open(REPO / cfg["data"]["annotation_file"], encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    records = [r for r in records if len(r.get("gtboxes", [])) >= cfg["data"]["min_person_count"]]
    records.sort(key=lambda r: r["ID"])
    rng = random.Random(cfg["run"]["seed"])
    sample = sorted(rng.sample(records, min(cfg["data"]["n_samples"], len(records))), key=lambda r: r["ID"])

    # 历史检出（只读）与历史遮挡明细（旧口径）
    det_map = {}
    with open(SRC / "detections_crowdhuman.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            det_map.setdefault(r["image_id"], []).append(
                [float(r["x1"]), float(r["y1"]), float(r["x2"]), float(r["y2"])])
    old_detail = {}
    with open(SRC / "occlusion_recall_detail.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            old_detail[r["image_id"]] = (int(r["occluded_gt_count"]), int(r["occluded_matched"]))

    compare_rows = []
    sum_gt = sum_old = sum_new = 0
    for r in sample:
        full, occluded = [], []
        for g in r["gtboxes"]:
            if g.get("tag") != "person" or g.get("extra", {}).get("ignore", 0) == 1:
                continue
            fb = g["fbox"]
            full.append([fb[0], fb[1], fb[0] + fb[2], fb[1] + fb[3]])
            if g.get("extra", {}).get("occ", 0) == 1:
                occluded.append(len(full) - 1)
        if not occluded:
            continue
        gt = np.array(full).reshape(-1, 4)
        dets = np.array(det_map.get(r["ID"], [])).reshape(-1, 4)
        matched, _ = hungarian_match(dets, gt, iou_thr)
        new_tp = occluded_matched_count(matched, occluded)
        old_tp = old_buggy_occluded_count(dets, gt[occluded], iou_thr)
        old_gt, old_stored = old_detail.get(r["ID"], (len(occluded), -1))
        if old_gt != len(occluded) or (old_stored >= 0 and old_stored != old_tp):
            log(f"警告: {r['ID']} 重算旧口径({old_tp})与存档({old_stored})不一致，以重算为准")
        sum_gt += len(occluded)
        sum_old += old_tp
        sum_new += new_tp
        compare_rows.append([r["ID"], len(occluded), old_tp, new_tp, len(dets)])

    with open(OUT / "occlusion_recall_compare.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["image_id", "occluded_gt_count", "occluded_matched_old_buggy",
                    "occluded_matched_new_one_to_one", "det_count_raw"])
        w.writerows(compare_rows)

    old_recall = sum_old / sum_gt if sum_gt else 0.0
    new_recall = sum_new / sum_gt if sum_gt else 0.0
    with open(OUT / "metrics_compare.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["口径", "occluded_matched", "occluded_gt_total", "occluded_recall", "说明"])
        w.writerow(["旧(逐列取最大,有缺陷)", sum_old, sum_gt, round(old_recall, 4),
                    "一个检测框可重复匹配多个遮挡GT, 9/18报告0.4094即此口径"])
        w.writerow(["新(全体一对一匹配分层)", sum_new, sum_gt, round(new_recall, 4),
                    "从全体匈牙利匹配结果提取, 与总体recall同一套匹配"])

    log(f"遮挡GT总数={sum_gt}  旧口径匹配={sum_old} (recall={old_recall:.4f})")
    log(f"                新口径匹配={sum_new} (recall={new_recall:.4f})  差={sum_old - sum_new}")
    log(f"输出: {OUT}/occlusion_recall_compare.csv, metrics_compare.csv")


if __name__ == "__main__":
    main()
