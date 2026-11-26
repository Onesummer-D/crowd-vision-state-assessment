# -*- coding: utf-8 -*-
"""RQ3：ONNX → RKNN(FP16/INT8) 转换 + 模拟器推理 + 三端对照（2026-11-26 复审整改版）。

在 WSL2 Ubuntu（micromamba 环境 rknn232，rknn-toolkit2 2.3.2，Python 3.12）中运行；
Windows 训练 venv 不装 rknn-toolkit2，避免污染训练环境（RQ3 一阶段方案约定）。

两种模式：
1. 自检模式（默认）：--onnx + --model-name，对清单图像跑 RKNN 与 ONNXRuntime
   逐通道对照 + 最终检出配对（NMS 用 --nms，主口径 0.7）。
2. 原始输出导出模式：加 --dump <npz>，仅跑 RKNN 推理并逐图保存原始输出
   与 letterbox 元数据，供 Windows venv 侧 `rq3_ref_compare32.py` 做
   PyTorch/ONNXRuntime/RKNN 三端统一后处理对照（后处理统一走 ultralytics
   ops.non_max_suppression，保证与正式评价入口一致）。

预处理契约（复审 P0-1/2 整改后，统一走 scripts/rq3_preprocess.py）：
- 颜色：cv2.imread BGR → letterbox → **唯一一次 BGR→RGB**；
  RKNN 不做颜色转换（2.3.2 实测），Ultralytics 预测入口内部 BGR→RGB
  （8.4.150 BasePredictor.preprocess 源码核验）——旧版直送 BGR 系两端
  同错输入互洽，已与原模型契约偏离，2026-11-26 起修正。
- 归一化：ONNX 路径手动 /255（NCHW float32）；RKNN 路径喂 uint8 NHWC
  RGB 0-255，/255 由 rknn.config mean=0/std=255 施加（不重复）。
- letterbox：灰度 114 填充，与 ultralytics 默认一致。
- 输出布局：检测头 (1,4+C,A) → transpose (A,4+C)；E4-a 单类 1280 输入
  (1,5,33600)、960 (1,5,18900)、640 (1,5,8400)；B0 80 类 (1,84,A)
  （复审 P0-6：旧契约 (1,84,8400) 为历史残留，已修正）。

一致性口径（2026-11-26 复审修订）：
- NMS IoU 主口径 **0.7**（与 RQ1 正式评价 configs 一致）；0.45 为历史部署
  探索口径，仅旧报告留存（复审 P0-4）。
- 主判据（最终检出等价）：每图 NMS 后检出数一致，IoU≥0.5 贪心配对全部
  成功，配对分数差 <0.01；框回归/分数通道差异与锚点翻转均为记录项。
- INT8 口径不变：只以最终检出等价为主判据，量化噪声指标为记录项；
  golden（浮点模拟器）对 ONNX 的管线自洽校验一并记录。

INT8 反量化说明（避免重蹈首轮 FAIL 覆辙）：
rknn-toolkit2 **2.3.2 的 RKNN.inference 没有 data_type 参数**，量化模型在
模拟器上返回原生 int8 原始值，与 FP32 直接比对会产生检出全 0、max_abs
数百的假差异（首轮 INT8 FAIL 即此因）。且 load_rknn 不支持模拟器推理。
INT8 对照改用官方 accuracy_analysis（输入 NCHW float32 npy，0-255）：
simulator/npy/output0.npy 已反量化回 float32，golden/npy/output0.npy 为
浮点模型同输入参照（管线自洽校验）；每张图单独调用一次（独立 output_dir）。

用法（WSL 内，code/ 目录的 /mnt 路径）：
    # 自检（FP16）
    ~/bin/micromamba run -n rknn232 python scripts/rq3_rknn_convert.py \
        --onnx outputs/exp_rq3_rknn_pc/e4a_best_1280.onnx --model-name E4a
    # 导出 32 张原始输出给三端对照
    ~/bin/micromamba run -n rknn232 python scripts/rq3_rknn_convert.py \
        --onnx outputs/exp_rq3_rknn_pc/e4a_best_1280.onnx --model-name E4a \
        --manifest outputs/exp_rq3_real32/manifest_32.csv \
        --dump outputs/exp_rq3_real32/rknn_raw_32.npz
    # INT8（校准仅用训练来源图像）
    ~/bin/micromamba run -n rknn232 python scripts/rq3_rknn_convert.py \
        --onnx outputs/exp_rq3_rknn_pc/e4a_best_1280.onnx --model-name E4a \
        --int8 --dataset outputs/exp_rq3_rknn/calibration_train200.txt
"""
import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
from rq3_preprocess import (  # noqa: E402
    CONF_MAIN, NMS_IOU_MAIN, MAX_DET_MAIN,
    guard_manifest, guard_output, letterbox_bgr, onnx_input, preprocess,
    rknn_input,
)

OUT = REPO / "outputs" / "exp_rq3_rknn"
# 兼容旧诊断脚本（rq3_rknn_diag.py / rq3_rknn_flip_case.py，历史分析证据）
# 的历史导入；letterbox 与颜色空间无关，旧脚本行为不变。
letterbox = letterbox_bgr
# 默认冒烟清单（冻结，与主口径同源；禁止用测试集）
DEV_IMG = REPO / "outputs" / "exp_rq1_data_prep" / "dev_ids_coco200.csv"
IMG_ROOT_COCO = REPO.parent / "data" / "coco" / "val2017"
N_CHECK = 8  # 自检模式对照图像数

CONTRACT = {
    "imgsz": 1280, "color": "RGB（唯一一次 BGR→RGB，rq3_preprocess）",
    "normalize": "ONNX: /255 NCHW f32; RKNN: config mean=0 std=255",
    "letterbox_fill": 114,
    "output_layout": "(1,4+C,A)->(A,4+C)；E4a@1280=(1,5,33600)",
    "conf": CONF_MAIN, "iou_nms": NMS_IOU_MAIN, "max_det": MAX_DET_MAIN,
}


def fail(stage, msg, report):
    report["failed_stage"] = stage
    report["error"] = msg
    OUT.mkdir(parents=True, exist_ok=True)
    name = report["model"].replace("/", "_")
    (OUT / f"{name}_rknn_FAIL.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[FAIL] {stage}: {msg}", file=sys.stderr)
    sys.exit(1)


def load_manifest_rows(manifest_path, expect_n=None):
    """读清单并硬校验（数量/唯一性/存在/SHA-256，复审 P0-7）。"""
    rows = list(csv.DictReader(open(manifest_path, encoding="utf-8")))
    n = expect_n if expect_n is not None else len(rows)
    guard_manifest(rows, n, REPO.parent)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--onnx", required=True)
    ap.add_argument("--model-name", required=True)  # E0 / E4a / B0
    ap.add_argument("--person-channel", type=int, default=None,
                    help="80 类模型（如 B0）的 person 类通道索引（COCO=0）；"
                         "单类模型不用传")
    ap.add_argument("--int8", action="store_true",
                    help="INT8 量化构建（须配 --dataset，校准图像只用训练来源）")
    ap.add_argument("--dataset", default=None,
                    help="校准图像清单 txt（绝对路径，每行一张训练来源图像）")
    ap.add_argument("--imgsz", type=int, default=1280,
                    help="模型输入尺寸（须与 ONNX 静态输入一致；默认 1280）")
    ap.add_argument("--manifest", default=None,
                    help="对照图像清单 csv（img_path,image_id,sha256）；"
                         "缺省用开发集前 8 张冒烟")
    ap.add_argument("--dump", default=None,
                    help="原始输出导出 npz 路径（供 rq3_ref_compare32.py）")
    args = ap.parse_args()

    from rknn.api import RKNN  # noqa: E402（须在 rknn 环境内运行）

    import onnxruntime as ort

    report = {"model": args.model_name, "onnx": str(args.onnx),
              "contract": {**CONTRACT, "imgsz": args.imgsz},
              "runtime": "simulator(非真实NPU)",
              "steps": []}
    OUT.mkdir(parents=True, exist_ok=True)
    tag = args.model_name.replace("/", "_")
    suffix = "int8" if args.int8 else "fp16"

    def log(step, ok=True, **kw):
        report["steps"].append({"step": step, "ok": ok, **kw})
        print(f"[{'OK' if ok else 'FAIL'}] {step} {kw}")

    # ---- 1. 转换 ----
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
    if args.int8:
        if not args.dataset:
            print("[FAIL] INT8 须配 --dataset 校准清单", file=sys.stderr)
            sys.exit(2)
        try:
            build_rc = rknn.build(do_quantization=True, dataset=args.dataset)
        except Exception as e:
            fail("build_int8", f"INT8 构建异常: {type(e).__name__}: {e}", report)
        quant = True
    else:
        try:
            build_rc = rknn.build(do_quantization=False)
        except Exception as e:  # toolkit 内部 bug 会以异常形式抛出
            fail("build_fp16", f"FP16 构建异常: {type(e).__name__}: {e}", report)
        quant = False
    if build_rc != 0:
        fail("build", "构建失败（完整日志见 stderr）", report)
    log("build", quantization=quant,
        dataset=args.dataset if args.int8 else None)
    rknn_path = OUT / f"{tag}_{suffix}.rknn"
    if rknn.export_rknn(str(rknn_path)) != 0:
        fail("export", "export_rknn 失败", report)
    log("export", path=str(rknn_path), bytes=rknn_path.stat().st_size)

    # ---- 2. 清单 ----
    if args.manifest:
        rows = load_manifest_rows(args.manifest)
    else:
        ids = [r["image_id"] for r in
               csv.DictReader(open(DEV_IMG, encoding="utf-8"))][:N_CHECK]
        rows = [{"image_id": str(int(i)),
                 "img_path": f"data/coco/val2017/{int(i):012d}.jpg"}
                for i in ids]

    # INT8 的 accuracy_analysis 快照目录（WSL 原生盘，快）
    snap_root = Path.home() / "tmp" / f"rq3aa_{tag}"

    if args.dump:
        # ---- 导出模式：仅 RKNN 原始输出 + 元数据 ----
        if args.int8:
            fail("dump_mode", "导出模式仅支持 FP16（INT8 经 accuracy_analysis "
                              "路径，见自检模式）", report)
        if rknn.init_runtime() != 0:
            fail("init_runtime", "模拟器初始化失败", report)
        log("init_runtime", note="x86 模拟器，不代表真实 NPU 精度/速度")
        dump = {}
        for r in rows:
            p = REPO.parent / r["img_path"]
            try:
                prep = preprocess(p, args.imgsz)
            except SystemExit as e:
                fail("preprocess", str(e), report)
            raw = rknn.inference(inputs=[rknn_input(prep["rgb_u8"])])[0]
            try:
                guard_output(raw, name=f"rknn[{r['image_id']}]")
            except SystemExit as e:
                fail("guard_output", str(e), report)
            key = r["image_id"]
            dump[f"raw_{key}"] = raw
            dump[f"meta_{key}"] = np.array(
                [prep["r"], prep["pad_l"], prep["pad_t"],
                 prep["orig_h"], prep["orig_w"]], dtype=np.float64)
            print(f"[DUMP] {key} raw{raw.shape}")
        dump_path = Path(args.dump)
        dump_path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(dump_path, **dump)
        log("dump", path=str(dump_path), n_images=len(rows),
            bytes=dump_path.stat().st_size)
        rknn.release()
        report["status"] = "DUMPED"
        (Path(args.dump).parent / f"{tag}_rknn_dump_report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"导出完成: {dump_path}")
        return

    # ---- 3. 自检模式：RKNN vs ONNXRuntime ----
    sess = ort.InferenceSession(args.onnx, providers=["CPUExecutionProvider"])
    in_name = sess.get_inputs()[0].name  # 期望 (1,3,imgsz,imgsz) float32

    conf = CONF_MAIN
    diffs, det_counts = [], {"rknn": [], "onnx": []}
    golden_checks = []
    n_ch = None
    rknn_ready = False

    def ensure_runtime():
        nonlocal rknn_ready
        if not rknn_ready:
            if rknn.init_runtime() != 0:
                fail("init_runtime", "模拟器初始化失败", report)
            log("init_runtime", note="x86 模拟器，不代表真实 NPU 精度/速度")
            rknn_ready = True

    for idx, r in enumerate(rows):
        p = REPO.parent / r["img_path"]
        try:
            prep = preprocess(p, args.imgsz)
        except SystemExit as e:
            fail("preprocess", str(e), report)
        oh, ow = prep["orig_h"], prep["orig_w"]
        inp_onnx = onnx_input(prep["rgb_u8"])          # RGB NCHW f32 [0,1]
        out_onnx = sess.run(None, {in_name: inp_onnx})[0]
        try:
            guard_output(out_onnx, name=f"onnx[{r['image_id']}]")
        except SystemExit as e:
            fail("guard_output", str(e), report)

        if not args.int8:
            ensure_runtime()
            out_rknn = rknn.inference(
                inputs=[rknn_input(prep["rgb_u8"])])[0]  # FP16: float32
        else:
            # INT8：官方 accuracy_analysis（NCHW float32 npy，0-255）
            aa_in = OUT / "_int8_npy_in"
            aa_in.mkdir(parents=True, exist_ok=True)
            npy_path = aa_in / f"{tag}_img{idx:02d}.npy"
            np.save(npy_path, inp_onnx[0] * 255.0)  # RGB NCHW 0-255
            snap_dir = snap_root / f"img{idx:02d}"
            snap_dir.mkdir(parents=True, exist_ok=True)
            try:
                aa_rc = rknn.accuracy_analysis(inputs=[str(npy_path)],
                                               output_dir=str(snap_dir))
            except Exception as e:
                fail("accuracy_analysis",
                     f"图像{idx} accuracy_analysis 异常: "
                     f"{type(e).__name__}: {e}", report)
            if aa_rc != 0:
                fail("accuracy_analysis", f"图像{idx} accuracy_analysis "
                                          f"返回 {aa_rc}", report)
            try:
                out_rknn = np.load(snap_dir / "simulator" / "npy" / "output0.npy")
                out_gold = np.load(snap_dir / "golden" / "npy" / "output0.npy")
            except FileNotFoundError as e:
                fail("accuracy_analysis", f"图像{idx} 快照缺失: {e}", report)
            g = np.abs(out_gold.astype(np.float64) - out_onnx.astype(np.float64))
            golden_checks.append({"img_idx": idx,
                                  "golden_vs_onnx_mean_abs": float(g.mean()),
                                  "golden_vs_onnx_max_abs": float(g.max())})
        try:
            guard_output(out_rknn, name=f"rknn[{r['image_id']}]")
        except SystemExit as e:
            fail("guard_output", str(e), report)

        if out_rknn.shape != out_onnx.shape:
            fail("shape", f"图像{idx} 输出 shape 不一致: "
                          f"{out_rknn.shape} vs {out_onnx.shape}", report)
        n_ch = int(out_rknn.shape[1])

        d = np.abs(out_rknn.astype(np.float64) - out_onnx.astype(np.float64))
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
        flips = int(((sc_r >= conf) != (sc_o >= conf)).sum())
        diff = {"image_id": r["image_id"],
                "mean_abs": float(d.mean()), "max_abs": float(d.max()),
                "box_rel_mean": float(box_rel),
                "cls_max_abs(score≥0.1区)": cls_max,
                "decision_flips@0.25": flips}
        diffs.append(diff)
        det_counts["rknn"].append(int((sc_r >= conf).sum()))
        det_counts["onnx"].append(int((sc_o >= conf).sum()))
        print(f"[CHECK] {r['image_id']} anchors_r={int((sc_r>=conf).sum())} "
              f"anchors_o={int((sc_o>=conf).sum())} flips={flips}")

    if args.int8:
        report["golden_pipeline_check"] = golden_checks
        ea = snap_root / f"img{len(rows)-1:02d}" / "error_analysis.txt"
        if ea.exists():
            for line in ea.read_text(encoding="utf-8",
                                     errors="replace").splitlines():
                if "output0" in line:
                    report["accuracy_analysis_output_layer"] = line.strip()

    mr = float(np.mean([x["box_rel_mean"] for x in diffs]))
    cm = float(np.max([x["cls_max_abs(score≥0.1区)"] for x in diffs]))
    tf = int(sum(x["decision_flips@0.25"] for x in diffs))
    count_match = sum(a == b for a, b in zip(det_counts["rknn"],
                                             det_counts["onnx"]))
    report["consistency"] = {
        "per_image": diffs,
        "output_channels": n_ch,
        "box_rel_mean(平均)": mr,
        "cls_max_abs(score≥0.1区)": cm,
        "decision_flips@0.25(合计,仅记录)": tf,
        "det_count_match": f"{count_match}/{len(rows)}",
        "passed_anchor_level_only": None,
        "tolerance": "锚点级对照（自检模式）；最终检出等价判定由 "
                     "rq3_ref_compare32.py 统一后处理（ultralytics NMS "
                     f"{NMS_IOU_MAIN}）完成",
    }
    report["det_anchor_counts"] = det_counts
    log("consistency_anchor_level", box_rel_mean=round(mr, 6),
        cls_max_abs=round(cm, 5), flips=tf, count_match=count_match)

    rknn.release()
    report["status"] = "DONE"
    report_path = OUT / f"{tag}_rknn_{suffix}_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=1),
                           encoding="utf-8")
    print(f"报告: {report_path}")
    sys.exit(0)


if __name__ == "__main__":
    main()
