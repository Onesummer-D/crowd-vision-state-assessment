# -*- coding: utf-8 -*-
"""E2 遮挡增强：受控局部遮挡模拟（第三轮复审 2.3 / 三.E2 整改）。

背景：实测 ultralytics 8.4.150 的 copy_paste 对纯框标注**不生效**
（labels['segments'] 为空 → apply_image 的 drawContours 空转，探针证据见
outputs/exp_rq1_data_prep/copypaste_probe.json）。E2 改用本模块的在线遮挡增强，
保持与 E0 完全相同的训练样本数与优化步数（只改变增强这一个自变量）。

遮挡规则（可验证、可手算复核）：
- 触发概率 p（默认 0.5，按图像）；触发时放置 K 个遮挡块（默认 1–4）。
- 位置：70% 概率"贴人"——遮挡块中心落在随机 person 框内（保证遮挡发生在人身上）；
  30% 概率全图随机（模拟环境中遮挡物）。
- 遮挡块：边长为图像短边 8%–25% 的矩形，颜色取自图像自身像素均值±噪声
  （近似"被人/物挡住"而非纯黑块，避免引入域偏移）。
- 标注保留规则：遮挡块不改变任何框坐标；若某框被遮挡面积 >70%（可见 <30%），
  删除该框并计数（该人近似不可见，保留框只会教模型 hallucinate）。
- 全程计数：触发次数、贴人次数、删框数，供训练日志审计。

与训练框架的集成：
    from occlusion_aug import OcclusionAugment, build_e2_trainer
    trainer = build_e2_trainer(overrides={...})   # DetectionTrainer 子类，插到变换链最前

单独验证（不训练）：
    .venv/Scripts/python.exe scripts/occlusion_aug.py --n 32
输出 outputs/exp_rq1_data_prep/e2_occlusion_probe/：
    trigger_stats.json、before_after/（增强前后成对样本，框叠加显示）
"""
import argparse
import json
import random
from pathlib import Path

import cv2
import numpy as np

REPO = Path(__file__).resolve().parent.parent
DATA = REPO.parent / "data"
OUT = REPO / "outputs" / "exp_rq1_data_prep" / "e2_occlusion_probe"


class OcclusionAugment:
    """可计数的受控局部遮挡增强（bbox 感知，标注保留规则见模块 docstring）。"""

    def __init__(self, p=0.5, n_min=1, n_max=4, person_centered_prob=0.7,
                 size_frac=(0.08, 0.25), drop_visible_thresh=0.3, seed=None):
        self.p = p
        self.n_min, self.n_max = n_min, n_max
        self.person_centered_prob = person_centered_prob
        self.size_frac = size_frac
        self.drop_visible_thresh = drop_visible_thresh
        self.rng = random.Random(seed)
        self.counters = {"images_seen": 0, "images_triggered": 0,
                         "person_centered": 0, "boxes_dropped": 0, "occluders_placed": 0}

    def __call__(self, labels):
        """labels: ultralytics 格式 dict（img, cls, bboxes(xyxy, denormalized 或 normalized+shape)）。"""
        self.counters["images_seen"] += 1
        if self.rng.random() >= self.p:
            return labels
        img = labels["img"]
        h, w = img.shape[:2]
        inst = labels.get("instances")
        boxes = inst.bboxes.astype(float) if inst is not None else np.zeros((0, 4))
        if getattr(inst, "normalized", False) if inst is not None else False:
            boxes = boxes * np.array([w, h, w, h])

        self.counters["images_triggered"] += 1
        n_occ = self.rng.randint(self.n_min, self.n_max)
        occ_rects = []
        for _ in range(n_occ):
            side = int(self.rng.uniform(*self.size_frac) * min(w, h))
            if boxes.shape[0] and self.rng.random() < self.person_centered_prob:
                b = boxes[self.rng.randrange(boxes.shape[0])]
                cx = self.rng.uniform(b[0], b[2])
                cy = self.rng.uniform(b[1], b[3])
                self.counters["person_centered"] += 1
            else:
                cx, cy = self.rng.uniform(0, w), self.rng.uniform(0, h)
            x1, y1 = int(cx - side / 2), int(cy - side / 2)
            x2, y2 = x1 + side, y1 + side
            occ_rects.append((max(x1, 0), max(y1, 0), min(x2, w), min(y2, h)))
            # 颜色：图像局部均值 ± 噪声（近似真实遮挡物）
            patch = img[max(y1, 0):min(y2, h), max(x1, 0):min(x2, w)]
            if patch.size:
                color = patch.reshape(-1, 3).mean(0) + np.random.uniform(-30, 30, 3)
                cv2.rectangle(img, (max(x1, 0), max(y1, 0)), (min(x2, w) - 1, min(y2, h) - 1),
                              tuple(int(c) for c in color), thickness=-1)
            self.counters["occluders_placed"] += 1
        labels["img"] = img

        # 标注保留规则：可见比例 < drop_visible_thresh 的框删除
        if inst is not None and len(boxes):
            area = np.maximum(boxes[:, 2] - boxes[:, 0], 1) * np.maximum(boxes[:, 3] - boxes[:, 1], 1)
            covered = np.zeros(len(boxes))
            for (ox1, oy1, ox2, oy2) in occ_rects:
                ix1 = np.maximum(boxes[:, 0], ox1)
                iy1 = np.maximum(boxes[:, 1], oy1)
                ix2 = np.minimum(boxes[:, 2], ox2)
                iy2 = np.minimum(boxes[:, 3], oy2)
                covered += np.maximum(ix2 - ix1, 0) * np.maximum(iy2 - iy1, 0)
            keep = (covered / area) <= (1 - self.drop_visible_thresh)
            self.counters["boxes_dropped"] += int((~keep).sum())
            if (~keep).any():
                idx = np.where(keep)[0]
                inst._bboxes.bboxes = inst.bboxes[idx]
                if getattr(inst, "cls", None) is not None:
                    inst.cls = inst.cls[idx]
                labels["cls"] = labels["cls"][idx] if len(labels.get("cls", [])) else labels["cls"]
        return labels


def build_e2_trainer(overrides=None, aug_kwargs=None):
    """返回插入 OcclusionAugment 的 DetectionTrainer 子类实例（E2 训练入口）。"""
    from ultralytics.models.yolo.detect import DetectionTrainer

    aug = OcclusionAugment(**(aug_kwargs or {}))

    class E2Trainer(DetectionTrainer):
        def build_dataset(self, img_path, mode="train", batch=None):
            ds = super().build_dataset(img_path, mode=mode, batch=batch)
            if mode == "train":
                ds.transforms.transforms.insert(0, aug)  # 变换链最前，先于 mosaic
            return ds

    return E2Trainer(overrides=overrides or {}), aug


def run_probe(n=32, seed=0):
    """在真实训练数据上运行遮挡增强，输出触发统计与增强前后成对样本。"""
    from ultralytics.cfg import get_cfg
    from ultralytics.data import build_yolo_dataset
    from ultralytics.data.utils import check_det_dataset
    from ultralytics.utils import DEFAULT_CFG

    yaml_path = DATA.parent / "datasets" / "crowdhuman_finetune" / "dataset.yaml"
    cfg = get_cfg(DEFAULT_CFG)
    cfg.imgsz = 1280
    data = check_det_dataset(str(yaml_path))
    ds = build_yolo_dataset(cfg, data["train"], 16, data, mode="train")

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "before_after").mkdir(exist_ok=True)
    rng = random.Random(seed)
    aug = OcclusionAugment(seed=seed)
    shown = 0
    idxs = rng.sample(range(len(ds)), min(n, len(ds)))
    for i in idxs:
        item_before = ds[int(i)]
        # 重新取一次以拿到未增强原图（transforms 每次随机），用同索引原数据重绘
        raw = ds.get_image_and_label(i)
        img0 = raw["img"].copy()
        item_after = aug(dict(raw))
        if shown < 8:
            for tag, im, lb in (("before", img0, raw), ("after", item_after["img"], item_after)):
                vis = im.copy()
                h, w = vis.shape[:2]
                inst = lb.get("instances")
                if inst is not None:
                    boxes = inst.bboxes.astype(float)
                    if getattr(inst, "normalized", False):
                        boxes = boxes * np.array([w, h, w, h])
                    for b in boxes:
                        cv2.rectangle(vis, (int(b[0]), int(b[1])), (int(b[2]), int(b[3])), (0, 255, 0), 2)
                cv2.imwrite(str(OUT / "before_after" / f"{tag}_{i:05d}.jpg"), vis)
            shown += 1
    stats = dict(aug.counters)
    stats["trigger_rate"] = round(stats["images_triggered"] / max(stats["images_seen"], 1), 4)
    (OUT / "trigger_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    print(f"输出: {OUT}/trigger_stats.json, before_after/")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=32, help="探针样本数")
    args = ap.parse_args()
    run_probe(n=args.n)
