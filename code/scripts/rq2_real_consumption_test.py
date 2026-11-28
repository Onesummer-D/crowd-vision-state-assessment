# -*- coding: utf-8 -*-
"""RQ2 真实轨迹消费测试入口（复审 §五 并行授权：样本到位后立即执行）。

输入 = 生产端（邓的 Agent）整改后交付的样本目录，按
docs/RQ2_RQ3轨迹数据接口契约.md v1.1 组织：

    <sample>/
      tracks.csv          必需（契约 §二：timestamp_s / track_id ≥ 1 / 绑定列）
      run_summary.json    必需（fps 全精度 / n_frames，契约 §三.2）
      frame_status.csv    可选（缺失/推理失败帧，契约 §三.1）
      calib.json          可选；缺省时物理指标按质量门控输出 None（不虚构标定）
      zones.json          必需（正式模式凸多边形、禁正面积重叠）

输出 = 消费测试报告（JSON）：契约硬校验结果、质量报告、逐窗口指标摘要、
核对清单。未提供期望文件时输出实际值供人工核对；提供 expected.json
（子树，同 hand_cases 深比较语义）时做自动比对。

真实标定未提供时：物理面积/密度/绝对速度按既有质量门控输出 None，
本脚本不虚构任何标定参数（契约 §一.13）。

用法（仓库根目录）：
    python code/scripts/rq2_real_consumption_test.py <sample_dir> [--expected <json>]
"""
import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import zone_metrics_v1 as zm           # noqa: E402
import zone_metrics_dynamic as zd      # noqa: E402


def _digest_windows(result, max_windows=5):
    """逐窗口摘要（区域归属/人数/停留/事件分类/质量状态核对用）。"""
    out = []
    for w in result["windows"][:max_windows]:
        zd_out = {}
        for z, m in w["zones"].items():
            stag = m["stagnation"]
            flow = m["flow"]
            zd_out[z] = {
                "mean_occupancy": m["mean_occupancy"],
                "density": m["density"],
                "physical_ok": m["physical_ok"],
                "flow": None if flow is None else {
                    k: flow[k] for k in (
                        "in_confirmed", "out_confirmed", "in_cross_gap",
                        "out_cross_gap", "in_appearance", "out_disappearance",
                        "in_gap", "out_gap", "uncertain_in", "uncertain_out")},
                "stagnation": None if stag is None else {
                    "N_stag": stag["N_stag"],
                    "in_zone_total": stag["in_zone_total"],
                    "growth_basis": stag["growth_basis"]},
            }
        out.append({"index": w["index"], "frame_start": w["frame_start"],
                    "frame_end": w["frame_end"], "usable": w["usable"],
                    "coverage": w["coverage"], "zones": zd_out})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sample_dir", type=Path)
    ap.add_argument("--expected", type=Path, default=None,
                    help="可选：期望 JSON 子树，自动深比较")
    args = ap.parse_args()
    d = args.sample_dir
    if not d.is_dir():
        raise SystemExit(f"样本目录不存在: {d}")

    report = {"sample_dir": str(d), "contract_checks": {}, "errors": []}

    # —— 契约硬校验（任何一步失败即报告并退出，不静默继续）——
    tracks_path = d / "tracks.csv"
    meta_path = d / "run_summary.json"
    for name, path in (("tracks.csv", tracks_path),
                       ("run_summary.json", meta_path)):
        report["contract_checks"][name] = "present" if path.exists() \
            else "MISSING"
        if not path.exists():
            report["errors"].append(f"缺少必需文件 {name}")
    if report["errors"]:
        print(json.dumps(report, ensure_ascii=False, indent=1))
        raise SystemExit(1)

    try:
        tracks, track_meta = zm.load_tracks(tracks_path)
        report["contract_checks"]["load_tracks"] = \
            f"ok（{len(tracks)} 行观测）"
    except ValueError as e:
        report["contract_checks"]["load_tracks"] = f"REJECTED: {e}"
        report["errors"].append(f"轨迹 CSV 未通过契约硬校验: {e}")
        print(json.dumps(report, ensure_ascii=False, indent=1))
        raise SystemExit(1)

    try:
        run_meta = zm.load_run_metadata(meta_path)
        report["contract_checks"]["run_summary"] = \
            f"ok（fps={run_meta['fps']} n_frames={run_meta['n_frames']}）"
    except ValueError as e:
        report["contract_checks"]["run_summary"] = f"REJECTED: {e}"
        report["errors"].append(f"run 元数据未通过校验: {e}")
        print(json.dumps(report, ensure_ascii=False, indent=1))
        raise SystemExit(1)

    zones_path = d / "zones.json"
    if not zones_path.exists():
        report["errors"].append("缺少 zones.json")
        print(json.dumps(report, ensure_ascii=False, indent=1))
        raise SystemExit(1)
    zones, zones_meta = zm.load_zones_v1(zones_path)
    calib_path = d / "calib.json"
    calib = zm.load_calibration(calib_path) if calib_path.exists() else None
    report["calibration"] = (
        {"provided": True, "source": calib.source, "version": calib.version,
         "valid": calib.valid, "session": calib.session}
        if calib else {"provided": False})
    status_path = d / "frame_status.csv"
    frame_status = zm.load_frame_status(status_path
                                        if status_path.exists() else None)

    fps = run_meta["fps"]
    n_frames = run_meta["n_frames"]
    out = zm.compute(tracks, zones, fps, n_frames=n_frames,
                     frame_status=frame_status, calibration=calib,
                     zones_meta=zones_meta, track_meta=track_meta)
    frame_rows, track_rows, summary_rows, zone_names, quality, obs_rows = out
    cfg = zd.DynamicConfig(fps=fps)
    dynamic = zd.compute_dynamic(obs_rows, track_rows, frame_rows,
                                 zone_names, summary_rows, quality, cfg)

    report["quality"] = {k: v for k, v in quality.items()
                         if not isinstance(v, (list, dict)) or v}
    report["zones"] = zone_names
    report["dynamic_digest"] = _digest_windows(dynamic)
    report["trend_meta"] = {z: {"coverage": t["coverage"],
                                "coverage_gated": t["coverage_gated"],
                                "n_valid_points": t["n_valid_points"]}
                            for z, t in dynamic["trends"].items()}
    report["checklist"] = {
        "区域归属（zones）": "见 dynamic_digest 各区 stagnation/flow",
        "人数（对照口径，非完整区域人数）": "见 mean_occupancy / in_zone_total",
        "停留时长与滞留": "见 stagnation（basis 分列；estimated 不计入可靠滞留）",
        "事件分类": "见 flow（confirmed 为观测口径）",
        "质量状态": "见 usable / coverage / quality",
    }

    if args.expected:
        exp = json.loads(args.expected.read_text(encoding="utf-8"))
        errs = []

        def _cmp(got, e, label):
            if isinstance(e, dict):
                if not isinstance(got, dict):
                    errs.append(f"{label}: 期望对象 实际{type(got).__name__}")
                    return
                for k, v in e.items():
                    if k not in got:
                        errs.append(f"{label}.{k}: 实际缺失")
                    else:
                        _cmp(got[k], v, f"{label}.{k}")
            elif isinstance(e, list):
                if not isinstance(got, list) or len(got) != len(e):
                    errs.append(f"{label}: 列表长度不符")
                    return
                for i, (g, v) in enumerate(zip(got, e)):
                    _cmp(g, v, f"{label}[{i}]")
            elif e is None:
                if got is not None:
                    errs.append(f"{label}: 期望 None 实际 {got!r}")
            elif got != e and not (isinstance(e, (int, float))
                                   and isinstance(got, (int, float))
                                   and abs(got - e) <= 1e-9):
                errs.append(f"{label}: 期望 {e!r} 实际 {got!r}")

        _cmp(dynamic, exp, "dynamic")
        report["expected_comparison"] = \
            "PASS" if not errs else f"FAIL: {errs}"

    print(json.dumps(report, ensure_ascii=False, indent=1,
                     default=str))


if __name__ == "__main__":
    main()
