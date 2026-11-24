# -*- coding: utf-8 -*-
"""after_download_steps.extract_flat 安全回归测试（第五轮最终复审 四）。

背景：旧实现把 zip 直接解到 DATA 再平铺，验证集源目录与目标目录同为 Images/，
会把刚解压的文件当“已存在”删除；重跑训练包也可能把验证图像误移进训练目录。
本测试用合成 zip 验证修复后的行为：独立临时目录解压、平铺、幂等、不串目录。

运行：code/ 目录下任意 python（仅标准库）：
    python tests/test_after_download_steps.py
"""
import io
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import after_download_steps as ads  # noqa: E402


def make_zip(path: Path, entries: dict, top_folder: str = "Images"):
    """entries: {文件名: 字节内容}，放到 zip 内 top_folder/ 下（top_folder 为空则放根）。"""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries.items():
            prefix = f"{top_folder}/" if top_folder else ""
            zf.writestr(f"{prefix}{name}", data)


class TestExtractFlatSafety(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name)
        self.data = t / "crowdhuman"
        self.data.mkdir()
        self.dest_train = self.data / "Images_train"
        self.dest_val = self.data / "Images"
        # 隔离：替换模块级 DATA，避免碰真实数据目录
        self._orig_data = ads.DATA
        ads.DATA = self.data

    def tearDown(self):
        ads.DATA = self._orig_data
        self.tmp.cleanup()

    def test_flatten_from_images_folder(self):
        z = self.data / "train02.zip"
        make_zip(z, {"a.jpg": b"AAA", "b.jpg": b"BBB"})
        ads.extract_flat(z, self.dest_train)
        self.assertEqual((self.dest_train / "a.jpg").read_bytes(), b"AAA")
        self.assertEqual((self.dest_train / "b.jpg").read_bytes(), b"BBB")

    def test_flatten_flat_zip_without_folder(self):
        z = self.data / "flat.zip"
        make_zip(z, {"c.jpg": b"CCC"}, top_folder="")
        ads.extract_flat(z, self.dest_val)
        self.assertEqual((self.dest_val / "c.jpg").read_bytes(), b"CCC")

    def test_rerun_is_idempotent_no_delete(self):
        z = self.data / "val.zip"
        make_zip(z, {"v1.jpg": b"V1", "v2.jpg": b"V2"})
        ads.extract_flat(z, self.dest_val)
        first = {p.name: p.read_bytes() for p in self.dest_val.iterdir()}
        # 关键回归点：旧实现此处会把目标目录内文件当重复文件删除
        ads.extract_flat(z, self.dest_val)
        second = {p.name: p.read_bytes() for p in self.dest_val.iterdir()}
        self.assertEqual(first, second)
        self.assertEqual(len(second), 2)

    def test_no_cross_contamination_train_vs_val(self):
        zt = self.data / "train03.zip"
        make_zip(zt, {"t1.jpg": b"T1"})
        zv = self.data / "val.zip"
        make_zip(zv, {"v1.jpg": b"V1"})
        ads.extract_flat(zt, self.dest_train)
        ads.extract_flat(zv, self.dest_val)
        # 训练目录不得混入验证图像，反之亦然
        self.assertEqual([p.name for p in self.dest_train.iterdir()], ["t1.jpg"])
        self.assertEqual([p.name for p in self.dest_val.iterdir()], ["v1.jpg"])
        # 重跑训练包后验证目录仍完好（旧实现会误删/误移）
        ads.extract_flat(zt, self.dest_train)
        self.assertTrue((self.dest_val / "v1.jpg").exists())
        self.assertEqual((self.dest_val / "v1.jpg").read_bytes(), b"V1")

    def test_preexisting_file_not_overwritten(self):
        self.dest_val.mkdir(exist_ok=True)
        (self.dest_val / "keep.jpg").write_bytes(b"ORIGINAL")
        z = self.data / "val.zip"
        make_zip(z, {"keep.jpg": b"NEW", "new.jpg": b"N"})
        ads.extract_flat(z, self.dest_val)
        # 已存在的同名文件保留原内容，不覆盖不删除
        self.assertEqual((self.dest_val / "keep.jpg").read_bytes(), b"ORIGINAL")
        self.assertEqual((self.dest_val / "new.jpg").read_bytes(), b"N")


if __name__ == "__main__":
    unittest.main()
