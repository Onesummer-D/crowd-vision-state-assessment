# -*- coding: utf-8 -*-
"""E2 遮挡召回差异的 Bootstrap 显著性分析（E2结果复审 任务②）。

方法：图像级配对重采样（paired bootstrap）。对 dev 集逐图统计 E0/E2 的遮挡匹配数
差异 delta_i = matched_e2_i - matched_e0_i，有放回重采样 10000 次，每次计算
均值差 delta*，得到 delta 的 95% 百分位置信区间。若 CI 不含 0 且方向一致，
可判定差异显著；含 0 则不能拒绝"无差异"。

另统计逐图差异方向分布：增 / 不变 / 减 的张数。

输入（两个实验的遮挡分层明细，行数与 image_id 必须一致）：
    outputs/exp_e0_eval_crowdhuman/occlusion_recall_detail.csv
    outputs/exp_e2_eval_crowdhuman/occlusion_recall_detail.csv
输出：
    outputs/exp_e2_bootstrap/bootstrap_result.json（精确数值+参数）
    outputs/exp_e2_bootstrap/per_image_delta.csv（逐图差异，供复核）
    code/records/rq1_evidence/e2_bootstrap_result.json（证据副本）

复现：.venv/Scripts/python.exe scripts/e2_bootstrap.py（种子固定，结果确定）
"""
import csv
import json
import random
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
E0_CSV = REPO / "outputs" / "exp_e0_eval_crowdhuman" / "occlusion_recall_detail.csv"
E2_CSV = REPO / "outputs" / "exp_e2_eval_crowdhuman" / "occlusion_recall_detail.csv"
OUT_DIR = REPO / "outputs" / "exp_e2_bootstrap"
EVIDENCE = REPO / "records" / "rq1_evidence"

SEED = 20261125
N_BOOT = 10000
CI = 0.95


def load(path):
    rows = {}
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            rows[r["image_id"]] = int(r["occluded_matched"])
    return rows


def main():
    e0 = load(E0_CSV)
    e2 = load(E2_CSV)
    ids = sorted(set(e0) & set(e2))
    only0, only2 = set(e0) - set(e2), set(e2) - set(e0)
    if only0 or only2:
        raise SystemExit(f"image_id 不对齐: only_e0={len(only0)} only_e2={len(only2)}")
    deltas = [e2[i] - e0[i] for i in ids]
    n = len(deltas)
    mean_delta = sum(deltas) / n

    # 配对重采样
    rng = random.Random(SEED)
    boot = []
    for _ in range(N_BOOT):
        s = sum(deltas[rng.randrange(n)] for _ in range(n))
        boot.append(s / n)
    boot.sort()
    lo_i = int((1 - CI) / 2 * N_BOOT)
    hi_i = int((1 + CI) / 2 * N_BOOT) - 1
    ci_lo, ci_hi = boot[lo_i], boot[hi_i]
    # 双侧经验 p：|boot| >= |观测均值| 的比例（含连续性修正前的直接估计）
    ge = sum(1 for b in boot if abs(b) >= abs(mean_delta)) / N_BOOT

    inc = sum(1 for d in deltas if d > 0)
    dec = sum(1 for d in deltas if d < 0)
    eq = n - inc - dec
    matched_e0 = sum(e0[i] for i in ids)
    matched_e2 = sum(e2[i] for i in ids)
    # 召回率差（分母相同）
    occ_gt = None
    with open(E2_CSV, newline="", encoding="utf-8") as f:
        occ_gt = sum(int(r["occluded_gt_count"]) for r in csv.DictReader(f))

    result = {
        "method": "paired image-level bootstrap (resample images with replacement)",
        "n_images": n,
        "n_boot": N_BOOT,
        "seed": SEED,
        "ci_level": CI,
        "delta_units": "occluded matched count per image (E2 - E0)",
        "matched_total_e0": matched_e0,
        "matched_total_e2": matched_e2,
        "occluded_gt_total": occ_gt,
        "recall_e0": round(matched_e0 / occ_gt, 4),
        "recall_e2": round(matched_e2 / occ_gt, 4),
        "recall_diff_pp": round((matched_e2 - matched_e0) / occ_gt * 100, 2),
        "mean_delta_per_image": round(mean_delta, 4),
        "ci95": [round(ci_lo, 4), round(ci_hi, 4)],
        "ci95_total_matched": [round(ci_lo * n, 1), round(ci_hi * n, 1)],
        "ci95_recall_diff_pp": [round(ci_lo * n / occ_gt * 100, 2),
                                round(ci_hi * n / occ_gt * 100, 2)],
        "empirical_two_sided_p": round(ge, 4),
        "images_increased": inc,
        "images_unchanged": eq,
        "images_decreased": dec,
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "bootstrap_result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    with open(OUT_DIR / "per_image_delta.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["image_id", "matched_e0", "matched_e2", "delta"])
        for i in ids:
            w.writerow([i, e0[i], e2[i], e2[i] - e0[i]])
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    (EVIDENCE / "e2_bootstrap_result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"输出: {OUT_DIR}/bootstrap_result.json, per_image_delta.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
