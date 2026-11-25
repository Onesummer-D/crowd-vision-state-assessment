# -*- coding: utf-8 -*-
"""E4-a 训练集分布报告（E2结果复审 指令三：各来源人数/框数/目标尺寸）。

在 build + verify 通过后运行，扫描 datasets/e4a_mix：
- 各来源（CH 3200 / COCO 800）图像数、标签框数、空标签数；
- 每图人数分布（min/p25/p50/p75/p90/max、直方图）；
- 目标框归一化与绝对尺寸统计（宽/高/面积分位数）。

输出：outputs/exp_e4a_data_prep/e4a_dist_report.json

用法（code/ 目录下）：
    .venv/Scripts/python.exe scripts/e4a_dist_report.py
"""
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ROOT = REPO.parent
E4A_DIR = ROOT / "datasets" / "e4a_mix"
OUT = REPO / "outputs" / "exp_e4a_data_prep"


def log(msg):
    print(f"[e4a-dist] {msg}")


def pct(vals, q):
    if not vals:
        return None
    s = sorted(vals)
    i = min(len(s) - 1, max(0, round((q / 100) * (len(s) - 1))))
    return s[i]


def summarize(vals):
    if not vals:
        return {}
    return {"n": len(vals), "min": min(vals), "p25": pct(vals, 25),
            "p50": pct(vals, 50), "p75": pct(vals, 75), "p90": pct(vals, 90),
            "max": max(vals),
            "mean": round(sum(vals) / len(vals), 4)}


def main():
    imgs = sorted((E4A_DIR / "images" / "train").glob("*.jpg"))
    if not imgs:
        raise SystemExit(f"未找到训练图像: {E4A_DIR / 'images' / 'train'}（先 build）")

    import cv2
    src_stats = {
        "crowdhuman": {"images": 0, "boxes": 0, "empty_labels": 0,
                       "persons_per_img": [], "box_w": [], "box_h": [], "box_area": []},
        "coco_train2017": {"images": 0, "boxes": 0, "empty_labels": 0,
                           "persons_per_img": [], "box_w": [], "box_h": [], "box_area": []},
    }
    bad = []
    for img in imgs:
        src = "coco_train2017" if img.name.startswith("coco_") else "crowdhuman"
        st = src_stats[src]
        st["images"] += 1
        lb = E4A_DIR / "labels" / "train" / (img.stem + ".txt")
        lines = lb.read_text(encoding="utf-8").splitlines() if lb.exists() else []
        lines = [l for l in lines if l.strip()]
        if not lines:
            st["empty_labels"] += 1
        st["persons_per_img"].append(len(lines))
        h_px, w_px = cv2.imread(str(img)).shape[:2]
        for ln in lines:
            p = ln.split()
            if len(p) != 5:
                bad.append(f"{lb.name}: {ln[:50]}")
                continue
            _, _cx, _cy, w, h = (float(v) for v in p)
            st["boxes"] += 1
            st["box_w"].append(round(w * w_px, 1))
            st["box_h"].append(round(h * h_px, 1))
            st["box_area"].append(round(w * w_px * h * h_px, 1))

    report = {"dataset": str(E4A_DIR), "total_images": len(imgs),
              "bad_label_lines": bad[:10], "sources": {}}
    for src, st in src_stats.items():
        report["sources"][src] = {
            "images": st["images"], "boxes": st["boxes"],
            "empty_labels": st["empty_labels"],
            "persons_per_image": summarize(st["persons_per_img"]),
            "box_width_px": summarize(st["box_w"]),
            "box_height_px": summarize(st["box_h"]),
            "box_area_px2": summarize(st["box_area"]),
        }
        log(f"{src}: {st['images']} 图 / {st['boxes']} 框 / "
            f"空标签 {st['empty_labels']}")

    OUT.mkdir(parents=True, exist_ok=True)
    dst = OUT / "e4a_dist_report.json"
    dst.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"报告: {dst}")
    if bad:
        raise SystemExit("存在非法标签行，详见报告")
    print("overall: PASS")


if __name__ == "__main__":
    sys.exit(main())
