# -*- coding: utf-8 -*-
"""RQ3 统一预处理合成回归测试（RQ3第二阶段复审 P0-1/2/3/7/8）。

核验点（合成，无需权重/GPU/真实数据）：
1. 非对称颜色合成图：BGR→RGB 恰好一次（通道断言 + 与 cv2 参照一致）；
2. onnx_input/rknn_input 不再二次换通道，值域与布局正确；
3. letterbox：尺寸/比例/pad/灰填充/居中；
4. guard_manifest：数量/唯一性/缺失/SHA-256 失配全部硬失败；
5. guard_output：NaN/Inf/空/batch!=1 硬失败，合法放行；
6.（ultralytics 可用时）letterbox 与 ultralytics.utils.ops.letterbox 数值 parity。

运行：.venv/Scripts/python.exe tests/test_rq3_preprocess.py
（CI aug-tests job 已装 numpy/opencv-headless；parity 用例无 ultralytics 时自动跳过）
"""
import sys
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from rq3_preprocess import (  # noqa: E402
    guard_manifest, guard_output, letterbox_bgr, bgr_to_rgb,
    make_asymmetric_color_image, onnx_input, preprocess, rknn_input,
)


class TestColorContract(unittest.TestCase):
    """P0-1/2/3：BGR→RGB 恰好一次，通道序可检测。"""

    def test_asymmetric_swap_exactly_once(self):
        bgr = make_asymmetric_color_image()
        rgb = bgr_to_rgb(bgr)
        ref = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        np.testing.assert_array_equal(rgb, ref)
        # 左半（视觉蓝，BGR B=255）→ RGB 后 R=0, B=255
        np.testing.assert_array_equal(rgb[:, :64, 0], 0)    # R
        np.testing.assert_array_equal(rgb[:, :64, 2], 255)  # B
        # 右半（视觉红，BGR R=255）→ RGB 后 R=255, B=0
        np.testing.assert_array_equal(rgb[:, 64:, 0], 255)
        np.testing.assert_array_equal(rgb[:, 64:, 2], 0)
        # 转换确实发生了（与原始 BGR 不同）
        self.assertFalse(np.array_equal(rgb, bgr))

    def test_inputs_do_not_swap_again(self):
        """onnx_input 通道 0 必须仍是 R（不得二次转换）。"""
        bgr = make_asymmetric_color_image()
        rgb = bgr_to_rgb(bgr)
        x = onnx_input(rgb)
        self.assertEqual(x.shape, (1, 3, 96, 128))
        np.testing.assert_allclose(x[0, 0, :, :64], 0.0, atol=1e-6)
        np.testing.assert_allclose(x[0, 0, :, 64:], 1.0, atol=1e-6)
        r = rknn_input(rgb)
        self.assertEqual(r.shape, (1, 96, 128, 3))
        self.assertEqual(r.dtype, np.uint8)
        np.testing.assert_array_equal(r[0, :, :64, 0], 0)
        np.testing.assert_array_equal(r[0, :, 64:, 0], 255)


class TestLetterbox(unittest.TestCase):
    def test_size_and_meta(self):
        img = np.random.randint(0, 256, (480, 640, 3), np.uint8)
        lb, r, pl, pt = letterbox_bgr(img, 1280)
        self.assertEqual(lb.shape, (1280, 1280, 3))
        self.assertAlmostEqual(r, 2.0)
        self.assertEqual((pl, pt), (0, 160))  # 高 480→960，上下各垫 160
        # 高度方向居中填充 114
        np.testing.assert_array_equal(lb[:160], 114)
        np.testing.assert_array_equal(lb[1120:], 114)

    def test_preprocess_end_to_end(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "t.jpg"
            cv2.imwrite(str(p), np.random.randint(0, 256, (300, 500, 3), np.uint8))
            out = preprocess(p, 640)
        self.assertEqual(out["rgb_u8"].shape, (640, 640, 3))
        self.assertEqual((out["orig_h"], out["orig_w"]), (300, 500))
        # RGB：写进去的是 BGR(10,20,30)，读回 RGB 应为 (30,20,10)
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "c.png"
            cv2.imwrite(str(p), np.full((40, 40, 3), (10, 20, 30), np.uint8))
            out = preprocess(p, 64)
        px = out["rgb_u8"][0, 0]
        # letterbox 后顶部为填充，取图像区域中心
        px = out["rgb_u8"][32, 32]
        self.assertEqual(tuple(int(v) for v in px), (30, 20, 10))


class TestGuardManifest(unittest.TestCase):
    def _mk(self, td, name="a.jpg", content=b"x"):
        p = Path(td) / name
        p.write_bytes(content)
        return p

    def _row(self, p, root, iid="1"):
        import hashlib
        return {"image_id": iid,
                "img_path": str(p.relative_to(root)),
                "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}

    def test_ok_passes(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            p = self._mk(td)
            rows = [self._row(p, root)]
            guard_manifest(rows, 1, root)  # 不抛即过

    def test_wrong_count(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            rows = [self._row(self._mk(td), root)]
            with self.assertRaises(SystemExit):
                guard_manifest(rows, 2, root)

    def test_duplicate_ids(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            p = self._mk(td)
            rows = [self._row(p, root, "1"), self._row(p, root, "1")]
            with self.assertRaises(SystemExit):
                guard_manifest(rows, 2, root)

    def test_missing_file(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            p = self._mk(td)
            row = self._row(p, root)
            row["img_path"] = "nope.jpg"
            with self.assertRaises(SystemExit):
                guard_manifest([row], 1, root)

    def test_sha_mismatch(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            p = self._mk(td)
            row = self._row(p, root)
            row["sha256"] = "0" * 64
            with self.assertRaises(SystemExit):
                guard_manifest([row], 1, root)


class TestGuardOutput(unittest.TestCase):
    def test_nan_inf_empty_batch(self):
        with self.assertRaises(SystemExit):
            guard_output(np.array([[[np.nan]]]))
        with self.assertRaises(SystemExit):
            guard_output(np.array([[[np.inf]]]))
        with self.assertRaises(SystemExit):
            guard_output(np.zeros((0,)))
        with self.assertRaises(SystemExit):
            guard_output(np.zeros((2, 5, 10)))  # batch!=1

    def test_ok(self):
        guard_output(np.random.rand(1, 5, 100).astype(np.float32))


class TestUltralyticsParity(unittest.TestCase):
    """letterbox 与 ultralytics 官方实现数值 parity（可选，CI 专用 job）。"""

    def setUp(self):
        try:
            from ultralytics.utils import ops  # noqa
        except ImportError:
            self.skipTest("ultralytics 不可用（CI parity job 中运行）")

    def test_letterbox_parity(self):
        # 8.4.150：letterbox 为 ultralytics.data.augment.LetterBox 类
        from ultralytics.data.augment import LetterBox
        rng = np.random.default_rng(42)
        for (h, w) in [(480, 640), (720, 1280), (1000, 667), (1080, 1920)]:
            img = rng.integers(0, 256, (h, w, 3), dtype=np.uint8)
            ours, r, pl, pt = letterbox_bgr(img, 1280)
            theirs = LetterBox(new_shape=(1280, 1280), auto=False, stride=32)(
                image=img.copy())
            self.assertEqual(theirs.shape[:2], (1280, 1280))
            diff = np.abs(ours.astype(int) - theirs.astype(int))
            self.assertLessEqual(diff.max(), 1,
                                 f"{h}x{w} letterbox 不一致 max={diff.max()}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
