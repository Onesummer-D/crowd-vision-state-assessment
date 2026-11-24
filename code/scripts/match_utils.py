# -*- coding: utf-8 -*-
"""匹配工具：全体 GT 一对一匈牙利匹配 + 遮挡分层统计。

2026-11-24 整改（审查意见 P0）：旧版 crowdhuman_eval.py 的遮挡召回用
`iou_matrix(dets, occ_gt).max(axis=0) >= thr` 逐列取最大，允许同一个检测框
同时匹配多个遮挡 GT（密集遮挡下一框贴两框时虚增遮挡召回）。
整改口径：先对全体 GT 做一次匈牙利一对一匹配，再从匹配对中提取
"GT 属于遮挡子集且 IoU 达标"的数量。分层召回因此不可能超过总体召回的
对应比例，口径与总体 recall 完全一致。
"""
import numpy as np
from scipy.optimize import linear_sum_assignment


def iou_matrix(a, b):
    if len(a) == 0 or len(b) == 0:
        return np.zeros((len(a), len(b)))
    x1 = np.maximum(a[:, None, 0], b[None, :, 0])
    y1 = np.maximum(a[:, None, 1], b[None, :, 1])
    x2 = np.minimum(a[:, None, 2], b[None, :, 2])
    y2 = np.minimum(a[:, None, 3], b[None, :, 3])
    inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    area_a = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1])
    area_b = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    union = area_a[:, None] + area_b[None, :] - inter
    return np.where(union > 0, inter / union, 0.0)


def hungarian_match(dets, gt, iou_thr):
    """全体 GT 的一对一匹配。返回 (matched_gt_idx:set, pairs:list[(det_i, gt_j, iou)])。"""
    if len(gt) == 0 or len(dets) == 0:
        return set(), []
    m = iou_matrix(dets, gt)
    rows, cols = linear_sum_assignment(-m)
    pairs = [(int(i), int(j), float(m[i, j])) for i, j in zip(rows, cols) if m[i, j] >= iou_thr]
    return {j for _, j, _ in pairs}, pairs


def occluded_matched_count(matched_gt_idx, occluded_indices):
    """从全体一对一匹配结果中提取遮挡 GT 被匹配的数量（整改后口径）。"""
    return sum(1 for j in occluded_indices if j in matched_gt_idx)


def old_buggy_occluded_count(dets, occ_gt, iou_thr):
    """旧（有缺陷）口径，仅用于整改前后对照，禁止再用于正式评测：
    逐列取最大 IoU，一个检测框可重复匹配多个遮挡 GT。"""
    if len(dets) == 0 or len(occ_gt) == 0:
        return 0
    m2 = iou_matrix(dets, occ_gt)
    return int(sum(1 for j in range(len(occ_gt)) if m2[:, j].max() >= iou_thr))
