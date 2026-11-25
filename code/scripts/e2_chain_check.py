# -*- coding: utf-8 -*-
"""E2 小规模训练链验证（第四轮复审 四.6）：证明遮挡增强在真实训练链路中生效。

用 E2Trainer（变换链插入 OcclusionAugment）在 smoke 数据集上跑 1 epoch（workers=0），
训练后读取增强器计数器：触发率/贴人/删框必须与探针量级一致（p=0.5 → 约半数 batch 触发）。
不允许正式训练；本验证仅证机制。
"""
import json
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "outputs" / "exp_e2_chain_check"


def main():
    sys.path.insert(0, str(REPO / "scripts"))
    from occlusion_aug import build_e2_trainer

    OUT.mkdir(parents=True, exist_ok=True)
    neutral = REPO / "weights" / "smoke_init.pt"
    if not neutral.exists():
        shutil.copy2(REPO / "weights" / "yolov8n.pt", neutral)

    overrides = dict(
        model=str(neutral),
        data=str(REPO.parent / "datasets" / "crowdhuman_smoke" / "dataset.yaml"),
        epochs=1, imgsz=1280, batch=16, seed=42, workers=0,
        project=str(REPO / "outputs"), name="exp_e2_chain_check", exist_ok=True,
    )
    trainer, aug = build_e2_trainer(overrides=overrides, aug_kwargs=dict(seed=42))
    trainer.train()
    stats = dict(aug.counters)
    stats["trigger_rate"] = round(stats["images_triggered"] / max(stats["images_seen"], 1), 4)
    (OUT / "aug_counters.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print("AUG_COUNTERS:", json.dumps(stats, ensure_ascii=False))
    ok = 0.3 < stats["trigger_rate"] < 0.7 and stats["occluders_placed"] > 0
    print("CHAIN_CHECK:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
