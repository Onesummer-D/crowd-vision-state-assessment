# -*- coding: utf-8 -*-
"""第二批B 动态指标手算/合成用例校验器。

校验规则（终审 §四）：
- 期望 JSON 树与实际结果树深比较：未知期望键直接报错（不允许静默跳过）、
  类型不符报错、None 只等于 None、数值容差 1e-9、拒绝 NaN/inf；
- 每例可选 config.json 覆盖 DynamicConfig 与 v1 n_frames；
- 覆盖场景：静止/正常通行/双向运动/逆向运动/轨迹中断/异常时间戳/无标定/
  绑定失败/全窗口无效/真实空场/跨窗口滞留/趋势。

用法(在 code/ 目录下):
    python tests/run_hand_cases_dynamic.py
"""
import json
import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import zone_metrics_v1 as zm           # noqa: E402
import zone_metrics_dynamic as zd      # noqa: E402

BASE = Path(__file__).resolve().parent / "hand_cases_dynamic"
FPS = 10.0


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _cmp(got, exp, label, errs):
    if _is_num(got) and isinstance(got, float) and not math.isfinite(got):
        errs.append(f"{label}: 非有限指标 {got}")
        return
    if isinstance(exp, dict):
        if not isinstance(got, dict):
            errs.append(f"{label}: 期望对象 实际{type(got).__name__}")
            return
        for k, v in exp.items():
            if k not in got:
                errs.append(f"{label}.{k}: 实际结果缺失该键")
            else:
                _cmp(got[k], v, f"{label}.{k}", errs)
    elif isinstance(exp, list):
        if not isinstance(got, list) or len(got) != len(exp):
            errs.append(f"{label}: 期望列表{exp!r:.80} 实际{got!r:.80}")
            return
        for i, (g, e) in enumerate(zip(got, exp)):
            _cmp(g, e, f"{label}[{i}]", errs)
    elif exp is None:
        if got is not None:
            errs.append(f"{label}: 期望空值(不可评估) 实际{got}")
    elif got is None:
        errs.append(f"{label}: 期望{exp!r} 实际空值(不可评估)")
    elif isinstance(exp, bool):
        if bool(got) != exp:
            errs.append(f"{label}: 期望{exp} 实际{got}")
    elif isinstance(exp, str):
        if got != exp:
            errs.append(f"{label}: 期望{exp!r} 实际{got!r}")
    elif _is_num(exp):
        if not _is_num(got) or abs(got - exp) > 1e-9:
            errs.append(f"{label}: 期望{exp} 实际{got}")
    else:
        if got != exp:
            errs.append(f"{label}: 期望{exp!r} 实际{got!r}")


def run_case(case_dir):
    exp = json.loads((case_dir / "expected.json").read_text(encoding="utf-8"))
    errs = []
    cfg_j = {}
    cfg_path = case_dir / "config.json"
    if cfg_path.exists():
        cfg_j = json.loads(cfg_path.read_text(encoding="utf-8"))
    zones, zones_meta = zm.load_zones_v1(case_dir / "zones.json")
    tracks, track_meta = zm.load_tracks(case_dir / "tracks.csv")
    status_path = case_dir / "frame_status.csv"
    frame_status = zm.load_frame_status(status_path if status_path.exists() else None)
    calib = zm.load_calibration(case_dir / "calib.json") \
        if (case_dir / "calib.json").exists() else None
    out = zm.compute(tracks, zones, cfg_j.get("fps", FPS),
                     n_frames=cfg_j.get("n_frames"),
                     frame_status=frame_status, calibration=calib,
                     zones_meta=zones_meta, track_meta=track_meta)
    frame_rows, track_rows, summary_rows, zone_names, quality, obs_rows = out
    cfg = zd.DynamicConfig(
        fps=cfg_j.get("fps", FPS),
        window_frames=cfg_j.get("window_frames", 10),
        step_frames=cfg_j.get("step_frames", 10),
        v_stationary=cfg_j.get("v_stationary", 0.1),
        theta_stag_s=cfg_j.get("theta_stag_s", 2.0),
        min_samples=cfg_j.get("min_samples", 3),
        coverage_min=cfg_j.get("coverage_min", 0.8),
        main_directions=cfg_j.get("main_directions"),
        trend_eps=cfg_j.get("trend_eps", 1e-9),
        min_trend_points=cfg_j.get("min_trend_points", 5),
    )
    result = zd.compute_dynamic(obs_rows, track_rows, frame_rows, zone_names,
                                summary_rows, quality, cfg)
    if "v1_quality" in exp:
        _cmp(quality, exp.pop("v1_quality"), "v1质量", errs)
    _cmp(result, exp, "dynamic", errs)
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
