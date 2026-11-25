# -*- coding: utf-8 -*-
"""E1 真实训练链冒烟（E2结果复审 二.3）：workers=2 + close_mosaic 阶段核验。

验证项：
1. LowLightAugment 在 workers=2 正式配置下真实生效（触发率≈p=0.5）；
2. close_mosaic=10（epoch 15 重建）之后增强持续执行——复用 E2 修复机制
   attach_augmentation，调用总数应 ≈ 25×128（允许预取边界小量偏差）。

运行：.venv/Scripts/python.exe scripts/smoke_e1_chain_check.py
"""
import json
from collections import defaultdict
from pathlib import Path
import sys

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

OUT = REPO / "outputs" / "exp_smoke_e1_chain_check"
COUNTER = OUT / "aug_counter_log.csv"


def main():
    import torch
    from lowlight_aug import build_e1_trainer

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
    trainer, aug = build_e1_trainer(
        overrides=overrides,
        aug_kwargs=dict(p=0.5, gamma_range=(1.5, 2.5), brightness_keep=(0.3, 0.6),
                        noise_sigma=(3.0, 12.0), seed=42,
                        counter_log_path=str(COUNTER)))
    trainer.train()

    rows = COUNTER.read_text(encoding="utf-8").strip().splitlines()[1:]
    by_pid_seen, by_pid_trig = defaultdict(int), defaultdict(int)
    for r in rows:
        pid, s, t = r.split(",")
        by_pid_seen[pid] = max(by_pid_seen[pid], int(s))
        by_pid_trig[pid] = max(by_pid_trig[pid], int(t))
    seen = len(rows)
    trig = sum(by_pid_trig.values())
    report = {
        "epochs": 25, "close_mosaic": 10, "train_images": 128,
        "expected_calls": 25 * 128, "actual_calls": seen,
        "triggered_total": trig, "trigger_rate": round(trig / max(seen, 1), 4),
        "params_sample": aug.params_log[:8],
        "per_worker_final": {p: {"seen": by_pid_seen[p], "triggered": by_pid_trig[p]}
                             for p in sorted(by_pid_seen)},
        "note": ("重建点在 epoch 15；actual_calls≈25×128 且重建点后持续触发"
                 "（close_mosaic 免疫挂载生效）；触发率应≈0.5"),
    }
    (OUT / "chain_check_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
