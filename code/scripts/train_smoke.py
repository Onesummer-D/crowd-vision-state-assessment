# -*- coding: utf-8 -*-
"""E0 冒烟训练入口（第四轮复审 五）：1 epoch、128 张、独立 experiment_id。

- 用中性文件名拷贝预训练权重，绕过 ultralytics 8.4.150 的 yolov8n→yolo26n 名称重定向
  （该重定向会无视本地文件向 github.com 发起下载，而本机 github 直连不通）。
- 进程内线程每秒记录 GPU 显存/利用率（nvidia-smi 在本环境 NVML 不可用）。
- 冒烟权重不入正式实验、不作性能结论。
"""
import csv
import shutil
import threading
import time
from pathlib import Path

import torch

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "outputs" / "exp_e0_smoke"
GPU_LOG = OUT / "gpu_log.csv"

STOP = False


def monitor():
    with open(GPU_LOG, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["t_s", "mem_alloc_MB", "mem_reserved_MB", "util_sm80plus_dummy"])
        t0 = time.time()
        while not STOP:
            if torch.cuda.is_available():
                w.writerow([round(time.time() - t0, 1),
                            round(torch.cuda.memory_allocated() / 1e6, 1),
                            round(torch.cuda.memory_reserved() / 1e6, 1), ""])
                f.flush()
            time.sleep(1)


def main():
    from ultralytics import YOLO
    OUT.mkdir(parents=True, exist_ok=True)
    neutral = REPO / "weights" / "smoke_init.pt"
    if not neutral.exists():
        shutil.copy2(REPO / "weights" / "yolov8n.pt", neutral)

    th = threading.Thread(target=monitor, daemon=True)
    th.start()
    t0 = time.time()
    model = YOLO(str(neutral))
    results = model.train(
        data=str(REPO.parent / "datasets" / "crowdhuman_smoke" / "dataset.yaml"),
        epochs=1, imgsz=1280, batch=16, seed=42, workers=2,
        project=str(REPO / "outputs"), name="exp_e0_smoke", exist_ok=True,
        deterministic=True, verbose=True,
    )
    global STOP
    STOP = True
    th.join(timeout=5)
    peak = torch.cuda.max_memory_allocated() / 1e6
    print(f"SMOKE_DONE elapsed={time.time()-t0:.1f}s peak_vram={peak:.0f}MB")
    print(f"weights: {Path(results.save_dir) / 'weights'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
