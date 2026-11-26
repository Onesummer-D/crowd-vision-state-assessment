# -*- coding: utf-8 -*-
"""v1 手算/合成用例校验器：空间、尺度与数据质量口径逐位比对。

校验规则（第二批A 复审要求，2026-11-26 ADJUST 后严格化）：
- 同时检查期望区域集合与实际区域集合，集合不一致即失败（防漏报）；
- 校验实际汇总区域行数与字段数（行数 == 区域数）；
- 期望字段无法识别时直接报错（zone_summary / quality / 轨迹段键一律严格，
  不允许测试静默跳过）；
- 所有数值指标拒绝 NaN/inf（实现层置 None + 校验层双重防线）；
- 数值 0 与 None（不可评估）严格区分；
- 轨迹驻留段精确校验起止帧、事件分类（confirmed/appearance/disappearance/
  gap/cross_gap）与停留质量标记（observed/estimated/lower_bound）；
- 质量统计键按 expected 中给出的键逐一核对（进出事件类型分列统计）；
- 支持 "expect_error" 用例（无效多边形/无效区域/正式模式重叠等加载期显式拒绝）。

用法(在 code/ 目录下):
    .venv/Scripts/python tests/run_hand_cases_v1.py
"""
import json
import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import zone_metrics_v1 as zm  # noqa: E402

BASE = Path(__file__).resolve().parent / "hand_cases_v1"
FPS = 10.0

SUMMARY_KEYS = {"zone_type", "bottleneck", "enter_events", "exit_events",
                "enter_confirmed", "enter_appearance", "enter_gap", "enter_cross_gap",
                "exit_confirmed", "exit_disappearance", "exit_gap", "exit_cross_gap",
                "max_occupancy", "mean_occupancy_valid_frames",
                "peak_density_per_10k_px2_debug", "area_px2", "area_m2",
                "peak_density_per_m2", "frames_valid", "frames_missing", "frames_invalid"}
TRACK_KEYS = {"track_id", "zone", "frames_in_zone", "dwell_s", "entered", "exited",
              "seg_start_frame", "seg_end_frame", "enter_class", "exit_class",
              "dwell_status"}
QUALITY_KEYS = {"position_mode", "dropped_duplicate_rows", "dropped_invalid_frame_rows",
                "dropped_degenerate_boxes", "observations_bad_ts",
                "observations_out_of_order_ts", "observations_duplicate_ts",
                "dwell_fallback_fps_segments",
                "ambiguous_assignments", "truncated_box_observations",
                "calibration_resolution_mismatch",
                "calibration_resolution_mismatch_observations",
                "estimated_frame_dt_s",
                "calibration_valid", "calibration_invalid_reason", "zones_total",
                "zones_mode", "overlapped_zones_debug", "roi_projection_singular",
                "segments_total", "enter_confirmed", "enter_appearance", "enter_gap",
                "enter_cross_gap", "exit_confirmed", "exit_disappearance", "exit_gap",
                "exit_cross_gap", "calibration_source", "calibration_version",
                "calibration_binding_mismatch", "dwell_segments_with_anomalous_ts",
                "calibration_binding_mismatch_reasons"}
ENTER_CLASSES = {"confirmed", "appearance", "disappearance", "gap", "cross_gap"}
DWELL_STATUS = {"observed", "estimated", "lower_bound"}


def _is_finite_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _cmp(got, exp, label, errs):
    """None 只等于 None；数值严格相等（容差 1e-9）；拒绝非有限值。"""
    if isinstance(got, float) and not math.isfinite(got):
        errs.append(f"{label}: 非有限指标 {got}")
        return
    if exp is None:
        if got is not None:
            errs.append(f"{label}: 期望空值(不可评估) 实际{got}")
    elif got is None:
        errs.append(f"{label}: 期望{exp} 实际空值(不可评估)")
    elif isinstance(exp, bool):
        if bool(got) != exp:
            errs.append(f"{label}: 期望{exp} 实际{got}")
    elif isinstance(exp, str):
        if got != exp:
            errs.append(f"{label}: 期望{exp!r} 实际{got!r}")
    elif isinstance(exp, (int, float)):
        if not _is_finite_num(got) or abs(got - exp) > 1e-9:
            errs.append(f"{label}: 期望{exp} 实际{got}")
    else:
        if got != exp:
            errs.append(f"{label}: 期望{exp} 实际{got}")


def _check_no_nan(value, label, errs):
    """递归拒绝 NaN/inf 出现在任何实际输出中。"""
    if isinstance(value, float) and not math.isfinite(value):
        errs.append(f"{label}: 非有限值 {value}")
    elif isinstance(value, (list, tuple)):
        for i, v in enumerate(value):
            _check_no_nan(v, f"{label}[{i}]", errs)
    elif isinstance(value, dict):
        for k, v in value.items():
            _check_no_nan(v, f"{label}.{k}", errs)


def run_case(case_dir):
    exp = json.loads((case_dir / "expected.json").read_text(encoding="utf-8"))
    errs = []

    # 错误用例：加载/计算必须显式拒绝
    if "expect_error" in exp:
        try:
            zm.load_zones_v1(case_dir / "zones.json")
            tracks = zm.load_tracks(case_dir / "tracks.csv")
            zm.compute(tracks, zm.load_zones_v1(case_dir / "zones.json")[0], FPS)
        except (ValueError, AssertionError) as e:
            if exp["expect_error"] not in str(e):
                errs.append(f"错误信息不符: 期望含{exp['expect_error']!r} 实际{e}")
        except Exception as e:  # noqa: BLE001
            errs.append(f"错误类型不符: 期望ValueError 实际{type(e).__name__}: {e}")
        else:
            errs.append("期望报错但未报错")
        return errs

    mode = exp.get("position_mode", zm.FOOTPOINT)
    zones, zones_meta = zm.load_zones_v1(case_dir / "zones.json")
    tracks, track_meta = zm.load_tracks(case_dir / "tracks.csv")
    status_path = case_dir / "frame_status.csv"
    frame_status = zm.load_frame_status(status_path if status_path.exists() else None)
    calib_path = case_dir / "calib.json"
    calibration = zm.load_calibration(calib_path) if calib_path.exists() else None
    frame_rows, track_rows, summary_rows, zone_names, quality, obs_rows = zm.compute(
        tracks, zones, FPS, frame_status=frame_status, calibration=calibration,
        position_mode=mode, zones_meta=zones_meta, track_meta=track_meta)
    _check_no_nan(frame_rows, "帧占用", errs)
    _check_no_nan(track_rows, "轨迹段", errs)
    _check_no_nan(summary_rows, "区域汇总", errs)

    # 1) 区域集合一致性（期望集合 == 实际集合）
    exp_zones = exp["zones"]
    if zone_names != exp_zones:
        errs.append(f"区域集合不一致: 期望{exp_zones} 实际{zone_names}")

    # 2) 逐帧占用
    exp_occ = exp["zone_frame_occupancy"]
    got_occ = {z: [] for z in zone_names}
    for row in frame_rows:
        for j, z in enumerate(zone_names):
            got_occ[z].append(row[1 + j])
    for z in zone_names:
        _cmp(got_occ[z], exp_occ.get(z), f"帧占用 {z}", errs)

    # 3) 区域汇总：行数 == 区域数；期望字段全部可识别，未知字段直接报错
    if len(summary_rows) != len(zone_names):
        errs.append(f"汇总行数不符: 期望{len(zone_names)} 实际{len(summary_rows)}")
    exp_sum = exp["zone_summary"]
    if not set(exp_sum.keys()) <= set(zone_names):
        errs.append(f"汇总区域键越界: 期望{sorted(exp_sum)} 实际区域{sorted(zone_names)}")
    for zone_name, e in exp_sum.items():
        for k_ in e:
            if k_ not in SUMMARY_KEYS:
                errs.append(f"区域汇总 {zone_name}: 未知期望字段 {k_!r}（校验器拒绝静默跳过）")
    keys = ["zone", "zone_type", "bottleneck", "enter_events", "exit_events",
        "enter_confirmed", "enter_appearance", "enter_gap", "enter_cross_gap",
        "exit_confirmed", "exit_disappearance", "exit_gap", "exit_cross_gap",
        "max_occupancy", "mean_occupancy_valid_frames",
        "peak_density_per_10k_px2_debug", "area_px2", "area_m2",
        "peak_density_per_m2", "frames_valid", "frames_missing", "frames_invalid"]
    for row in summary_rows:
        if len(row) != len(keys):
            errs.append(f"汇总字段数不符: 区域{row[0]} 期望{len(keys)} 实际{len(row)}")
            continue
        d = dict(zip(keys, row))
        e = exp_sum.get(row[0], {})
        for k_ in e:
            if k_ in d:
                _cmp(d[k_], e[k_], f"区域汇总 {row[0]}.{k_}", errs)

    # 4) 轨迹驻留段（含起止帧、事件分类与停留质量标记）
    for d in exp["zone_track_summary"]:
        for k_ in d:
            if k_ not in TRACK_KEYS:
                errs.append(f"轨迹段: 未知期望字段 {k_!r}")
        if d["enter_class"] not in ENTER_CLASSES:
            errs.append(f"轨迹段 enter_class 非法: {d['enter_class']!r}")
        if d["dwell_status"] not in DWELL_STATUS:
            errs.append(f"轨迹段 dwell_status 非法: {d['dwell_status']!r}")
    exp_tracks = sorted((d["track_id"], d["zone"], d["frames_in_zone"], d["dwell_s"],
                         d["entered"], d["exited"], d["seg_start_frame"], d["seg_end_frame"],
                         d["enter_class"], d["exit_class"], d["dwell_status"])
                        for d in exp["zone_track_summary"])
    got_tracks = sorted(tuple(r) for r in track_rows)
    if got_tracks != exp_tracks:
        errs.append(f"轨迹汇总不一致:\n  期望{exp_tracks}\n  实际{got_tracks}")

    # 5) 质量统计：未知键直接报错
    for k_ in exp.get("quality", {}):
        if k_ not in QUALITY_KEYS:
            errs.append(f"质量统计: 未知期望字段 {k_!r}")
    for k_, v in exp.get("quality", {}).items():
        if k_ in QUALITY_KEYS:
            _cmp(quality.get(k_, "<缺失>"), v, f"质量 {k_}", errs)
    return errs


def main():
    failures = 0
    for case in sorted(BASE.iterdir()):
        if not case.is_dir():
            continue
        errs = run_case(case)
        status = "PASS" if not errs else "FAIL"
        print(f"[{status}] {case.name}")
        for e in errs:
            print("   ", e)
        failures += bool(errs)
    print("ALL PASS" if not failures else f"{failures} case(s) FAILED")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
