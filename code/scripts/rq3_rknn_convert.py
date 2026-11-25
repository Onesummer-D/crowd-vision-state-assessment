# -*- coding: utf-8 -*-
"""RQ3 二阶段：ONNX → RKNN(FP16) 转换 + 模拟器推理与一致性对照。

在 WSL2 Ubuntu（micromamba 环境 rknn232，rknn-toolkit2 2.3.2，Python 3.12）中运行；
Windows 训练 venv 不装 rknn-toolkit2，避免污染训练环境（RQ3 一阶段方案约定）。

流程（每步失败即落盘失败日志并退出非零，不静默跳过）：
1. RKNN.config(target_platform='rk3588') + load_onnx（静态 1280 输入，opset 17）
2. build(do_quantization=False) → FP16 RKNN；export_rknn 落盘
3. init_runtime()（模拟器，**非真实 NPU**）→ 真实开发集图像推理
4. 与 ONNXRuntime 输出逐通道分型对照（框回归看相对误差，类别分数看绝对误差）
5. 坐标还原 + conf=0.25 过滤 + NMS 后给出检出数，与主口径可比

预处理后处理契约（与训练/主口径统一）：
- 颜色：RKNN 默认输入为 NHWC BGR uint8，与 OpenCV 读图一致
- 归一化：mean=0, std=255（等价 /255；不做训练集 mean/std 标准化）
- letterbox：1280×1280 保持长宽比填充 114（与 ultralytics 默认一致）
- 坐标还原：y 减 pad_top、x 减 pad_left 后除以 scale，clip 到原图
- 输出布局：YOLOv8 单类检测头 (1, 5, 33600)（4 框 + 1 类分数；33600=1280 三尺度锚点）
  → transpose 为 (33600, 5)；B0 80 类为 (1, 84, 33600)，后处理需取 person 通道

一致性通过口径（FP16 模拟器，2026-11-26 翻转个案后修订）：
- **主判据（最终检出等价）**：每图 NMS 后保留检出数一致，且按 IoU≥0.5
  贪心配对全部成功，配对分数差 <0.01；
- 辅助指标：类别分数 max 差 <0.01、框回归相对 mean 差 <1e-2；
- 原始锚点决策翻转数仅作记录——若翻转锚点在任一侧被 NMS 吸收或为
  重复检出（与保留检出 IoU≥0.5），不改变最终检出，判为良性
  （E0 实测个案：翻转分数 0.2438/0.2511，NMS 吸收，与保留检出 IoU=0.933）。
原始输出 mean_abs 不设限（差异集中于框回归通道的 FP16 精度）。

用法（WSL 内，code/ 目录的 /mnt 路径）：
    ~/bin/micromamba run -n rknn232 python scripts/rq3_rknn_convert.py \
        --onnx outputs/exp_rq3_rknn_pc/e0_best_1280.onnx --model-name E0
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "outputs" / "exp_rq3_rknn"
# 开发集固定真实图像（冻结清单内，与主口径同源；禁止用测试集）
DEV_IMG = REPO / "outputs" / "exp_rq1_data_prep" / "dev_ids_coco200.csv"
IMG_ROOT_COCO = REPO.parent / "data" / "coco" / "val2017"
IMG_ROOT_CH = REPO.parent / "data" / "crowdhuman" / "Images"
N_CHECK = 8  # 一致性对照图像数（受模拟器速度限制）

CONTRACT = {
    "imgsz": 1280, "color": "BGR(NHWC uint8)", "normalize": "mean=0 std=255",
    "letterbox_fill": 114, "output_layout": "(1,84,8400)->(8400,84)",
    "conf": 0.25, "iou_nms": 0.45,
}


def letterbox(im, new=1280):
    import cv2
    h, w = im.shape[:2]
    r = new / max(h, w)
    nh, nw = int(round(h * r)), int(round(w * r))
    im2 = cv2.resize(im, (nw, nh), interpolation=cv2.INTER_LINEAR)
    top, left = (new - nh) // 2, (new - nw) // 2
    bottom, right = new - nh - top, new - nw - left
    return (cv2.copyMakeBorder(im2, top, bottom, left, right,
                               cv2.BORDER_CONSTANT, value=(114, 114, 114)),
            r, left, top)


def nms_xyxy(dets, iou_thr=0.45):
    """dets: (N,6) x1y1x2y2,score,cls（单类可省 cls）。"""
    if len(dets) == 0:
        return dets
    order = dets[:, 4].argsort()[::-1]
    keep = []
    while order.size:
        i = order[0]
        keep.append(i)
        xx1 = np.maximum(dets[i, 0], dets[order[1:], 0])
        yy1 = np.maximum(dets[i, 1], dets[order[1:], 1])
        xx2 = np.minimum(dets[i, 2], dets[order[1:], 2])
        yy2 = np.minimum(dets[i, 3], dets[order[1:], 3])
        inter = np.maximum(0, xx2 - xx1) * np.maximum(0, yy2 - yy1)
        area_i = (dets[i, 2] - dets[i, 0]) * (dets[i, 3] - dets[i, 1])
        area_o = (dets[order[1:], 2] - dets[order[1:], 0]) * \
                 (dets[order[1:], 3] - dets[order[1:], 1])
        iou = inter / np.maximum(area_i + area_o - inter, 1e-9)
        order = order[1:][iou <= iou_thr]
    return dets[keep]


def postprocess(raw, scale, pad_l, pad_t, orig_w, orig_h, conf=0.25,
                person_channel=None):
    """raw: (1,4+C,A) float32（模拟器输出）→ 原图坐标检出。
    person_channel: 80 类模型取该类通道索引；None（单类）取全部类通道 max。"""
    pred = raw[0].T  # (A,4+C): cx,cy,w,h,cls_scores...
    xywh = pred[:, :4]
    if person_channel is None:
        scores = pred[:, 4:].max(axis=1)
    else:
        scores = pred[:, 4 + person_channel]
    mask = scores >= conf
    if not mask.any():
        return np.zeros((0, 6))
    xywh, scores = xywh[mask], scores[mask]
    x1 = (xywh[:, 0] - xywh[:, 2] / 2 - pad_l) / scale
    y1 = (xywh[:, 1] - xywh[:, 3] / 2 - pad_t) / scale
    x2 = (xywh[:, 0] + xywh[:, 2] / 2 - pad_l) / scale
    y2 = (xywh[:, 1] + xywh[:, 3] / 2 - pad_t) / scale
    x1, x2 = np.clip(x1, 0, orig_w), np.clip(x2, 0, orig_w)
    y1, y2 = np.clip(y1, 0, orig_h), np.clip(y2, 0, orig_h)
    dets = np.stack([x1, y1, x2, y2, scores], axis=1)
    return nms_xyxy(dets)


def match_dets(dr, do, iou_thr=0.5):
    """贪心 IoU 配对两列检出（dr/do: (N,5) x1y1x2y2,score）。
    返回 (pairs, 未配对rknn索引, 未配对onnx索引)。"""
    pairs, used_o = [], set()
    for i in range(len(dr)):
        best_j, best_iou = -1, iou_thr
        for j in range(len(do)):
            if j in used_o:
                continue
            xx1 = max(dr[i, 0], do[j, 0])
            yy1 = max(dr[i, 1], do[j, 1])
            xx2 = min(dr[i, 2], do[j, 2])
            yy2 = min(dr[i, 3], do[j, 3])
            inter = max(0, xx2 - xx1) * max(0, yy2 - yy1)
            a1 = (dr[i, 2] - dr[i, 0]) * (dr[i, 3] - dr[i, 1])
            a2 = (do[j, 2] - do[j, 0]) * (do[j, 3] - do[j, 1])
            iou = inter / max(a1 + a2 - inter, 1e-9)
            if iou >= best_iou:
                best_iou, best_j = iou, j
        if best_j >= 0:
            used_o.add(best_j)
            pairs.append((i, best_j))
    return pairs, [i for i in range(len(dr))
                   if i not in {p[0] for p in pairs}], \
        [j for j in range(len(do)) if j not in used_o]


def fail(stage, msg, report):
    report["failed_stage"] = stage
    report["error"] = msg
    OUT.mkdir(parents=True, exist_ok=True)
    name = report["model"].replace("/", "_")
    (OUT / f"{name}_rknn_FAIL.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[FAIL] {stage}: {msg}", file=sys.stderr)
    sys.exit(1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--onnx", required=True)
    ap.add_argument("--model-name", required=True)  # E0 / E4a / B0
    ap.add_argument("--img-root", default=str(IMG_ROOT_COCO),
                    help="真实图像根目录（默认 COCO val2017，可选 CH）")
    ap.add_argument("--person-channel", type=int, default=None,
                    help="80 类模型（如 B0）的 person 类通道索引（COCO=0）；"
                         "单类模型不用传（默认取全部类别通道的 max）")
    args = ap.parse_args()

    from rknn.api import RKNN  # noqa: E402（须在 rknn 环境内运行）

    import cv2
    import onnxruntime as ort

    report = {"model": args.model_name, "onnx": str(args.onnx),
              "contract": CONTRACT, "runtime": "simulator(非真实NPU)",
              "steps": []}
    OUT.mkdir(parents=True, exist_ok=True)
    tag = args.model_name.replace("/", "_")
    rknn_path = OUT / f"{tag}_fp16.rknn"

    def log(step, ok=True, **kw):
        report["steps"].append({"step": step, "ok": ok, **kw})
        print(f"[{'OK' if ok else 'FAIL'}] {step} {kw}")

    # ---- 1. 转换 FP16 ----
    rknn = RKNN(verbose=False)
    if rknn.config(mean_values=[[0, 0, 0]], std_values=[[255, 255, 255]],
                   target_platform="rk3588") != 0:
        fail("config", "rknn.config 返回非 0", report)
    log("config", mean=0, std=255, platform="rk3588")
    try:
        load_rc = rknn.load_onnx(model=args.onnx)
    except Exception as e:
        fail("load_onnx", f"load_onnx 异常: {type(e).__name__}: {e}", report)
    if load_rc != 0:
        fail("load_onnx", f"无法加载 {args.onnx}", report)
    log("load_onnx")
    try:
        build_rc = rknn.build(do_quantization=False)
    except Exception as e:  # toolkit 内部 bug 会以异常形式抛出而非返回非 0
        fail("build_fp16", f"FP16 构建异常: {type(e).__name__}: {e}", report)
    if build_rc != 0:
        fail("build_fp16", "FP16 构建失败（完整日志见 stderr）", report)
    log("build_fp16", quantization=False)
    if rknn.export_rknn(str(rknn_path)) != 0:
        fail("export", "export_rknn 失败", report)
    log("export", path=str(rknn_path), bytes=rknn_path.stat().st_size)

    # ---- 2. 模拟器推理 + 与 ONNXRuntime 对照 ----
    if rknn.init_runtime() != 0:
        fail("init_runtime", "模拟器初始化失败", report)
    log("init_runtime", note="x86 模拟器，不代表真实 NPU 精度/速度")

    sess = ort.InferenceSession(args.onnx, providers=["CPUExecutionProvider"])
    in_name = sess.get_inputs()[0].name  # 期望 (1,3,1280,1280) float32

    import csv
    ids = [r["image_id"] for r in
           csv.DictReader(open(DEV_IMG, encoding="utf-8"))][:N_CHECK]

    diffs, det_counts, flips = [], {"rknn": [], "onnx": []}, []
    n_ch = None
    conf = CONTRACT["conf"]
    for iid in ids:
        img_path = Path(args.img_root) / f"{int(iid):012d}.jpg"
        if not img_path.exists():
            img_path = Path(args.img_root) / f"{iid}.jpg"
        img = cv2.imread(str(img_path))
        if img is None:
            fail("read_image", f"图像不存在: {img_path}", report)
        oh, ow = img.shape[:2]
        lb, scale, pl, pt = letterbox(img)
        inp_u8 = lb.reshape(1, 1280, 1280, 3)  # NHWC BGR uint8（RKNN 契约）

        out_rknn = rknn.inference(inputs=[inp_u8])[0]  # (1,4+C,A)
        inp_f32 = inp_u8.transpose(0, 3, 1, 2).astype(np.float32) / 255.0
        out_onnx = sess.run(None, {in_name: inp_f32})[0]

        if out_rknn.shape != out_onnx.shape:
            fail("shape", f"输出 shape 不一致: {out_rknn.shape} vs {out_onnx.shape}",
                 report)
        n_ch = int(out_rknn.shape[1])
        d = np.abs(out_rknn.astype(np.float64) - out_onnx.astype(np.float64))
        # 通道分型：0-3 为框回归（值域大，看相对误差）；分数通道看绝对误差——
        # B0 80 类时只统计实际使用的 person 通道，其余类通道不作判定依据；
        # 且只在"潜在检出区"（任一侧分数≥0.1，远低于 0.25 工作点）统计，
        # 全锚点 max 仅作记录（低分垃圾锚点的绝对差无操作意义）
        box_rel = (d[:, :4, :] / (np.abs(out_onnx[:, :4, :]) + 1e-6)).mean()
        if args.person_channel is None:
            sc_r_all, sc_o_all = out_rknn[0, 4:, :], out_onnx[0, 4:, :]
        else:
            sc_r_all = out_rknn[0, 4 + args.person_channel, :].reshape(1, -1)
            sc_o_all = out_onnx[0, 4 + args.person_channel, :].reshape(1, -1)
        sc_r = sc_r_all.max(axis=0) if sc_r_all.shape[0] > 1 else sc_r_all[0]
        sc_o = sc_o_all.max(axis=0) if sc_o_all.shape[0] > 1 else sc_o_all[0]
        region = np.maximum(sc_r, sc_o) >= 0.1
        cls_max = float(d[:, 4:, :][:, :, region].max()) if region.any() else 0.0
        cls_max_global = float(d[:, 4:, :].max())
        s_r, s_o = sc_r, sc_o
        flip = int(((s_r >= conf) != (s_o >= conf)).sum())
        flips.append(flip)
        diffs.append({"mean_abs": float(d.mean()), "max_abs": float(d.max()),
                      "box_rel_mean": float(box_rel),
                      "cls_max_abs(score≥0.1区)": cls_max,
                      "cls_max_abs(全锚点,仅记录)": cls_max_global,
                      "decision_flips@0.25": flip})

        dr = postprocess(out_rknn.astype(np.float32), scale, pl, pt, ow, oh,
                         person_channel=args.person_channel)
        do = postprocess(out_onnx.astype(np.float32), scale, pl, pt, ow, oh,
                         person_channel=args.person_channel)
        det_counts["rknn"].append(int(len(dr)))
        det_counts["onnx"].append(int(len(do)))
        pairs, unr, uno = match_dets(dr, do)
        score_diffs = [abs(float(dr[i, 4]) - float(do[j, 4]))
                       for i, j in pairs]
        diffs[-1]["det_pairs"] = len(pairs)
        diffs[-1]["unmatched_rknn"] = len(unr)
        diffs[-1]["unmatched_onnx"] = len(uno)
        diffs[-1]["pair_score_diff_max"] = (max(score_diffs)
                                            if score_diffs else 0.0)

    count_match = sum(a == b for a, b in zip(det_counts["rknn"],
                                             det_counts["onnx"]))
    mr = float(np.mean([x["box_rel_mean"] for x in diffs]))
    cm = float(np.max([x["cls_max_abs(score≥0.1区)"] for x in diffs]))
    cm_g = float(np.max([x["cls_max_abs(全锚点,仅记录)"] for x in diffs]))
    tf = int(sum(flips))
    pair_ok = all(x["unmatched_rknn"] == 0 and x["unmatched_onnx"] == 0
                  for x in diffs)
    score_ok = max((x["pair_score_diff_max"] for x in diffs), default=0.0) < 0.01
    passed = (count_match == len(ids) and pair_ok and score_ok and mr < 1e-2)
    report["consistency"] = {
        "per_image": diffs,
        "output_channels": n_ch,
        "box_rel_mean(平均)": mr,
        "cls_max_abs(score≥0.1区)": cm,
        "cls_max_abs(全锚点,仅记录)": cm_g,
        "decision_flips@0.25(合计,仅记录)": tf,
        "det_count_match": f"{count_match}/{len(ids)}",
        "det_pairs_all_matched": pair_ok,
        "pair_score_diff_max": max((x["pair_score_diff_max"]
                                    for x in diffs), default=0.0),
        "passed": passed,
        "tolerance": "FP16模拟器口径（主判据=最终检出等价）：NMS后检出数一致 且 "
                     "IoU≥0.5贪心配对全部成功 且 配对分数差<0.01 且 框回归相对mean"
                     "<1e-2；cls分数区/全锚点max与原始锚点翻转均为记录项"
                     "（B0仅统计person通道；E0个案证实阈下重复锚点的分数噪声"
                     "不影响最终检出）",
    }
    report["det_counts"] = det_counts
    log("consistency", passed=passed, box_rel_mean=round(mr, 6),
        cls_max_abs=round(cm, 5), flips=tf, count_match=count_match,
        pairs_all_matched=pair_ok)

    rknn.release()
    report["status"] = "PASS" if passed else "FAIL"
    (OUT / f"{tag}_rknn_fp16_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"报告: {OUT / f'{tag}_rknn_fp16_report.json'}")
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
