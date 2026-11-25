# -*- coding: utf-8 -*-
"""E0 冒烟测试数据准备（第四轮复审 五）：独立 smoke 清单、独立目录、独立 experiment_id。

从已到位 1278 张（train01 覆盖）中按固定 seed 抽 128 张，验证集用完整 dev 200；
输出 datasets/crowdhuman_smoke/（与正式数据集完全隔离，不污染 4000 张目录）。
"""
import csv
import json
import random
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ROOT = REPO.parent
sys.path.insert(0, str(REPO / "scripts"))

import prepare_finetune_data as prep  # noqa: E402

SMOKE_SEED = 20251125
N_SMOKE = 128
OUT = REPO / "outputs" / "exp_e0_smoke"
SMOKE_DS = ROOT / "datasets" / "crowdhuman_smoke"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    train_ids = prep.load_ids(REPO / "outputs" / "exp_rq1_data_prep" / "train_ids_crowdhuman.csv")
    images_dir = ROOT / "data" / "crowdhuman" / "Images_train"
    available = [i for i in train_ids if (images_dir / (i + ".jpg")).exists()]
    print(f"冻结清单 {len(train_ids)}，已到位 {len(available)}")
    rng = random.Random(SMOKE_SEED)
    smoke_ids = sorted(rng.sample(available, N_SMOKE))
    with open(OUT / "smoke_ids_train128.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["image_id", "role", "seed", "source"])
        for i in smoke_ids:
            w.writerow([i, "smoke_train", SMOKE_SEED, "train01_available_1278"])

    ann = {}
    with open(ROOT / "data" / "crowdhuman" / "annotation_train.odgt", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                r = json.loads(line)
                ann[r["ID"]] = r["gtboxes"]
    ann_val = {}
    with open(ROOT / "data" / "crowdhuman" / "annotation_val.odgt", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                r = json.loads(line)
                ann_val[r["ID"]] = r["gtboxes"]

    stats = {}
    missing = prep.build_split(smoke_ids, images_dir, ann, "train", SMOKE_DS, prep.default_image_size_fn, stats)
    dev_ids = prep.load_ids(REPO / "outputs" / "exp_20260918_crowdhuman_baseline" / "baseline_ids.csv")
    missing_v = prep.build_split(dev_ids, ROOT / "data" / "crowdhuman" / "Images", ann_val,
                                 "val", SMOKE_DS, prep.default_image_size_fn, stats)
    if missing or missing_v:
        print("ERROR 缺失:", missing[:3], missing_v[:3])
        return 2
    (SMOKE_DS / "dataset.yaml").write_text(
        f"path: {SMOKE_DS.as_posix()}\n"
        f"train: images/train\nval: images/val\nnames: ['person']\n", encoding="utf-8")
    stats["n_smoke"] = N_SMOKE
    (OUT / "smoke_prep_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"smoke 数据集: train {N_SMOKE} + val {len(dev_ids)}, 标签统计 {stats}")
    print(f"输出: {SMOKE_DS}/dataset.yaml, {OUT}/smoke_ids_train128.csv")
    return 0


if __name__ == "__main__":
    sys.exit(main())
