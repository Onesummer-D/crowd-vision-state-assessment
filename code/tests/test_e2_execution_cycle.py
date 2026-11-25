# -*- coding: utf-8 -*-
"""E2 增强执行周期修复的合成测试（E2结果复审 第三节）。

覆盖两类缺陷的回归：
1. close_mosaic 重建免疫：ultralytics 8.4.150 的 dataset.close_mosaic() 会调用
   self.build_transforms(hyp) 整体重建变换链，仅 insert 一次的自定义增强
   在重建点（epoch = epochs - close_mosaic）之后丢失。attach_augmentation
   包装实例 build_transforms，重建后自动重新 insert。
2. worker RNG 差异化：spawn 模式下各 worker 拿到同一 seed 的 rng 副本，
   _reseed_if_new_pid 在 worker 进程首调时按 (base_seed, pid) 重播种；
   owner 进程保持原流；同一进程跨调用不重播种。

运行：.venv/Scripts/python.exe tests/test_e2_execution_cycle.py（纯合成，无需 GPU/数据）
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from occlusion_aug import OcclusionAugment, attach_augmentation


class _Compose:
    """最小 Compose 替身：只需 .transforms 列表。"""

    def __init__(self, transforms):
        self.transforms = list(transforms)


class _FakeTrainDataset:
    """模拟 ultralytics YOLODataset 的重建行为（close_mosaic 路径）。"""

    def __init__(self):
        self.transforms = _Compose(["letterbox"])
        self.rebuild_count = 0

    def build_transforms(self, hyp=None):
        self.rebuild_count += 1
        # 框架重建出的"干净"链：不含任何自定义增强
        return _Compose(["mosaic", "letterbox"])

    def close_mosaic(self, hyp=None):
        """8.4.150 data/dataset.py close_mosaic 的实际语义。"""
        self.transforms = self.build_transforms(hyp)


class TestAttachAugmentationCloseMosaicImmunity(unittest.TestCase):
    def test_aug_present_after_initial_attach(self):
        ds = _FakeTrainDataset()
        aug = OcclusionAugment(seed=1)
        attach_augmentation(ds, aug)
        self.assertIs(ds.transforms.transforms[0], aug)

    def test_aug_survives_close_mosaic_rebuild(self):
        """重建后增强必须仍在链首，且不得重复插入。"""
        ds = _FakeTrainDataset()
        aug = OcclusionAugment(seed=1)
        attach_augmentation(ds, aug)
        ds.close_mosaic(None)  # epoch == epochs - close_mosaic 触发
        self.assertIs(ds.transforms.transforms[0], aug)
        self.assertEqual(ds.transforms.transforms.count(aug), 1)
        # 多次重建仍稳定
        ds.close_mosaic(None)
        self.assertEqual(ds.transforms.transforms.count(aug), 1)
        self.assertIs(ds.transforms.transforms[0], aug)

    def test_rebuild_chain_otherwise_intact(self):
        """包装不得破坏框架自身重建内容（mosaic/letterbox 顺序保留）。"""
        ds = _FakeTrainDataset()
        aug = OcclusionAugment(seed=1)
        attach_augmentation(ds, aug)
        ds.close_mosaic(None)
        self.assertEqual(ds.transforms.transforms, [aug, "mosaic", "letterbox"])

    def test_double_attach_no_duplicate(self):
        ds = _FakeTrainDataset()
        aug = OcclusionAugment(seed=1)
        attach_augmentation(ds, aug)
        attach_augmentation(ds, aug)  # 重复挂载不应产生副本
        self.assertEqual(ds.transforms.transforms.count(aug), 1)


class TestWorkerRngDifferentiation(unittest.TestCase):
    def test_different_pids_give_different_streams(self):
        a1 = OcclusionAugment(seed=42)
        a2 = OcclusionAugment(seed=42)
        # 模拟 spawn 到两个不同 worker 进程
        a1._reseed_if_new_pid(pid=9001)
        a2._reseed_if_new_pid(pid=9002)
        s1 = [a1.rng.random() for _ in range(64)]
        s2 = [a2.rng.random() for _ in range(64)]
        self.assertNotEqual(s1, s2)

    def test_worker_reseed_is_deterministic_per_pid(self):
        """同一 (seed, pid) 组合重播种后流必须可复现。"""
        a1 = OcclusionAugment(seed=42)
        a2 = OcclusionAugment(seed=42)
        a1._reseed_if_new_pid(pid=9001)
        a2._reseed_if_new_pid(pid=9001)
        self.assertEqual([a1.rng.random() for _ in range(64)],
                         [a2.rng.random() for _ in range(64)])

    def test_same_pid_not_reseeded_twice(self):
        """同一进程内第二次调用不得重置随机流。"""
        a = OcclusionAugment(seed=42)
        a._reseed_if_new_pid(pid=9001)
        first = a.rng.random()
        a._reseed_if_new_pid(pid=9001)  # 同 pid，不应重播种
        self.assertNotEqual(a.rng.random(), first)  # 流继续而非重置

    def test_owner_pid_keeps_original_stream(self):
        """创建者进程不重播种，保持 Random(seed) 原流（兼容既有行为）。"""
        import os
        a = OcclusionAugment(seed=7)
        owner = a._owner_pid
        self.assertEqual(owner, os.getpid())
        a._reseed_if_new_pid(pid=owner)
        ref = OcclusionAugment(seed=7)  # 未触发重播种的对照
        self.assertEqual([a.rng.random() for _ in range(32)],
                         [ref.rng.random() for _ in range(32)])

    def test_call_reseeds_in_foreign_pid(self):
        """__call__ 路径必须在 worker 进程自动完成重播种。"""
        import os
        import numpy as np
        a = OcclusionAugment(seed=42, p=1.0, n_min=1, n_max=1)
        a._owner_pid = -1  # 强制非 owner 场景
        labels = {"img": np.zeros((64, 64, 3), dtype=np.uint8),
                  "instances": None, "cls": None}
        a(labels)
        self.assertEqual(a._pid_seeded, os.getpid())


if __name__ == "__main__":
    unittest.main(verbosity=2)
