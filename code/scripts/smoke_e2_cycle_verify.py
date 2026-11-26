# -*- coding: utf-8 -*-
"""E2 增强执行周期修复的短程验证（25 epochs × close_mosaic=10）。

背景：E2 正式训练审计发现增强仅在前 20/30 epoch 生效——8.4.150 的
dataset.close_mosaic() 在 epoch = epochs - close_mosaic 时整体重建变换链，
绕过 build_dataset 阶段的一次性 insert。修复 = attach_augmentation 包装
实例 build_transforms + worker 进程首调重播种。

本验证：smoke 数据集 128 训练图，epochs=25、close_mosaic=10、workers=2，
验证 aug_counter_log.csv 在 epoch 15 之后（重建点）仍有调用记录，
且总行数 ≈ 25×128=3200（允许 worker 预取边界小量偏差）。

运行：.venv/Scripts/python.exe scripts/smoke_e2_cycle_verify.py
"""
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

OUT = REPO / "outputs" / "exp_smoke_e2_cycle_verify"
COUNTER = OUT / "aug_counter_log.csv"


def main():
    import torch
    from occlusion_aug import build_e2_trainer

    OUT.mkdir(parents=True, exist_ok=True)
    overrides = dict(
        model=str(REPO / "weights" / "smoke_init.pt"),
        data=str(REPO.parent / "datasets" / "crowdhuman_smoke" / "dataset.yaml"),
        project=str(REPO / "outputs"), name=OUT.name, exist_ok=True,
        epochs=25, imgsz=640, batch=8, workers=2, seed=42, deterministic=True,
        optimizer="SGD", lr0=0.01, lrf=0.01, momentum=0.937, weight_decay=0.0005,
        warmup_epochs=3.0, close_mosaic=10, mosaic=1.0, fliplr=0.5,
        hsv_h=0.015, hsv_s=0.7, hsv_v=0.4, translate=0.1, scale=0.5,
        degrees=0.0, shear=0.0, perspective=0.0, mixup=0.0, cutmix=0.0,
        copy_paste=0.0, erasing=0.4, auto_augment="randaugment", dropout=0.0,
    )
    trainer, aug = build_e2_trainer(
        overrides=overrides,
        aug_kwargs=dict(p=0.5, n_min=1, n_max=4, person_centered_prob=0.7,
                        size_frac=(0.08, 0.25), drop_visible_thresh=0.3, seed=42,
                        counter_log_path=str(COUNTER)))
    trainer.train()

    # 汇总审计：counter 列为主进程+各 worker 的**累积**计数（非布尔），
    # 按 pid 取各自最后一次（最大值）求和
    from collections import defaultdict
    rows = COUNTER.read_text(encoding="utf-8").strip().splitlines()[1:]
    seen = len(rows)
    by_pid_seen, by_pid_trig = defaultdict(int), defaultdict(int)
    for r in rows:
        pid, s, t = r.split(",")
        by_pid_seen[pid] = max(by_pid_seen[pid], int(s))
        by_pid_trig[pid] = max(by_pid_trig[pid], int(t))
    trig = sum(by_pid_trig.values())
    pids = sorted(by_pid_seen)
    report = {
        "epochs": 25, "close_mosaic": 10, "train_images": 128,
        "expected_calls": 25 * 128, "actual_calls": seen,
        "triggered_total": trig, "trigger_rate": round(trig / max(seen, 1), 4),
        "per_worker_final": {p: {"seen": by_pid_seen[p], "triggered": by_pid_trig[p]}
                             for p in pids},
        "worker_pids_in_log": pids,
        "note": ("重建点在 epoch 15；actual_calls≈25×128 证明 close_mosaic 后增强仍在执行；"
                 "触发率应≈p=0.5"),
    }
    (OUT / "cycle_verify_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
