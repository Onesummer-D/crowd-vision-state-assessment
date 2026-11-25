# -*- coding: utf-8 -*-
"""数据准备脚本合成测试（第三轮复审 三）：无需真实数据集与 GPU。

覆盖：odgt→YOLO 标注转换（含 ignore/非 person/越界剔除）、清单重复 ID 硬检查、
build_split 缺失图像记录与标签生成、隔离检查 NOT_READY/FAIL/PASS 判定。
运行：code/ 目录下任意 python（仅标准库）：
    python tests/test_prepare_finetune_data.py
"""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import prepare_finetune_data as prep  # noqa: E402
from make_test_split import isolation_verdict  # noqa: E402


class TestYoloLines(unittest.TestCase):
    def test_normal_box(self):
        gtb = [{"tag": "person", "fbox": [10, 20, 100, 200], "extra": {"ignore": 0}}]
        lines, sk = prep.yolo_lines_from_gtboxes(gtb, 640, 480)
        self.assertEqual(len(lines), 1)
        cls, cx, cy, nw, nh = lines[0].split()
        self.assertEqual(cls, "0")
        self.assertAlmostEqual(float(cx), 60 / 640, places=4)
        self.assertAlmostEqual(float(cy), 120 / 480, places=4)
        self.assertAlmostEqual(float(nw), 100 / 640, places=4)
        self.assertAlmostEqual(float(nh), 200 / 480, places=4)
        self.assertEqual(sum(sk.values()), 0)

    def test_skip_nonperson_and_ignore(self):
        gtb = [
            {"tag": "mask", "fbox": [0, 0, 50, 50], "extra": {"ignore": 0}},
            {"tag": "person", "fbox": [0, 0, 50, 50], "extra": {"ignore": 1}},
            {"tag": "person", "fbox": [0, 0, 50, 50], "extra": {}},
        ]
        lines, sk = prep.yolo_lines_from_gtboxes(gtb, 640, 480)
        self.assertEqual(len(lines), 1)
        self.assertEqual(sk["skip_tag"], 1)
        self.assertEqual(sk["skip_ignore"], 1)

    def test_partial_oob_clipped_full_oob_dropped(self):
        gtb = [
            {"tag": "person", "fbox": [-20, 0, 100, 100], "extra": {}},   # 部分越界 → 裁剪
            {"tag": "person", "fbox": [-500, -500, 20, 20], "extra": {}},  # 全越界 → 剔除
        ]
        lines, sk = prep.yolo_lines_from_gtboxes(gtb, 640, 480)
        self.assertEqual(len(lines), 1)
        self.assertEqual(sk["skip_oob"], 1)
        _, cx, cy, nw, nh = lines[0].split()
        self.assertGreater(float(cx), 0)  # 裁剪后中心在图内


class TestCheckIdList(unittest.TestCase):
    def test_duplicate_raises(self):
        with self.assertRaises(prep.DataPrepError):
            prep.check_id_list(["a", "b", "a"], "t")

    def test_empty_raises(self):
        with self.assertRaises(prep.DataPrepError):
            prep.check_id_list([], "t")

    def test_ok(self):
        prep.check_id_list(["a", "b"], "t")


class TestBuildSplit(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="prep_test_"))
        self.images = self.tmp / "images_src"
        self.images.mkdir()
        self.dataset = self.tmp / "ds"
        self.size_fn = lambda p: (640, 480)
        self.ann = {
            "img1": [{"tag": "person", "fbox": [10, 20, 100, 200], "extra": {}}],
            "img2": [{"tag": "person", "fbox": [0, 0, 50, 50], "extra": {}}],
        }
        (self.images / "img1.jpg").write_bytes(b"fakejpg")
        (self.images / "img2.jpg").write_bytes(b"fakejpg")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_labels_and_links_written(self):
        stats = {}
        missing = prep.build_split(["img1", "img2"], self.images, self.ann, "train",
                                   self.dataset, self.size_fn, stats)
        self.assertEqual(missing, [])
        lbl = (self.dataset / "labels" / "train" / "img1.txt").read_text(encoding="utf-8")
        self.assertTrue(lbl.startswith("0 "))
        self.assertTrue((self.dataset / "images" / "train" / "img1.jpg").exists())
        self.assertEqual(stats["train_background_imgs"], 0)

    def test_missing_image_recorded_not_skipped_silently(self):
        stats = {}
        missing = prep.build_split(["img1", "imgX"], self.images, self.ann, "train",
                                   self.dataset, self.size_fn, stats)
        self.assertEqual(missing, ["imgX"])
        self.assertFalse((self.dataset / "labels" / "train" / "imgX.txt").exists())

    def test_all_missing(self):
        stats = {}
        missing = prep.build_split(["a", "b"], self.images, self.ann, "val",
                                   self.dataset, self.size_fn, stats)
        self.assertEqual(sorted(missing), ["a", "b"])

    def test_zero_person_image_writes_empty_label(self):
        ann = {"img1": []}
        stats = {}
        prep.build_split(["img1"], self.images, ann, "train", self.dataset, self.size_fn, stats)
        lbl = (self.dataset / "labels" / "train" / "img1.txt").read_text(encoding="utf-8")
        self.assertEqual(lbl, "")
        self.assertEqual(stats["train_background_imgs"], 1)


class TestIsolationVerdict(unittest.TestCase):
    def test_not_ready_beats_pass(self):
        # 清单缺失时即使无交集证据也不得 PASS（第三轮复审 4.1）
        self.assertTrue(isolation_verdict(True, False).startswith("NOT_READY"))

    def test_fail_on_intersection(self):
        self.assertTrue(isolation_verdict(False, True).startswith("FAIL"))

    def test_pass_only_when_ready_and_clean(self):
        self.assertTrue(isolation_verdict(True, True).startswith("PASS"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
