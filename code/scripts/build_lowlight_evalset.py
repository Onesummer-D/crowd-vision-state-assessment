# -*- coding: utf-8 -*-
"""低照度评价集（来源 A）挑选脚本（docs/低照度评价集设计.md）。

从 CrowdHuman val（4,370 张）中剔除 dev 200 与独立测试 200 后，
按图像亮度（灰度均值）取最低分位且含遮挡 GT 的图像 ~150 张，seed 固定。

输出 outputs/exp_rq1_lowlight/：
- lowlight_ids_a.csv（image_id, brightness_mean, n_gt, n_occluded）
- selection_stats.json（挑选口径、分位数、与 dev/test 交集核查）
- vis/ 亮度分布直方图与抽样可视化（本地，不入库）

用法（code/ 目录下，CV 任务用 .venv python）：
    .venv/Scripts/python.exe scripts/build_lowlight_evalset.py [--n 150] [--seed 42]
"""
import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

REPO = Path(__file__).resolve().parent.parent
DATA = REPO.parent / "data"
OUT = REPO / "outputs" / "exp_rq1_lowlight"
DEV_CH = REPO / "outputs" / "exp_20260918_crowdhuman_baseline" / "baseline_ids.csv"
TEST_CH = REPO / "outputs" / "exp_rq1_data_prep" / "test_ids_crowdhuman200.csv"


def load_ids(path):
    import csv
    with open(path, newline="", encoding="utf-8") as f:
        return set(r["image_id"] for r in csv.DictReader(f))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=150)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    dev_ids = load_ids(DEV_CH)
    test_ids = load_ids(TEST_CH)
    excluded = dev_ids | test_ids

    # 标注索引
    ann = {}
    ann_path = DATA / "crowdhuman" / "annotation_val.odgt"
    with open(ann_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                r = json.loads(line)
                ann[r["ID"]] = r["gtboxes"]

    img_dir = DATA / "crowdhuman" / "Images"
    cands = []
    for iid in sorted(ann):
        if iid in excluded:
            continue
        p = img_dir / f"{iid}.jpg"
        if not p.exists():
            continue
        gt = [g for g in ann[iid]
              if g.get("tag") == "person" and not g.get("extra", {}).get("ignore", 0)]
        if not gt:
            continue
        img = cv2.imread(str(p), cv2.IMREAD_GRAYSCALE)
        if img is None:
            continue
        bright = float(img.mean())
        n_occ = sum(1 for g in gt
                    if g.get("extra", {}).get("occ") in (1, "1", True))
        cands.append({"image_id": iid, "brightness_mean": round(bright, 2),
                      "n_gt": len(gt), "n_occluded": n_occ})

    arr = np.array([c["brightness_mean"] for c in cands])
    # 口径：亮度最低分位（取 n/len 分位内的全部候选）且含遮挡 GT
    thr = np.quantile(arr, args.n / len(cands))
    dark = [c for c in cands if c["brightness_mean"] <= thr and c["n_occluded"] > 0]
    rng = np.random.default_rng(args.seed)
    rng.shuffle(dark)
    picked = sorted(dark, key=lambda c: c["brightness_mean"])[:args.n]

    picked_ids = {c["image_id"] for c in picked}
    assert not (picked_ids & dev_ids), "与 dev 200 重叠！"
    assert not (picked_ids & test_ids), "与独立测试 200 重叠！"

    OUT.mkdir(parents=True, exist_ok=True)
    import csv as _csv
    with open(OUT / "lowlight_ids_a.csv", "w", newline="", encoding="utf-8") as f:
        w = _csv.DictWriter(f, fieldnames=["image_id", "brightness_mean",
                                           "n_gt", "n_occluded"])
        w.writeheader()
        w.writerows(picked)
    stats = {
        "source": "CrowdHuman val 暗光子集（来源 A）",
        "n_val_total": len(ann), "n_excluded_dev_test": len(excluded),
        "n_candidates_scored": len(cands),
        "n_picked": len(picked),
        "brightness": {"min": float(arr.min()), "max": float(arr.max()),
                       "median": float(np.median(arr)),
                       "picked_mean": float(np.mean([c["brightness_mean"] for c in picked])),
                       "picked_max": float(max(c["brightness_mean"] for c in picked))},
        "overlap_with_dev": len(picked_ids & dev_ids),
        "overlap_with_test": len(picked_ids & test_ids),
        "seed": args.seed,
        "verdict": "PASS: 与 dev/test 零重叠" if not (picked_ids & excluded) else "FAIL",
    }
    (OUT / "selection_stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    return 0 if stats["verdict"].startswith("PASS") else 1


if __name__ == "__main__":
    raise SystemExit(main())
