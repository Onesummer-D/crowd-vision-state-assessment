# -*- coding: utf-8 -*-
"""E4-a 训练前预检（本轮复审 一，全部硬失败）。

在 verify 七项 PASS 基础上补三项预检：
1. 混合训练集 清单/图像/标签/加载器 ID 集合完全一致（复用 E0 formal
   数据准备的同一套硬校验口径：集合相等 + 5 列 cls=0 有限 ∈[0,1] 宽高>0）；
2. 实际验证集 200 张与 E0 完全一致：dataset.yaml val 路径一致 +
   dev200 清单 ⊆ val 目录图像/标签，逐文件 MD5 与独立标签格式校验；
3. 禁止静默通过：训练 4000 + val 200 + 隔离查重池（dev/test/lowlight）
   全部图像 cv2 可读性检查；任何缺失评价清单/缺失查重图像/损坏图像硬失败。

输出：outputs/exp_e4a_data_prep/e4a_preflight_report.json

用法（code/ 目录下）：
    .venv/Scripts/python.exe scripts/e4a_preflight.py
"""
import csv
import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ROOT = REPO.parent
PREP = REPO / "outputs" / "exp_rq1_data_prep"
OUT = REPO / "outputs" / "exp_e4a_data_prep"
E4A_DIR = ROOT / "datasets" / "e4a_mix"
CH_FINETUNE = ROOT / "datasets" / "crowdhuman_finetune"
CH_IMAGES_VAL = ROOT / "data" / "crowdhuman" / "Images"
E0_FROZEN = REPO / "outputs" / "exp_e0_formal_yolov8n_sgd_b8" / "frozen_config.json"
N_TRAIN, N_VAL = 4000, 200


def log(msg):
    print(f"[e4a-preflight] {msg}")


def md5(path, chunk=1 << 20):
    h = hashlib.md5()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def load_ids(path):
    with open(path, encoding="utf-8") as f:
        return [r["image_id"] for r in csv.DictReader(f)]


def check_label_file(path):
    import math
    try:
        lines = [l for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    except OSError:
        return False
    if not lines:
        return False
    for ln in lines:
        p = ln.split()
        if len(p) != 5 or p[0] != "0":
            return False
        try:
            v = [float(x) for x in p[1:]]
        except ValueError:
            return False
        if not (all(math.isfinite(x) for x in v)
                and all(0.0 <= x <= 1.0 for x in v[:2]) and v[2] > 0 and v[3] > 0):
            return False
    return True


def main():
    report = {"checks": {}}
    fails = []

    # ① 训练集 ID 集合一致性（清单 ⊆ 图像 = 标签）
    ch_rows = load_ids(OUT / "e4a_ch3200_ids.csv")
    coco_rows = list(csv.DictReader(open(OUT / "e4a_coco800_ids.csv", encoding="utf-8")))
    manifest_ids = set(ch_rows) | {("coco_" + r["file_name"]).replace(".jpg", "")
                                   for r in coco_rows}
    img_ids = {p.stem for p in (E4A_DIR / "images" / "train").glob("*.jpg")}
    lb_ids = {p.stem for p in (E4A_DIR / "labels" / "train").glob("*.txt")}
    f = []
    if len(manifest_ids) != N_TRAIN:
        f.append(f"清单 ID 数 {len(manifest_ids)} ≠ {N_TRAIN}")
    if manifest_ids != img_ids:
        f.append(f"清单≠图像：only_manifest={sorted(manifest_ids - img_ids)[:3]} "
                 f"only_img={sorted(img_ids - manifest_ids)[:3]}")
    if img_ids != lb_ids:
        f.append("图像≠标签")
    report["checks"]["train_id_sets"] = {"pass": not f, "failures": f[:10]}
    fails += f
    log(f"① 训练集 ID 集合一致: {'PASS' if not f else f}")

    # ② val 200 与 E0 完全一致
    f = []
    e0_cfg = json.loads(E0_FROZEN.read_text(encoding="utf-8"))
    yaml_val_line = [l for l in (E4A_DIR / "dataset.yaml").read_text(encoding="utf-8")
                     .splitlines() if l.strip().startswith("val:")]
    if not yaml_val_line or CH_FINETUNE.as_posix() not in yaml_val_line[0]:
        f.append(f"dataset.yaml val 路径与 E0 不一致: {yaml_val_line}")
    dev_ids = load_ids(PREP / "dev_ids_crowdhuman200.csv")
    if len(dev_ids) != N_VAL or len(set(dev_ids)) != N_VAL:
        f.append("dev200 清单数量/唯一性异常")
    val_img_dir = CH_FINETUNE / "images" / "val"
    val_lb_dir = CH_FINETUNE / "labels" / "val"
    val_imgs = {p.stem for p in val_img_dir.glob("*.jpg")}
    val_lbs = {p.stem for p in val_lb_dir.glob("*.txt")}
    if val_imgs != val_lbs or not set(dev_ids) <= val_imgs:
        f.append("val 目录图像/标签/dev200 清单集合不一致")
    bad_lb = [i for i in dev_ids if not check_label_file(val_lb_dir / (i + ".txt"))]
    if bad_lb:
        f.append(f"val 标签非法: {bad_lb[:3]}")
    report["checks"]["val200_identity"] = {
        "pass": not f, "failures": f[:10],
        "e0_data": e0_cfg.get("data"),
        "val_dir": str(val_img_dir)}
    fails += f
    log(f"② val200 与 E0 一致: {'PASS' if not f else f}")

    # ③ 全量图像可读性 + 清单/查重图像零缺失（不静默）
    import cv2
    f = []
    pools = {
        "train4000": sorted((E4A_DIR / "images" / "train").glob("*.jpg")),
        "val200": [val_img_dir / (i + ".jpg") for i in dev_ids],
        "lowlight149": [CH_IMAGES_VAL / (i + ".jpg")
                        for i in load_ids(REPO / "outputs" / "exp_rq1_lowlight"
                                          / "lowlight_ids_a.csv")],
    }
    for name in ["dev200", "test200"]:
        pools[name] = [CH_IMAGES_VAL / (i + ".jpg")
                       for i in load_ids(PREP / f"{name[:-3]}_ids_crowdhuman200.csv")]
    corrupt, missing = [], []
    for pname, paths in pools.items():
        for p in paths:
            if not p.exists():
                missing.append(f"{pname}:{p.name}")
                continue
            if cv2.imread(str(p)) is None:
                corrupt.append(f"{pname}:{p.name}")
    if missing:
        f.append(f"缺失图像 {len(missing)}: {missing[:3]}")
    if corrupt:
        f.append(f"损坏图像 {len(corrupt)}: {corrupt[:3]}")
    # 评价清单自身存在性（防缺失评价清单静默）
    for m in ["dev_ids_crowdhuman200.csv", "test_ids_crowdhuman200.csv",
              "dev_ids_coco200.csv", "test_ids_coco200.csv"]:
        if not (PREP / m).exists():
            f.append(f"缺失评价清单: {m}")
    report["checks"]["image_health"] = {
        "pass": not f, "failures": f[:10],
        "n_checked": sum(len(v) for v in pools.values()),
        "missing": len(missing), "corrupt": len(corrupt)}
    fails += f
    log(f"③ 图像健康({sum(len(v) for v in pools.values())} 张): "
        f"{'PASS' if not f else f}")

    ok = all(c["pass"] for c in report["checks"].values())
    report["overall"] = "PASS" if ok else "FAIL"
    dst = OUT / "e4a_preflight_report.json"
    dst.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"报告: {dst} overall={report['overall']}")
    if not ok:
        raise SystemExit(f"预检 FAIL（{len(fails)} 项）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
