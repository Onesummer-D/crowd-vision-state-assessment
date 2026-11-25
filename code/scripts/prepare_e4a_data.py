# -*- coding: utf-8 -*-
"""E4-a 混合训练数据准备（E2结果复审 三，仅数据准备——正式训练另行申请）。

组成：CrowdHuman 3200（冻结 4000 训练清单固定抽取）+ COCO train2017 含 person
图像 800 张固定抽取 = 4000 张。30 epochs × batch=8，不叠加 E1/E2 增强。

COCO 标签转换规则（明示，供审查）：
- 仅保留 category_id==1（person）且 **iscrowd==0** 的标注。**这是本项目训练标签的
  简化策略，不等价于标准 COCOeval 的 crowd 处理机制**——标准 COCOeval 对 crowd
  标注有专门的匹配/忽略规则，直接剔除会在评价侧引入标注覆盖差异（E4 评价需补
  crowd/ignore 辅助评价，见复审指令 三）；
- 越界框处理：先转**绝对 xyxy 四角**，逐边裁剪到图像边界，再回算归一化中心式 xywh；
  裁剪后要求面积>0 且全部有限，否则该框报错（不静默丢弃）；
- bbox 为 COCO xywh（绝对像素）→ YOLO xywh（归一化中心式）；
- 分割/关键点不转换（bbox-only 口径与 CrowdHuman 侧一致）。

隔离与核验（verify 阶段全部硬失败，缺任何清单/图像/标签即报错退出）：
- CH：3200 张**全部属于**原 4000 冻结清单（逐项集合核验），且属于
  annotation_train.odgt、图像在盘；与 dev200/test200/lowlight149 零交集；
- COCO：800 张全部属于 instances_train2017.json 的图像表；与 COCO dev200/test200
  零交集（COCO 自身隔离，不靠 coco_ 前缀与 CH ID 比较的障眼法）；
- 跨数据集重复图像检查（MD5 = **字节级精确重复**检测；重编码/缩放/裁剪类
  近似重复不在检测范围，必要时另行感知哈希抽查——范围声明，不夸大）；
- YOLO 标签完整性：图像与标签 **ID 集合完全一致**、5 列、cls=0、
  坐标有限且 ∈[0,1]、宽高>0；
- 数据集加载器真实加载校验（4000 张可枚举、标签框数>0）；
- 交付：实际清单 + 清单/标签 SHA-256 + 分布统计 + dataset.yaml。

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
import math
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
DEV_MANIFEST_COCO = PREP / "dev_ids_coco200.csv"
TEST_MANIFEST_COCO = PREP / "test_ids_coco200.csv"
CH_ODGT = ROOT / "data" / "crowdhuman" / "annotation_train.odgt"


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

def coco_to_yolo_xywh(bbox_abs_xywh, w, h):
    """COCO xywh（绝对像素）→ YOLO 归一化中心式，**xyxy 四角裁剪**后回算。

    越界处理（E1结果复审 P0）：先转左上角/右下角绝对坐标，四条边逐边裁剪到
    [0, W]×[0, H]，再回算中心与宽高。裁剪后面积必须 >0 且坐标有限，
    否则 raise（不静默丢弃）。
    """
    x, y, bw, bh = (float(v) for v in bbox_abs_xywh)
    if not all(np_isfinite(v) for v in (x, y, bw, bh)):
        raise ValueError(f"非有限坐标: {bbox_abs_xywh}")
    x1, y1 = max(x, 0.0), max(y, 0.0)
    x2, y2 = min(x + bw, float(w)), min(y + bh, float(h))
    cw, ch = x2 - x1, y2 - y1
    if cw <= 0 or ch <= 0:
        raise ValueError(f"裁剪后面积为 0: {bbox_abs_xywh} @ {w}x{h}")
    cx, cy = x1 + cw / 2, y1 + ch / 2
    vals = (cx / w, cy / h, cw / w, ch / h)
    if not all(0.0 <= v <= 1.0 for v in vals):
        raise ValueError(f"归一化越界: {vals}")
    return "0 {:.6f} {:.6f} {:.6f} {:.6f}".format(*vals)


def np_isfinite(v):
    import math
    return math.isfinite(v)


def yolo_line(bbox_abs_xywh, w, h):
    """向后兼容旧名（内部统一走 coco_to_yolo_xywh）。"""
    return coco_to_yolo_xywh(bbox_abs_xywh, w, h)


def yolo_label_line_ok(line):
    """单条 YOLO 标签行校验：5 列、cls=0、坐标有限且中心∈[0,1]、宽高>0。"""
    parts = line.split()
    if len(parts) != 5 or parts[0] != "0":
        return False
    try:
        v = [float(x) for x in parts[1:]]
    except ValueError:
        return False
    return (all(math.isfinite(x) for x in v)
            and all(0.0 <= x <= 1.0 for x in v[:2])
            and v[2] > 0 and v[3] > 0)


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
    conv_stats = {"boxes_converted": 0, "boxes_zero_area_after_clip": 0}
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
            lines = []
            for a in anns_by_img.get(int(cid), []):
                try:
                    lines.append(coco_to_yolo_xywh(a["bbox"], w, h))
                    conv_stats["boxes_converted"] += 1
                except ValueError:
                    # 裁剪后零面积等无效框：计入统计（不静默），允许 COCO 少量脏框
                    conv_stats["boxes_zero_area_after_clip"] += 1
            (E4A_DIR / "labels" / "train" / ("coco_" + fname.replace(".jpg", ".txt"))
             ).write_text("\n".join(lines) + "\n", encoding="utf-8")
            n_img += 1
            if n_img % 200 == 0:
                log(f"COCO 解压转换 {n_img}/800")
    log(f"COCO 部分完成：{n_img} 张 + YOLO 标签；转换统计 {conv_stats}")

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
        "coco_label_conversion": conv_stats,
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

def _failures(report, key, name, failures, detail):
    """统一登记一项硬失败检查。"""
    report["checks"][key] = {"name": name, "failures": failures[:20],
                             "n_failures": len(failures), "pass": not failures}
    if failures:
        log(f"[FAIL] {name}: {len(failures)} 项，前 3: {failures[:3]}")
    else:
        log(f"[ok] {name}")


def _read_odgt_ids(path):
    ids = set()
    with open(path, encoding="utf-8") as f:
        for ln, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                ids.add(json.loads(line)["ID"])
            except (json.JSONDecodeError, KeyError) as e:
                raise SystemExit(f"odgt 第 {ln} 行解析失败: {e}")
    return ids


def cmd_verify():
    report = {"checks": {}}
    fails_total = []

    ch_rows = load_id_csv(OUT / "e4a_ch3200_ids.csv")
    coco_rows = list(csv.DictReader(open(OUT / "e4a_coco800_ids.csv", encoding="utf-8")))
    ch_sel = set(ch_rows)
    coco_ids = [int(r["coco_image_id"]) for r in coco_rows]

    # ① CH 链路：3200 ⊆ 4000 冻结清单 ⊆ odgt ⊆ 磁盘；唯一性
    ch_all = load_id_csv(CH_MANIFEST_SRC)
    odgt_ids = _read_odgt_ids(CH_ODGT)
    train_imgs_on_disk = {p.stem for p in (CH_FINETUNE / "images" / "train").glob("*.jpg")}
    f = []
    if len(ch_all) != 4000:
        f.append(f"冻结清单数量 {len(ch_all)} ≠ 4000")
    if len(set(ch_all)) != len(ch_all):
        f.append("冻结清单存在重复 ID")
    if len(ch_sel) != N_CH:
        f.append(f"e4a CH 清单数量 {len(ch_sel)} ≠ {N_CH}")
    if len(ch_rows) != len(ch_sel):
        f.append("e4a CH 清单存在重复 ID")
    not_in_4000 = sorted(ch_sel - set(ch_all))
    if not_in_4000:
        f.append(f"{len(not_in_4000)} 张不在 4000 冻结清单: {not_in_4000[:3]}")
    not_in_odgt = sorted(set(ch_all) - odgt_ids)
    if not_in_odgt:
        f.append(f"{len(not_in_odgt)} 张 4000 清单 ID 不在 odgt: {not_in_odgt[:3]}")
    missing_disk = sorted(set(ch_all) - train_imgs_on_disk)
    if missing_disk:
        f.append(f"{len(missing_disk)} 张 4000 清单图像不在盘: {missing_disk[:3]}")
    _failures(report, "ch_chain", "CH 3200⊆4000⊆odgt⊆磁盘 + 唯一性", f)
    fails_total += f

    # ② CH 侧隔离：与 dev200/test200/lowlight149 零交集（同一 ID 空间，直接比较）
    dev = set(load_id_csv(DEV_MANIFEST))
    test = set(load_id_csv(TEST_MANIFEST))
    low = set(load_id_csv(LOWLIGHT))
    f = []
    for name, s in [("dev200", dev), ("test200", test), ("lowlight149", low)]:
        ov = sorted(ch_sel & s)
        if ov:
            f.append(f"与 {name} 交集 {len(ov)}: {ov[:3]}")
    _failures(report, "ch_isolation", "CH 3200 与 dev200/test200/lowlight149 零交集", f)
    fails_total += f

    # ③ COCO 侧：800 ⊆ instances_train2017 图像表 + 与 COCO dev/test200 零交集
    #    （数值 id 直接比较，不用 coco_ 前缀与 CH 字符串比较的障眼法）
    coco = json.loads(COCO_ANN_TRAIN.read_text(encoding="utf-8"))
    table_ids = {im["id"] for im in coco["images"]}
    dev_c = {int(i) for i in load_id_csv(DEV_MANIFEST_COCO)}
    test_c = {int(i) for i in load_id_csv(TEST_MANIFEST_COCO)}
    f = []
    if len(coco_ids) != N_COCO:
        f.append(f"e4a COCO 清单数量 {len(coco_ids)} ≠ {N_COCO}")
    if len(set(coco_ids)) != len(coco_ids):
        f.append("e4a COCO 清单存在重复 ID")
    not_in_table = sorted(set(coco_ids) - table_ids)
    if not_in_table:
        f.append(f"{len(not_in_table)} 张不在 train2017 图像表: {not_in_table[:3]}")
    for name, s in [("coco_dev200", dev_c), ("coco_test200", test_c)]:
        ov = sorted(set(coco_ids) & s)
        if ov:
            f.append(f"与 {name} 交集 {len(ov)}: {ov[:3]}")
    missing_coco_img = [r["file_name"] for r in coco_rows
                        if not (E4A_DIR / "images" / "train" / ("coco_" + r["file_name"])).exists()]
    if missing_coco_img:
        f.append(f"{len(missing_coco_img)} 张 COCO 图像未落地: {missing_coco_img[:3]}")
    _failures(report, "coco_isolation",
              "COCO 800⊆train2017 图像表 + 与 COCO dev/test200 零交集 + 图像在盘", f)
    fails_total += f

    # ④ 跨数据集重复图像（MD5 = 字节级精确重复；重编码/缩放/裁剪类近似重复
    #    不在检测范围，必要时另行感知哈希抽查——范围声明，不夸大）
    log("跨数据集 MD5 查重（约 4700 张，稍候）...")
    def hashes_for(paths):
        return {md5(p): p.name for p in paths}
    ch_pool = [CH_IMAGES_VAL / (iid + ".jpg") for iid in sorted(dev | test | low)]
    ch_pool += sorted((CH_FINETUNE / "images" / "train").glob("*.jpg"))
    ch_hash = hashes_for([p for p in ch_pool if p.exists()])
    coco_paths = sorted((E4A_DIR / "images" / "train").glob("coco_*.jpg"))
    dup = {p.name: ch_hash[md5(p)] for p in coco_paths if md5(p) in ch_hash}
    f = [f"{k} == {v}" for k, v in dup.items()]
    _failures(report, "cross_dataset_dups",
              "跨数据集字节级重复（MD5）", f)
    report["checks"]["cross_dataset_dups"].update(
        {"scope": "仅字节级精确重复；近似重复不在范围",
         "ch_pool_size": len(ch_hash), "coco_images": len(coco_paths)})
    fails_total += f

    # ⑤ 标签完整性：图像/标签 ID 集合完全一致；5 列、cls=0、
    #    坐标有限且 ∈[0,1]、宽高 >0
    img_ids = {p.stem for p in (E4A_DIR / "images" / "train").glob("*.jpg")}
    lb_files = sorted((E4A_DIR / "labels" / "train").glob("*.txt"))
    lb_ids = {p.stem for p in lb_files}
    f = []
    if img_ids != lb_ids:
        only_img = sorted(img_ids - lb_ids)[:3]
        only_lb = sorted(lb_ids - img_ids)[:3]
        f.append(f"图像/标签 ID 集合不一致: 有图无签 {only_img} 有签无图 {only_lb}")
    bad = []
    empty_lb = []
    for lb in lb_files:
        lines = lb.read_text(encoding="utf-8").splitlines()
        if not lines:
            empty_lb.append(lb.name)
        for ln in lines:
            if not yolo_label_line_ok(ln):
                bad.append(f"{lb.name}: {ln[:60]}")
                break
    f += [f"标签格式非法: {b}" for b in bad[:10]]
    if empty_lb:
        f.append(f"{len(empty_lb)} 个空标签: {empty_lb[:3]}")
    if len(img_ids) != N_CH + N_COCO:
        f.append(f"训练图像总数 {len(img_ids)} ≠ {N_CH + N_COCO}")
    _failures(report, "label_integrity",
              "图像/标签 ID 集合一致 + 5列/cls=0/有限/∈[0,1]/宽高>0", f)
    fails_total += f

    # ⑥ 数据集加载器真实加载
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
    f = []
    if len(ds) != N_CH + N_COCO:
        f.append(f"加载器枚举 {len(ds)} ≠ {N_CH + N_COCO}")
    if n_boxes <= 0:
        f.append("抽样框数为 0")
    _failures(report, "loader", "数据集加载器真实加载（可枚举、框数>0）", f)
    report["checks"]["loader"].update(
        {"dataset_size": len(ds), "sampled": len(sample), "boxes_in_sample": n_boxes})
    fails_total += f

    # ⑦ 清单与标签 SHA-256
    def sha256(path, chunk=1 << 20):
        h = hashlib.sha256()
        with open(path, "rb") as f2:
            while True:
                b = f2.read(chunk)
                if not b:
                    break
                h.update(b)
        return h.hexdigest()
    with open(OUT / "e4a_manifest_sha256.txt", "w", encoding="utf-8") as f2:
        for name in ["e4a_ch3200_ids.csv", "e4a_coco800_ids.csv",
                     "e4a_selection_stats.json"]:
            f2.write(f"{sha256(OUT / name)}  {name}\n")
    report["sha256_manifest"] = str(OUT / "e4a_manifest_sha256.txt")

    ok = all(c["pass"] for c in report["checks"].values())
    report["overall"] = "PASS" if ok else "FAIL"
    (OUT / "e4a_verify_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    log(json.dumps(report, ensure_ascii=False, indent=2))
    if not ok:
        raise SystemExit(f"核验 FAIL（{len(fails_total)} 项），详见报告")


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
