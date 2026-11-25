# -*- coding: utf-8 -*-
"""E1 暗光增强：在线低照度模拟（E2结果复审 二.2 条件式批准）。

唯一自变量：训练集图像在送入检测头前叠加低照度退化（E0 其余配置全部冻结）。
设计目标（可核验、可手算复核）：
- 触发概率 p=0.5（按图像，与 E2 同机制）；
- **Gamma 暗化**：对归一化像素做幂变换 out = 255·(v/255)^gamma，gamma ∈ [1.5, 2.5]
  （gamma > 1 → 暗化，gamma < 1 才是增亮，方向已核验）；
- **亮度衰减 40–70%**：gamma 后再乘保留系数 factor ∈ [0.3, 0.6]
  （"衰减 40–70%" 按"减少 40–70%"解释，即保留 30–60%；若复审另有口径可单点调整）；
- **高斯噪声**：σ ∈ [3, 12]（暗光成像噪声随增益上升）；
- **像素截断**：全程 float32 运算，输出前 clip 到 [0, 255] 再转 uint8（禁止负值/溢出回绕）；
- **标注不变性**：只替换 labels["img"]，bboxes/segments/cls 一概不碰
  （照度退化不改变目标几何与可见性标注）；
- 随机性：所有参数经 self.rng 抽取；numpy 噪声用 rng 派生的独立种子生成
  （逐像素 rng.gauss 过慢）；worker 进程首调按 f"{seed}:{pid}" 重播种
  （与 occlusion_aug.py 同一整改机制）；支持 counter_log_path 计数审计；
- close_mosaic 免疫：经 attach_augmentation 挂载（occlusion_aug.py），
  重建变换链后仍保留。

与训练框架集成：
    from lowlight_aug import build_e1_trainer
    trainer, aug = build_e1_trainer(overrides={...}, aug_kwargs={...})
单独验证：.venv/Scripts/python.exe scripts/lowlight_aug.py --n 8
"""
import argparse
import csv
import json
import random
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "outputs" / "exp_rq1_lowlight" / "e1_lowlight_probe"


class LowLightAugment:
    """可计数的在线低照度退化增强（标注不变，仅替换图像）。"""

    def __init__(self, p=0.5, gamma_range=(1.5, 2.5), brightness_keep=(0.3, 0.6),
                 noise_sigma=(3.0, 12.0), seed=42, counter_log_path=None):
        self.p = p
        self.gamma_range = tuple(gamma_range)
        self.brightness_keep = tuple(brightness_keep)
        self.noise_sigma = tuple(noise_sigma)
        self._base_seed = seed
        self.rng = random.Random(seed)
        import os
        self._owner_pid = os.getpid()
        self._pid_seeded = None
        self.counters = {"images_seen": 0, "images_triggered": 0}
        self.params_log = []  # 最近 N 次触发参数（审计用，含 gamma/factor/sigma）
        self.counter_log_path = Path(counter_log_path) if counter_log_path else None

    def _reseed_if_new_pid(self, pid=None):
        """与 OcclusionAugment._reseed_if_new_pid 同一机制：worker 差异化重播种。"""
        import os
        pid = os.getpid() if pid is None else pid
        if pid == self._owner_pid:
            return
        if self._pid_seeded != pid:
            self.rng = random.Random(f"{self._base_seed}:{pid}")
            self._pid_seeded = pid

    def _log_call(self, triggered, params=None):
        if params is not None:
            self.params_log.append(params)
            if len(self.params_log) > 200:
                self.params_log = self.params_log[-200:]
        if not self.counter_log_path:
            return
        try:
            import os
            new = not self.counter_log_path.exists()
            with open(self.counter_log_path, "a", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                if new:
                    w.writerow(["pid", "images_seen", "images_triggered"])
                w.writerow([os.getpid(), self.counters["images_seen"],
                            self.counters["images_triggered"]])
        except OSError:
            pass

    def __call__(self, labels):
        """labels: ultralytics 格式 dict；只替换 labels['img']，标注不动。"""
        self._reseed_if_new_pid()
        self.counters["images_seen"] += 1
        if self.rng.random() >= self.p:
            self._log_call(False)
            return labels
        img = labels["img"]
        gamma = self.rng.uniform(*self.gamma_range)
        factor = self.rng.uniform(*self.brightness_keep)
        sigma = self.rng.uniform(*self.noise_sigma)
        np_seed = self.rng.randrange(2 ** 31)

        out = img.astype(np.float32) / 255.0
        out = 255.0 * np.power(out, gamma)     # gamma 暗化（>1 作用于归一化像素）
        out = out * factor                      # 亮度衰减 40–70%（保留 30–60%）
        out = out + np.random.default_rng(np_seed).normal(0.0, sigma, out.shape)
        np.clip(out, 0.0, 255.0, out=out)       # 像素截断
        labels["img"] = out.astype(np.uint8)

        self.counters["images_triggered"] += 1
        self._log_call(True, {"gamma": round(gamma, 4), "keep": round(factor, 4),
                              "sigma": round(sigma, 3)})
        return labels


def build_e1_trainer(overrides=None, aug_kwargs=None):
    """返回插入 LowLightAugment 的 DetectionTrainer 子类实例（E1 训练入口）。

    与 build_e2_trainer 结构一致；增强经 attach_augmentation 挂载，
    close_mosaic 重建变换链后仍保留（E2 教训）。
    """
    from ultralytics.models.yolo.detect import DetectionTrainer
    from occlusion_aug import attach_augmentation

    aug = LowLightAugment(**(aug_kwargs or {}))

    class E1Trainer(DetectionTrainer):
        def build_dataset(self, img_path, mode="train", batch=None):
            ds = super().build_dataset(img_path, mode=mode, batch=batch)
            if mode == "train":
                attach_augmentation(ds, aug)
            return ds

    return E1Trainer(overrides=overrides or {}), aug


def run_probe(n=8, seed=0):
    """在真实训练数据上跑 n 次增强：触发统计 + 增强前后成对样本 + 参数分布。"""
    import cv2
    from ultralytics.cfg import get_cfg
    from ultralytics.data import build_yolo_dataset
    from ultralytics.data.utils import check_det_dataset
    from ultralytics.utils import DEFAULT_CFG

    yaml_path = REPO.parent / "datasets" / "crowdhuman_finetune" / "dataset.yaml"
    cfg = get_cfg(DEFAULT_CFG)
    cfg.imgsz = 1280
    data = check_det_dataset(str(yaml_path))
    ds = build_yolo_dataset(cfg, data["train"], 16, data, mode="train")

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "before_after").mkdir(exist_ok=True)
    rng = random.Random(seed)
    aug = LowLightAugment(seed=seed)
    idxs = rng.sample(range(len(ds)), min(n, len(ds)))
    for i in idxs:
        raw = ds.get_image_and_label(i)
        img_before = raw["img"].copy()
        after = dict(raw)
        after["img"] = raw["img"].copy()
        item = aug(after)
        mean_before = float(img_before.mean())
        mean_after = float(item["img"].mean())
        cv2.imwrite(str(OUT / "before_after" / f"{i:05d}_before.jpg"), img_before)
        cv2.imwrite(str(OUT / "before_after" / f"{i:05d}_after.jpg"), item["img"])
        print(f"[{i}] 亮度 {mean_before:.1f} -> {mean_after:.1f} "
              f"(ratio={mean_after / max(mean_before, 1):.3f})")
    stats = dict(aug.counters)
    stats["trigger_rate"] = round(stats["images_triggered"] / max(stats["images_seen"], 1), 4)
    stats["params_sample"] = aug.params_log[:10]
    (OUT / "trigger_stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    print(f"输出: {OUT}/trigger_stats.json, before_after/")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=8)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()
    run_probe(n=args.n, seed=args.seed)
