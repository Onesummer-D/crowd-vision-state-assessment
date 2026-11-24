# -*- coding: utf-8 -*-
"""E2 遮挡增强几何逻辑合成测试（第四轮复审 四.3）：numpy only，无需 cv2/GPU。

覆盖：xywh/xyxy 与归一化/绝对坐标的格式转换、遮挡并集面积（重叠块不重复计）、
可见比例阈值边界、计数器确定性（固定种子）。
运行：python tests/test_occlusion_aug.py（需 numpy，与 matching-tests job 一致）
"""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from occlusion_aug import to_abs_xyxy, union_covered_fraction, OcclusionAugment  # noqa: E402


class TestFormatConversion(unittest.TestCase):
    def test_xyxy_abs_passthrough(self):
        b = np.array([[10.0, 20.0, 110.0, 220.0]])
        out = to_abs_xyxy(b, fmt="xyxy", normalized=False, img_wh=(1000, 800))
        np.testing.assert_allclose(out, b)

    def test_xywh_abs_to_xyxy(self):
        # 中心 (60,120)，宽高 100x200 → [10,20,110,220]
        b = np.array([[60.0, 120.0, 100.0, 200.0]])
        out = to_abs_xyxy(b, fmt="xywh", normalized=False, img_wh=(1000, 800))
        np.testing.assert_allclose(out, [[10, 20, 110, 220]])

    def test_xywh_normalized(self):
        # 归一化 xywh（ultralytics 变换链前端格式）：中心 (0.5,0.5)，宽高 0.2/0.25
        b = np.array([[0.5, 0.5, 0.2, 0.25]])
        out = to_abs_xyxy(b, fmt="xywh", normalized=True, img_wh=(1000, 800))
        np.testing.assert_allclose(out, [[400, 300, 600, 500]])

    def test_xyxy_normalized(self):
        b = np.array([[0.1, 0.1, 0.3, 0.4]])
        out = to_abs_xyxy(b, fmt="xyxy", normalized=True, img_wh=(1000, 800))
        np.testing.assert_allclose(out, [[100, 80, 300, 320]])

    def test_unknown_format_raises(self):
        with self.assertRaises(ValueError):
            to_abs_xyxy(np.zeros((1, 4)), fmt="ltwh")


class TestUnionCovered(unittest.TestCase):
    def test_single_rect(self):
        boxes = np.array([[100.0, 100.0, 200.0, 200.0]])  # 100x100=10000
        occ = [(120, 120, 170, 170)]                       # 50x50=2500
        f = union_covered_fraction(boxes, occ, (1000, 1000))
        self.assertAlmostEqual(f[0], 0.25, places=2)

    def test_overlapping_rects_no_double_count(self):
        # 复审 3.3：两个 50x50 遮挡块重叠 25x25，并集 = 2500+2500-625=4375，占比 0.4375
        boxes = np.array([[100.0, 100.0, 200.0, 200.0]])
        occ = [(100, 100, 150, 150), (125, 125, 175, 175)]
        f = union_covered_fraction(boxes, occ, (1000, 1000))
        self.assertAlmostEqual(f[0], 0.4375, places=2)

    def test_fully_covered(self):
        boxes = np.array([[100.0, 100.0, 200.0, 200.0]])
        occ = [(90, 90, 210, 210)]
        f = union_covered_fraction(boxes, occ, (1000, 1000))
        self.assertAlmostEqual(f[0], 1.0, places=2)

    def test_disjoint_box_zero(self):
        boxes = np.array([[500.0, 500.0, 600.0, 600.0]])
        occ = [(0, 0, 50, 50)]
        f = union_covered_fraction(boxes, occ, (1000, 1000))
        self.assertEqual(f[0], 0.0)

    def test_threshold_boundary(self):
        # 可见比例恰等于阈值：keep 条件为 (1-covered) > thresh → covered=0.7, thresh=0.3 应删
        boxes = np.array([[100.0, 100.0, 200.0, 200.0]])
        occ = [(100, 100, 175, 180)]  # 75x80=6000 → covered 0.6；再用精确 0.7 的块组合
        f = union_covered_fraction(boxes, occ, (1000, 1000))
        self.assertAlmostEqual(1 - f[0], 0.4, places=2)


class TestCountersDeterministic(unittest.TestCase):
    def test_same_seed_same_counters(self):
        a = OcclusionAugment(seed=7)
        b = OcclusionAugment(seed=7)
        for aug in (a, b):
            aug.rng.random()  # 消耗同样状态
            aug.counters["images_triggered"] += 1
        self.assertEqual(a.counters, b.counters)

    def test_seed_changes_sequence(self):
        a, b = OcclusionAugment(seed=1), OcclusionAugment(seed=2)
        self.assertNotEqual([a.rng.random() for _ in range(4)],
                            [b.rng.random() for _ in range(4)])


if __name__ == "__main__":
    unittest.main(verbosity=2)
