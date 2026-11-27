# -*- coding: utf-8 -*-
"""E4-a best.pt 导出 1280 静态 ONNX（opset 17, simplify）+ PyTorch↔ONNXRuntime 一致性。

协议与 RQ3 一阶段 rq3_onnx_consistency.py 完全一致：
固定种子 [0,1) 随机输入，容差 mean_abs<1e-4 且 (max_abs<1e-2 或 max_rel<1e-3)。
导出前硬校验 best.pt SHA-256 == 候选模型登记指纹。

用法（code/ 目录，Windows 训练 venv）：
    .venv/Scripts/python.exe scripts/rq3_export_e4a_onnx.py
"""
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "outputs" / "exp_rq3_rknn_pc"
PT = REPO / "outputs" / "exp_e4a_formal_yolov8n_sgd_b8_mix" / "weights" / "best.pt"
EXPECT_SHA = "5340c3a92709417aee548d0d683fe054c9cd091efebe765e9e64f6813f2075af"
ONNX_OUT = OUT / "e4a_best_1280.onnx"


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def main():
    actual = sha256(PT)
    if actual != EXPECT_SHA:
        print(f"[FAIL] best.pt SHA 不符: {actual}", file=sys.stderr)
        sys.exit(1)
    print(f"[OK] best.pt SHA 核验通过: {actual[:16]}…")

    import torch
    from ultralytics import YOLO

    torch.manual_seed(0)
    model = YOLO(str(PT))
    out = model.export(format="onnx", imgsz=1280, opset=17,
                       simplify=True, dynamic=False, verbose=False)
    exported = Path(out)
    if exported.resolve() != ONNX_OUT.resolve():
        ONNX_OUT.write_bytes(exported.read_bytes())
    print(f"[OK] 导出: {ONNX_OUT} ({ONNX_OUT.stat().st_size} bytes)")

    # ---- 一致性（协议同一阶段脚本：eval 模式直接模块前向）----
    import onnxruntime as ort
    rng = np.random.RandomState(0)
    x = rng.rand(1, 3, 1280, 1280).astype(np.float32)

    model.model.eval()
    with torch.no_grad():
        pt_out = model.model(torch.from_numpy(x))
    if isinstance(pt_out, (list, tuple)):
        pt_out = pt_out[0]
    pt_out = pt_out.numpy()

    sess = ort.InferenceSession(str(ONNX_OUT),
                                providers=["CPUExecutionProvider"])
    in_name = sess.get_inputs()[0].name
    print(f"[OK] ONNX 输入: {sess.get_inputs()[0].name} "
          f"{sess.get_inputs()[0].shape} {sess.get_inputs()[0].type}")

    ort_out = sess.run(None, {in_name: x})[0]
    if list(pt_out.shape) != list(ort_out.shape):
        print(f"[FAIL] 输出 shape 不一致: {pt_out.shape} vs {ort_out.shape}",
              file=sys.stderr)
        sys.exit(1)
    if not (np.isfinite(pt_out).all() and np.isfinite(ort_out).all()):
        print("[FAIL] 输出含非有限数值，拒绝比较", file=sys.stderr)
        sys.exit(1)

    pt64, ort64 = pt_out.astype(np.float64), ort_out.astype(np.float64)
    d = np.abs(pt64 - ort64)
    mean_abs, max_abs = float(d.mean()), float(d.max())
    max_rel = float((d / (np.abs(pt64) + 1e-6)).max())
    passed = mean_abs < 1e-4 and (max_abs < 1e-2 or max_rel < 1e-3)
    print(f"[{'OK' if passed else 'FAIL'}] 一致性: mean={mean_abs:.2e} "
          f"max_abs={max_abs:.2e} max_rel={max_rel:.2e}")

    report = {
        "model": "E4a",
        "source_pt": str(PT),
        "source_pt_sha256": actual,
        "onnx": str(ONNX_OUT),
        "onnx_sha256": sha256(ONNX_OUT),
        "export": {"imgsz": 1280, "opset": 17, "simplify": True,
                   "dynamic": False},
        "consistency": {"mean_abs": mean_abs, "max_abs": max_abs,
                        "max_rel": max_rel, "passed": passed},
    }
    path = OUT / "e4a_onnx_export_report.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=1),
                    encoding="utf-8")
    print(f"报告: {path}")
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
