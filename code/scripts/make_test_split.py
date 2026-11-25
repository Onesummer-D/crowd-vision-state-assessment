# -*- coding: utf-8 -*-
"""独立测试集清单生成 + 数据隔离检查（微调数据准备，第二轮复审指令 一.2）。

生成三份互不相交的清单并实际运行交集检查：
- 开发验证集：9 月固定清单（COCO val seed=0 200 张 / CrowdHuman val seed=0 200 张）——只评测不训练
- 独立测试集：COCO val 另抽 200 张（seed=1，与 seed=0 清单不相交）、
  CrowdHuman val 未抽中图像另抽 200 张（seed=1）
- 训练集：CrowdHuman train 抽样清单（见 prepare_finetune_data.py，seed=42）

输出 outputs/exp_rq1_data_prep/：
    test_ids_coco200.csv / test_ids_crowdhuman200.csv / isolation_report.txt
历史清单 outputs/exp_20260918_*_baseline/baseline_ids.csv 只读。

用法（code/ 目录下）:
    .venv/Scripts/python scripts/make_test_split.py
"""
import csv
import json
import random
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DATA = REPO.parent / "data"
OUT = REPO / "outputs" / "exp_rq1_data_prep"
DEV_COCO = REPO / "outputs" / "exp_20260918_coco_baseline" / "baseline_ids.csv"
DEV_CH = REPO / "outputs" / "exp_20260918_crowdhuman_baseline" / "baseline_ids.csv"
TRAIN_LIST = OUT / "train_ids_crowdhuman.csv"   # 由 prepare_finetune_data.py 生成
SEED_TEST = 1
N_TEST = 200


def isolation_verdict(ok: bool, ready: bool) -> str:
    """隔离检查结论（第三轮复审整改：缺清单必须 NOT_READY，禁止默认 PASS）。

    ok: 已载入清单间交集是否全为 0；ready: 必需清单是否齐备。
    """
    if not ready:
        return "NOT_READY: 必需清单缺失，隔离检查未完成，禁止宣称通过"
    if ok:
        return "PASS: 训练/开发/独立测试三清单互不相交（低照度评价集待生成后补查）"
    return "FAIL: 存在交集"


def load_ids(path, col="image_id"):
    with open(path, encoding="utf-8") as f:
        return [r[col] for r in csv.DictReader(f)]


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    report = []

    def log(msg):
        print(msg)
        report.append(msg)

    # ---- COCO 独立测试清单（seed=1，候选池与 9/18 相同：含 person 非 crowd 的 val2017 图）----
    with open(DATA / "coco" / "annotations" / "instances_val2017.json", encoding="utf-8") as f:
        coco = json.load(f)
    person_cat = next(c["id"] for c in coco["categories"] if c["name"] == "person")
    persons_per_img = {}
    for ann in coco["annotations"]:
        if ann["category_id"] == person_cat and ann.get("iscrowd", 0) == 0:
            persons_per_img[ann["image_id"]] = persons_per_img.get(ann["image_id"], 0) + 1
    candidates = sorted(persons_per_img)
    dev_coco = set(int(x) for x in load_ids(DEV_COCO))
    rng = random.Random(SEED_TEST)
    pool = [i for i in candidates if i not in dev_coco]
    test_coco = sorted(rng.sample(pool, N_TEST))
    img_info = {im["id"]: im for im in coco["images"]}
    with open(OUT / "test_ids_coco200.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["image_id", "file_name", "gt_person_count", "role", "seed"])
        for iid in test_coco:
            w.writerow([iid, img_info[iid]["file_name"], persons_per_img[iid], "independent_test", SEED_TEST])
    log(f"COCO 独立测试清单: {N_TEST} 张 (seed={SEED_TEST}, 与 dev 交集 {len(set(test_coco) & dev_coco)})")

    # ---- CrowdHuman 独立测试清单（seed=1，val 中排除 dev 200 张）----
    records = []
    with open(DATA / "crowdhuman" / "annotation_val.odgt", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    records = [r for r in records if len(r.get("gtboxes", [])) >= 1]
    records.sort(key=lambda r: r["ID"])
    dev_ch = set(load_ids(DEV_CH))
    pool_ch = [r["ID"] for r in records if r["ID"] not in dev_ch]
    rng = random.Random(SEED_TEST)
    test_ch = sorted(rng.sample(pool_ch, N_TEST))
    with open(OUT / "test_ids_crowdhuman200.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["image_id", "role", "seed"])
        for iid in test_ch:
            w.writerow([iid, "independent_test", SEED_TEST])
    log(f"CrowdHuman 独立测试清单: {N_TEST} 张 (seed={SEED_TEST}, 与 dev 交集 {len(set(test_ch) & dev_ch)})")

    # ---- 隔离检查（第三轮复审整改：缺清单必须 NOT_READY，禁止默认 PASS）----
    import hashlib

    def sha256_of(path):
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()

    # dev 完整清单副本入本目录，供审查方独立核验交集（历史目录只读不动）
    for src, dst_name in ((DEV_COCO, "dev_ids_coco200.csv"), (DEV_CH, "dev_ids_crowdhuman200.csv")):
        dst = OUT / dst_name
        dst.write_text(Path(src).read_text(encoding="utf-8"), encoding="utf-8")

    ok, ready = True, True
    if TRAIN_LIST.exists():
        train_ids = set(load_ids(TRAIN_LIST))
        inter_dev = train_ids & dev_ch
        inter_test = train_ids & set(test_ch)
        log(f"训练集(CrowdHuman train 抽样) 与 dev 交集: {len(inter_dev)}")
        log(f"训练集(CrowdHuman train 抽样) 与独立测试集交集: {len(inter_test)}")
        if inter_dev or inter_test:
            ok = False
            log("!! 训练集与评测清单存在交集，隔离检查未通过")
    else:
        ready = False
        ok = False
        log(f"!! 训练清单不存在（{TRAIN_LIST.name}），隔离检查无法完成（NOT_READY）")
    inter_dt = dev_ch & set(test_ch)
    log(f"dev 与独立测试集交集: {len(inter_dt)}")
    if inter_dt:
        ok = False

    # 清单 SHA-256 留痕（审查方可独立复算）
    for p in ("dev_ids_coco200.csv", "dev_ids_crowdhuman200.csv",
              "test_ids_coco200.csv", "test_ids_crowdhuman200.csv",
              "train_ids_crowdhuman.csv"):
        f = OUT / p
        if f.exists():
            log(f"sha256({p}) = {sha256_of(f)}")

    # 官方 split 层面声明：CrowdHuman train/val 图像 ID 集合本身应不相交
    train_all = set()
    with open(DATA / "crowdhuman" / "annotation_train.odgt", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                train_all.add(json.loads(line)["ID"])
    split_overlap = train_all & dev_ch
    log(f"CrowdHuman 官方 train 与 val(dev200) ID 交集: {len(split_overlap)}（官方划分应为 0）")
    log(f"COCO 侧未使用 train2017 图像（训练仅 CrowdHuman train），无跨集泄漏面")
    log("注意：低照度评价集尚未生成，本报告仅覆盖训练/开发/独立测试三个数据角色")

    verdict = isolation_verdict(ok, ready)
    log(f"隔离检查结论: {verdict}")
    (OUT / "isolation_report.txt").write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"输出: {OUT}/isolation_report.txt")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
