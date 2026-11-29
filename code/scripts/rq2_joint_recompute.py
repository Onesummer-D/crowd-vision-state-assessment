# -*- coding: utf-8 -*-
"""P1 证据链：三模型真实 CSV 批量复算入口（可重复执行，无需 GPU/重推理）。

对样本根目录（含 b0/e0/e4a 模型子目录，如 exp_rq3_video_eval_v1_2_sample）
逐模型调用 rq2_joint_consume 的严格正式路径，输出结构化结果与索引：
- <out>/<model>.json：联合消费完整结果（含 meta 输入指纹/manifest 核验/
  ROI 版本/标定适用性）；
- <out>/recompute_index.json：三模型比值、双源对账、manifest 与 ROI 版本
  绑定，便于逐项复核与跨轮对比。

用法（仓库根目录）：
    python code/scripts/rq2_joint_recompute.py <sample_root> --zones <z.json>
        [--calib <c.json>] [--out <dir>] [--coverage-min 0.8]
        [--window-frames 300] [--step-frames 300]

v1.2 样本基线复算命令（评审基线）：
    python code/scripts/rq2_joint_recompute.py \
        code/outputs/exp_rq3_video_eval_v1_2_sample \
        --zones <连续ROI文件> --out <结果目录>
"""
import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import rq2_joint_consume as rj   # noqa: E402

DEFAULT_MODELS = ("b0", "e0", "e4a")


def main():
    ap = argparse.ArgumentParser(description="RQ2 双源联合消费批量复算")
    ap.add_argument("sample_root", help="样本根目录（含模型子目录）")
    ap.add_argument("--models", default=",".join(DEFAULT_MODELS))
    ap.add_argument("--zones", default=None)
    ap.add_argument("--calib", default=None)
    ap.add_argument("--allow-defaults", action="store_true")
    ap.add_argument("--coverage-min", type=float, default=0.8)
    ap.add_argument("--window-frames", type=int, default=300)
    ap.add_argument("--step-frames", type=int, default=300)
    ap.add_argument("--out", default=None, help="结果目录（默认 <sample_root>/_rq2_recompute）")
    ap.add_argument("--force", action="store_true",
                    help="允许覆盖结果目录中既有 recompute_index.json 及"
                         "单模型结果 JSON（默认禁止覆盖冻结实验既有证据，"
                         "须换新目录或显式 --force）")
    args = ap.parse_args()

    root = Path(args.sample_root)
    out_dir = Path(args.out) if args.out else root / "_rq2_recompute"
    out_dir.mkdir(parents=True, exist_ok=True)
    if (out_dir / "recompute_index.json").exists() and not args.force:
        raise ValueError(
            f"结果目录已存在 recompute_index.json：{out_dir}（禁止默认覆盖"
            f"冻结实验既有证据；请更换 --out 目录或显式 --force）")
    index = {"sample_root": str(root),
             "params": {"zones_file": args.zones, "calib": args.calib,
                        "allow_defaults": args.allow_defaults,
                        "coverage_min": args.coverage_min,
                        "window_frames": args.window_frames,
                        "step_frames": args.step_frames},
             "models": {}, "calibration_applicable": {}}
    for m in args.models.split(","):
        m = m.strip()
        mdir = root / m
        if not mdir.exists():
            raise ValueError(f"模型目录缺失: {mdir}")
        loaded = rj.load_model_dir(mdir, args.zones, args.calib,
                                   args.allow_defaults)
        result = rj.joint_consume(loaded, coverage_min=args.coverage_min,
                                  window_frames=args.window_frames,
                                  step_frames=args.step_frames)
        out_path = out_dir / f"{m}.json"
        if out_path.exists() and not args.force:
            raise ValueError(
                f"单模型结果已存在：{out_path}（禁止默认覆盖冻结实验既有"
                f"证据；请更换 --out 目录或显式 --force）")
        out_path.write_text(json.dumps(result, ensure_ascii=False, indent=1),
                            encoding="utf-8")
        meta = result["meta"]
        dr, tr = result["det_reconciliation"], result["track_reconciliation"]
        index["models"][m] = {
            "result_file": str(out_path),
            "roi_version": meta["roi_version"],
            "input_file_sha256": meta["input_files"],
            "manifest_sha256": (meta["manifest"] or {}).get("sha256"),
            "manifest_model_subdir": (meta["manifest"] or {})
            .get("model_subdir"),
            "manifest_other_models": (meta["manifest"] or {})
            .get("other_models"),
            "manifest_shared": (meta["manifest"] or {}).get("shared"),
            "manifest_zones_override": (meta["manifest"] or {})
            .get("zones_override"),
            "ratio": result["ratio"]["track_obs_to_det_ratio"],
            "det_global": dr["global"],
            "det_registered": dr["summary_registered"],
            "det_reconciles": dr["reconciles"],
            "track_global": tr["global"],
            "track_registered": tr["summary_registered"],
            "track_reconciles": tr["reconciles"],
            "n_frames": meta["n_frames"],
            "n_windows": len(result["windows"]),
        }
        index["calibration_applicable"][m] = meta["calibration"]["applicable"]
        print(f"[{m}] ratio={index['models'][m]['ratio']} "
              f"det_reconciles={dr['reconciles']} "
              f"track_reconciles={tr['reconciles']} -> {out_path}")
    idx_path = out_dir / "recompute_index.json"
    idx_path.write_text(json.dumps(index, ensure_ascii=False, indent=1),
                        encoding="utf-8")
    print(f"索引: {idx_path}")


if __name__ == "__main__":
    main()
