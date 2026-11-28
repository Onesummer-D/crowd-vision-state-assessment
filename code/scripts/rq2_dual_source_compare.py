# -*- coding: utf-8 -*-
"""RQ2 双数据源区域级对照（检测框 vs 有效身份轨迹，契约 §4.7 实测）。

背景（复审要求）：检测框用于区域人数及物理密度，有效身份轨迹用于速度、
方向、流量及停留；两套人数分别记录；未标定时物理指标保持不可用；
检测覆盖率、轨迹观测数量比、有效帧覆盖率分别表达。

本脚本只做消费端分析，不修改任何 RQ1/RQ3 生产端代码：

- 检出层 dets_<tag>.csv（frame_id,x1,y1,x2,y2,conf,ts）→ 按落脚点
  （position_mode="footpoint"：框底边中点，与 zone_metrics_v1.compute 一致）
  逐帧逐区域统计检测人数；
- 轨迹层 tracks_<tag>.csv → zm.load_tracks 契约硬校验后按同一落脚点口径
  统计轨迹人数（obs 级）；
- 两套人数分别记录，同时给出轨迹/检测观测比、模型级关联覆盖率
  （summary 登记值 + 本地复算值）、有效帧覆盖率；
- 区分全局与区域级统计：全局合计、区域级差值（det − track）；
- 时间变化：按 10 秒窗口给出两套人数的区域级均值序列与逐窗口差值；
- zm.compute + zone_metrics_dynamic 真实消费一遍，断言未标定时
  物理面积/密度/绝对速度全为 None（不虚构标定参数）。

用法（仓库根目录）：
    python code/scripts/rq2_dual_source_compare.py <sample_dir> <zones.json>

sample_dir 布局按契约 v1.1（PR #13 exp_rq3_video_eval_v1_1_sample）：
    run_summary.json、frame_status.csv、dets_<tag>.csv、tracks_<tag>.csv、
    summary_<tag>.json、frame_status_<tag>.csv（tag ∈ b0/e0/e4a）。
zones.json 为消费端自建区域定义（样本不含区域定义，报告中须声明）。
"""
import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import zone_metrics_v1 as zm           # noqa: E402
import zone_metrics_dynamic as zd      # noqa: E402

MODEL_TAGS = ("b0", "e0", "e4a")


def _footpoint(x1, y1, x2, y2):
    return (x1 + x2) / 2.0, y2


def _load_dets(path):
    rows = []
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            rows.append((int(r["frame_id"]), float(r["x1"]), float(r["y1"]),
                         float(r["x2"]), float(r["y2"]), float(r["conf"])))
    return rows


def _per_zone_counts(dets, zones):
    """逐帧落脚点区域归属；返回 {zone: {frame: n}} 与区外观测数。"""
    per = {z.name: defaultdict(int) for z in zones}
    outside = 0
    for f, x1, y1, x2, y2, _c in dets:
        px, py = _footpoint(x1, y1, x2, y2)
        name, _hits = zm.assign_zone_v1(px, py, zones)
        if name == zm.OUTSIDE:
            outside += 1
        else:
            per[name][f] += 1
    return per, outside


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sample_dir", type=Path)
    ap.add_argument("zones_json", type=Path)
    args = ap.parse_args()
    d = args.sample_dir
    if not d.is_dir():
        raise SystemExit(f"样本目录不存在: {d}")

    run_summary = json.loads((d / "run_summary.json").read_text(
        encoding="utf-8"))
    zones, zones_meta = zm.load_zones_v1(args.zones_json)
    frame_status = zm.load_frame_status(d / "frame_status.csv")
    n_status = len(frame_status)
    n_valid = sum(1 for v in frame_status.values() if v == "valid")
    fps = run_summary["fps"]
    n_frames = run_summary["n_frames"]

    report = {
        "sample_dir": str(d),
        "zones_meta": {"camera_id": zones_meta.get("camera_id"),
                       "coordinate_system":
                           zones_meta.get("coordinate_system"),
                       "mode": zones_meta.get("mode"),
                       "zone_names": [z.name for z in zones],
                       "note": "区域定义为消费端自建（样本不含区域文件），"
                               "仅供双数据源对照，非经核验的正式 CSI 区域。"},
        "calibration": {"provided": False,
                        "status": run_summary.get("calibration_status")},
        "frame_coverage": {"n_frames": n_frames, "n_status_rows": n_status,
                           "valid": n_valid,
                           "valid_frame_coverage":
                               round(n_valid / n_frames, 6)},
        "models": {},
    }
    all_physical_none = True

    for tag in MODEL_TAGS:
        dets_path = d / tag / f"dets_{tag}.csv"
        tracks_path = d / tag / f"tracks_{tag}.csv"
        summary_path = d / tag / f"summary_{tag}.json"
        for p in (dets_path, tracks_path, summary_path):
            if not p.exists():
                raise SystemExit(f"缺少 {p.name}（契约 v1.1 必需）")

        # —— 轨迹层：契约硬校验 ——
        tracks, track_meta = zm.load_tracks(tracks_path)
        n_tracks = len({r["track_id"] for r in tracks})
        run_meta = zm.load_run_metadata(summary_path)
        model_summary = next(v for k, v in run_summary["per_model"].items()
                             if k.lower() == tag)

        # —— 检出层：本地复算并与 summary 登记值核对 ——
        dets = _load_dets(dets_path)
        assert len(dets) == model_summary["detected_persons"], \
            f"{tag}: dets 行数 {len(dets)} != 登记 {model_summary['detected_persons']}"
        assert len(tracks) == model_summary["tracked_persons"], \
            f"{tag}: tracks 行数 {len(tracks)} != 登记 {model_summary['tracked_persons']}"

        # —— 两套人数（同一落脚点口径，分别记录）——
        det_per, det_outside = _per_zone_counts(dets, zones)
        trk_per, trk_outside = _per_zone_counts(
            [(r["frame_id"], r["x1"], r["y1"], r["x2"], r["y2"], r["conf"])
             for r in tracks], zones)

        zone_table = {}
        tot_det = tot_trk = 0
        for z in zones:
            dc = sum(det_per[z.name].values())
            tc = sum(trk_per[z.name].values())
            tot_det += dc
            tot_trk += tc
            zone_table[z.name] = {
                "det_persons": dc,
                "track_persons": tc,
                "diff_det_minus_track": dc - tc,
                "track_over_det": (round(tc / dc, 6) if dc else None),
                "frames_with_det": len(det_per[z.name]),
                "frames_with_track": len(trk_per[z.name]),
            }
        zone_table["__outside__"] = {
            "det_persons": det_outside, "track_persons": trk_outside,
            "diff_det_minus_track": det_outside - trk_outside,
            "track_over_det": (round(trk_outside / det_outside, 6)
                               if det_outside else None),
        }
        zone_table["__global__"] = {
            "det_persons": tot_det, "track_persons": tot_trk,
            "diff_det_minus_track": tot_det - tot_trk,
            "track_over_det": (round(tot_trk / tot_det, 6) if tot_det else None),
            "note": "不含区外（自建区域覆盖全画面时区外为 0）；"
                    "比值仅为轨迹观测数/检出数，未获得实际关联索引证明前"
                    "不得宣称为严格身份关联率或真实人员召回率（复审 §四）。",
        }

        # —— 时间变化：10 秒窗口两套人数区域级均值与逐窗口差值 ——
        win_frames = max(1, int(round(fps * 10)))
        time_variation = []
        for w0 in range(0, n_frames, win_frames):
            w1 = min(w0 + win_frames - 1, n_frames - 1)
            entry = {"frame_start": w0, "frame_end": w1,
                     "t_start_s": round(w0 / fps, 3),
                     "t_end_s": round((w1 + 1) / fps, 3), "zones": {}}
            for z in zones:
                dvals = [det_per[z.name].get(f, 0)
                         for f in range(w0, w1 + 1)]
                tvals = [trk_per[z.name].get(f, 0)
                         for f in range(w0, w1 + 1)]
                dm = sum(dvals) / len(dvals)
                tm = sum(tvals) / len(tvals)
                entry["zones"][z.name] = {
                    "det_mean_per_frame": round(dm, 6),
                    "track_mean_per_frame": round(tm, 6),
                    "diff_mean_per_frame": round(dm - tm, 6),
                }
            time_variation.append(entry)

        # —— 真实消费：zm.compute + 动态指标，断言未标定物理全 None ——
        out = zm.compute(tracks, zones, fps, n_frames=n_frames,
                         frame_status=frame_status, calibration=None,
                         zones_meta=zones_meta, track_meta=track_meta)
        frame_rows, track_rows, summary_rows, zone_names, quality, obs_rows = out
        cfg = zd.DynamicConfig(fps=fps)
        dynamic = zd.compute_dynamic(obs_rows, track_rows, frame_rows,
                                     zone_names, summary_rows, quality, cfg)
        phys = {"physical_ok": quality.get("physical_ok"),
                "physical_area_m2": None, "density": None,
                "speed": None}
        for w in dynamic["windows"]:
            for z, m in w["zones"].items():
                if m["density"] is not None or m["physical_ok"]:
                    all_physical_none = False
        for srow in summary_rows:
            if srow[17] is not None or srow[18] is not None:
                all_physical_none = False

        report["models"][tag] = {
            "registered": model_summary,
            "local_recompute": {
                "dets_rows": len(dets), "tracks_rows": len(tracks),
                "n_tracks": n_tracks,
                "assoc_coverage": round(len(tracks) / len(dets), 6)},
            "valid_frame_coverage":
                round(n_valid / n_frames, 6),
            "dual_source_zone_table": zone_table,
            "dual_source_time_variation_10s": time_variation,
            "consumption": {
                "quality_scalar": {k: v for k, v in quality.items()
                                   if not isinstance(v, (list, dict)) or v},
                "n_windows": len(dynamic["windows"]),
                "trend_meta": {z: {"coverage": t["coverage"],
                                   "coverage_gated": t["coverage_gated"]}
                               for z, t in dynamic["trends"].items()},
            },
        }

    report["physical_assertion"] = {
        "no_calibration_physical_all_none": all_physical_none,
        "note": "calibrated=false：物理面积/密度/绝对速度一律 None，"
                "未虚构任何标定参数。",
    }
    print(json.dumps(report, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
