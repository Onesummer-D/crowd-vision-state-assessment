# -*- coding: utf-8 -*-
"""E2 训练链验证（E0结果复审 条件③）：正式 workers=2 配置下验证增强实际触发。

第四轮版用 workers=0 单进程；本版按复审要求改为 **workers=2（正式训练配置）**：
- 每个 DataLoader worker 是独立进程（Windows spawn），计数器各持副本，无法直接汇总；
- 故 OcclusionAugment 开启 counter_log_path，每次调用向 CSV 追加 (pid, seen, triggered)；
- 训练结束后从 CSV 汇总多进程触发记录（pid 种数 = worker 数，触发率按行统计）。
不允许正式训练；本验证仅证机制与多进程计数。
"""
import csv
import json
import shutil
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "outputs" / "exp_e2_chain_check_w2"


def main():
    sys.path.insert(0, str(REPO / "scripts"))
    from occlusion_aug import build_e2_trainer

    OUT.mkdir(parents=True, exist_ok=True)
    counter_log = OUT / "counter_log.csv"
    if counter_log.exists():
        counter_log.unlink()
    neutral = REPO / "weights" / "smoke_init.pt"
    if not neutral.exists():
        shutil.copy2(REPO / "weights" / "yolov8n.pt", neutral)

    overrides = dict(
        model=str(neutral),
        data=str(REPO.parent / "datasets" / "crowdhuman_smoke" / "dataset.yaml"),
        epochs=1, imgsz=1280, batch=8, seed=42, workers=2,
        project=str(REPO / "outputs"), name="exp_e2_chain_check_w2", exist_ok=True,
    )
    trainer, aug = build_e2_trainer(
        overrides=overrides,
        aug_kwargs=dict(seed=42, counter_log_path=str(counter_log)),
    )
    trainer.train()

    # 多进程计数汇总：按 pid 聚合
    per_pid = defaultdict(lambda: {"seen": 0, "triggered": 0})
    with open(counter_log, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            s = per_pid[int(r["pid"])]
            s["seen"] = max(s["seen"], int(r["images_seen"]))      # 单调递增，取最后值
            s["triggered"] = max(s["triggered"], int(r["images_triggered"]))
    total_seen = sum(s["seen"] for s in per_pid.values())
    total_trig = sum(s["triggered"] for s in per_pid.values())
    stats = {
        "workers_observed": len(per_pid),
        "total_images_seen": total_seen,
        "total_images_triggered": total_trig,
        "trigger_rate": round(total_trig / max(total_seen, 1), 4),
        "per_pid": {str(k): v for k, v in sorted(per_pid.items())},
        "main_process_counters": dict(aug.counters),  # 主进程副本（workers=2 下恒 0，仅留痕）
    }
    (OUT / "aug_counters_workers2.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print("AUG_COUNTERS_W2:", json.dumps(stats, ensure_ascii=False))
    ok = (len(per_pid) >= 2            # 确实多进程
          and 0.3 < stats["trigger_rate"] < 0.7
          and total_trig > 0)
    print("CHAIN_CHECK_WORKERS2:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
