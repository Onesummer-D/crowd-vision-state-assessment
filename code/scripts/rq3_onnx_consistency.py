# -*- coding: utf-8 -*-
"""RQ3 RKNN 上板前 PC 侧验证（第一步：ONNX 契约与三端一致性基线）。

复审范围：RQ3 APPROVED，先做 PC 侧——ONNX 导出检查、输入输出契约固化、
PyTorch↔ONNXRuntime 数值一致性，为后续 RKNN-Toolkit2 转换与模拟器验证打底。

本脚本（无需 GPU，CPU 即可）：
1. 解析九月遗留 weights/yolov8n.onnx 的 I/O 契约（opset/输入名/shape/dtype/输出）；
2. 从 E0/E1 best.pt 确定性导出 1280 输入的 ONNX（ultralytics 导出，seed 固定）；
3. 固定种子合成输入，比较 PyTorch 前向 vs ONNXRuntime 前向（max/mean abs diff）；
4. 汇总报告 outputs/exp_rq3_rknn_pc/rq3_onnx_baseline_report.json。

用法（code/ 目录下）：
    .venv/Scripts/python.exe scripts/rq3_onnx_consistency.py
"""
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "outputs" / "exp_rq3_rknn_pc"
LEGACY_ONNX = REPO / "weights" / "yolov8n.onnx"
E0_PT = REPO / "outputs" / "exp_e0_formal_yolov8n_sgd_b8" / "weights" / "best.pt"
E1_PT = REPO / "outputs" / "exp_e1_formal_yolov8n_sgd_b8_lowlight" / "weights" / "best.pt"
IMGSZ = 1280
SEED = 42


def log(msg):
    print(f"[rq3] {msg}")


def sha256(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def describe_onnx(path):
    import onnx
    m = onnx.load(str(path))
    return {
        "ir_version": m.ir_version,
        "opset": [f"{o.domain or 'ai.onnx'}:{o.version}" for o in m.opset_import],
        "inputs": [{"name": i.name,
                    "shape": [d.dim_value or d.dim_param for d in i.type.tensor_type.shape.dim],
                    "dtype": i.type.tensor_type.elem_type} for i in m.graph.input],
        "outputs": [{"name": o.name,
                     "shape": [d.dim_value or d.dim_param for d in o.type.tensor_type.shape.dim],
                     "dtype": o.type.tensor_type.elem_type} for o in m.graph.output],
        "n_nodes": len(m.graph.node),
        "file_sha256": sha256(path),
    }


def export_onnx(pt_path, dst):
    from ultralytics import YOLO
    model = YOLO(str(pt_path))
    out = model.export(format="onnx", imgsz=IMGSZ, opset=17, simplify=True,
                       dynamic=False, verbose=False)
    out = Path(out)
    if out.resolve() != dst.resolve():
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(out.read_bytes())
    return dst


def torch_forward(pt_path, x):
    import torch
    from ultralytics import YOLO
    model = YOLO(str(pt_path))
    model.model.eval()
    with torch.no_grad():
        y = model.model(torch.from_numpy(x))
    if isinstance(y, (list, tuple)):
        y = y[0]
    return y.numpy()


def onnx_forward(onnx_path, x):
    import onnxruntime as ort
    so = ort.SessionOptions()
    so.log_severity_level = 3
    sess = ort.InferenceSession(str(onnx_path), sess_options=so,
                                providers=["CPUExecutionProvider"])
    inp = sess.get_inputs()[0].name
    return sess.run(None, {inp: x})[0]


def guard_outputs(yt, yo):
    """比较前硬校验：shape 一致、全部数值有限（防广播误判/NaN 扩散）。"""
    if list(yt.shape) != list(yo.shape):
        raise SystemExit(f"输出 shape 不一致: {yt.shape} vs {yo.shape}")
    if not (np.isfinite(yt).all() and np.isfinite(yo).all()):
        raise SystemExit("输出含非有限数值（NaN/Inf），拒绝比较")


def compare(pt_path, onnx_path, x):
    yt = torch_forward(pt_path, x)
    yo = onnx_forward(onnx_path, x)
    guard_outputs(yt, yo)
    yt64, yo64 = yt.astype(np.float64), yo.astype(np.float64)
    diff = np.abs(yt64 - yo64)
    # 原始检测头输出含无界回归通道，float32 跨框架累积顺序差异使
    # 绝对差随输出幅值缩放；故采用 mean 严格 + max 相对/绝对双容差：
    #   mean_abs < 1e-4 且（max_abs < 1e-2 或 max_rel < 1e-3）
    max_rel = float((diff / np.maximum(np.abs(yt64), 1e-6)).max())
    return {
        "torch_shape": list(yt.shape), "onnx_shape": list(yo.shape),
        "max_abs_diff": float(diff.max()), "mean_abs_diff": float(diff.mean()),
        "max_rel_diff": max_rel,
        "pass": bool(diff.mean() < 1e-4
                     and (diff.max() < 1e-2 or max_rel < 1e-3)),
    }


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)
    # 用 [0,1) 均匀输入模拟真实图像像素域；标准正态输入会放大激活值，
    # 使 float32 噪声的绝对差失去判别意义
    x = rng.random((1, 3, IMGSZ, IMGSZ)).astype(np.float32)

    report = {"imgsz": IMGSZ, "seed": SEED, "legacy_onnx": None, "exports": {}}

    # ① 九月遗留 ONNX 契约
    if LEGACY_ONNX.exists():
        report["legacy_onnx"] = describe_onnx(LEGACY_ONNX)
        log(f"遗留 ONNX：{report['legacy_onnx']['inputs']} opset={report['legacy_onnx']['opset']}")
    else:
        log(f"未找到遗留 ONNX: {LEGACY_ONNX}")

    # ② E0/E1 导出 + 一致性（必需模型缺失一律硬失败，禁止 all(empty) 误报 PASS）
    missing = [f"{tag}:{pt}" for tag, pt in [("e0", E0_PT), ("e1", E1_PT)]
               if not pt.exists()]
    if missing:
        raise SystemExit(f"必需权重缺失，拒绝运行: {missing}")
    for tag, pt in [("e0", E0_PT), ("e1", E1_PT)]:
        dst = OUT / f"{tag}_best_1280.onnx"
        log(f"导出 {tag}: {pt.name} -> {dst.name}")
        export_onnx(pt, dst)
        # ONNX checker：图结构/契约合法性（含 shape 推导）
        import onnx
        onnx.checker.check_model(str(dst))
        cmp = compare(pt, dst, x)
        report["exports"][tag] = {
            "pt": str(pt.relative_to(REPO)), "pt_sha256": sha256(pt),
            "onnx": str(dst.relative_to(REPO)), "onnx_sha256": sha256(dst),
            "onnx_contract": describe_onnx(dst),
            "onnx_checker": "PASS",
            "consistency": cmp,
        }
        log(f"{tag} 一致性: max|diff|={cmp['max_abs_diff']:.3e} pass={cmp['pass']}")

    if not report["exports"]:
        raise SystemExit("无任何导出产物，拒绝判定（防 all(empty)=True 误判 PASS）")
    ok = all(e["consistency"]["pass"] for e in report["exports"].values())
    report["overall"] = "PASS" if ok else "FAIL"
    # 范围声明：当前结果仅验证固定种子**合成输入**的前向一致性，
    # 不证明检测链一致；真实图像检测对照属第二阶段（RKNN 链路）。
    report["scope"] = ("仅合成输入前向数值一致性；"
                       "B0 未重新导出验证；九月遗留 ONNX 仅作历史参照")
    rpt = OUT / "rq3_onnx_baseline_report.json"
    rpt.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"报告: {rpt} overall={report['overall']}")
    if not ok:
        raise SystemExit("一致性 FAIL")
    print("next: RKNN-Toolkit2 转换 + 模拟器验证（见 records/RQ3_RKNN_PC验证方案.md）")


if __name__ == "__main__":
    sys.exit(main())
