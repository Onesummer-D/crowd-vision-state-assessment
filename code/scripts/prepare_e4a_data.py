# -*- coding: utf-8 -*-
"""E4-a 混合训练数据准备（E2结果复审 三，仅数据准备——正式训练另行申请）。

组成：CrowdHuman 3200（冻结 4000 训练清单固定抽取）+ COCO train2017 含 person
图像 800 张固定抽取 = 4000 张。30 epochs × batch=8，不叠加 E1/E2 增强。

COCO 标签转换规则（明示，供审查）：
- 仅保留 category_id==1（person）且 **iscrowd==0** 的标注；iscrowd==1 不计入
  训练标签（与 official_ap_eval.py 的 GT 协议一致：COCOeval 标准设置亦忽略 crowd）；
- bbox 为 COCO xywh（绝对像素）→ YOLO xywh（归一化中心式），越界裁剪到 [0,1]；
- 分割/关键点/ ignore 区域：COCO person 无 ignore 标记，crowd 由 iscrowd 表达，
  已按上条处理；分割一律不转换（bbox-only 口径与 CrowdHuman 侧一致）。

隔离与核验：
- train(E4a 4000) ∩ dev200 ∩ lowlight149 ∩ test200 = ∅（四清单核验）；
- 跨数据集重复图像检查：COCO 800 与 CrowdHuman 全部图像做 MD5 比对；
- YOLO 标签完整性（每图有标签、5 列、cls=0）、数据集加载器真实加载校验；
- 交付：实际清单 + 标签 SHA-256 + 分布统计 + dataset.yaml。

三阶段（可独立执行，均确定性可复现，seed=42）：
    select  只做选择（需 instances_train2017.json + 冻结清单，不需要图像）
    build   落地目录（CH 硬链接/复制 + COCO 图像从 zip 选择性解压 + 标签生成）
    verify  全部核验（隔离/重复/标签/加载器），输出核验报告

用法（code/ 目录下）：
    .venv/Scripts/python.exe scripts/prepare_e4a_data.py select
    .venv/Scripts/python.exe scripts/prepare_e4a_data.py build
    .venv/Scripts/python.exe scripts/prepare_e4a_data.py verify
"""
import argparse
import csv
import hashlib
import json
import random
import shutil
import sys
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ROOT = REPO.parent
PREP = REPO / "outputs" / "exp_rq1_data_prep"
LOWLIGHT = REPO / "outputs" / "exp_rq1_lowlight" / "lowlight_ids_a.csv"
OUT = REPO / "outputs" / "exp_e4a_data_prep"
E4A_DIR = ROOT / "datasets" / "e4a_mix"
CH_FINETUNE = ROOT / "datasets" / "crowdhuman_finetune"
CH_IMAGES_VAL = ROOT / "data" / "crowdhuman" / "Images"
COCO_TRAIN_ZIP = ROOT / "data" / "coco" / "train2017.zip"
COCO_ANN_TRAIN = ROOT / "data" / "coco" / "annotations" / "instances_train2017.json"

SEED = 42
N_CH = 3200
N_COCO = 800
PERSON_CAT = 1

CH_MANIFEST_SRC = PREP / "train_ids_crowdhuman.csv"
DEV_MANIFEST = PREP / "dev_ids_crowdhuman200.csv"
TEST_MANIFEST = PREP / "test_ids_crowdhuman200.csv"


def log(msg):
    print(f"[e4a] {msg}")


def md5(path, chunk=1 << 20):
    h = hashlib.md5()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def load_id_csv(path):
    with open(path, encoding="utf-8") as f:
        return [r["image_id"] for r in csv.DictReader(f)]


# ---------- select ----------

def cmd_select():
    OUT.mkdir(parents=True, exist_ok=True)
    # --- CH 3200：冻结 4000 清单固定抽取 ---
    ch_all = load_id_csv(CH_MANIFEST_SRC)
    assert len(ch_all) == 4000, f"冻结清单应为 4000，实际 {len(ch_all)}"
    rng = random.Random(SEED)
    ch_sel = sorted(rng.sample(ch_all, N_CH))
    with open(OUT / "e4a_ch3200_ids.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["image_id", "source", "selected_from", "seed"])
        for iid in ch_sel:
            w.writerow([iid, "crowdhuman", "train_ids_crowdhuman.csv(4000)", SEED])
    log(f"CH 3200 选定（seed={SEED}），清单 e4a_ch3200_ids.csv")

    # --- COCO 800：含 person(iscrowd=0) 图像固定抽取 ---
    log("读取 instances_train2017.json（约 50MB，稍候）...")
    coco = json.loads(COCO_ANN_TRAIN.read_text(encoding="utf-8"))
    person_imgs = set()
    n_person_ann = 0
    n_iscrowd_ann = 0
    for a in coco["annotations"]:
        if a["category_id"] != PERSON_CAT:
            continue
        n_person_ann += 1
        if a.get("iscrowd", 0) == 1:
            n_iscrowd_ann += 1
            continue
        person_imgs.add(a["image_id"])
    person_imgs = sorted(person_imgs)
    rng2 = random.Random(SEED)
    coco_sel = sorted(rng2.sample(person_imgs, N_COCO))
    info = coco["info"]
    with open(OUT / "e4a_coco800_ids.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["coco_image_id", "file_name", "source", "seed"])
        fn = {im["id"]: im["file_name"] for im in coco["images"]}
        for cid in coco_sel:
            w.writerow([cid, fn[cid], "coco_train2017", SEED])
    stats = {
        "seed": SEED,
        "coco_info": info,
        "n_train_images_total": len(coco["images"]),
        "n_person_annotations_total": n_person_ann,
        "n_person_iscrowd_excluded": n_iscrowd_ann,
        "n_images_with_person_noncrowd": len(person_imgs),
        "n_selected": N_COCO,
        "selection_rule": "category_id==1 且 iscrowd==0 的图像集合中固定种子抽样",
        "ch_selection_rule": "冻结 4000 训练清单(seed=42)中固定种子抽样 3200",
    }
    (OUT / "e4a_selection_stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"COCO 800 选定：含 person(非crowd) 图像池 {len(person_imgs)}，"
        f"iscrowd 排除标注 {n_iscrowd_ann} 条")
    log(f"分布统计: {OUT / 'e4a_selection_stats.json'}")


# ---------- build ----------

def yolo_line(bbox_abs_xywh, w, h):
    x, y, bw, bh = bbox_abs_xywh
    cx, cy = x + bw / 2, y + bh / 2
    cx, cy = min(max(cx / w, 0.0), 1.0), min(max(cy / h, 0.0), 1.0)
    nw, nh = min(max(bw / w, 0.0), 1.0), min(max(bh / h, 0.0), 1.0)
    return f"0 {cx:.6f} {cy:.6f} {nw:.6f} {nh:.6f}"


def cmd_build(coco_source_zip=None):
    (E4A_DIR / "images" / "train").mkdir(parents=True, exist_ok=True)
    (E4A_DIR / "labels" / "train").mkdir(parents=True, exist_ok=True)

    # --- CH 部分：图像硬链接（同盘）+ 标签复制 ---
    ch_sel = load_id_csv(OUT / "e4a_ch3200_ids.csv")
    n_link = n_copy = 0
    for iid in ch_sel:
        src_img = CH_FINETUNE / "images" / "train" / (iid + ".jpg")
        dst_img = E4A_DIR / "images" / "train" / (iid + ".jpg")
        src_lb = CH_FINETUNE / "labels" / "train" / (iid + ".txt")
        dst_lb = E4A_DIR / "labels" / "train" / (iid + ".txt")
        if not src_img.exists():
            raise SystemExit(f"缺图: {src_img}")
        if dst_img.exists():
            dst_img.unlink()
        try:
            import os
            os.link(src_img, dst_img)
            n_link += 1
        except OSError:
            shutil.copy2(src_img, dst_img)
            n_copy += 1
        shutil.copy2(src_lb, dst_lb)
    log(f"CH 部分完成：{len(ch_sel)} 张（硬链接 {n_link}，复制 {n_copy}）+ 标签")

    # --- COCO 部分：选择性解压 800 张 + 标签转换 ---
    coco_rows = list(csv.DictReader(open(OUT / "e4a_coco800_ids.csv", encoding="utf-8")))
    fnames = {r["coco_image_id"]: r["file_name"] for r in coco_rows}
    # 图像尺寸表（转换标签需 w/h）
    coco = json.loads(COCO_ANN_TRAIN.read_text(encoding="utf-8"))
    img_meta = {im["id"]: im for im in coco["images"] if str(im["id"]) in fnames}
    anns_by_img = {}
    for a in coco["annotations"]:
        if a["category_id"] == PERSON_CAT and a.get("iscrowd", 0) == 0 \
                and str(a["image_id"]) in fnames:
            anns_by_img.setdefault(a["image_id"], []).append(a)
    src_zip = Path(coco_source_zip) if coco_source_zip else COCO_TRAIN_ZIP
    if not src_zip.exists():
        raise SystemExit(f"COCO zip 不存在: {src_zip}（先完成 train2017 下载）")
    n_img = 0
    with zipfile.ZipFile(src_zip) as zf:
        names = zf.namelist()
        # zip 内目录前缀自适应（train2017.zip 为 train2017/，测试用 val2017.zip 为 val2017/）
        first = next(iter(fnames.values()))
        hit = [n for n in names if n.endswith(first)]
        if not hit:
            raise SystemExit(f"{src_zip} 中找不到 COCO 图像条目: {first}")
        prefix = hit[0][:-len(first)]
        for cid, fname in fnames.items():
            meta = img_meta[int(cid)]
            w, h = meta["width"], meta["height"]
            dst_img = E4A_DIR / "images" / "train" / ("coco_" + fname)
            with zf.open(prefix + fname) as src, open(dst_img, "wb") as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
            lines = [yolo_line(a["bbox"], w, h) for a in anns_by_img.get(int(cid), [])]
            (E4A_DIR / "labels" / "train" / ("coco_" + fname.replace(".jpg", ".txt"))
             ).write_text("\n".join(lines) + "\n", encoding="utf-8")
            n_img += 1
            if n_img % 200 == 0:
                log(f"COCO 解压转换 {n_img}/800")
    log(f"COCO 部分完成：{n_img} 张 + YOLO 标签（iscrowd 已排除）")

    # --- dataset.yaml（val 复用 CH dev200 现有目录）---
    yaml_text = (
        f"path: {E4A_DIR.as_posix()}\n"
        "train: images/train\n"
        f"val: {CH_FINETUNE.as_posix()}/images/val\n"
        f"    # dev200 与 E0/E2 完全同一批图，保持验证口径不变\n"
        "names: ['person']\n")
    (E4A_DIR / "dataset.yaml").write_text(yaml_text, encoding="utf-8")
    log(f"dataset.yaml 写入完成: {E4A_DIR / 'dataset.yaml'}")

    # --- 混合训练配置（明示未获批，禁止直接启动训练）---
    frozen = {
        "experiment_id": "exp_e4a_formal_yolov8n_sgd_b8_mix",
        "status": "DATA_PREP_ONLY_TRAINING_HOLD",
        "note": "E2结果复审：E4-a 仅数据准备获批；正式训练须另行申请后才可启动",
        "data": str(E4A_DIR / "dataset.yaml"),
        "model": str(REPO / "weights" / "smoke_init.pt"),
        "mix": {"crowdhuman": N_CH, "coco_train2017": N_COCO,
                "total": N_CH + N_COCO,
                "no_e1_e2_augmentation": True},
        "train_params_same_as_e0": {
            "epochs": 30, "imgsz": 1280, "batch": 8, "optimizer": "SGD",
            "lr0": 0.01, "lrf": 0.01, "momentum": 0.937, "weight_decay": 0.0005,
            "warmup_epochs": 3.0, "workers": 2, "seed": 42, "deterministic": True,
            "nbs": 64, "close_mosaic": 10, "mosaic": 1.0},
    }
    (OUT / "e4a_frozen_train_config.json").write_text(
        json.dumps(frozen, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"混合配置写入: {OUT / 'e4a_frozen_train_config.json'}（DATA_PREP_ONLY）")


# ---------- verify ----------

def cmd_verify():
    report = {"checks": {}}
    ch_sel = set(load_id_csv(OUT / "e4a_ch3200_ids.csv"))
    coco_rows = list(csv.DictReader(open(OUT / "e4a_coco800_ids.csv", encoding="utf-8")))
    e4a_train = ch_sel | {("coco_" + r["file_name"]).replace(".jpg", "")
                          for r in coco_rows}

    # ① 四清单隔离
    dev = set(load_id_csv(DEV_MANIFEST))
    test = set(load_id_csv(TEST_MANIFEST))
    low = set(load_id_csv(LOWLIGHT))
    leaks = {"dev200": e4a_train & dev, "test200": e4a_train & test,
             "lowlight149": e4a_train & low}
    report["checks"]["isolation_4manifests"] = {
        "e4a_train_size": len(e4a_train),
        "overlap": {k: sorted(v) for k, v in leaks.items() if v},
        "pass": not any(leaks.values())}

    # ② 跨数据集重复图像（MD5）：COCO800 vs CH(dev/test/lowlight/4000train)
    log("跨数据集 MD5 查重（约 4700 张，稍候）...")
    def hashes_for(paths):
        return {md5(p): p.name for p in paths}
    ch_pool = []
    for iid in sorted(dev | test | low):
        ch_pool.append(CH_IMAGES_VAL / (iid + ".jpg"))
    ch_pool += sorted((CH_FINETUNE / "images" / "train").glob("*.jpg"))
    ch_hash = hashes_for([p for p in ch_pool if p.exists()])
    coco_paths = sorted((E4A_DIR / "images" / "train").glob("coco_*.jpg"))
    dup = {p.name: ch_hash[md5(p)] for p in coco_paths if md5(p) in ch_hash}
    report["checks"]["cross_dataset_dups"] = {
        "ch_pool_size": len(ch_hash), "coco_images": len(coco_paths),
        "duplicates": dup, "pass": not dup}

    # ③ 标签完整性
    bad = []
    n_train_imgs = len(list((E4A_DIR / "images" / "train").glob("*.jpg")))
    for lb in sorted((E4A_DIR / "labels" / "train").glob("*.txt")):
        for ln in lb.read_text(encoding="utf-8").splitlines():
            parts = ln.split()
            if len(parts) != 5 or parts[0] != "0":
                bad.append(f"{lb.name}: {ln[:60]}")
                break
    report["checks"]["label_integrity"] = {
        "train_images": n_train_imgs, "train_labels":
            len(list((E4A_DIR / "labels" / "train").glob("*.txt"))),
        "bad_files": bad[:10], "pass": not bad and n_train_imgs == 4000}

    # ④ 数据集加载器真实加载
    from ultralytics.cfg import get_cfg
    from ultralytics.data import build_yolo_dataset
    from ultralytics.data.utils import check_det_dataset
    from ultralytics.utils import DEFAULT_CFG
    cfg = get_cfg(DEFAULT_CFG)
    cfg.imgsz = 1280
    data = check_det_dataset(str(E4A_DIR / "dataset.yaml"))
    ds = build_yolo_dataset(cfg, data["train"], 16, data, mode="train")
    sample = [ds.get_image_and_label(i) for i in range(0, len(ds), max(1, len(ds) // 32))][:32]
    n_boxes = sum(len(s["instances"].bboxes) for s in sample)
    report["checks"]["loader"] = {
        "dataset_size": len(ds), "sampled": len(sample),
        "boxes_in_sample": n_boxes, "pass": len(ds) == 4000 and n_boxes > 0}

    # ⑤ 清单与标签 SHA-256
    def sha256(path, chunk=1 << 20):
        h = hashlib.sha256()
        with open(path, "rb") as f:
            while True:
                b = f.read(chunk)
                if not b:
                    break
                h.update(b)
        return h.hexdigest()
    with open(OUT / "e4a_manifest_sha256.txt", "w", encoding="utf-8") as f:
        for name in ["e4a_ch3200_ids.csv", "e4a_coco800_ids.csv",
                     "e4a_selection_stats.json"]:
            f.write(f"{sha256(OUT / name)}  {name}\n")
    report["sha256_manifest"] = str(OUT / "e4a_manifest_sha256.txt")

    ok = all(c["pass"] for c in report["checks"].values())
    report["overall"] = "PASS" if ok else "FAIL"
    (OUT / "e4a_verify_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    log(json.dumps(report, ensure_ascii=False, indent=2))
    if not ok:
        raise SystemExit("核验 FAIL，详见报告")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("phase", choices=["select", "build", "verify"])
    ap.add_argument("--coco-source-zip", default=None,
                    help="build 阶段 COCO zip 路径（默认 data/coco/train2017.zip）")
    args = ap.parse_args()
    {"select": cmd_select,
     "build": lambda: cmd_build(args.coco_source_zip),
     "verify": cmd_verify}[args.phase]()
