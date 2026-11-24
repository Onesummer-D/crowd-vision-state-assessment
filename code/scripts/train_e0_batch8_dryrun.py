# -*- coding: utf-8 -*-
"""batch=8 短程验证（第五轮复审 一.1）。

采用与正式 E0 完全一致的优化器 / 学习率 / AMP / DataLoader 配置，
在 smoke 数据集上跑 1 epoch，实测显存与迭代耗时，为正式训练最终配置提供依据。
输出：outputs/exp_e0_batch8_dryrun/（含 gpu_log.csv、results.csv、train_log.txt）
"""
import csv
import threading
import time
from pathlib import Path

import torch

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "outputs" / "exp_e0_batch8_dryrun"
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


# 与正式 E0 冻结配置保持一致的短程验证参数（scripts/train_e0.py 引用同一来源）
DRYRUN_HYP = dict(
    optimizer="SGD",
    lr0=0.01,
    lrf=0.01,
    momentum=0.937,
    weight_decay=0.0005,
    warmup_epochs=3.0,
    box=7.5,
    cls=0.5,
    dfl=1.5,
    label_smoothing=0.0,
    amp=True,
    workers=2,
    seed=42,
    deterministic=True,
)


def main():
    from ultralytics import YOLO
    OUT.mkdir(parents=True, exist_ok=True)
    neutral = REPO / "weights" / "smoke_init.pt"
    assert neutral.exists(), "缺少中性名初始权重"

    th = threading.Thread(target=monitor, daemon=True)
    th.start()
    torch.cuda.reset_peak_memory_stats()
    t0 = time.time()
    model = YOLO(str(neutral))
    results = model.train(
        data=str(REPO.parent / "datasets" / "crowdhuman_smoke" / "dataset.yaml"),
        epochs=1, imgsz=1280, batch=8,
        project=str(REPO / "outputs"), name="exp_e0_batch8_dryrun", exist_ok=True,
        verbose=True,
        **DRYRUN_HYP,
    )
    global STOP
    STOP = True
    th.join(timeout=5)
    peak = torch.cuda.max_memory_allocated() / 1e6
    elapsed = time.time() - t0
    n_it = 128 // 8  # 1 epoch 的迭代数（train128 / batch8）
    print(f"BATCH8_DRYRUN_DONE elapsed={elapsed:.1f}s peak_vram={peak:.0f}MB "
          f"n_iter={n_it} s_per_it={elapsed / n_it:.2f}")
    print(f"weights: {Path(results.save_dir) / 'weights'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
