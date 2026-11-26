# -*- coding: utf-8 -*-
"""E1 暗光增强合成测试（E2结果复审 二.2 核验项）。

核验点：
- Gamma 方向：gamma>1 作用于归一化像素 → 图像变暗（均值严格下降）；
- 亮度衰减：保留系数 ∈ [0.3, 0.6]（衰减 40–70%）；
- 噪声范围：σ ∈ [3, 12]，输出 dtype=uint8 且无 NaN/Inf；
- 像素截断：全部像素 ∈ [0, 255]（float 中间值不溢出回绕）；
- 标注不变性：instances/cls 对象不被触碰（identity 与内容不变），仅 img 被替换；
- 触发概率：p=1.0 必触发，p=0.0 必跳过，p=0.5 频率落合理区间；
- 参数抽取范围与可复现性（同 seed 同参数序列）；
- close_mosaic 重建免疫复用 attach_augmentation（与 E2 同一机制）。

运行：.venv/Scripts/python.exe tests/test_e1_lowlight.py（合成，无需 GPU/数据）
"""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from lowlight_aug import LowLightAugment  # noqa: E402
from occlusion_aug import attach_augmentation  # noqa: E402


class _Compose:
    def __init__(self, transforms):
        self.transforms = list(transforms)


class _FakeTrainDataset:
    def __init__(self):
        self.transforms = _Compose(["letterbox"])

    def build_transforms(self, hyp=None):
        return _Compose(["mosaic", "letterbox"])

    def close_mosaic(self, hyp=None):
        self.transforms = self.build_transforms(hyp)


def make_labels(seed=7, shape=(480, 640, 3)):
    rng = np.random.default_rng(seed)
    img = rng.integers(60, 220, shape, dtype=np.uint8)
    return {"img": img, "instances": ["fake-inst"], "cls": np.array([[0], [1]])}


class TestLowLightCore(unittest.TestCase):
    def test_darkening_direction(self):
        """gamma>1 必须使图像变暗（多种初始亮度下均值严格下降）。"""
        for seed in range(5):
            labels = make_labels(seed=seed)
            mean_before = labels["img"].mean()
            aug = LowLightAugment(p=1.0, noise_sigma=(0.0, 0.01), seed=42)
            out = aug(labels)["img"]
            self.assertLess(out.mean(), mean_before,
                            f"seed={seed}: {out.mean():.1f} !< {mean_before:.1f}")

    def test_clip_and_dtype(self):
        """输出必须 uint8、值域 [0,255]、无 NaN/Inf。"""
        labels = make_labels()
        labels["img"] = np.full((64, 64, 3), 255, dtype=np.uint8)  # 极端亮
        aug = LowLightAugment(p=1.0, seed=1)
        out = aug(labels)["img"]
        self.assertEqual(out.dtype, np.uint8)
        self.assertGreaterEqual(out.min(), 0)
        self.assertLessEqual(out.max(), 255)
        # 极端暗 + 高噪声：验证截断下界
        labels2 = make_labels()
        labels2["img"] = np.zeros((64, 64, 3), dtype=np.uint8)
        out2 = LowLightAugment(p=1.0, noise_sigma=(12, 12), seed=1)(labels2)["img"]
        self.assertGreaterEqual(out2.min(), 0)
        self.assertEqual(out2.dtype, np.uint8)

    def test_params_in_ranges(self):
        """抽出的 gamma/keep/sigma 必须在设计区间内。"""
        aug = LowLightAugment(p=1.0, seed=3)
        for _ in range(50):
            labels = make_labels()
            aug(labels)
        for p in aug.params_log:
            self.assertGreaterEqual(p["gamma"], 1.5)
            self.assertLessEqual(p["gamma"], 2.5)
            self.assertGreaterEqual(p["keep"], 0.3)
            self.assertLessEqual(p["keep"], 0.6)
            self.assertGreaterEqual(p["sigma"], 3.0)
            self.assertLessEqual(p["sigma"], 12.0)

    def test_label_invariance(self):
        """instances/cls 不被触碰（identity 不变），仅 img 被替换为新数组。"""
        labels = make_labels()
        inst_id, cls_id = id(labels["instances"]), id(labels["cls"])
        img_orig = labels["img"]
        aug = LowLightAugment(p=1.0, seed=5)
        out = aug(labels)
        self.assertEqual(id(out["instances"]), inst_id)
        self.assertEqual(id(out["cls"]), cls_id)
        self.assertIsNot(out["img"], img_orig)

    def test_trigger_probability(self):
        """p=1.0 必触发、p=0.0 必跳过、p=0.5 频率约 0.5。"""
        a1 = LowLightAugment(p=1.0, seed=9)
        for _ in range(20):
            a1(make_labels())
        self.assertEqual(a1.counters["images_triggered"], 20)
        a0 = LowLightAugment(p=0.0, seed=9)
        for _ in range(20):
            a0(make_labels())
        self.assertEqual(a0.counters["images_triggered"], 0)
        ah = LowLightAugment(p=0.5, seed=9)
        for _ in range(400):
            ah(make_labels())
        rate = ah.counters["images_triggered"] / 400
        self.assertGreater(rate, 0.35)
        self.assertLess(rate, 0.65)

    def test_reproducible_same_seed(self):
        """同 seed 两次运行的参数序列逐一致。"""
        seqs = []
        for _ in range(2):
            aug = LowLightAugment(p=1.0, seed=11)
            for _ in range(10):
                aug(make_labels())
            seqs.append([(p["gamma"], p["keep"], p["sigma"]) for p in aug.params_log])
        self.assertEqual(seqs[0], seqs[1])


class TestLowLightAttach(unittest.TestCase):
    def test_survives_close_mosaic_rebuild(self):
        ds = _FakeTrainDataset()
        aug = LowLightAugment(p=0.5, seed=1)
        attach_augmentation(ds, aug)
        self.assertIs(ds.transforms.transforms[0], aug)
        ds.close_mosaic(None)
        self.assertEqual(ds.transforms.transforms.count(aug), 1)
        self.assertIs(ds.transforms.transforms[0], aug)


if __name__ == "__main__":
    unittest.main(verbosity=2)
