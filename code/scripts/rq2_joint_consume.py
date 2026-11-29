# -*- coding: utf-8 -*-
"""第三批 P0.3：双数据源联合消费入口（同一模型目录一键消费）。

统一读取 <model_dir>/ 下的 dets.csv、tracks.csv、frame_status.csv、
run_summary.json、zones.json（可用 --zones 显式覆盖，连续 ROI 优先）及可选
--calib；复用 zone_metrics_occupancy（检测层）、zone_metrics_v1 +
zone_metrics_dynamic（轨迹层），**不修改任何已验收计算语义**。

默认执行 P0.2 正式严格校验（--allow-defaults 显式启用历史兼容便捷默认：
frame_status 缺文件/缺行时补全 valid）；校验失败整体拒绝，不静默消费。

输出（JSON，--out 落盘）：
- meta：模型标识、样本 manifest 指纹、ROI 版本、契约版本、配置版本；
- per_frame：同一帧的检测人数与轨迹对照人数（0/None 语义 + 帧状态）；
- windows：对齐动态窗口的两套人数统计 + 检测口径窗口物理密度 +
  有效帧覆盖率 + 低覆盖降级标记（--coverage-min 候选参数）；
- ratio：轨迹观测/检出数量比（分母为 0 时 None，不宣称真实召回率）；
- reconciliation：区域、区外、全局及登记行数对账。

用法（仓库根目录）：
    python code/scripts/rq2_joint_consume.py <model_dir> [--zones z.json]
        [--calib c.json] [--allow-defaults] [--coverage-min 0.8]
        [--window-frames 300] [--step-frames 300] [--out result.json]
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import zone_metrics_v1 as zm           # noqa: E402
import zone_metrics_dynamic as zd      # noqa: E402
import zone_metrics_occupancy as zo    # noqa: E402
import rq2_input_validation as rv      # noqa: E402

CONTRACT_VERSION = "1.2"
ROI_VERSION_TAG = "zones_file_sha256"   # ROI 版本 = 区域文件内容指纹


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_model_dir(model_dir, zones_path=None, calib_path=None,
                   allow_defaults=False):
    """统一加载 + 严格校验。返回计算所需全部对象与 meta。"""
    model_dir = Path(model_dir)
    dets_p = model_dir / "dets.csv"
    tracks_p = model_dir / "tracks.csv"
    status_p = model_dir / "frame_status.csv"
    summary_p = model_dir / "run_summary.json"
    for p in (dets_p, tracks_p, summary_p):
        if not p.exists():
            raise ValueError(f"模型目录缺少必需文件: {p}")
    run_meta = zm.load_run_metadata(summary_p)
    dets, det_meta = zo.load_dets(dets_p)
    tracks, track_meta = zm.load_tracks(tracks_p)
    if status_p.exists():
        frame_status = rv.load_frame_status_strict(status_p)
    elif allow_defaults:
        frame_status = {}    # 便捷默认（显式启用）：缺行按 valid 处理
    else:
        raise ValueError(
            "正式消费缺少 frame_status.csv（不默认缺失帧为 valid；历史兼容"
            "请显式 --allow-defaults）")
    if allow_defaults:
        for f in range(run_meta["n_frames"]):
            frame_status.setdefault(f, zm.VALID)
    zones_file = Path(zones_path) if zones_path else model_dir / "zones.json"
    if not zones_file.exists():
        raise ValueError(f"区域文件缺失: {zones_file}（可用 --zones 显式指定）")
    zones, zones_meta = zm.load_zones_v1(zones_file)
    calib = zm.load_calibration(calib_path) if calib_path else None

    errs = rv.validate_run_strict(
        dets, det_meta, tracks, track_meta, frame_status,
        run_meta["fps"], run_meta["n_frames"], run_meta, zones_meta, calib)
    if errs:
        raise ValueError("正式严格校验拒绝：\n- " + "\n- ".join(errs))
    return {
        "run_meta": run_meta, "dets": dets, "det_meta": det_meta,
        "tracks": tracks, "track_meta": track_meta,
        "frame_status": frame_status, "zones": zones,
        "zones_meta": zones_meta, "calib": calib,
        "zones_file": zones_file,
    }


def joint_consume(loaded, coverage_min=0.8, window_frames=300,
                  step_frames=300):
    """执行双源消费并返回合并结果（见模块 docstring）。"""
    run_meta = loaded["run_meta"]
    fps = run_meta["fps"]
    n_frames = run_meta["n_frames"]
    frame_status = loaded["frame_status"]
    zones = loaded["zones"]
    zones_meta = loaded["zones_meta"]
    calib = loaded["calib"]

    occ = zo.compute_occupancy(
        loaded["dets"], zones, fps, n_frames=n_frames,
        frame_status=frame_status, calibration=calib,
        zones_meta=zones_meta, det_meta=loaded["det_meta"])
    v1 = zm.compute(loaded["tracks"], zones, fps, n_frames=n_frames,
                    frame_status=frame_status, calibration=calib,
                    zones_meta=zones_meta, track_meta=loaded["track_meta"])
    frame_rows, track_rows, summary_rows, zone_names, quality, obs_rows = v1
    dyn = zd.compute_dynamic(
        obs_rows, track_rows, frame_rows, zone_names, summary_rows, quality,
        zd.DynamicConfig(fps=fps, window_frames=window_frames,
                         step_frames=step_frames, coverage_min=coverage_min))

    # per-frame 双源人数（0/None 语义：无效帧 None，真实空场 0）
    per_frame = []
    det_counts = {z: occ["zones"][z].get("frame_counts", {})
                  for z in occ["zones"]}
    for row in frame_rows:
        fi = row[0]
        st = frame_status.get(fi, zm.VALID)
        entry = {"frame_id": fi, "status": st,
                 "det": {}, "track_ref": {}}
        for i, z in enumerate(zone_names):
            if st == zm.VALID:
                entry["det"][z] = det_counts.get(z, {}).get(str(fi), 0)
                entry["track_ref"][z] = row[i + 1]
            else:
                entry["det"][z] = None
                entry["track_ref"][z] = None
        per_frame.append(entry)

    # 轨迹观测/检出数量比（有效帧口径；分母 0 → None）
    n_det = sum(1 for r in loaded["dets"]
                if frame_status.get(r["frame_id"]) == zm.VALID)
    n_trk = sum(1 for r in loaded["tracks"]
                if frame_status.get(r["frame_id"]) == zm.VALID)
    ratio = (round(n_trk / n_det, 6) if n_det > 0 else None)

    # 对齐动态窗口的双源统计 + 检测口径窗口密度 + 低覆盖降级
    windows = []
    for w in dyn.get("windows", []):
        s, e = w["frame_start"], w["frame_end"]
        vf = [f for f in range(s, e + 1)
              if frame_status.get(f, zm.VALID) == zm.VALID]
        cov = round(len(vf) / (e - s + 1), 6) if e >= s else None
        wout = {"frame_start": s, "frame_end": e, "frames_valid": len(vf),
                "valid_frame_coverage": cov,
                "degraded_low_coverage": bool(cov is not None
                                              and cov < coverage_min)}
        if vf:
            wout["det"] = {}
            wout["track_ref"] = {}
            for z in zone_names:
                wout["det"][z] = {
                    "mean_per_frame_valid": round(
                        sum(det_counts.get(z, {}).get(str(f), 0) for f in vf)
                        / len(vf), 6),
                    "peak": max((det_counts.get(z, {}).get(str(f), 0)
                                 for f in vf), default=0)}
                vals = [row[i + 1] for row in frame_rows
                        for i, zz in enumerate(zone_names)
                        if zz == z and row[0] in vf and row[i + 1] is not None]
                wout["track_ref"][z] = {
                    "mean_per_frame_valid": round(sum(vals) / len(vf), 6)
                    if vals else None,
                    "peak": max(vals) if vals else None}
                # 检测口径窗口物理密度（密度门控沿用 occupancy 结果）
                dz = occ["zones"][z]["density"]
                if dz["physical_ok"] and dz["area_m2"]:
                    elig_area = dz["area_m2"]
                    wout["det"][z]["density_per_m2_mean"] = round(
                        wout["det"][z]["mean_per_frame_valid"] / elig_area, 6)
                else:
                    wout["det"][z]["density_per_m2_mean"] = None
        else:
            wout["det"] = None
            wout["track_ref"] = None
        windows.append(wout)

    return {
        "meta": {
            "model_dir": str(loaded.get("model_dir", "")),
            "zones_file": str(loaded["zones_file"]),
            "roi_version": _sha256(loaded["zones_file"]),
            "contract_version": CONTRACT_VERSION,
            "coverage_min_candidate": coverage_min,
            "fps": fps, "n_frames": n_frames,
            "session_id": run_meta.get("session_id"),
        },
        "per_frame": per_frame,
        "windows": windows,
        "ratio": {"track_obs_to_det_ratio": ratio,
                  "semantics": "observation_ratio_not_recall",
                  "note": "轨迹观测数/检出数；无关联索引证明，不宣称真实"
                          "召回率；分母为 0 时 None"},
        "det_occupancy": occ,
        "track_reference": {
            "summary_registered": {
                "detected_persons": run_meta.get("detected_persons"),
                "tracked_persons": run_meta.get("tracked_persons")},
            "reconciles": occ["global"]["reconciles"],
        },
        "dynamic_digest": dyn,
    }


def main():
    ap = argparse.ArgumentParser(description="RQ2 双数据源联合消费入口")
    ap.add_argument("model_dir")
    ap.add_argument("--zones", default=None)
    ap.add_argument("--calib", default=None)
    ap.add_argument("--allow-defaults", action="store_true",
                    help="显式启用历史兼容便捷默认（frame_status 缺省补 valid）")
    ap.add_argument("--coverage-min", type=float, default=0.8,
                    help="低覆盖降级候选门槛（参数化，不冻结正式阈值）")
    ap.add_argument("--window-frames", type=int, default=300)
    ap.add_argument("--step-frames", type=int, default=300)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    loaded = load_model_dir(args.model_dir, args.zones, args.calib,
                            args.allow_defaults)
    loaded["model_dir"] = str(Path(args.model_dir))
    result = joint_consume(loaded, coverage_min=args.coverage_min,
                           window_frames=args.window_frames,
                           step_frames=args.step_frames)
    text = json.dumps(result, ensure_ascii=False, indent=1)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"已写出: {args.out}")
    else:
        print(text)


if __name__ == "__main__":
    main()
