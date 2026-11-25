# -*- coding: utf-8 -*-
"""E4-a 五模型统一评价总表生成（本轮复审 二）。

汇总 B0/E0/E2/E1/E4-a × {CH dev200, COCO dev200, lowlight149}：
P/R/AP/MAE/occR/TP-FP-FN/推理耗时；E4-a 对 E0 目标域收益保留比例；
E4-a vs E0 遮挡召回差的 image-level Bootstrap CI；典型失败案例。

输出：
- outputs/exp_e4a_master/master_metrics.csv
- records/E4a结果报告.md

用法（code/ 目录下）：
    .venv/Scripts/python.exe scripts/e4a_master_report.py
"""
import csv
import json
import random
import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "outputs" / "exp_e4a_master"

CH = {"B0": "exp_20260918_crowdhuman_baseline", "E0": "exp_e0_eval_crowdhuman",
      "E2": "exp_e2_eval_crowdhuman", "E1": "exp_e1_eval_crowdhuman",
      "E4a": "exp_e4a_eval_crowdhuman"}
COCO = {"B0": "exp_20260918_coco_baseline", "E0": "exp_e0_eval_coco",
        "E2": "exp_e2_eval_coco", "E1": "exp_e1_eval_coco",
        "E4a": "exp_e4a_eval_coco"}
LL = {"B0": "exp_b0_eval_lowlight149", "E0": "exp_e0_eval_lowlight149",
      "E2": "exp_e2_eval_lowlight149", "E1": "exp_e1_eval_lowlight149",
      "E4a": "exp_e4a_eval_lowlight149"}
AP = {"B0": "exp_20261125_b0_official_ap", "E0": "exp_e0_formal_official_ap",
      "E2": "exp_e2_formal_official_ap", "E1": "exp_e1_official_ap",
      "E4a": "exp_e4a_official_ap"}
ORDER = ["B0", "E0", "E2", "E1", "E4a"]


def read_metrics(d):
    return {r["指标"]: r["数值"] for r in
            csv.DictReader(open(REPO / "outputs" / d / "metrics.csv", encoding="utf-8"))}


def occ_detail(d):
    p = REPO / "outputs" / d / "occlusion_recall_detail.csv"
    if not p.exists():
        return []
    return [(r["image_id"], int(r["occluded_gt_count"]), int(r["occluded_matched"]))
            for r in csv.DictReader(open(p, encoding="utf-8"))]


def lowlight_ap(d):
    log = (REPO / "outputs" / d / "run_log.txt").read_text(encoding="utf-8")
    m = re.findall(r"AP=([0-9.]+) AP50=([0-9.]+)", log)
    return (float(m[-1][0]), float(m[-1][1])) if m else (None, None)


def official_ap(d, ds):
    p = REPO / "outputs" / d / f"ap_metrics_{ds}.csv"
    rows = {r["指标"]: r["数值"] for r in csv.DictReader(open(p, encoding="utf-8"))}
    return float(rows["AP_mAP50_95"])


def bootstrap_diff(a, b, n=10000, seed=42):
    """a/b: [(id, gt, matched)]；差 = b 的召回率 - a 的召回率（image cluster 重采样）。"""
    rng = random.Random(seed)
    idx = list(range(len(a)))
    diffs = []
    for _ in range(n):
        sel = [idx[rng.randrange(len(idx))] for _ in idx]
        ga = sum(a[i][1] for i in sel)
        ma = sum(a[i][2] for i in sel)
        gb = sum(b[i][1] for i in sel)
        mb = sum(b[i][2] for i in sel)
        diffs.append(mb / gb - ma / ga)
    diffs.sort()
    return diffs[25], diffs[5000], diffs[9750]  # 2.5% / median / 97.5%


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    occ_ch = {}
    for tag in ORDER:
        ch, co, ll = read_metrics(CH[tag]), read_metrics(COCO[tag]), read_metrics(LL[tag])
        ap_ch = official_ap(AP[tag], "crowdhuman200")
        ap_co = official_ap(AP[tag], "coco200")
        ap_ll, ap50_ll = lowlight_ap(LL[tag])
        det = occ_detail(CH[tag])
        occ_ch[tag] = det
        occr_ch = (sum(m for _, _, m in det) / sum(g for _, g, _ in det)) if det else None
        rows.append([
            tag,
            ch.get("precision"), ch.get("recall"), ap_ch, ch.get("count_MAE"),
            round(occr_ch, 4) if occr_ch else None,
            f"{ch.get('TP')}/{ch.get('FP')}/{ch.get('FN')}", ch.get("time_mean"),
            co.get("precision"), co.get("recall"), ap_co, co.get("count_MAE"),
            ll.get("precision"), ll.get("recall"), ap_ll, ll.get("count_MAE"),
            ll.get("occluded_recall"),
        ])
    header = ["model",
              "CH_P", "CH_R", "CH_AP", "CH_MAE", "CH_occR", "CH_TP/FP/FN", "CH_ms/图",
              "COCO_P", "COCO_R", "COCO_AP", "COCO_MAE",
              "LL_P", "LL_R", "LL_AP", "LL_MAE", "LL_occR"]
    with open(OUT / "master_metrics.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    print("主表:", OUT / "master_metrics.csv")

    # Bootstrap：E4a vs E0 遮挡召回差（CH dev200 / lowlight 用聚合近似不可重采样，仅 CH）
    lo, med, hi = bootstrap_diff(occ_ch["E0"], occ_ch["E4a"])
    print(f"CH occR E4a-E0 bootstrap CI: [{lo*100:+.2f}, {hi*100:+.2f}] pp, median {med*100:+.2f}")

    # 失败案例：E4a CH dev200 遮挡漏检最多的图
    fails = sorted(occ_ch["E4a"], key=lambda x: x[1] - x[2], reverse=True)[:5]
    print("top failure cases:")
    for iid, g, m_ in fails:
        print(f"  {iid}: occluded {g}, missed {g - m_}")
    json.dump({"bootstrap_ch_occR_e4a_minus_e0_pp": [lo * 100, med * 100, hi * 100],
               "failure_cases": [{"image_id": i, "occluded_gt": g, "missed": g - m_}
                                 for i, g, m_ in fails]},
              open(OUT / "analysis.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
