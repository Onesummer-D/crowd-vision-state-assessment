# -*- coding: utf-8 -*-
"""遮挡分层匹配逻辑单测（2026-11-24 整改，对应审查意见 P0）。

核心缺陷场景：密集遮挡下一个检测框同时与两个遮挡 GT 的 IoU 均 >= 阈值。
- 旧口径（逐列取最大）：两个遮挡 GT 都算被召回 —— 虚增。
- 整改口径（全体一对一匈牙利匹配再分层）：一个检测框只能匹配一个 GT。

用法（code/ 目录下）：.venv/Scripts/python tests/test_occluded_matching.py
"""
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
from match_utils import (  # noqa: E402
    hungarian_match, occluded_matched_count, old_buggy_occluded_count,
)

IOU_THR = 0.5


def case_one_det_two_occluded_gt():
    """一个检测框贴两个遮挡 GT（IOU 均 0.6）：旧口径计 2，整改后计 1。"""
    dets = np.array([[0, 0, 10, 10]], float)
    gt = np.array([[0, 0, 10, 10], [1, 1, 10, 10], [100, 100, 120, 120]], float)
    occluded = [0, 1]  # 前两个 GT 被遮挡
    matched, _ = hungarian_match(dets, gt, IOU_THR)
    new = occluded_matched_count(matched, occluded)
    old = old_buggy_occluded_count(dets, gt[occluded], IOU_THR)
    assert old == 2, f"旧口径应计 2（这正是缺陷），实际 {old}"
    assert new == 1, f"整改后必须计 1，实际 {new}"
    print("[PASS] case_one_det_two_occluded_gt: 旧=2(缺陷) 新=1")


def case_two_dets_two_occluded_gt():
    """两个检测框分别匹配两个遮挡 GT：新旧口径一致，均为 2。"""
    dets = np.array([[0, 0, 10, 10], [20, 20, 30, 30]], float)
    gt = np.array([[0, 0, 10, 10], [20, 20, 30, 30]], float)
    occluded = [0, 1]
    matched, _ = hungarian_match(dets, gt, IOU_THR)
    new = occluded_matched_count(matched, occluded)
    old = old_buggy_occluded_count(dets, gt[occluded], IOU_THR)
    assert new == 2 and old == 2, f"新旧均应计 2，实际 新={new} 旧={old}"
    print("[PASS] case_two_dets_two_occluded_gt: 新旧一致=2")


def case_occluded_not_in_one_to_one():
    """遮挡 GT 与某检测框 IoU 达标但在全局匹配中输给另一个 GT：
    旧口径算被召回，整改后不算（一对一优先）。"""
    det = np.array([[0, 0, 10, 10]], float)
    gt_a = np.array([[0, 0, 10, 10]], float)      # 与 det 完全重合，赢得匹配
    gt_b = np.array([[2, 2, 10, 10]], float)      # 遮挡 GT，IOU(det,gt_b)≈0.64 达标但匹配不到
    gt = np.vstack([gt_a, gt_b])
    occluded = [1]
    matched, _ = hungarian_match(det, gt, IOU_THR)
    new = occluded_matched_count(matched, occluded)
    old = old_buggy_occluded_count(det, gt[occluded], IOU_THR)
    assert old == 1, f"旧口径应计 1，实际 {old}"
    assert new == 0, f"整改后必须计 0，实际 {new}"
    print("[PASS] case_occluded_not_in_one_to_one: 旧=1 新=0")


def case_no_dets():
    dets = np.zeros((0, 4))
    gt = np.array([[0, 0, 10, 10]], float)
    matched, pairs = hungarian_match(dets, gt, IOU_THR)
    assert matched == set() and pairs == []
    assert occluded_matched_count(matched, [0]) == 0
    print("[PASS] case_no_dets: 0")


def main():
    case_one_det_two_occluded_gt()
    case_two_dets_two_occluded_gt()
    case_occluded_not_in_one_to_one()
    case_no_dets()
    print("ALL PASS")


if __name__ == "__main__":
    main()
