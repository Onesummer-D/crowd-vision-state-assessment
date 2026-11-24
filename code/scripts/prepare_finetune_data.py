# -*- coding: utf-8 -*-
"""微调训练数据准备：CrowdHuman train 抽样 → YOLO 训练清单 + 标签（复审指令 一.1）。

两个子命令（code/ 目录下）：
    .venv/Scripts/python scripts/prepare_finetune_data.py ids
        抽样并写 train_ids_crowdhuman.csv（seed=42 固定），同时检查与 dev 清单无交集。
        不需要图像文件。
    .venv/Scripts/python scripts/prepare_finetune_data.py labels
        需要 CrowdHuman_train01.zip 已解压到 data/crowdhuman/Images_train/。
        逐图读尺寸，odgt(fbox) → YOLO 归一化标签（class 0 = person）：
        - 跳过 tag != "person" 与 extra.ignore == 1 的 GT（与评测口径一致）
        - 框裁剪到图像边界；越界导致宽/高 <=0 的框跳过
        写出 labels/*.txt + finetune_crowdhuman.yaml + sha256 清单。

训练子集规模 N_TRAIN=4000（seed=42，min_person_count=1），
是训练用开发子集，不与任何评测清单相交（交集检查内置，非零即报错退出）。
"""
import csv
import hashlib
import json
import random
import sys
from pathlib import Path

import cv2

REPO = Path(__file__).resolve().parent.parent
DATA = REPO.parent / "data"
OUT = REPO / "outputs" / "exp_rq1_data_prep"
TRAIN_IMAGES = DATA / "crowdhuman" / "Images_train"
LABELS_DIR = REPO / "data" / "crowdhuman_train_labels"
SEED = 42
N_TRAIN = 4000
MIN_PERSON = 1


def load_ids(path, col="image_id"):
    with open(path, encoding="utf-8") as f:
        return [r[col] for r in csv.DictReader(f)]


def cmd_ids() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    records = []
    with open(DATA / "crowdhuman" / "annotation_train.odgt", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    records = [r for r in records if len(r.get("gtboxes", [])) >= MIN_PERSON]
    records.sort(key=lambda r: r["ID"])
    rng = random.Random(SEED)
    sample = sorted(rng.sample(records, min(N_TRAIN, len(records))), key=lambda r: r["ID"])
    ids = [r["ID"] for r in sample]

    # 与 dev 固定清单交集检查（硬约束）
    dev_ch = set(load_ids(REPO / "outputs" / "exp_20260918_crowdhuman_baseline" / "baseline_ids.csv"))
    inter = set(ids) & dev_ch
    assert not inter, f"训练抽样与 dev 清单存在 {len(inter)} 个交集: {list(inter)[:5]}"

    with open(OUT / "train_ids_crowdhuman.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["image_id", "n_gtboxes_raw", "role", "seed"])
        for r in sample:
            w.writerow([r["ID"], len(r["gtboxes"]), "train", SEED])
    print(f"训练清单: {len(ids)} 张 (seed={SEED}) -> {OUT}/train_ids_crowdhuman.csv")
    print(f"与 dev 固定清单交集: 0（断言通过）")
    return 0


def cmd_labels() -> int:
    ids = load_ids(OUT / "train_ids_crowdhuman.csv")
    LABELS_DIR.mkdir(parents=True, exist_ok=True)
    # 标注索引
    ann = {}
    with open(DATA / "crowdhuman" / "annotation_train.odgt", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                r = json.loads(line)
                ann[r["ID"]] = r["gtboxes"]

    n_ok = n_missing_img = n_skip_box = 0
    used = []
    for iid in ids:
        img_path = TRAIN_IMAGES / (iid + ".jpg")
        if not img_path.exists():
            # train 图像分三个 zip，未下载的包内图像跳过并记录
            n_missing_img += 1
            continue
        img = cv2.imread(str(img_path))
        if img is None:
            n_missing_img += 1
            continue
        h, w = img.shape[:2]
        lines = []
        for g in ann.get(iid, []):
            if g.get("tag") != "person" or g.get("extra", {}).get("ignore", 0) == 1:
                continue
            x, y, bw, bh = g["fbox"]
            x1, y1 = max(x, 0.0), max(y, 0.0)
            x2, y2 = min(x + bw, float(w)), min(y + bh, float(h))
            if x2 - x1 <= 1 or y2 - y1 <= 1:
                n_skip_box += 1
                continue
            cx, cy = (x1 + x2) / 2 / w, (y1 + y2) / 2 / h
            nw, nh = (x2 - x1) / w, (y2 - y1) / h
            lines.append(f"0 {cx:.6f} {cy:.6f} {nw:.6f} {nh:.6f}")
        (LABELS_DIR / (iid + ".txt")).write_text("\n".join(lines) + "\n", encoding="utf-8")
        used.append(str(img_path.relative_to(REPO)))
        n_ok += 1

    # ultralytics 数据集 yaml（路径相对 code/ 运行目录解析为绝对路径更稳）
    yaml_path = OUT / "finetune_crowdhuman.yaml"
    yaml_path.write_text(
        f"path: {(DATA).as_posix()}\n"
        f"train: {OUT.joinpath('train_images.txt').as_posix()}\n"
        f"val: {(REPO / 'outputs' / 'exp_20260918_crowdhuman_baseline' / 'baseline_ids.txt').as_posix()}\n"
        f"names: ['person']\n",
        encoding="utf-8")
    (OUT / "train_images.txt").write_text("\n".join(used) + "\n", encoding="utf-8")

    # sha256 清单（训练标签集合完整性校验值）
    digest = hashlib.sha256()
    for p in sorted(LABELS_DIR.glob("*.txt")):
        digest.update(p.name.encode())
        digest.update(p.read_bytes())
    (OUT / "labels_sha256.txt").write_text(
        f"labels_dir={LABELS_DIR}\nfile_count={n_ok}\nsha256={digest.hexdigest()}\n",
        encoding="utf-8")

    print(f"标签生成: {n_ok} 张（图像缺失跳过 {n_missing_img}，越界框跳过 {n_skip_box}）")
    print(f"输出: {yaml_path}, train_images.txt, labels_sha256.txt")
    if n_ok < len(ids) * 0.9:
        print("警告: 可用训练图像不足 90%，请确认 train zip 下载/解压情况")
    return 0


if __name__ == "__main__":
    sub = sys.argv[1] if len(sys.argv) > 1 else "ids"
    sys.exit(cmd_ids() if sub == "ids" else cmd_labels())
