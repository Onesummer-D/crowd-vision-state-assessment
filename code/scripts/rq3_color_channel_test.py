# -*- coding: utf-8 -*-
"""RQ3 非对称颜色通道顺序测试（RQ3第二阶段复审 P0-3）。

合成图（左半视觉蓝 / 右半视觉红，R 与 B 处处不等）依次过三端，判定：
- 正确链路（恰好一次 BGR→RGB）下三端输出一致；
- 故意 BGR 直送的错误链路输出与正确链路存在可检测差异（证明测试有分辨力，
  也反证旧版"两端同错互洽"的失效模式）。

分两腿运行：
- Windows venv：  python scripts/rq3_color_channel_test.py --leg pt --imgsz 1280
      （PyTorch predict + ONNXRuntime 各跑一次正确/错误输入）
- WSL rknn232：   python scripts/rq3_color_channel_test.py --leg rknn --imgsz 1280 \
      --onnx outputs/exp_rq3_rknn_pc/e4a_best_1280.onnx
      （RKNN 模拟器正确/错误输入各一次 + onnxruntime 参照）

输出：outputs/exp_rq3_real32/color_test_{leg}.json，合并核对人工/脚本能做。
"""
import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
from rq3_preprocess import (  # noqa: E402
    CONF_MAIN, MAX_DET_MAIN, NMS_IOU_MAIN,
    bgr_to_rgb, letterbox_bgr, make_asymmetric_color_image, onnx_input,
    rknn_input,
)

OUT = REPO / "outputs" / "exp_rq3_real32"
OUT.mkdir(parents=True, exist_ok=True)


def synth_path(imgsz):
    """确定性合成图（BGR png）。左右不对称：左半 B=(255,0,0)，右半 R=(0,0,255)。"""
    p = OUT / "asymmetric_color.png"
    if not p.exists():
        base = make_asymmetric_color_image(h=max(96, imgsz // 4),
                                           w=max(128, imgsz // 3))
        cv2.imwrite(str(p), base)
    return p


def nms_numpy(raw, conf=CONF_MAIN, iou_thr=NMS_IOU_MAIN, max_det=MAX_DET_MAIN):
    """单类 numpy NMS（与 ultralytics 同参数；RKNN 腿参照用）。"""
    pred = raw[0].T
    xywh, scores = pred[:, :4], pred[:, 4]
    m = scores >= conf
    xywh, scores = xywh[m], scores[m]
    if len(scores) == 0:
        return []
    order = scores.argsort()[::-1][:max_det]
    keep = []
    while order.size:
        i = order[0]
        keep.append(i)
        xx1 = np.maximum(xywh[i, 0] - xywh[i, 2] / 2,
                         xywh[order[1:], 0] - xywh[order[1:], 2] / 2)
        yy1 = np.maximum(xywh[i, 1] - xywh[i, 3] / 2,
                         xywh[order[1:], 1] - xywh[order[1:], 3] / 2)
        xx2 = np.minimum(xywh[i, 0] + xywh[i, 2] / 2,
                         xywh[order[1:], 0] + xywh[order[1:], 2] / 2)
        yy2 = np.minimum(xywh[i, 1] + xywh[i, 3] / 2,
                         xywh[order[1:], 1] + xywh[order[1:], 3] / 2)
        inter = np.maximum(0, xx2 - xx1) * np.maximum(0, yy2 - yy1)
        a = xywh[order[1:], 2] * xywh[order[1:], 3]
        ai = xywh[i, 2] * xywh[i, 3]
        iou = inter / np.maximum(a + ai - inter, 1e-9)
        order = order[1:][iou <= iou_thr]
    d = np.concatenate([xywh[keep, :4], scores[keep, None]], axis=1)
    return d.tolist()


def prep_pair(p, imgsz):
    """返回 (正确 RGB 输入元组, 错误 BGR 输入元组, prep_meta)。"""
    img = cv2.imread(str(p))
    lb, r, pl, pt = letterbox_bgr(img, imgsz)
    rgb = bgr_to_rgb(lb)
    prep = {"r": r, "pad_l": pl, "pad_t": pt,
            "orig_h": img.shape[0], "orig_w": img.shape[1],
            "rgb_u8": rgb, "bgr_u8": lb}
    return prep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--leg", required=True, choices=["pt", "rknn"])
    ap.add_argument("--weights", default=str(
        REPO / "outputs/exp_e4a_formal_yolov8n_sgd_b8_mix/weights/best.pt"))
    ap.add_argument("--onnx", default=str(
        REPO / "outputs/exp_rq3_rknn_pc/e4a_best_1280.onnx"))
    ap.add_argument("--imgsz", type=int, default=1280)
    ap.add_argument("--nc", type=int, default=1)
    args = ap.parse_args()

    p = synth_path(args.imgsz)
    prep = prep_pair(p, args.imgsz)
    report = {"leg": args.leg, "image": str(p), "imgsz": args.imgsz,
              "correct": None, "wrong": None}

    if args.leg == "pt":
        from ultralytics import YOLO
        model = YOLO(args.weights)
        res = model.predict(str(p), imgsz=args.imgsz, conf=CONF_MAIN,
                            iou=NMS_IOU_MAIN, max_det=MAX_DET_MAIN,
                            verbose=False)[0]
        d = res.boxes.xyxy.cpu().numpy()
        c = res.boxes.conf.cpu().numpy()
        report["correct"] = {"pt_dets": np.concatenate(
            [d, c[:, None]], axis=1).tolist() if len(d) else []}
        report["note_pt"] = ("ultralytics 内部 BGR→RGB（preprocess 源码核验），"
                             "predict 收 BGR 文件 = 正确链路")
        # 原始输出层差异（判别力来源：合成图无人物，检出恒空，
        # 必须比原始分数才能证明通道序被正确处理）
        import torch
        rt = torch.from_numpy(prep["rgb_u8"]).permute(2, 0, 1)[None].float() / 255.0
        bt = torch.from_numpy(prep["bgr_u8"]).permute(2, 0, 1)[None].float() / 255.0
        with torch.no_grad():
            r_raw = model.model(rt.to(next(model.model.parameters()).device))[0]
            b_raw = model.model(bt.to(next(model.model.parameters()).device))[0]
        report["correct"]["pt_raw_cls_max"] = float(r_raw[0, 4].max())
        report["correct"]["pt_raw_box_mean"] = float(r_raw[0, :4].mean())
        report["wrong"] = {
            "pt_raw_cls_max": float(b_raw[0, 4].max()),
            "pt_raw_box_mean": float(b_raw[0, :4].mean()),
            "note": "故意把 BGR 当 RGB 喂入（模拟旧脚本错误链路）",
        }
        # 真实图像判别检查（首张清单图）：正确链路 vs 错误链路
        import csv as _csv
        mrows = list(_csv.DictReader(open(OUT / "manifest_32.csv", encoding="utf-8")))
        rp = REPO.parent / mrows[0]["img_path"]
        rimg = cv2.imread(str(rp))
        rlb, _, _, _ = letterbox_bgr(rimg, args.imgsz)
        rrgb = bgr_to_rgb(rlb)
        res_r = model.predict(str(rp), imgsz=args.imgsz, conf=CONF_MAIN,
                              iou=NMS_IOU_MAIN, max_det=MAX_DET_MAIN,
                              verbose=False)[0]
        d_ok = len(res_r.boxes)
        conf_ok = float(res_r.boxes.conf.max()) if d_ok else None
        from ultralytics.utils.nms import non_max_suppression  # 8.4.150 已迁出 ops
        wt = torch.from_numpy(rlb).permute(2, 0, 1)[None].float() / 255.0
        with torch.no_grad():
            w_raw = model.model(wt.to(next(model.model.parameters()).device))
        pw = non_max_suppression(w_raw, CONF_MAIN, NMS_IOU_MAIN, None,
                                 False, max_det=MAX_DET_MAIN,
                                 nc=args.nc)[0]
        report["real_image_check"] = {
            "image_id": mrows[0]["image_id"],
            "correct_dets_n": int(d_ok),
            "correct_conf_max": conf_ok,
            "wrong_dets_n": 0 if pw is None else int(len(pw)),
            "wrong_conf_max": None if pw is None or len(pw) == 0
                              else float(pw[:, 4].max()),
            "interpretation": "正确链路（predict）与错误链路（BGR 当 RGB）"
                              "检出数/分数应存在可检测差异",
        }
    else:
        import onnxruntime as ort
        from rknn.api import RKNN  # noqa
        sess = ort.InferenceSession(args.onnx, providers=["CPUExecutionProvider"])
        in_name = sess.get_inputs()[0].name

        rknn = RKNN(verbose=False)
        rknn.config(mean_values=[[0, 0, 0]], std_values=[[255, 255, 255]],
                    target_platform="rk3588")
        assert rknn.load_onnx(model=args.onnx) == 0
        assert rknn.build(do_quantization=False) == 0
        assert rknn.init_runtime() == 0

        def run(raw_provider):
            o_rknn = rknn.inference(inputs=[raw_provider("rknn")])[0]
            o_onnx = sess.run(None, {in_name: raw_provider("onnx")})[0]
            return {"rknn_top1_cls_max": float(o_rknn[0, 4].max()),
                    "onnx_top1_cls_max": float(o_onnx[0, 4].max()),
                    "rknn_dets": nms_numpy(o_rknn),
                    "onnx_dets": nms_numpy(o_onnx),
                    "raw_cosine": float(
                        np.dot(o_rknn.ravel(), o_onnx.ravel()) /
                        (np.linalg.norm(o_rknn) * np.linalg.norm(o_onnx)
                         + 1e-12))}

        def correct(which):
            if which == "rknn":
                return rknn_input(prep["rgb_u8"])
            return onnx_input(prep["rgb_u8"])

        def wrong(which):
            if which == "rknn":
                return rknn_input(prep["bgr_u8"])  # 故意不转换
            return onnx_input(prep["bgr_u8"])

        report["correct"] = run(correct)
        report["wrong"] = run(wrong)
        rknn.release()

    out = OUT / f"color_test_{args.leg}.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    print(f"报告: {out}")
    print(json.dumps(report.get("correct", {}), ensure_ascii=False)[:400])


if __name__ == "__main__":
    main()
