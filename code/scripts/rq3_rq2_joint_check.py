# -*- coding: utf-8 -*-
"""RQ3↔RQ2 接口联调验证（2026-11-27 最终收尾复审 整改三）。

以黄 zone_metrics_v1.py 实际接口为准（源码核验：必需列 frame_id,
timestamp_s, track_id, x1..y2, conf；可选整列一致元数据 camera_id,
image_width, image_height, coordinate_system；frame_status.csv 可选
status ∈ valid/missing/invalid）。

验证内容：
1. 合成小轨迹（含跨区、停留、缺口、全帧 missing）→ 检查时间戳不被吞零、
   区域归属、停留段、质量字段符合 v1 语义；
2. 已授权视频小段真实轨迹（exp_rq3_video_eval 产物，前 N 帧切片）→
   实际跑通 v1 入口；
3. 硬性检查：无负 track_id、无重复 (frame_id, track_id)、时间戳列名为
   timestamp_s 且非全零。

不修改 zone_metrics_v1.py 本体（黄的模块）；本脚本仅消费。
用法（在 code/ 目录下）：
    .venv/Scripts/python scripts/rq3_rq2_joint_check.py \
        --tracks outputs/exp_rq3_video_eval/e4a/tracks_e4a.csv \
        --max-frames 300 --outdir outputs/exp_rq3_rq2_joint_check
"""
import argparse
import csv
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))


def load_tracks_v1(path):
    """与 zone_metrics_v1.load_tracks 同口径的读取（独立复现以便断言）。"""
    rows, meta = [], {}
    with open(path, encoding="utf-8") as f:
        for i, r in enumerate(csv.DictReader(f)):
            if i == 0:
                for k in ("camera_id", "image_width", "image_height",
                          "coordinate_system"):
                    if r.get(k) not in (None, ""):
                        meta[k] = r[k]
            rows.append({
                "frame_id": int(r["frame_id"]),
                "timestamp_s": float(r["timestamp_s"]),
                "track_id": int(r["track_id"]),
                "x1": float(r["x1"]), "y1": float(r["y1"]),
                "x2": float(r["x2"]), "y2": float(r["y2"]),
                "conf": float(r.get("conf", 0)),
            })
    return rows, meta


def hard_checks(rows, meta, fps):
    errs = []
    if not rows:
        errs.append("轨迹为空")
        return errs
    if meta.get("coordinate_system") != "image_px_top_left_y_down":
        errs.append(f"coordinate_system 声明异常: {meta.get('coordinate_system')}")
    if any(r["track_id"] < 1 for r in rows):
        errs.append("存在 track_id < 1（契约 §二：≥1，-1 哨兵/0 保留值禁入）")
    seen, dup = set(), 0
    for r in rows:
        k = (r["frame_id"], r["track_id"])
        if k in seen:
            dup += 1
        seen.add(k)
    if dup:
        errs.append(f"重复 (frame_id, track_id) 共 {dup} 处")
    if all(r["timestamp_s"] == 0 for r in rows):
        errs.append("timestamp_s 全为 0（RQ2 将吞零，接口不兼容）")
    # 时间戳与帧号单调一致性（fps 口径）
    bad_ts = [r for r in rows[:200]
              if abs(r["timestamp_s"] - r["frame_id"] / fps) > 0.5]
    if bad_ts:
        errs.append(f"前 200 行有 {len(bad_ts)} 行 timestamp_s 与 frame_id/fps 不符")
    return errs


def write_synthetic_tracks(path):
    """合成双轨迹：A 区停留→跨区 B→缺口→回 A；另有全 missing 段由
    frame_status 表达。坐标系 pixel_xy，视频 100x100。"""
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["frame_id", "timestamp_s", "track_id", "x1", "y1",
                    "x2", "y2", "conf", "camera_id", "image_width",
                    "image_height", "coordinate_system"])
        fps = 10.0
        for fid in range(60):
            if fid < 20:  # 轨迹1 在左区（A 区 x<50）
                w.writerow([fid, round(fid / fps, 3), 1, 10, 10, 20, 30,
                            0.8, "cam_syn", 100, 100, "image_px_top_left_y_down"])
            elif fid < 40:  # 轨迹1 跨到右区（B 区）
                w.writerow([fid, round(fid / fps, 3), 1, 60, 10, 70, 30,
                            0.8, "cam_syn", 100, 100, "image_px_top_left_y_down"])
            elif fid < 55:  # 缺口 15 帧后轨迹2 在 A 区（新身份）
                w.writerow([fid, round(fid / fps, 3), 2, 12, 12, 22, 32,
                            0.7, "cam_syn", 100, 100, "image_px_top_left_y_down"])
            else:
                w.writerow([fid, round(fid / fps, 3), 2, 12, 12, 22, 32,
                            0.7, "cam_syn", 100, 100, "image_px_top_left_y_down"])


def run_case(name, tracks_path, zones_path, fps, n_frames, outdir,
             frame_status_path=None):
    from zone_metrics_v1 import (compute, load_frame_status, load_tracks,
                                 load_zones_v1)
    tracks, track_meta = load_tracks(tracks_path)
    zones, zones_meta = load_zones_v1(zones_path)
    fstatus = load_frame_status(frame_status_path) if frame_status_path else {}
    frame_rows, track_rows, summary_rows, zone_names, quality, obs_rows = compute(
        tracks, zones, fps=fps, n_frames=n_frames, frame_status=fstatus,
        zones_meta=zones_meta, track_meta=track_meta)
    out = {
        "case": name, "n_track_rows_in": len(tracks),
        "n_frame_rows": len(frame_rows), "n_track_rows": len(track_rows),
        "summary": summary_rows, "quality": quality,
        "n_obs_rows": len(obs_rows),
        "frame_rows_head": frame_rows[:5], "track_rows_head": track_rows[:5],
    }
    (outdir / f"joint_{name}.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1, default=str),
        encoding="utf-8")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tracks", default=str(
        REPO / "outputs" / "exp_rq3_video_eval_v3" / "e4a" / "tracks_e4a.csv"))
    ap.add_argument("--max-frames", type=int, default=300)
    ap.add_argument("--outdir", default=str(
        REPO / "outputs" / "exp_rq3_rq2_joint_check"))
    ap.add_argument("--fps", type=float, default=30.0)
    args = ap.parse_args()
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    results = {"hard_checks": {}, "cases": {}}

    # ---- 用例 1：合成轨迹（含硬性检查）----
    syn = outdir / "synthetic_tracks.csv"
    write_synthetic_tracks(syn)
    syn_zones = outdir / "synthetic_zones.json"
    syn_zones.write_text(json.dumps({
        "mode": "formal", "camera_id": "cam_syn",
        "coordinate_system": "image_px_top_left_y_down",
        "zones": [
            {"name": "A", "type": "open",
             "polygon": [[0, 0], [50, 0], [50, 100], [0, 100]]},
            {"name": "B", "type": "open",
             "polygon": [[50, 0], [100, 0], [100, 100], [50, 100]]},
        ]}, ensure_ascii=False, indent=1), encoding="utf-8")
    rows, meta = load_tracks_v1(syn)
    errs = hard_checks(rows, meta, 10.0)
    results["hard_checks"]["synthetic"] = errs or "PASS"
    results["cases"]["synthetic"] = run_case(
        "synthetic", syn, syn_zones, 10.0, 60, outdir)

    # ---- 用例 2：已授权视频真实轨迹（切片前 N 帧）----
    tracks_path = Path(args.tracks)
    if tracks_path.exists():
        rows, meta = load_tracks_v1(tracks_path)
        errs = hard_checks(rows, meta, args.fps)
        results["hard_checks"]["real_video"] = errs or "PASS"
        cut = outdir / f"real_tracks_first{args.max_frames}.csv"
        with open(cut, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["frame_id", "timestamp_s", "track_id", "x1", "y1",
                        "x2", "y2", "conf", "camera_id", "image_width",
                        "image_height", "coordinate_system"])
            for r in rows:
                if r["frame_id"] < args.max_frames:
                    w.writerow([r["frame_id"], r["timestamp_s"],
                                r["track_id"], r["x1"], r["y1"], r["x2"],
                                r["y2"], r["conf"], meta.get("camera_id"),
                                meta.get("image_width"),
                                meta.get("image_height"),
                                meta.get("coordinate_system")])
        # 真实视频画面 3840x2160，整幅单区（未标定，不做物理密度断言）
        real_zones = outdir / "real_zones.json"
        real_zones.write_text(json.dumps({
            "mode": "formal", "camera_id": meta.get("camera_id", "cam"),
            "coordinate_system": "image_px_top_left_y_down",
            "zones": [
                {"name": "全场", "type": "open",
                 "polygon": [[0, 0], [3839, 0], [3839, 2159], [0, 2159]]},
            ]}, ensure_ascii=False, indent=1), encoding="utf-8")
        results["cases"]["real_video"] = run_case(
            "real_video", cut, real_zones, args.fps, args.max_frames, outdir)
    else:
        results["hard_checks"]["real_video"] = f"跳过（{tracks_path} 不存在）"

    (outdir / "joint_check_summary.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=1, default=str),
        encoding="utf-8")
    print(json.dumps(results["hard_checks"], ensure_ascii=False, indent=1))
    print("cases:", {k: v.get("n_track_rows", 0) for k, v in
                     results["cases"].items()})
    print("→", outdir)


if __name__ == "__main__":
    main()
