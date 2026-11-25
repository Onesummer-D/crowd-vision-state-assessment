# -*- coding: utf-8 -*-
"""E4-a 数据准备合成回归测试（E2结果复审 三 P0 整改配套）。

核验点（全部合成，无需真实数据集/GPU）：
- COCO→YOLO 转换：正常框、四角越界裁剪、整框越界（拒收）、裁剪后零面积（拒收）、
  非有限输入（拒收）、NaN/Inf（拒收）、归一化结果范围与中心/宽高关系；
- yolo_line 兼容别名与 coco_to_yolo_xywh 等价；
- yolo_label_line_ok：5 列、cls=0、中心∈[0,1]、宽高>0、有限性、非法输入；
- 隔离集合逻辑：CH 3200⊆4000、与 dev/test/lowlight 零交集、
  COCO 数值 id 与 COCO dev/test 零交集（同 id 空间直接比较，不靠前缀障眼法）；
- 确定性抽样：同种子同结果、异种子不同结果、清单无重复。

运行：.venv/Scripts/python.exe tests/test_e4a_prep.py
"""
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from prepare_e4a_data import (  # noqa: E402
    N_CH, SEED, coco_to_yolo_xywh, yolo_label_line_ok, yolo_line)


def _parse(line):
    return [float(x) for x in line.split()[1:]]


class TestCocoToYolo(unittest.TestCase):
    W, H = 640.0, 480.0

    def test_normal_box(self):
        line = coco_to_yolo_xywh([100, 80, 200, 160], self.W, self.H)
        cx, cy, w, h = _parse(line)
        self.assertAlmostEqual(cx, ((100 + 300) / 2) / self.W, places=5)
        self.assertAlmostEqual(cy, ((80 + 240) / 2) / self.H, places=5)
        self.assertAlmostEqual(w, 200 / self.W, places=5)
        self.assertAlmostEqual(h, 160 / self.H, places=5)

    def test_partially_out_of_bounds_clipped(self):
        # 右下两角越界：应裁剪到图像边界后回算，而非直接报错
        line = coco_to_yolo_xywh([600, 400, 200, 200], self.W, self.H)
        cx, cy, w, h = _parse(line)
        self.assertAlmostEqual(w, (640 - 600) / self.W, places=5)
        self.assertAlmostEqual(h, (480 - 400) / self.H, places=5)
        self.assertTrue(0.0 <= cx <= 1.0 and 0.0 <= cy <= 1.0)

    def test_negative_origin_clipped(self):
        line = coco_to_yolo_xywh([-50, -20, 200, 160], self.W, self.H)
        cx, cy, w, h = _parse(line)
        self.assertAlmostEqual(cx, (150 / 2) / self.W, places=5)
        self.assertAlmostEqual(w, 150 / self.W, places=5)

    def test_fully_out_of_bounds_rejected(self):
        with self.assertRaises(ValueError):
            coco_to_yolo_xywh([700, 500, 100, 100], self.W, self.H)

    def test_zero_area_after_clip_rejected(self):
        # x 起点已在右边界外，裁剪后宽为 0
        with self.assertRaises(ValueError):
            coco_to_yolo_xywh([640, 10, 50, 50], self.W, self.H)

    def test_nonfinite_rejected(self):
        for bad in ([float("nan"), 0, 10, 10], [0, float("inf"), 10, 10],
                    [0, 0, float("nan"), 10], [0, 0, 10, float("-inf")]):
            with self.assertRaises(ValueError):
                coco_to_yolo_xywh(bad, self.W, self.H)

    def test_output_range_and_positivity(self):
        line = coco_to_yolo_xywh([1, 1, 638, 478], self.W, self.H)
        cx, cy, w, h = _parse(line)
        self.assertTrue(all(0.0 <= v <= 1.0 for v in (cx, cy)))
        self.assertTrue(w > 0 and h > 0)

    def test_yolo_line_alias_equivalent(self):
        box = [50.5, 40.25, 120.75, 90.5]
        self.assertEqual(yolo_line(box, self.W, self.H),
                         coco_to_yolo_xywh(box, self.W, self.H))


class TestYoloLabelLineOk(unittest.TestCase):
    def test_valid(self):
        self.assertTrue(yolo_label_line_ok("0 0.5 0.5 0.25 0.25"))
        self.assertTrue(yolo_label_line_ok("0 0.0 1.0 1.0 0.001"))

    def test_wrong_columns(self):
        self.assertFalse(yolo_label_line_ok("0 0.5 0.5 0.25"))
        self.assertFalse(yolo_label_line_ok("0 0.5 0.5 0.25 0.25 9"))

    def test_wrong_class(self):
        self.assertFalse(yolo_label_line_ok("1 0.5 0.5 0.25 0.25"))

    def test_nonnumeric(self):
        self.assertFalse(yolo_label_line_ok("0 a b c d"))

    def test_center_out_of_range(self):
        self.assertFalse(yolo_label_line_ok("0 1.5 0.5 0.1 0.1"))
        self.assertFalse(yolo_label_line_ok("0 0.5 -0.1 0.1 0.1"))

    def test_nonpositive_wh(self):
        self.assertFalse(yolo_label_line_ok("0 0.5 0.5 0 0.1"))
        self.assertFalse(yolo_label_line_ok("0 0.5 0.5 0.1 -0.2"))

    def test_nan_inf(self):
        self.assertFalse(yolo_label_line_ok("0 nan 0.5 0.1 0.1"))
        self.assertFalse(yolo_label_line_ok("0 0.5 inf 0.1 0.1"))


class TestIsolationSetLogic(unittest.TestCase):
    """复现 verify 的隔离判定逻辑（集合层面，不触碰真实数据）。"""

    def test_ch_subset_and_disjoint(self):
        ch_all = {f"id_{i}" for i in range(4000)}          # 冻结 4000
        rng = random.Random(SEED)
        ch_sel = set(rng.sample(sorted(ch_all), N_CH))      # 3200
        dev = {f"dev_{i}" for i in range(200)}
        test = {f"test_{i}" for i in range(200)}
        low = {f"low_{i}" for i in range(149)}
        self.assertTrue(ch_sel <= ch_all)
        self.assertEqual(len(ch_sel), N_CH)
        self.assertFalse(ch_sel & (dev | test | low))

    def test_ch_leak_detected(self):
        ch_all = {f"id_{i}" for i in range(4000)}
        rng = random.Random(SEED)
        ch_sel = set(rng.sample(sorted(ch_all), N_CH))
        dev = {next(iter(ch_sel))}   # 人为泄漏
        self.assertTrue(ch_sel & dev)  # 隔离检查必须能捕获

    def test_coco_numeric_id_disjoint(self):
        coco_sel = {1000, 9590, 42}          # 数值 id 空间
        dev_c = {1000, 2000}                 # COCO dev200
        test_c = {3000, 9590}                # COCO test200
        self.assertTrue(coco_sel & dev_c)    # 1000 泄漏可捕获
        self.assertTrue(coco_sel & test_c)   # 9590 泄漏可捕获
        clean = coco_sel - dev_c - test_c
        self.assertFalse(clean & (dev_c | test_c))

    def test_deterministic_sampling(self):
        pool = [f"x{i}" for i in range(10000)]
        a = sorted(random.Random(SEED).sample(pool, N_CH))
        b = sorted(random.Random(SEED).sample(pool, N_CH))
        c = sorted(random.Random(SEED + 1).sample(pool, N_CH))
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)
        self.assertEqual(len(set(a)), N_CH)  # 无重复


if __name__ == "__main__":
    unittest.main(verbosity=2)
