# -*- coding: utf-8 -*-
"""RKNN 模拟器 vs ONNXRuntime 逐通道差异定位诊断。

背景：E0 FP16 转换后检出数 8/8 图像与 ONNX 完全一致，但原始输出
mean_abs≈0.14——需要定位差异集中在哪些通道、是否影响检出决策。

输出解读：
- box/cls 通道分开的差值统计
- 每锚点 top1 分数差分布 + conf=0.25 决策翻转计数（关键指标）
- 高分锚点的框坐标对照

用法（WSL，code/ 目录）：
    ~/bin/micromamba run -n rknn232 python scripts/rq3_rknn_diag.py
"""
import csv
import sys
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rq3_rknn_convert import DEV_IMG, IMG_ROOT_COCO, letterbox  # noqa: E402

from rknn.api import RKNN  # noqa: E402


def main():
    rknn = RKNN(verbose=False)
    rknn.config(mean_values=[[0, 0, 0]], std_values=[[255, 255, 255]],
                target_platform="rk3588")
    assert rknn.load_onnx(model="outputs/exp_rq3_rknn_pc/e0_best_1280.onnx") == 0
    assert rknn.build(do_quantization=False) == 0
    assert rknn.init_runtime() == 0

    sess = ort.InferenceSession("outputs/exp_rq3_rknn_pc/e0_best_1280.onnx",
                                providers=["CPUExecutionProvider"])
    iname = sess.get_inputs()[0].name

    iid = next(csv.DictReader(open(DEV_IMG, encoding="utf-8")))["image_id"]
    img = cv2.imread(str(Path(str(IMG_ROOT_COCO)) / f"{int(iid):012d}.jpg"))
    lb, scale, pl, pt = letterbox(img)
    inp = lb.reshape(1, 1280, 1280, 3)
    o_r = rknn.inference(inputs=[inp])[0].astype(np.float64)  # (1,84,8400)
    o_o = sess.run(None, {iname: inp.transpose(0, 3, 1, 2).astype(np.float32)
                          / 255.0})[0].astype(np.float64)

    print("shape rknn", o_r.shape, "onnx", o_o.shape)
    d = np.abs(o_r - o_o)
    box_d, cls_d = d[:, :4, :], d[:, 4:, :]
    print(f"box通道: mean={box_d.mean():.5f} max={box_d.max():.4f}")
    print(f"cls通道: mean={cls_d.mean():.5f} max={cls_d.max():.4f}")
    s_r = o_r[0, 4:, :].max(axis=0)
    s_o = o_o[0, 4:, :].max(axis=0)
    sd = np.abs(s_r - s_o)
    print(f"top1分数: mean={sd.mean():.5f} p50={np.percentile(sd, 50):.5f} "
          f"p95={np.percentile(sd, 95):.5f} max={sd.max():.4f}")
    print(f"conf>=0.25 锚点数: rknn={int((s_r >= 0.25).sum())} "
          f"onnx={int((s_o >= 0.25).sum())}")
    print(f"决策翻转数(仅一侧>=0.25): "
          f"{int(((s_r >= 0.25) != (s_o >= 0.25)).sum())}")
    top = np.argsort(-s_o)[:5]
    for t in top:
        print(f"anchor{t}: rknn_box={np.round(o_r[0, :4, t], 2)} "
              f"onnx_box={np.round(o_o[0, :4, t], 2)} "
              f"score_r={s_r[t]:.4f} score_o={s_o[t]:.4f}")
    rknn.release()


if __name__ == "__main__":
    main()
