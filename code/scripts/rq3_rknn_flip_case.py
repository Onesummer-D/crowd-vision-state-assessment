# -*- coding: utf-8 -*-
"""定位 E0 第 7 张开发集图像上 conf=0.25 决策翻转的具体锚点。

背景：三端对照 8/8 检出数一致，但全量锚点比对发现 1 个决策翻转
（rknn 与 onnx 对同一锚点的分数分居 0.25 两侧）。需查明：
翻转锚点的两侧分数、翻转检出是否被 NMS 吸收、若保留则与邻近检出的 IoU。

用法（WSL，code/ 目录）：
    ~/bin/micromamba run -n rknn232 python scripts/rq3_rknn_flip_case.py
"""
import csv
import sys
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rq3_rknn_convert import (DEV_IMG, IMG_ROOT_COCO, CONTRACT, letterbox,  # noqa: E402
                              nms_xyxy)

from rknn.api import RKNN  # noqa: E402


def postprocess_full(raw, scale, pad_l, pad_t, orig_w, orig_h,
                     conf=0.25, iou_thr=0.45):
    """带调试信息的完整后处理：返回保留/被NMS吸收的检出。"""
    pred = raw[0].T
    xywh, scores = pred[:, :4], pred[:, 4:].max(axis=1)
    order_all = np.argsort(-scores)
    boxes = np.stack([
        (xywh[:, 0] - xywh[:, 2] / 2 - pad_l) / scale,
        (xywh[:, 1] - xywh[:, 3] / 2 - pad_t) / scale,
        (xywh[:, 0] + xywh[:, 2] / 2 - pad_l) / scale,
        (xywh[:, 1] + xywh[:, 3] / 2 - pad_t) / scale,
        scores], axis=1)
    order = scores.argsort()[::-1]
    keep = []
    while order.size:
        i = int(order[0])
        keep.append(i)
        xx1 = np.maximum(boxes[i, 0], boxes[order[1:], 0])
        yy1 = np.maximum(boxes[i, 1], boxes[order[1:], 1])
        xx2 = np.minimum(boxes[i, 2], boxes[order[1:], 2])
        yy2 = np.minimum(boxes[i, 3], boxes[order[1:], 3])
        inter = np.maximum(0, xx2 - xx1) * np.maximum(0, yy2 - yy1)
        ai = (boxes[i, 2] - boxes[i, 0]) * (boxes[i, 3] - boxes[i, 1])
        ao = (boxes[order[1:], 2] - boxes[order[1:], 0]) * \
             (boxes[order[1:], 3] - boxes[order[1:], 1])
        iou = inter / np.maximum(ai + ao - inter, 1e-9)
        order = order[1:][iou <= iou_thr]
    kept_idx = set(keep)
    above = set(np.where(scores >= conf)[0].tolist())
    return {"kept_after_nms": kept_idx & above, "absorbed_by_nms": above - kept_idx,
            "scores": scores, "xywh": xywh, "boxes": boxes, "order": order_all}


def main():
    conf = CONTRACT["conf"]
    rknn = RKNN(verbose=False)
    rknn.config(mean_values=[[0, 0, 0]], std_values=[[255, 255, 255]],
                target_platform="rk3588")
    assert rknn.load_onnx(model="outputs/exp_rq3_rknn_pc/e0_best_1280.onnx") == 0
    assert rknn.build(do_quantization=False) == 0
    assert rknn.init_runtime() == 0
    sess = ort.InferenceSession("outputs/exp_rq3_rknn_pc/e0_best_1280.onnx",
                                providers=["CPUExecutionProvider"])
    iname = sess.get_inputs()[0].name

    ids = [r["image_id"] for r in csv.DictReader(open(DEV_IMG, encoding="utf-8"))]
    iid = ids[6]  # 第 7 张（索引 6）有 1 个翻转
    img = cv2.imread(str(Path(str(IMG_ROOT_COCO)) / f"{int(iid):012d}.jpg"))
    oh, ow = img.shape[:2]
    lb, scale, pl, pt = letterbox(img)
    inp = lb.reshape(1, 1280, 1280, 3)
    o_r = rknn.inference(inputs=[inp])[0].astype(np.float64)
    o_o = sess.run(None, {iname: inp.transpose(0, 3, 1, 2).astype(np.float32)
                          / 255.0})[0].astype(np.float64)

    s_r, s_o = o_r[0, 4:, :].max(axis=0), o_o[0, 4:, :].max(axis=0)
    flip_idx = np.where((s_r >= conf) != (s_o >= conf))[0]
    print(f"翻转锚点: {flip_idx.tolist()}")
    pr = postprocess_full(o_r, scale, pl, pt, ow, oh, conf)
    po = postprocess_full(o_o, scale, pl, pt, ow, oh, conf)

    for t in flip_idx:
        print(f"anchor {t}: rknn_score={s_r[t]:.6f} onnx_score={s_o[t]:.6f}")
        print(f"  rknn侧 保留={t in pr['kept_after_nms']} 吸收={t in pr['absorbed_by_nms']}")
        print(f"  onnx侧 保留={t in po['kept_after_nms']} 吸收={t in po['absorbed_by_nms']}")
        # 与另一侧保留检出的 IoU
        side = pr if t in pr["kept_after_nms"] else po
        other = po if side is pr else pr
        b = side["xywh"][t]
        box = np.array([(b[0] - b[2] / 2 - pl) / scale, (b[1] - b[3] / 2 - pt) / scale,
                        (b[0] + b[2] / 2 - pl) / scale, (b[1] + b[3] / 2 - pt) / scale])
        print(f"  翻转框(原图坐标): {np.round(box, 1)}")
        for k in other["kept_after_nms"]:
            kb = other["xywh"][k]
            kbox = np.array([(kb[0] - kb[2] / 2 - pl) / scale,
                             (kb[1] - kb[3] / 2 - pt) / scale,
                             (kb[0] + kb[2] / 2 - pl) / scale,
                             (kb[1] + kb[3] / 2 - pt) / scale])
            xx1, yy1 = np.maximum(box[0], kbox[0]), np.maximum(box[1], kbox[1])
            xx2, yy2 = np.minimum(box[2], kbox[2]), np.minimum(box[3], kbox[3])
            inter = max(0, xx2 - xx1) * max(0, yy2 - yy1)
            a1 = (box[2] - box[0]) * (box[3] - box[1])
            a2 = (kbox[2] - kbox[0]) * (kbox[3] - kbox[1])
            iou = inter / max(a1 + a2 - inter, 1e-9)
            if iou > 0.3:
                print(f"  与另一侧保留锚点{k} IoU={iou:.3f}（其分数 "
                      f"rknn={s_r[k]:.4f} onnx={s_o[k]:.4f}）")
    rknn.release()


if __name__ == "__main__":
    main()
