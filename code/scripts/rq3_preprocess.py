# -*- coding: utf-8 -*-
"""RQ3 统一预处理模块（RQ3第二阶段复审 P0-1/2/3 整改）。

颜色与归一化责任划分（每条路径恰好一次，禁止重复转换）：
- 颜色：**本模块唯一一次** `cv2.COLOR_BGR2RGB`。RKNN-Toolkit2 不做任何颜色
  转换（2.3.2 实测：FP16 两端喂同一错误颜色序仍互洽 ⇒ 输入原样进图）；
  Ultralytics 预测入口收 BGR uint8、内部 flip 成 RGB（8.4.150
  `BasePredictor.preprocess` 源码核验），故 ONNX/PyTorch 契约 = RGB NCHW。
- letterbox：BGR 空间做（填充色 114 为灰度，通道序无关），保持长宽比，
  与 Ultralytics 默认一致（INTER_LINEAR、round、补到 imgsz×imgsz，
  imgsz 为 32 的倍数时与 ultralytics letterbox 数值一致——parity 测试把关）。
- 归一化：ONNX/PyTorch 路径由调用方做 /255（float32 NCHW）；
  RKNN 路径喂 **uint8 NHWC RGB 0-255**，/255 由 rknn.config mean=0/std=255
  在图前施加（责任方：转换配置，不在图像侧重复除）。

输出契约：
- `onnx_input(rgb_u8)` → (1,3,H,W) float32，值域 [0,1]
- `rknn_input(rgb_u8)` → (1,H,W,3) uint8，值域 [0,255]
- 检测头输出 (1,4+C,A)；E4-a 单类 (1,5,A)；B0 80 类 (1,84,A)（复审 P0-6：
  修正旧契约表中的 (1,84,8400) 历史残留——8400 仅是 640 输入的锚点数）

仅依赖 numpy + opencv，可在 CI（opencv-python-headless）运行。
"""
from pathlib import Path

import cv2
import numpy as np

# 与 RQ1 正式评价入口一致（configs/config_eval_lowlight_b0.yaml 等）：
# conf=0.25、NMS IoU=**0.7**、max_det=300。
# 0.45 为历史部署探索口径，仅旧报告留存，新验证一律 0.7（复审 P0-4）。
CONF_MAIN = 0.25
NMS_IOU_MAIN = 0.7
MAX_DET_MAIN = 300


def load_bgr(path):
    """读图，缺失/损坏硬失败（不静默跳过）。"""
    img = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if img is None:
        raise SystemExit(f"[rq3_preprocess] 图像不存在或损坏: {path}")
    return img


def letterbox_bgr(im, new):
    """保持长宽比缩放到 new×new，灰度 114 填充；返回 (img, r, pad_l, pad_t)。"""
    h, w = im.shape[:2]
    r = new / max(h, w)
    nh, nw = int(round(h * r)), int(round(w * r))
    im2 = cv2.resize(im, (nw, nh), interpolation=cv2.INTER_LINEAR)
    top, left = (new - nh) // 2, (new - nw) // 2
    bottom, right = new - nh - top, new - nw - left
    return (cv2.copyMakeBorder(im2, top, bottom, left, right,
                               cv2.BORDER_CONSTANT, value=(114, 114, 114)),
            r, left, top)


def bgr_to_rgb(im):
    """全链路唯一一次颜色转换（BGR→RGB）。"""
    return cv2.cvtColor(im, cv2.COLOR_BGR2RGB)


def preprocess(path, imgsz):
    """统一入口：读图 → letterbox(BGR) → BGR2RGB（唯一一次）。

    返回 dict(rgb_u8, r, pad_l, pad_t, orig_h, orig_w, path)。
    """
    p = Path(path)
    img = load_bgr(p)
    oh, ow = img.shape[:2]
    lb, r, pl, pt = letterbox_bgr(img, imgsz)
    rgb = bgr_to_rgb(lb)
    return {"rgb_u8": rgb, "r": float(r), "pad_l": int(pl), "pad_t": int(pt),
            "orig_h": int(oh), "orig_w": int(ow), "path": str(p)}


def onnx_input(rgb_u8):
    """(H,W,3) uint8 RGB → (1,3,H,W) float32 [0,1]（归一化责任：本函数）。"""
    x = rgb_u8.astype(np.float32) / 255.0
    return np.ascontiguousarray(x.transpose(2, 0, 1)[None])


def rknn_input(rgb_u8):
    """(H,W,3) uint8 RGB → (1,H,W,3) uint8（/255 由 rknn config 负责）。"""
    return np.ascontiguousarray(rgb_u8[None])


def guard_manifest(rows, expect_n, root, check_sha256=True):
    """清单硬校验（复审 P0-7）：数量、image_id 唯一、文件存在、SHA-256 匹配。
    任何一项失败 SystemExit。"""
    if len(rows) != expect_n:
        raise SystemExit(f"[rq3_preprocess] 清单数量 {len(rows)} != {expect_n}")
    ids = [r["image_id"] for r in rows]
    if len(set(ids)) != len(ids):
        raise SystemExit("[rq3_preprocess] 清单 image_id 存在重复")
    import hashlib
    for r in rows:
        rel = r["img_path"].replace("\\", "/")  # 防御 Windows 反斜杠清单
        p = Path(root) / rel
        if not p.exists():
            raise SystemExit(f"[rq3_preprocess] 清单图像缺失: {p}")
        if check_sha256:
            h = hashlib.sha256()
            with open(p, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
            if h.hexdigest() != r["sha256"]:
                raise SystemExit(f"[rq3_preprocess] SHA-256 不匹配: {p}")


def guard_output(raw, name="output", expect_batch1=True):
    """模型输出硬校验：有限值、batch=1、非空（复审 P0-7）。"""
    a = np.asarray(raw)
    if a.size == 0:
        raise SystemExit(f"[rq3_preprocess] {name} 输出为空")
    if expect_batch1 and a.shape[0] != 1:
        raise SystemExit(f"[rq3_preprocess] {name} batch!=1: {a.shape}")
    if not np.isfinite(a).all():
        raise SystemExit(f"[rq3_preprocess] {name} 输出含 NaN/Inf")


def make_asymmetric_color_image(h=96, w=128):
    """非对称颜色合成图（通道顺序测试用）：左半纯"蓝"(BGR 255,0,0)、
    右半纯"红"(BGR 0,0,255)，R 与 B 通道处处不等，任何 BGR/RGB 混淆都
    会在输出上留下可检测的差异。"""
    img = np.zeros((h, w, 3), dtype=np.uint8)
    img[:, : w // 2] = (255, 0, 0)   # BGR：视觉蓝色
    img[:, w // 2:] = (0, 0, 255)    # BGR：视觉红色
    return img
