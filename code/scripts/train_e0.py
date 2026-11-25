# -*- coding: utf-8 -*-
"""E0 正式微调训练入口（冻结配置，等待批准后方可执行）。

第五轮复审要求：
- 显式指定优化器 / 学习率 / AMP / DataLoader，避免框架默认值漂移；
- 初始权重为中性名 smoke_init.pt（与 yolov8n.pt SHA-256 一致，已核验）；
- 独立 experiment_id 目录，禁止覆盖既有实验（exist_ok=False + 目录存在即拒绝）；
- 支持 checkpoint 断点恢复：--resume <checkpoint.pt>；
- 进程内显存/利用率监控线程（nvidia-smi 在本环境不可用）。

用法（批准后在 code/ 下后台执行）：
    .venv/Scripts/python.exe scripts/train_e0.py
    .venv/Scripts/python.exe scripts/train_e0.py --resume outputs/exp_e0_formal_*/weights/last.pt
"""
import argparse
import csv
import json
import threading
import time
from pathlib import Path

import torch

REPO = Path(__file__).resolve().parent.parent

# ---- 冻结配置（E0 正式实验唯一口径；改动需重新走审批） ----
# 说明：label_smoothing 在 ultralytics 8.4.150 已弃用（默认 0.0），按审查要求从冻结配置移除；
# cos_lr 显式冻结为 False；nbs=64 默认，梯度累积 accumulate=nbs/batch=8 由框架统一处理，
# E0/E2/E1 各组一致，不单独覆盖。基础增强（mosaic/fliplr/hsv 等）沿用框架默认，与冒烟/batch8 验证相同。
FROZEN = dict(
    experiment_id="exp_e0_formal_yolov8n_sgd_b8",
    data=str(REPO.parent / "datasets" / "crowdhuman_finetune" / "dataset.yaml"),
    model=str(REPO / "weights" / "smoke_init.pt"),
    epochs=30,
    imgsz=1280,
    batch=8,
    optimizer="SGD",
    lr0=0.01,
    lrf=0.01,
    momentum=0.937,
    weight_decay=0.0005,
    warmup_epochs=3.0,
    box=7.5,
    cls=0.5,
    dfl=1.5,
    cos_lr=False,
    amp=True,
    workers=2,
    seed=42,
    deterministic=True,
)

STOP = False


def monitor(gpu_log: Path):
    with open(gpu_log, "w", newline="") as f:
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
    ap = argparse.ArgumentParser()
    ap.add_argument("--resume", default=None, help="last.pt 路径，断点恢复")
    args = ap.parse_args()

    from ultralytics import YOLO

    cfg = dict(FROZEN)
    exp_name = cfg.pop("experiment_id")
    data = cfg.pop("data")
    model_path = cfg.pop("model")
    out_dir = REPO / "outputs" / exp_name
    if out_dir.exists() and any(out_dir.iterdir()) and not args.resume:
        raise SystemExit(f"实验目录已存在，拒绝覆盖：{out_dir}（如需续跑请用 --resume）")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "frozen_config.json").write_text(
        json.dumps({**cfg, "experiment_id": exp_name, "data": data,
                    "model": model_path, "resume_from": args.resume},
                   indent=2, ensure_ascii=False),
        encoding="utf-8")

    gpu_log = out_dir / "gpu_log.csv"
    th = threading.Thread(target=monitor, args=(gpu_log,), daemon=True)
    th.start()
    torch.cuda.reset_peak_memory_stats()
    t0 = time.time()

    if args.resume:
        model = YOLO(args.resume)  # 加载 last.pt 自动恢复优化器/epoch
        results = model.train(resume=True)
    else:
        model = YOLO(model_path)
        results = model.train(
            data=data,
            project=str(REPO / "outputs"), name=exp_name, exist_ok=True,
            verbose=True,
            **cfg,
        )

    global STOP
    STOP = True
    th.join(timeout=5)
    peak = torch.cuda.max_memory_allocated() / 1e6
    print(f"E0_DONE elapsed={time.time() - t0:.1f}s peak_vram={peak:.0f}MB")
    print(f"save_dir: {results.save_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
