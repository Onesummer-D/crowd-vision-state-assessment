# -*- coding: utf-8 -*-
"""冻结 RQ3 真实图像 32 张三端验证清单（RQ3第二阶段复审 二）。

构成（在查看任何新验证结果前冻结，SHA-256 随清单落盘）：
- COCO dev200：前 8 张（与历史冒烟 8 张完全同源，保留回归可比性）
- CrowdHuman dev200：16 张，按 gt_person_count_fullbox 排序后等距抽样，
  覆盖低密度→高密度谱（确定性，无 RNG）
- 低亮度子集：8 张，按 brightness_mean 排序后等距抽样，覆盖最暗→次暗谱

输出：outputs/exp_rq3_real32/manifest_32.csv（含图像文件 SHA-256）
"""
import csv
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
OUT = ROOT / "code" / "outputs" / "exp_rq3_real32"
OUT.mkdir(parents=True, exist_ok=True)

COCO_IDS = ROOT / "code/outputs/exp_rq1_data_prep/dev_ids_coco200.csv"
CH_IDS = ROOT / "code/outputs/exp_rq1_data_prep/dev_ids_crowdhuman200.csv"
LOW_IDS = ROOT / "code/outputs/exp_rq1_lowlight/lowlight_ids_a.csv"
COCO_IMG = ROOT / "data/coco/val2017"
CH_IMG = ROOT / "data/crowdhuman/Images"


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def evenly_spaced(rows, n):
    """确定性等距抽样：排序后取 n 个，含首尾。"""
    if len(rows) <= n:
        return rows
    idx = [round(i * (len(rows) - 1) / (n - 1)) for i in range(n)]
    return [rows[i] for i in idx]


rows = []

# 1) COCO dev200 前 8（历史冒烟同源）
with open(COCO_IDS, encoding="utf-8") as f:
    for r in list(csv.DictReader(f))[:8]:
        img = COCO_IMG / f"{int(r['image_id']):012d}.jpg"
        rows.append({"source": "coco_dev200", "image_id": str(int(r["image_id"])),
                     "file_name": img.name, "img_path": img.relative_to(ROOT).as_posix(),
                     "sha256": sha256(img)})

# 2) CrowdHuman dev200：按 gt 人数排序等距抽 16（覆盖密度谱）
with open(CH_IDS, encoding="utf-8") as f:
    ch = sorted(csv.DictReader(f), key=lambda r: int(r["gt_person_count_fullbox"]))
picked = evenly_spaced(ch, 16)
for r in picked:
    img = CH_IMG / r["file_name"]
    rows.append({"source": "crowdhuman_dev200", "image_id": r["image_id"],
                 "file_name": r["file_name"],
                 "img_path": img.relative_to(ROOT).as_posix(),
                 "sha256": sha256(img)})

# 3) 低亮度子集：按 brightness_mean 排序等距抽 8（覆盖亮度谱）
with open(LOW_IDS, encoding="utf-8") as f:
    low = sorted(csv.DictReader(f), key=lambda r: float(r["brightness_mean"]))
picked = evenly_spaced(low, 8)
for r in picked:
    img = CH_IMG / f"{r['image_id']}.jpg"
    rows.append({"source": "lowlight_subset", "image_id": r["image_id"],
                 "file_name": img.name, "img_path": img.relative_to(ROOT).as_posix(),
                 "sha256": sha256(img)})

# 硬校验：32 张、image_id 唯一、文件存在
assert len(rows) == 32, f"数量 {len(rows)} != 32"
ids = [r["image_id"] for r in rows]
assert len(set(ids)) == 32, "image_id 不唯一"
for r in rows:
    assert (ROOT / r["img_path"]).exists(), f"缺失 {r['img_path']}"

out = OUT / "manifest_32.csv"
with open(out, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=["source", "image_id", "file_name",
                                      "img_path", "sha256"])
    w.writeheader()
    w.writerows(rows)
print(f"冻结 {len(rows)} 张 -> {out}")
from collections import Counter
print(Counter(r["source"] for r in rows))
