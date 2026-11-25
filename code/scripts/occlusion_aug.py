# -*- coding: utf-8 -*-
"""E2 遮挡增强：受控局部遮挡模拟（第四轮复审 3.2/3.3 整改版）。

背景：ultralytics 8.4.150 的 copy_paste 对纯框标注不生效（探针证据
outputs/exp_rq1_data_prep/copypaste_probe.json）。E2 改用本模块的在线遮挡增强，
保持与 E0 完全相同的训练样本数与优化步数（只改变增强这一个自变量）。

遮挡规则（可验证、可手算复核）：
- 触发概率 p（默认 0.5，按图像）；触发时放置 K 个遮挡块（默认 1–4），随机种子固定。
- 位置：70% 概率"贴人"（遮挡块中心落在随机 person 框内），30% 全图随机。
- 遮挡块：边长为图像短边 8%–25% 的矩形，颜色取图像局部均值±噪声（避免纯黑块引入域偏移）。
- 标注保留规则：遮挡块不改变框坐标；某框被遮挡**并集面积**占比 >(1-thresh)
  （默认可见 <30%）时删除该框并计数。
- 全程计数：触发/贴人/删框/遮挡块数，供审计。

E0结果复审整改（2026-11-25，条件式放行前置①②）：
- bbox 格式改用**框架可验证接口**读取：8.4.150 中 `inst.bbox_format` 不存在（构造时
  被消费进内部 `_bboxes`），labels 字典的 `bbox_format`/`normalized` 键在
  `update_labels_info` 阶段被 pop——旧 `getattr(inst,'bbox_format')` 恒为 None、
  回退默认 'xyxy'，与真实输入（xywh+归一化）不符，几何计算全部错位。
  现用 `convert_bbox("xyxy") + denormalize(w,h)` 在**深拷贝探针对象**上转绝对 xyxy
  （不改动原 inst 表示，下游 Mosaic/Format 不受影响）；写回仅做行筛选（表示无关）。
- 删框同步过滤 `inst.segments`（若有），保持 bboxes/cls/segments 行对齐。
- 支持 `counter_log_path`：每次调用向 CSV 追加 (pid, seen, triggered)，
  供 workers=2 多进程短程验证做计数审计（Windows spawn 各 worker 计数器独立）。
- 图像复制后修改；探针/调用方负责 instances 深拷贝（见 run_probe）。

与训练框架集成：
    from occlusion_aug import build_e2_trainer
    trainer, aug = build_e2_trainer(overrides={...})   # 插入变换链最前
单独验证：.venv/Scripts/python.exe scripts/occlusion_aug.py --n 32
"""
import argparse
import copy
import csv
import json
import random
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
DATA = REPO.parent / "data"
OUT = REPO / "outputs" / "exp_rq1_data_prep" / "e2_occlusion_probe"


# ---------- 纯函数（可单测，numpy only） ----------

def to_abs_xyxy(bboxes, fmt="xyxy", normalized=False, img_wh=(1, 1)):
    """任意格式框 → 绝对 xyxy。fmt: 'xywh'（中心点式，ultralytics 约定）或 'xyxy'。"""
    b = np.asarray(bboxes, dtype=float).reshape(-1, 4)
    if fmt == "xywh":
        x, y, w, h = b.T
        b = np.stack([x - w / 2, y - h / 2, x + w / 2, y + h / 2], axis=1)
    elif fmt != "xyxy":
        raise ValueError(f"未知 bbox 格式: {fmt}")
    if normalized:
        w, h = img_wh
        b = b * np.array([w, h, w, h], dtype=float)
    return b


def union_covered_fraction(boxes_abs_xyxy, occ_rects, img_wh):
    """各框被遮挡区域**并集**覆盖的面积占比（第四轮复审 3.3）。

    boxes_abs_xyxy: (N,4) 绝对 xyxy；occ_rects: [(x1,y1,x2,y2), ...]；
    返回 (N,) 占比 ∈ [0,1]。用像素掩码取并集，遮挡块重叠不重复计。
    """
    w, h = img_wh
    mask = np.zeros((max(h, 1), max(w, 1)), dtype=bool)
    for (x1, y1, x2, y2) in occ_rects:
        mask[max(int(y1), 0):min(int(y2), h), max(int(x1), 0):min(int(x2), w)] = True
    out = np.zeros(len(boxes_abs_xyxy))
    for i, (bx1, by1, bx2, by2) in enumerate(boxes_abs_xyxy):
        area = (bx2 - bx1) * (by2 - by1)
        if area <= 0:
            continue
        x1, y1 = max(int(bx1), 0), max(int(by1), 0)
        x2, y2 = min(int(np.ceil(bx2)), w), min(int(np.ceil(by2)), h)
        if x2 <= x1 or y2 <= y1:
            continue
        out[i] = mask[y1:y2, x1:x2].sum() / area
    return out


class OcclusionAugment:
    """可计数的受控局部遮挡增强（bbox 格式自适应，标注保留规则见模块 docstring）。"""

    def __init__(self, p=0.5, n_min=1, n_max=4, person_centered_prob=0.7,
                 size_frac=(0.08, 0.25), drop_visible_thresh=0.3, seed=42,
                 counter_log_path=None):
        self.p = p
        self.n_min, self.n_max = n_min, n_max
        self.person_centered_prob = person_centered_prob
        self.size_frac = size_frac
        self.drop_visible_thresh = drop_visible_thresh
        self._base_seed = seed
        self.rng = random.Random(seed)
        import os
        self._owner_pid = os.getpid()
        self._pid_seeded = None
        self.counters = {"images_seen": 0, "images_triggered": 0,
                         "person_centered": 0, "boxes_dropped": 0, "occluders_placed": 0}
        # 多进程计数审计：每次调用追加一行 (pid, seen, triggered)
        self.counter_log_path = Path(counter_log_path) if counter_log_path else None

    def _reseed_if_new_pid(self, pid=None):
        """worker RNG 差异化（E2结果复审整改）。

        Windows spawn 下每个 DataLoader worker 反序列化得到的是同一 seed 的
        rng 副本——两个 worker 的随机序列完全相同，增强决策跨 worker 相关。
        worker 进程首次调用时用 f"{base_seed}:{pid}" 重播种，保证不同进程之间
        随机流相互独立；同一进程内跨 epoch 不重播种，保持序列确定性。
        创建者进程（owner pid）不重播种，保持原 Random(seed) 流不变，
        兼容既有单进程/探针行为。
        """
        import os
        pid = os.getpid() if pid is None else pid
        if pid == self._owner_pid:
            return
        if self._pid_seeded != pid:
            self.rng = random.Random(f"{self._base_seed}:{pid}")
            self._pid_seeded = pid

    def _log_call(self, triggered):
        if not self.counter_log_path:
            return
        try:
            new = not self.counter_log_path.exists()
            import os
            with open(self.counter_log_path, "a", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                if new:
                    w.writerow(["pid", "images_seen", "images_triggered"])
                w.writerow([os.getpid(), self.counters["images_seen"],
                            self.counters["images_triggered"]])
        except OSError:
            pass

    @staticmethod
    def abs_boxes(inst, img_wh):
        """框架可验证的绝对 xyxy 读取（8.4.150 真实 Instances 对象）。

        在**深拷贝**上用 convert_bbox('xyxy') + denormalize 转换——不用任何
        getattr 猜测格式；原 inst 保持原生表示（xywh+归一化）不被触碰。
        """
        probe = copy.deepcopy(inst)
        w, h = img_wh
        probe.convert_bbox("xyxy")
        probe.denormalize(w, h)
        return np.asarray(probe.bboxes, dtype=float).reshape(-1, 4)

    def _get_abs_boxes(self, labels, img_wh):
        inst = labels.get("instances")
        if inst is None or not len(inst.bboxes):
            return None, None
        return inst, self.abs_boxes(inst, img_wh)

    def __call__(self, labels):
        """labels: ultralytics 格式 dict。不修改传入图像（内部复制）。"""
        self._reseed_if_new_pid()
        self.counters["images_seen"] += 1
        if self.rng.random() >= self.p:
            self._log_call(False)
            return labels
        import cv2
        img = labels["img"].copy()   # 浅拷贝防护：不修改原图（第四轮复审 3.3 末条）
        h, w = img.shape[:2]
        inst, boxes = self._get_abs_boxes(labels, (w, h))

        self.counters["images_triggered"] += 1
        n_occ = self.rng.randint(self.n_min, self.n_max)
        occ_rects = []
        for _ in range(n_occ):
            side = int(self.rng.uniform(*self.size_frac) * min(w, h))
            if boxes is not None and len(boxes) and self.rng.random() < self.person_centered_prob:
                b = boxes[self.rng.randrange(len(boxes))]
                cx = self.rng.uniform(b[0], b[2])
                cy = self.rng.uniform(b[1], b[3])
                self.counters["person_centered"] += 1
            else:
                cx, cy = self.rng.uniform(0, w), self.rng.uniform(0, h)
            x1, y1 = int(cx - side / 2), int(cy - side / 2)
            x2, y2 = x1 + side, y1 + side
            rx1, ry1, rx2, ry2 = max(x1, 0), max(y1, 0), min(x2, w), min(y2, h)
            occ_rects.append((rx1, ry1, rx2, ry2))
            patch = img[ry1:ry2, rx1:rx2]
            if patch.size:
                jitter = np.array([self.rng.uniform(-30, 30) for _ in range(3)])
                color = patch.reshape(-1, 3).mean(0) + jitter
                cv2.rectangle(img, (rx1, ry1), (rx2 - 1, ry2 - 1),
                              tuple(int(c) for c in color), thickness=-1)
            self.counters["occluders_placed"] += 1
        labels["img"] = img

        # 标注保留规则：可见比例 = 1 - 并集遮挡占比
        if boxes is not None and len(boxes):
            covered = union_covered_fraction(boxes, occ_rects, (w, h))
            keep = (1.0 - covered) > self.drop_visible_thresh
            self.counters["boxes_dropped"] += int((~keep).sum())
            if (~keep).any():
                self._drop(inst, keep)
                if labels.get("cls") is not None and len(labels["cls"]):
                    labels["cls"] = labels["cls"][np.where(keep)[0]]
        self._log_call(True)
        return labels

    @staticmethod
    def _drop(inst, keep):
        idx = np.where(keep)[0]
        inst._bboxes.bboxes = inst.bboxes[idx]
        if getattr(inst, "cls", None) is not None:
            inst.cls = inst.cls[idx]
        if getattr(inst, "segments", None) is not None and len(inst.segments) == len(keep):
            inst.segments = inst.segments[idx]
        if getattr(inst, "id", None) is not None:
            inst.id = None


class _BuildTransformsWithAug:
    """attach_augmentation 的可 pickle 包装（Windows spawn 兼容）。

    不能定义成闭包：DataLoader 把 dataset 序列化到 worker 进程时，
    函数内闭包无法 pickle（实测 AttributeError: Can't get local object）。
    模块级类的实例含 orig_build（bound method，可 pickle）与 aug（模块级类，
    可 pickle），worker 反序列化后行为一致。
    """

    def __init__(self, orig_build, aug):
        self._orig_build = orig_build
        self._aug = aug

    def __call__(self, hyp=None):
        transforms = self._orig_build(hyp)
        if self._aug not in transforms.transforms:
            transforms.transforms.insert(0, self._aug)  # 变换链最前，先于 mosaic
        return transforms


def attach_augmentation(ds, aug):
    """把增强挂到训练数据集上，使 close_mosaic 重建变换链后增强仍然保留。

    ultralytics 8.4.150：epoch == epochs - close_mosaic 时框架调用
    dataset.close_mosaic(hyp)，其实现是 self.transforms = self.build_transforms(hyp)
    整体重建变换链（data/dataset.py）。若只在 build_dataset 阶段 insert 一次，
    重建后自定义增强即从链上丢失。E2 实际运行日志证实该缺陷：30 epoch 训练、
    close_mosaic=10 时增强仅在前 20 epoch 生效（80064 次调用 ≈ 20×4000）。

    本函数包装**实例**的 build_transforms：每次重建后自动重新 insert 增强，
    对重建路径免疫；同时处理当前已构建的变换链。E1 等其他增强复用本函数。
    """
    ds.build_transforms = _BuildTransformsWithAug(ds.build_transforms, aug)
    if aug not in ds.transforms.transforms:
        ds.transforms.transforms.insert(0, aug)
    return ds


def build_e2_trainer(overrides=None, aug_kwargs=None):
    """返回插入 OcclusionAugment 的 DetectionTrainer 子类实例（E2 训练入口）。

    计数器在 Windows spawn 多进程下为各 worker 副本；审计计数请用 workers=0
    短跑或读取 counter_log（多进程追加，见 OcclusionAugment._log_call）。
    """
    from ultralytics.models.yolo.detect import DetectionTrainer

    aug = OcclusionAugment(**(aug_kwargs or {}))

    class E2Trainer(DetectionTrainer):
        def build_dataset(self, img_path, mode="train", batch=None):
            ds = super().build_dataset(img_path, mode=mode, batch=batch)
            if mode == "train":
                attach_augmentation(ds, aug)
            return ds

    return E2Trainer(overrides=overrides or {}), aug


def run_probe(n=32, seed=0):
    """在真实训练数据上运行遮挡增强：触发统计 + 增强前后成对样本（独立复制，互不污染）。"""
    from ultralytics.cfg import get_cfg
    from ultralytics.data import build_yolo_dataset
    from ultralytics.data.utils import check_det_dataset
    from ultralytics.utils import DEFAULT_CFG
    import cv2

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
    contaminated = 0
    for i in idxs:
        raw = ds.get_image_and_label(i)
        img_before = raw["img"]
        inst_before = copy.deepcopy(raw["instances"])
        n_boxes_before = len(raw["instances"].bboxes)
        # 独立复制后再增强（第四轮复审：禁止浅拷贝污染 before 记录）
        after_labels = dict(raw)
        after_labels["img"] = img_before.copy()
        after_labels["instances"] = copy.deepcopy(raw["instances"])
        if after_labels.get("cls") is not None and len(after_labels["cls"]):
            after_labels["cls"] = after_labels["cls"].copy()
        item_after = aug(after_labels)
        if shown < 8:
            if not np.array_equal(img_before, raw["img"]) or \
               len(raw["instances"].bboxes) != n_boxes_before or \
               not np.array_equal(inst_before.bboxes, raw["instances"].bboxes):
                contaminated += 1
            for tag, im, inst in (("before", img_before, inst_before),
                                  ("after", item_after["img"], item_after["instances"])):
                vis = im.copy()
                h, w = vis.shape[:2]
                if inst is not None and len(inst.bboxes):
                    boxes = OcclusionAugment.abs_boxes(inst, (w, h))  # 框架接口读绝对 xyxy
                    for b in boxes:
                        cv2.rectangle(vis, (int(b[0]), int(b[1])), (int(b[2]), int(b[3])),
                                      (0, 255, 0), 2)
                cv2.imwrite(str(OUT / "before_after" / f"{tag}_{i:05d}.jpg"), vis)
            shown += 1
    stats = dict(aug.counters)
    stats["trigger_rate"] = round(stats["images_triggered"] / max(stats["images_seen"], 1), 4)
    stats["before_contamination"] = contaminated
    (OUT / "trigger_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    print(f"输出: {OUT}/trigger_stats.json, before_after/")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=32, help="探针样本数")
    args = ap.parse_args()
    run_probe(n=args.n)
