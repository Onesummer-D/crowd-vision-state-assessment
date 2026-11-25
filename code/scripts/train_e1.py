# -*- coding: utf-8 -*-
"""E1 正式微调训练入口（E2结果复审 二.1 条件式批准）。

与 E0（scripts/train_e0.py）唯一差异：训练集变换链最前插入 LowLightAugment
（scripts/lowlight_aug.py，在线暗光退化）。数据清单、初始化权重
（smoke_init.pt，= yolov8n.pt SHA-256 f59b3d83…3b36）、训练预算
（30 epochs × 4000 张 × batch=8）、优化器、学习率调度、基础增强、
nbs/梯度累积、seed 全部与 E0 冻结值逐一致；不叠加 E2 遮挡增强。

增强经 attach_augmentation 挂载（E2 复审修复机制）：close_mosaic 重建
变换链后仍保留，worker 进程 RNG 差异化。

前置（全部完成，证据见 outputs/）：
- B0/E0/E2 三模型低光 149 张基线：exp_{b0,e0,e2}_eval_lowlight149
- 合成测试 7 例：tests/test_e1_lowlight.py
- 真实数据探针：exp_rq1_lowlight/e1_lowlight_probe/trigger_stats.json
- 训练链冒烟（workers=2，含 close_mosaic 阶段核验）：exp_smoke_e1_chain_check

用法（批准后在 code/ 下后台执行）：
    .venv/Scripts/python.exe scripts/train_e1.py
    .venv/Scripts/python.exe scripts/train_e1.py --resume outputs/exp_e1_formal_*/weights/last.pt
"""
import argparse
import csv
import json
import sys
import threading
import time
from pathlib import Path

import torch

REPO = Path(__file__).resolve().parent.parent
sys_scripts = str(REPO / "scripts")

# ---- 冻结配置（与 E0 train_e0.FROZEN 逐一致；差异仅在 experiment_id 与增强） ----
FROZEN = dict(
    experiment_id="exp_e1_formal_yolov8n_sgd_b8_lowlight",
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
    warmup_momentum=0.8,
    warmup_bias_lr=0.1,
    box=7.5,
    cls=0.5,
    dfl=1.5,
    cos_lr=False,
    amp=True,
    workers=2,
    seed=42,
    deterministic=True,
    # —— 以下共享项与 E0 args.yaml 一致（显式冻结）——
    nbs=64,
    close_mosaic=10,
    mosaic=1.0,
    fliplr=0.5,
    flipud=0.0,
    hsv_h=0.015,
    hsv_s=0.7,
    hsv_v=0.4,
    translate=0.1,
    scale=0.5,
    degrees=0.0,
    shear=0.0,
    perspective=0.0,
    mixup=0.0,
    cutmix=0.0,
    copy_paste=0.0,
    erasing=0.4,
    auto_augment="randaugment",
    dropout=0.0,
    label_smoothing=0.0,       # 8.4.150 已弃用该键，传入仅为留痕（框架忽略并警告）
)

# E1 专项变量：暗光增强（唯一自变量，参数冻结）
AUG_KW = dict(p=0.5, gamma_range=(1.5, 2.5), brightness_keep=(0.3, 0.6),
              noise_sigma=(3.0, 12.0), seed=42)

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
    sys.path.insert(0, sys_scripts)
    ap = argparse.ArgumentParser()
    ap.add_argument("--resume", default=None, help="last.pt 路径，断点恢复（仅限本次 E1）")
    args = ap.parse_args()

    from lowlight_aug import build_e1_trainer

    cfg = dict(FROZEN)
    exp_name = cfg.pop("experiment_id")
    data = cfg.pop("data")
    model_path = cfg.pop("model")
    out_dir = REPO / "outputs" / exp_name
    if out_dir.exists() and any(out_dir.iterdir()) and not args.resume:
        raise SystemExit(f"实验目录已存在，拒绝覆盖：{out_dir}（如需续跑请用 --resume）")
    out_dir.mkdir(parents=True, exist_ok=True)
    counter_log = out_dir / "aug_counter_log.csv"
    (out_dir / "frozen_config.json").write_text(
        json.dumps({**cfg, "experiment_id": exp_name, "data": data, "model": model_path,
                    "aug_kwargs": AUG_KW, "resume_from": args.resume},
                   indent=2, ensure_ascii=False),
        encoding="utf-8")

    gpu_log = out_dir / "gpu_log.csv"
    th = threading.Thread(target=monitor, args=(gpu_log,), daemon=True)
    th.start()
    torch.cuda.reset_peak_memory_stats()
    t0 = time.time()

    if args.resume:
        trainer, aug = build_e1_trainer(
            overrides={"resume": args.resume},
            aug_kwargs={**AUG_KW, "counter_log_path": str(counter_log)})
        trainer.train()
    else:
        trainer, aug = build_e1_trainer(
            overrides=dict(model=model_path, data=data,
                           project=str(REPO / "outputs"), name=exp_name, exist_ok=True,
                           **cfg),
            aug_kwargs={**AUG_KW, "counter_log_path": str(counter_log)})
        trainer.train()

    global STOP
    STOP = True
    th.join(timeout=5)
    peak = torch.cuda.max_memory_allocated() / 1e6
    print(f"E1_DONE elapsed={time.time() - t0:.1f}s peak_vram={peak:.0f}MB")
    print(f"save_dir: {trainer.save_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
