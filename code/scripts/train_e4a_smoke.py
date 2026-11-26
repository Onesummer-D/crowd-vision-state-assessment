# -*- coding: utf-8 -*-
"""E4-a 独立小规模冒烟训练（本轮复审一.6）。

- 数据：真实 e4a_mix（CH 3200 + COCO 800），验证混合标签真实可加载；
- 规模：1 epoch、batch=8、imgsz=1280（正式配置同款，仅 epochs=1）；
- 初始化：原始 yolov8n（smoke_init.pt，与正式训练同一文件）；
- 记录：loss、显存、速度、标签加载、权重保存（gpu_log.csv + results 目录）；
- **冒烟权重不用于正式训练初始化**，仅证明链路可跑。

用法（code/ 目录下）：
    .venv/Scripts/python.exe scripts/train_e4a_smoke.py
"""
import csv
import threading
import time
from pathlib import Path

import torch

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "outputs" / "exp_e4a_smoke"
GPU_LOG = OUT / "gpu_log.csv"

STOP = False


def monitor():
    with open(GPU_LOG, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["t_s", "mem_alloc_MB", "mem_reserved_MB", "util"])
        t0 = time.time()
        while not STOP:
            if torch.cuda.is_available():
                w.writerow([round(time.time() - t0, 1),
                            round(torch.cuda.memory_allocated() / 1e6, 1),
                            round(torch.cuda.memory_reserved() / 1e6, 1),
                            round(torch.cuda.utilization())])
                f.flush()
            time.sleep(1)


def main():
    from ultralytics import YOLO
    OUT.mkdir(parents=True, exist_ok=True)
    th = threading.Thread(target=monitor, daemon=True)
    th.start()
    t0 = time.time()
    model = YOLO(str(REPO / "weights" / "smoke_init.pt"))
    results = model.train(
        data=str(REPO.parent / "datasets" / "e4a_mix" / "dataset.yaml"),
        epochs=1, imgsz=1280, batch=8, seed=42, workers=2,
        optimizer="SGD", lr0=0.01, lrf=0.01, momentum=0.937, weight_decay=0.0005,
        warmup_epochs=3.0, cos_lr=False, amp=True,
        project=str(REPO / "outputs"), name="exp_e4a_smoke", exist_ok=True,
        deterministic=True, verbose=True,
    )
    global STOP
    STOP = True
    th.join(timeout=5)
    peak = torch.cuda.max_memory_allocated() / 1e6
    print(f"E4A_SMOKE_DONE elapsed={time.time() - t0:.1f}s peak_vram={peak:.0f}MB")
    print(f"weights: {Path(results.save_dir) / 'weights'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
