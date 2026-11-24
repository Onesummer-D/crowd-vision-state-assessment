# -*- coding: utf-8 -*-
"""E2 前置实验：验证 ultralytics 8.4.150 的 copy_paste 在纯框标注（无分割掩码）上是否实际生效。

方法：对同一份真实数据（datasets/crowdhuman_finetune，当前 1278 张已足够抽样），
分别用 copy_paste=0.3 与 copy_paste=0 构建训练变换链，各抽 64 个样本应用增强，
统计增强后实例数相对原图实例数的中位增量与粘贴触发率。

判据（写进 E2 设计）：
- 若 cp=0.3 组实例数显著 > cp=0 组 → copy_paste 在框标注下生效，可直接采用；
- 若无差异 → 复审 2.3 担忧成立，E2 改用受控局部遮挡增强（独立脚本，见同目录设计文档）。
"""
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from ultralytics.cfg import get_cfg
from ultralytics.data import build_yolo_dataset
from ultralytics.data.utils import check_det_dataset
from ultralytics.utils import DEFAULT_CFG

YAML = REPO.parent / "datasets" / "crowdhuman_finetune" / "dataset.yaml"
N_SAMPLES = 64


def sample_stats(copy_paste):
    cfg = get_cfg(DEFAULT_CFG)
    cfg.copy_paste = copy_paste
    cfg.mosaic = 1.0
    cfg.mixup = 0.0
    cfg.imgsz = 1280
    data = check_det_dataset(str(YAML))
    ds = build_yolo_dataset(cfg, data["train"], 16, data, mode="train")
    rng = np.random.RandomState(0)
    idxs = rng.choice(len(ds), size=min(N_SAMPLES, len(ds)), replace=False)
    gains, n_cls = [], []
    for i in idxs:
        item = ds[int(i)]
        # format 后 cls 形状 (N,1)；instances 数即增强后目标数
        n_after = int(item["cls"].shape[0]) if "cls" in item else 0
        n_before = len(ds.labels[int(i)]["cls"]) if "cls" in ds.labels[int(i)] else 0
        gains.append(n_after - n_before)
        n_cls.append(n_after)
    gains = np.array(gains)
    return {
        "copy_paste": copy_paste,
        "n_samples": len(gains),
        "trigger_rate": float((gains > 0).mean()),
        "gain_median": float(np.median(gains)),
        "gain_mean": float(gains.mean()),
        "gain_max": int(gains.max()),
        "instances_median": float(np.median(n_cls)),
    }


def main():
    out = {}
    for cp in (0.0, 0.3):
        s = sample_stats(cp)
        out[f"cp_{cp}"] = s
        print(s)
    import json
    dst = REPO / "outputs" / "exp_rq1_data_prep" / "copypaste_probe.json"
    dst.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"输出: {dst}")
    eff = out["cp_0.3"]["gain_median"] > out["cp_0.0"]["gain_median"]
    print("结论: copy_paste=0.3 在框标注数据上" + ("实际生效" if eff else "未生效（需替代遮挡增强方案）"))


if __name__ == "__main__":
    main()
