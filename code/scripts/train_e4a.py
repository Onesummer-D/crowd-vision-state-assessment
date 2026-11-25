# -*- coding: utf-8 -*-
"""E4-a 混合数据正式训练入口（本轮复审一 条件式放行：预检满足后直接启动）。

与 train_e0.py 的冻结配置**逐项一致**，仅改：
- experiment_id → exp_e4a_formal_yolov8n_sgd_b8_mix
- data → datasets/e4a_mix/dataset.yaml（CH 3200 + COCO 800）
**不叠加 E1/E2 增强**；初始化权重仍为原始 yolov8n（smoke_init.pt，与 E0 同源同 SHA）。

启动时自动落盘 SHA-256 记录（复审一.4）：
- 训练清单（ch3200/coco800/selection_stats）；
- 全部 4000 个标签文件聚合 SHA（逐文件哈希排序后串联再哈希）；
- 初始化权重、frozen_config、dataset.yaml。

用法（code/ 目录下，批准后直接执行）：
    .venv/Scripts/python.exe scripts/train_e4a.py
    .venv/Scripts/python.exe scripts/train_e4a.py --resume outputs/exp_e4a_formal_*/weights/last.pt
"""
import argparse
import csv
import hashlib
import json
import threading
import time
from pathlib import Path

import torch

REPO = Path(__file__).resolve().parent.parent

# ---- 冻结配置：逐字段复制 train_e0.py FROZEN，仅 experiment_id/data 不同 ----
FROZEN = dict(
    experiment_id="exp_e4a_formal_yolov8n_sgd_b8_mix",
    data=str(REPO.parent / "datasets" / "e4a_mix" / "dataset.yaml"),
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


def sha256(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def labels_aggregate_sha(label_dir: Path):
    """全部标签文件聚合 SHA-256：逐文件哈希按文件名排序后串联再哈希。"""
    h = hashlib.sha256()
    for p in sorted(label_dir.glob("*.txt"), key=lambda x: x.name):
        h.update(p.stem.encode())
        h.update(bytes.fromhex(sha256(p)))
    return h.hexdigest()


def write_sha_record(out_dir: Path, cfg: dict):
    prep = REPO / "outputs" / "exp_e4a_data_prep"
    rec = {
        "experiment_id": cfg["experiment_id"],
        "recorded_at_start": True,
        "train_manifests": {
            n: sha256(prep / n) for n in
            ["e4a_ch3200_ids.csv", "e4a_coco800_ids.csv", "e4a_selection_stats.json",
             "e4a_manifest_sha256.txt", "e4a_frozen_train_config.json",
             "e4a_verify_report.json", "e4a_preflight_report.json",
             "e4a_dist_report.json"]},
        "labels_train_aggregate_sha256": labels_aggregate_sha(
            REPO.parent / "datasets" / "e4a_mix" / "labels" / "train"),
        "init_weights": {"path": cfg["model"], "sha256": sha256(cfg["model"])},
        "dataset_yaml": {"path": cfg["data"], "sha256": sha256(cfg["data"])},
        "frozen_config_sha256": None,  # 写入 frozen_config 后回填
    }
    return rec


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
    frozen_path = out_dir / "frozen_config.json"
    frozen_path.write_text(
        json.dumps({**cfg, "experiment_id": exp_name, "data": data,
                    "model": model_path, "resume_from": args.resume},
                   indent=2, ensure_ascii=False),
        encoding="utf-8")

    rec = write_sha_record(out_dir, {**cfg, "experiment_id": exp_name,
                                     "data": data, "model": model_path})
    rec["frozen_config_sha256"] = sha256(frozen_path)
    (out_dir / "sha256_record.json").write_text(
        json.dumps(rec, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[e4a] SHA-256 记录已落盘: {out_dir / 'sha256_record.json'}")

    gpu_log = out_dir / "gpu_log.csv"
    th = threading.Thread(target=monitor, args=(gpu_log,), daemon=True)
    th.start()
    torch.cuda.reset_peak_memory_stats()
    t0 = time.time()

    if args.resume:
        model = YOLO(args.resume)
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
    print(f"E4A_DONE elapsed={time.time() - t0:.1f}s peak_vram={peak:.0f}MB")
    print(f"save_dir: {results.save_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
