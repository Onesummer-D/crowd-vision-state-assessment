# -*- coding: utf-8 -*-
"""微调训练数据准备：CrowdHuman train 抽样 → Ultralytics 标准数据集结构（第三轮复审 P0 整改）。

整改要点（对应复审 2.1 / 2.2）：
- 修复 img_path.relative_to(REPO) 路径错误（图像在 code/ 之外，必抛 ValueError）。
- 采用 Ultralytics 官方目录约定 datasets/crowdhuman_finetune/{images,labels}/{train,val}/
  + dataset.yaml；图像用硬链接（失败回退复制），不重复占空间。
- 缺失图像 / 缺失标注 / 重复 ID / 清单数量不一致 → 明确报错退出（exit 2），
  禁止静默跳过；--allow-partial 仅供管道验证，输出 missing_ids.csv 且仍返回非零。
- 验证集闭环：dev 固定清单（CrowdHuman val 200）同时生成 images/val + labels/val。
- 标注转换统计（ignore/非 person/越界剔除数、背景图数）写入 stats.json，
  并输出抽查可视化 vis/（标注保留规则见 docs/微调实验配置.md）。

三个子命令（code/ 目录下，CV 任务一律 .venv/Scripts/python.exe）：
    scripts/prepare_finetune_data.py ids      # 抽样冻结训练清单（seed=42，逻辑不变）
    scripts/prepare_finetune_data.py labels   # 生成数据集（训练+验证，硬失败策略）
    scripts/prepare_finetune_data.py verify   # 用 Ultralytics 加载器实际读取验证

训练子集规模 N_TRAIN=4000（seed=42），清单已冻结；
训练图像须三个包全部解压到 data/crowdhuman/Images_train/（清单分布核查：
scripts/check_zip_coverage.py）。
"""
import argparse
import csv
import hashlib
import json
import random
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ROOT = REPO.parent
DATA = ROOT / "data"
OUT = REPO / "outputs" / "exp_rq1_data_prep"
DATASET = ROOT / "datasets" / "crowdhuman_finetune"
SEED = 42
N_TRAIN = 4000
MIN_PERSON = 1


class DataPrepError(RuntimeError):
    """数据准备硬失败（缺失/重复/不一致），禁止静默跳过。"""


def load_ids(path, col="image_id"):
    with open(path, encoding="utf-8") as f:
        return [r[col] for r in csv.DictReader(f)]


# ---------- 纯函数（可单测） ----------

def yolo_lines_from_gtboxes(gtboxes, w, h):
    """odgt gtboxes(fbox) → YOLO 归一化行 + 剔除统计。

    标注保留规则（与评测口径一致）：跳过 tag != "person" 与 extra.ignore == 1；
    fbox 裁剪到图像边界，裁剪后宽/高 <=1px 的框剔除。
    局限（如实记录）：CrowdHuman train 的 ignore 标记在 extra.ignore，
    head_attr.ignore 为头部属性，不参与过滤；与 9 月基线评测脚本同口径。
    """
    lines, n_skip_tag, n_skip_ignore, n_skip_oob = [], 0, 0, 0
    for g in gtboxes:
        if g.get("tag") != "person":
            n_skip_tag += 1
            continue
        if g.get("extra", {}).get("ignore", 0) == 1:
            n_skip_ignore += 1
            continue
        x, y, bw, bh = g["fbox"]
        x1, y1 = max(x, 0.0), max(y, 0.0)
        x2, y2 = min(x + bw, float(w)), min(y + bh, float(h))
        if x2 - x1 <= 1 or y2 - y1 <= 1:
            n_skip_oob += 1
            continue
        cx, cy = (x1 + x2) / 2 / w, (y1 + y2) / 2 / h
        nw, nh = (x2 - x1) / w, (y2 - y1) / h
        lines.append(f"0 {cx:.6f} {cy:.6f} {nw:.6f} {nh:.6f}")
    return lines, {"skip_tag": n_skip_tag, "skip_ignore": n_skip_ignore, "skip_oob": n_skip_oob}


def check_id_list(ids, name):
    """重复 ID 与空清单硬检查。"""
    if not ids:
        raise DataPrepError(f"{name}: 清单为空")
    dup = sorted({i for i in ids if ids.count(i) > 1})
    if dup:
        raise DataPrepError(f"{name}: 存在 {len(dup)} 个重复 ID，样例 {dup[:5]}")


# ---------- ids 子命令（逻辑冻结，仅修复不变） ----------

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
    print("与 dev 固定清单交集: 0（断言通过）")
    return 0


# ---------- labels 子命令 ----------

def _link_or_copy(src: Path, dst: Path):
    import os
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        dst.unlink()
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def build_split(ids, images_dir, ann, split, dataset_root, image_size_fn, stats):
    """为一个 split 生成 images/ + labels/；返回缺失 ID 列表。

    第四轮复审 3.1：写入前清理目标目录中不在本清单内的残留文件
    （旧样本残留会被加载器额外读入），清理计数入 stats。
    """
    img_out = dataset_root / "images" / split
    lbl_out = dataset_root / "labels" / split
    img_out.mkdir(parents=True, exist_ok=True)
    lbl_out.mkdir(parents=True, exist_ok=True)
    idset = set(ids)
    stale = 0
    for d, suffix in ((img_out, ".jpg"), (lbl_out, ".txt")):
        for p in d.glob(f"*{suffix}"):
            if p.stem not in idset:
                p.unlink()
                stale += 1
    stats[f"{split}_stale_removed"] = stale
    missing, n_no_ann, n_bg = [], 0, 0
    for iid in ids:
        img_path = images_dir / (iid + ".jpg")
        if not img_path.exists():
            missing.append(iid)
            continue
        if iid not in ann:
            n_no_ann += 1
            continue
        w, h = image_size_fn(img_path)
        lines, sk = yolo_lines_from_gtboxes(ann[iid], w, h)
        for k, v in sk.items():
            stats[k] = stats.get(k, 0) + v
        if not lines:
            n_bg += 1
        (lbl_out / (iid + ".txt")).write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
        _link_or_copy(img_path, img_out / (iid + ".jpg"))
    stats[f"{split}_background_imgs"] = n_bg
    stats[f"{split}_missing_ann"] = n_no_ann
    return missing


def default_image_size_fn(path):
    import cv2
    img = cv2.imread(str(path))
    if img is None:
        raise DataPrepError(f"图像无法解码: {path}")
    h, w = img.shape[:2]
    return w, h


def cmd_labels(args) -> int:
    train_ids = load_ids(OUT / "train_ids_crowdhuman.csv")
    check_id_list(train_ids, "train_ids_crowdhuman.csv")
    # 第四轮复审 3.1：正式数据集必须严格等于冻结规模，禁止清单被截断/扩充后静默继续
    if len(train_ids) != N_TRAIN:
        print(f"ERROR: 冻结训练清单为 {len(train_ids)} 条，不等于 N_TRAIN={N_TRAIN}，禁止生成")
        return 2
    dev_ids = load_ids(REPO / "outputs" / "exp_20260918_crowdhuman_baseline" / "baseline_ids.csv")
    check_id_list(dev_ids, "dev crowdhuman 200")

    # 标注索引
    def load_ann(path):
        ann = {}
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    r = json.loads(line)
                    ann[r["ID"]] = r["gtboxes"]
        return ann

    ann_train = load_ann(DATA / "crowdhuman" / "annotation_train.odgt")
    ann_val = load_ann(DATA / "crowdhuman" / "annotation_val.odgt")

    image_size_fn = default_image_size_fn
    stats = {}
    missing_train = build_split(train_ids, DATA / "crowdhuman" / "Images_train", ann_train,
                                "train", DATASET, image_size_fn, stats)
    missing_val = build_split(dev_ids, DATA / "crowdhuman" / "Images", ann_val,
                              "val", DATASET, image_size_fn, stats)

    # 硬失败策略：缺失 / 无标注 一律不得静默跳过
    problems = []
    if missing_train:
        (OUT / "missing_ids_train.csv").write_text(
            "image_id\n" + "\n".join(missing_train) + "\n", encoding="utf-8")
        problems.append(f"训练图像缺失 {len(missing_train)}/{len(train_ids)}（清单见 missing_ids_train.csv）")
    if missing_val:
        problems.append(f"验证图像缺失 {len(missing_val)}/{len(dev_ids)}")
    if stats.get("train_missing_ann"):
        problems.append(f"训练清单中 {stats['train_missing_ann']} 个 ID 在 annotation_train.odgt 无记录")
    if stats.get("val_missing_ann"):
        problems.append(f"dev 清单中 {stats['val_missing_ann']} 个 ID 在 annotation_val.odgt 无记录")
    if problems:
        for p in problems:
            print(f"ERROR: {p}")
        if not args.allow_partial:
            print("数据不完整，已按硬失败策略终止（--allow-partial 仅供管道验证）")
            return 2

    n_train_ok = len(train_ids) - len(missing_train)
    n_val_ok = len(dev_ids) - len(missing_val)

    # dataset.yaml（Ultralytics 官方结构）
    (DATASET / "dataset.yaml").write_text(
        f"path: {DATASET.as_posix()}\n"
        f"train: images/train\n"
        f"val: images/val\n"
        f"names: ['person']\n",
        encoding="utf-8")

    # 转换统计 + 抽查可视化
    stats.update({"train_total": len(train_ids), "train_ok": n_train_ok,
                  "val_total": len(dev_ids), "val_ok": n_val_ok,
                  "allow_partial": bool(args.allow_partial)})
    (OUT / "labels_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    _write_vis(ann_train, train_ids, n=min(8, n_train_ok))

    # SHA-256 清单（清单文件 + 标签集合完整性校验值）
    def digest_paths(paths):
        d = hashlib.sha256()
        for p in sorted(paths):
            d.update(p.name.encode())
            d.update(Path(p).read_bytes())
        return d.hexdigest()

    (OUT / "labels_sha256.txt").write_text(
        f"dataset_yaml={DATASET / 'dataset.yaml'}\n"
        f"train_images={n_train_ok} val_images={n_val_ok}\n"
        f"sha256_train_labels={digest_paths((DATASET / 'labels' / 'train').glob('*.txt'))}\n"
        f"sha256_val_labels={digest_paths((DATASET / 'labels' / 'val').glob('*.txt'))}\n"
        f"sha256_train_ids_csv={hashlib.sha256((OUT / 'train_ids_crowdhuman.csv').read_bytes()).hexdigest()}\n"
        f"sha256_dev_ids_csv={hashlib.sha256((REPO / 'outputs' / 'exp_20260918_crowdhuman_baseline' / 'baseline_ids.csv').read_bytes()).hexdigest()}\n",
        encoding="utf-8")

    print(f"数据集生成: train {n_train_ok}/{len(train_ids)}, val {n_val_ok}/{len(dev_ids)}")
    print(f"标签剔除统计: {json.dumps({k: v for k, v in stats.items() if k.startswith('skip')}, ensure_ascii=False)}")
    print(f"输出: {DATASET}/dataset.yaml, labels_stats.json, labels_sha256.txt")
    return 0 if not problems else 2


def _write_vis(ann, ids, n=8):
    """抽查可视化：把保留的框画到 n 张样本图像上，供人工核对标注保留规则。"""
    import cv2
    vis_dir = OUT / "vis"
    vis_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(0)
    shown = 0
    for iid in rng.sample(list(ids), len(ids)):
        if shown >= n:
            break
        img_path = DATA / "crowdhuman" / "Images_train" / (iid + ".jpg")
        if not img_path.exists() or iid not in ann:
            continue
        img = cv2.imread(str(img_path))
        if img is None:
            continue
        h, w = img.shape[:2]
        for g in ann[iid]:
            if g.get("tag") != "person" or g.get("extra", {}).get("ignore", 0) == 1:
                continue
            x, y, bw, bh = g["fbox"]
            x1, y1 = max(int(x), 0), max(int(y), 0)
            x2, y2 = min(int(x + bw), w - 1), min(int(y + bh), h - 1)
            if x2 - x1 <= 1 or y2 - y1 <= 1:
                continue
            cv2.rectangle(img, (x1, y1), (x2, y2), (0, 255, 0), 2)
        cv2.imwrite(str(vis_dir / f"{iid}.jpg"), img)
        shown += 1
    print(f"抽查可视化: {shown} 张 -> {vis_dir}/")


# ---------- verify 子命令：Ultralytics 加载器实读 + 完整性校验 ----------

def _expected_sets(mode, ids_csv):
    """返回 {split: 期望 ID 集合}。拒绝空清单与重复 ID（第四轮复审 二.5）。"""
    if mode == "formal":
        train_ids = load_ids(OUT / "train_ids_crowdhuman.csv")
        if len(train_ids) != N_TRAIN:
            raise DataPrepError(f"formal 模式要求训练清单恰为 {N_TRAIN} 条，实际 {len(train_ids)}")
    else:
        train_ids = load_ids(Path(ids_csv))
    val_ids = load_ids(REPO / "outputs" / "exp_20260918_crowdhuman_baseline" / "baseline_ids.csv")
    check_id_list(train_ids, "train ids")
    check_id_list(val_ids, "dev ids")
    return {"train": set(train_ids), "val": set(val_ids)}


def cmd_verify(args) -> int:
    """smoke / formal 两种模式（第四轮复审 3.1）。

    通过条件（全部满足才返回 0）：
    - 目录中图像/标签 ID 集合与冻结清单完全一致（无缺、无残留、无重复）；
    - Ultralytics 加载器实际扫描的标签数与清单一致（校验前强制清缓存防污染）。
    """
    data_yaml = DATASET / "dataset.yaml" if args.mode == "formal" else Path(args.data)
    if not data_yaml.exists():
        print(f"数据集不存在: {data_yaml}（请先运行 labels 子命令）")
        return 1
    try:
        expected = _expected_sets(args.mode, args.ids)
    except DataPrepError as e:
        print(f"ERROR: {e}")
        return 2

    ok = True
    ds_root = data_yaml.parent
    for split in ("train", "val"):
        exp = expected[split]
        img_dir = ds_root / "images" / split
        lbl_dir = ds_root / "labels" / split
        imgs = {p.stem for p in img_dir.glob("*.jpg")}
        lbls = {p.stem for p in lbl_dir.glob("*.txt")}
        if imgs != exp:
            ok = False
            print(f"[{split}] FAIL 图像集与清单不一致: 缺 {len(exp - imgs)}，残留 {len(imgs - exp)}")
        missing_lbl = exp - lbls
        extra_lbl = lbls - exp
        if missing_lbl or extra_lbl:
            ok = False
            print(f"[{split}] FAIL 标签集不一致: 缺 {len(missing_lbl)}，残留 {len(extra_lbl)}")
        for cache in lbl_dir.glob("*.cache"):
            cache.unlink()  # 强制重新扫描，防缓存污染
    if not ok:
        return 1

    from ultralytics.cfg import get_cfg
    from ultralytics.data import build_yolo_dataset
    from ultralytics.data.utils import check_det_dataset
    from ultralytics.utils import DEFAULT_CFG

    cfg = get_cfg(DEFAULT_CFG)
    data = check_det_dataset(str(data_yaml))
    for split in ("train", "val"):
        ds = build_yolo_dataset(cfg, data[split], batch=16, data=data, mode=split)
        got = {Path(p).stem for p in ds.im_files}
        n_ok = len(ds)
        if got != expected[split] or n_ok != len(expected[split]):
            ok = False
            print(f"[{split}] FAIL 加载器结果不一致: 扫描 {n_ok}，期望 {len(expected[split])}")
        else:
            print(f"[{split}] PASS 加载器 {n_ok} 张与清单完全一致")
    print(f"verify({args.mode}): {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd")
    sp_labels = sub.add_parser("labels", help="生成 Ultralytics 数据集（硬失败策略）")
    sp_labels.add_argument("--allow-partial", action="store_true",
                           help="仅供管道验证：允许缺失并记录，仍返回非零退出码")
    sp_verify = sub.add_parser("verify", help="完整性校验 + Ultralytics 加载器实读（smoke/formal）")
    sp_verify.add_argument("--mode", choices=["smoke", "formal"], default="formal")
    sp_verify.add_argument("--data", default=str(DATASET / "dataset.yaml"), help="数据集 yaml 路径")
    sp_verify.add_argument("--ids", default=str(OUT / "smoke_ids.csv"), help="smoke 模式训练清单 CSV")
    args = ap.parse_args()
    if args.cmd == "labels":
        return cmd_labels(args)
    if args.cmd == "verify":
        return cmd_verify(args)
    return cmd_ids()


if __name__ == "__main__":
    sys.exit(main())
