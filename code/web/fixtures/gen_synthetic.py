"""W2 服务端合成数据集生成器（synthetic/debug，符合 v0.3 候选合同）。

覆盖场景（任务书 P0.1 + PR #30 集中整改 P0.1C）：
1. 两个会话 × 每会话两个区域；2. 多窗口；3. 四态 ok/not_evaluable/no_data/fault；
4. 真实零值（headcount=0）与 null 区分；5. degraded 可展示但无评分资格；
6. 历史资格完整（随窗口保存 replay）与 detail_missing（明细未知）；
7. 同窗口序号不同配置身份（独立 scope）；8. revision 更新（归档旧 revision）
   与同 revision 不同内容冲突对。

数据身份：全部 synthetic / replay / candidate|debug，csi=null、level=null、
formal_scoring_permitted=false；不读取真实 M7/历史算法产物/原始视频。

统计口径（整改后，counts 与 D1 严格一致）：
- headcount = 窗口末帧在框人数（合成帧级序列的末端值）；
- peak_density = 窗口内帧级在框人数最大值 / area（真实峰值口径，
  不以任意瞬时人数除面积冒充窗口峰值密度）；counts.peak_headcount 留存
  合成峰值人数供逐窗口断言复核；
- D1 raw.peak_per_m2 = counts.peak_density（同一物理量）；
  D1 INMV = clip((peak_density−L)/(U−L),0,1)×100（候选正向映射常量，
  与接口文档手算复核口径一致；生成器不对真实数据做归一化）。

候选资格（不降低 min_valid_domains）：
- corridor：V=V_score=[D1,D3,D4,D6]，|V_score|=4 ≥ 4 且 critical ⊆ V_score
  → candidate_met（与接口文档示例 A 同型）；
- open：V=V_score=[D1,D3,D4]，|V_score|=3 < 4 → candidate_not_met
  （数据健康、评估完成，候选资格不足；status 仍为 ok）；
- 真实零值窗口：D1/D3 为真实 0 值（INMV=0.0），D4 无轨迹缺失，
  |V_score|=2 → candidate_not_met，peak_density=0.0（正密度矛盾消除）。

用法：
    python code/web/fixtures/gen_synthetic.py            # 写入默认数据集
    python code/web/fixtures/gen_synthetic.py --out DIR --windows 720  # 大规模（资源测试）
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from typing import Any

# 配置身份与生成器/仓储/会话登记共用同一入口（server/identity.py）
_HERE = os.path.dirname(os.path.abspath(__file__))
_SERVER_DIR = os.path.normpath(os.path.join(_HERE, "..", "server"))
if _SERVER_DIR not in sys.path:
    sys.path.insert(0, _SERVER_DIR)

from identity import (  # noqa: E402
    check_domain_sets,
    check_input_boundary,
    check_window_bounds,
    compute_scope_id,
)

FPS = 30.0

CONFIG_A = {"window_frames": 300, "step_frames": 300, "min_samples": 200, "coverage_min": 0.8, "fps": FPS}
CONFIG_B = {"window_frames": 240, "step_frames": 240, "min_samples": 160, "coverage_min": 0.8, "fps": FPS}

SCOPE_A_ID = compute_scope_id("csi-candidate-0.1", "csi-rules-v3.1", CONFIG_A)
SCOPE_B_ID = compute_scope_id("csi-candidate-0.2", "csi-rules-v3.2", CONFIG_B)

A_SET = ["D1", "D2", "D3", "D4", "D5", "D6", "D7"]
A_OPEN = ["D1", "D2", "D3", "D4", "D5", "D7"]

DENSITY_BASIS = (
    "peak_density=窗口内帧级在框人数最大值/area（合成峰值口径）；"
    "headcount=窗口末帧在框人数；不以瞬时人数除面积冒充窗口峰值密度"
)


def ts(frame: int) -> float:
    return round(frame / FPS, 6)


def inmv_forward_unit(v: float, L: float, U: float) -> float:
    """候选正向映射（合成数据作者口径，常量可手算复核）：clip((v−L)/(U−L),0,1)×100。"""
    if U <= L:
        raise ValueError("归一化界非法")
    return round(min(max((v - L) / (U - L), 0.0), 1.0) * 100, 6)


def frame_profile(end_count: int, peak_count: int, n_frames: int) -> list[int]:
    """确定性合成帧级在框人数序列：三角峰（峰值居中，末端=end_count）。"""
    if n_frames < 1:
        return []
    if n_frames == 1 or peak_count <= end_count:
        return [end_count] * n_frames
    out = []
    for i in range(n_frames):
        t = 1.0 - abs(2.0 * i / (n_frames - 1) - 1.0)  # 0..1..0
        out.append(round(end_count + (peak_count - end_count) * t))
    out[-1] = end_count
    return out


def window_id(index: int, revision: int, cfg: dict[str, Any]) -> dict[str, Any]:
    start = index * int(cfg["step_frames"])
    end = start + int(cfg["window_frames"]) - 1
    return {
        "index": index, "revision": revision,
        "frame_start": start, "frame_end": end,
        "start_ts": ts(start), "end_ts": ts(end),
        "last_valid_frame": end, "last_valid_ts": ts(end),
    }


def metric_ok(dim: str, name: str, raw: dict[str, Any], inmv: float | None,
              direction: str, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    m: dict[str, Any] = {
        "dim": dim, "name": name, "source": "tracks" if dim != "D1" else "dets",
        "raw": raw, "inmv": inmv, "direction": direction, "state": "valid",
        "local_eligible": True, "scoring_eligible": True,
    }
    if extra:
        m.update(extra)
    return m


def d7_pending() -> dict[str, Any]:
    return {
        "dim": "D7", "name": "dwell_online_lower_bound", "source": "tracks",
        "raw": {"median_lower_bound_s": 8.4, "n_persons": 7, "unit": "s"},
        "online_stats": {"available": True, "stats_version": "dwell_online_PR25",
                         "entry_basis": "window_end_present"},
        "adapter_wiring": {"state": "pending", "detail": "adapter_m3_wiring_pending_signoff"},
        "inmv": None, "state": "missing",
        "local_eligible": True, "scoring_eligible": False,
        "missing_reason": {"layer": "engineering",
                           "detail": "dwell_online_stats_ready_scoring_not_wired"},
    }


def d_pending(dim: str, name: str) -> dict[str, Any]:
    return {
        "dim": dim, "name": name, "source": "tracks", "raw": None, "inmv": None,
        "state": "config_not_ready",
        "local_eligible": False, "scoring_eligible": False,
        "not_ready_reason": {"layer": "engineering", "detail": f"{dim}_integration_pending"},
    }


def d8_diag() -> dict[str, Any]:
    return {
        "dim": "D8", "name": "trend", "state": "diagnostic_only",
        "raw": {"slope_per_min": 0.4, "unit": "person/min"},
        "note": "D8 恒诊断域，不入 A/V/V_score，不参与任何聚合",
    }


def d4_missing(reason: str = "absolute_speed_unavailable") -> dict[str, Any]:
    return {
        "dim": "D4", "name": "speed", "source": "tracks",
        "raw": {"person_median_mps": None, "unit": "m/s"},
        "inmv": None, "direction": "reverse", "state": "missing",
        "local_eligible": False, "scoring_eligible": False,
        "missing_reason": {"layer": "quality", "detail": reason},
    }


def d1_metric(peak_density: float | None, mean_density: float | None,
              state: str = "valid", inmv: float | None = None,
              degraded: bool = False) -> dict[str, Any]:
    """D1：raw.peak_per_m2 与 counts.peak_density 同一物理量（严格一致）。"""
    raw = {"peak_per_m2": peak_density, "mean_per_m2": mean_density, "unit": "person/m2"}
    if degraded:
        raw["peak_basis"] = "reliable_lower_bound"
    m = metric_ok(
        "D1", "peak_density", raw, inmv, "forward",
        {"normalization": {"L": 0.2, "U": 2.0, "saturated": False, "basis": "candidate_P10_P90"}},
    )
    if degraded:
        m["state"] = "degraded"
        m["scoring_eligible"] = False
        m["degraded_reason"] = {"layer": "quality",
                                "detail": "partial_exclusion：raw peak 按可靠下界口径给出；降级展示、不入评分"}
    return m


def base_window(session: str, zone: str, scope_id: str, index: int, revision: int,
                cfg: dict[str, Any], config_version: str, rules_version: str,
                status: str = "ok") -> dict[str, Any]:
    return {
        "schema_version": "0.3", "contract_version": "1.2",
        "config_version": config_version,
        "rules_config_version": rules_version,
        "window_config": dict(cfg),
        "scope_id": scope_id,
        "candidate": True,
        "data_origin": "synthetic", "run_mode": "replay",
        "purpose": "candidate", "formal_scoring_permitted": False,
        "status": status,
        "zone_id": zone, "session_id": session,
        "window_id": window_id(index, revision, cfg),
        "time_basis": "video_relative",
        "generated_at": 1766000000 + index * 15 + revision,
        "csi": None, "csi_null_reason": "formal_scoring_pending_signoff",
        "level": None,
        "metrics": [],
        "diagnostics": [],
        "human_review": {"evidence_checked": False, "recommended": False,
                         "note": "无可靠异常证据：不得因候选分数自行产生人工核查提示"},
        "device_fault": None,
        "counts": {"headcount": None, "area_m2": None, "frames_valid": None,
                   "frames_total": int(cfg["window_frames"]), "peak_density": None,
                   "peak_headcount": None, "density_basis": DENSITY_BASIS},
    }


def ok_metrics_open(end_count: int, peak_density: float,
                    zero_window: bool = False) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    """open 区域 ok 窗口的域明细（D1 与 counts 同一峰值密度口径）。

    真实零值窗口：D1/D3 为真实 0 值（INMV=0.0），D4 无轨迹缺失。
    """
    area = 120.0
    frames = frame_profile(end_count, round(peak_density * area), 300)
    mean_density = round((sum(frames) / len(frames)) / area, 4) if frames else None
    d1_inmv = inmv_forward_unit(peak_density, 0.2, 2.0)
    if zero_window:
        metrics = [
            d1_metric(0.0, 0.0, inmv=0.0),
            metric_ok("D3", "stagnation",
                      {"N_stag": 0, "growth_per_s": 0.0, "unit": "person|person/s"},
                      0.0, "forward",
                      {"components": [
                          {"component": "N_stag", "raw": 0, "bounds": [0, 20],
                           "component_score": 0.0, "scale": "0-1"},
                          {"component": "growth_per_s", "raw": 0.0, "bounds": [0, 0.04],
                           "component_score": 0.0, "scale": "0-1", "growth_basis": "ok"}]}),
            d4_missing(),
            d7_pending(),
            d_pending("D2", "flow_ratio"),
            d_pending("D5", "resultant_R"),
        ]
        sets = {"A": list(A_OPEN), "V": ["D1", "D3"], "V_score": ["D1", "D3"],
                "critical": ["D1", "D3"]}
        cov = {"valid_over_applicable": "2/6", "scoring_over_valid": "2/2", "min_valid_domains": 4}
        return metrics, sets, cov
    metrics = [
        d1_metric(peak_density, mean_density, inmv=d1_inmv),
        metric_ok("D3", "stagnation",
                  {"N_stag": 7, "growth_per_s": 0.0132, "unit": "person|person/s"},
                  34.0, "forward",
                  {"components": [
                      {"component": "N_stag", "raw": 7, "bounds": [0, 20],
                       "component_score": 0.35, "scale": "0-1"},
                      {"component": "growth_per_s", "raw": 0.0132, "bounds": [0, 0.04],
                       "component_score": 0.33, "scale": "0-1", "growth_basis": "ok"}]}),
        metric_ok("D4", "speed",
                  {"person_median_mps": 1.05, "unit": "m/s"},
                  12.5, "reverse",
                  {"deviation": {"phase_reference_mps": 1.2, "deviation_ratio": 0.125,
                                 "formula": "clip((mu-v)/mu,0,1), mu>0"}}),
        d7_pending(),
        d_pending("D2", "flow_ratio"),
        d_pending("D5", "resultant_R"),
    ]
    sets = {"A": list(A_OPEN), "V": ["D1", "D3", "D4"], "V_score": ["D1", "D3", "D4"],
            "critical": ["D1", "D3"]}
    cov = {"valid_over_applicable": "3/6", "scoring_over_valid": "3/3", "min_valid_domains": 4}
    return metrics, sets, cov


def corridor_metrics(peak_density: float) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    """corridor 区域：D6 逆向比例有效（单向准入正向映射），|V_score|=4 候选满足。"""
    area = 120.0
    end_count = 180
    frames = frame_profile(end_count, round(peak_density * area), 300)
    mean_density = round((sum(frames) / len(frames)) / area, 4)
    metrics = [
        d1_metric(peak_density, mean_density,
                  inmv=inmv_forward_unit(peak_density, 0.2, 2.0)),
        metric_ok("D3", "stagnation",
                  {"N_stag": 7, "growth_per_s": 0.0132, "unit": "person|person/s"},
                  34.0, "forward",
                  {"components": [
                      {"component": "N_stag", "raw": 7, "bounds": [0, 20],
                       "component_score": 0.35, "scale": "0-1"},
                      {"component": "growth_per_s", "raw": 0.0132, "bounds": [0, 0.04],
                       "component_score": 0.33, "scale": "0-1", "growth_basis": "ok"}]}),
        metric_ok("D4", "speed",
                  {"person_median_mps": 1.05, "unit": "m/s"},
                  12.5, "reverse",
                  {"deviation": {"phase_reference_mps": 1.2, "deviation_ratio": 0.125,
                                 "formula": "clip((mu-v)/mu,0,1), mu>0"}}),
        metric_ok("D6", "reverse_ratio", {"reverse_ratio": 0.18},
                  18.0, "forward",
                  {"normalization": {"L": 0.0, "U": 1.0, "basis": "candidate_unit_interval"}}),
        d7_pending(),
        d_pending("D2", "flow_ratio"),
        d_pending("D5", "resultant_R"),
    ]
    if peak_density >= 2.0:
        metrics[0]["normalization"]["saturated"] = True
        metrics[0]["inmv"] = 100.0
    sets = {"A": list(A_SET), "V": ["D1", "D3", "D4", "D6"], "V_score": ["D1", "D3", "D4", "D6"],
            "critical": ["D1", "D3", "D6"]}
    cov = {"valid_over_applicable": "4/7", "scoring_over_valid": "4/4", "min_valid_domains": 4}
    return metrics, sets, cov


def zero_corridor_metrics() -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    """corridor 真实零值窗口：保留 corridor 自身适用/关键域身份。

    零观测下 D6（逆向比例）无运动可分类 → 缺失（不得以 open 区域的
    适用集合/关键域替代 corridor 身份）；|V_score|=2 < 4 → 候选资格不足。
    """
    metrics = [
        d1_metric(0.0, 0.0, inmv=0.0),
        metric_ok("D3", "stagnation",
                  {"N_stag": 0, "growth_per_s": 0.0, "unit": "person|person/s"},
                  0.0, "forward",
                  {"components": [
                      {"component": "N_stag", "raw": 0, "bounds": [0, 20],
                       "component_score": 0.0, "scale": "0-1"},
                      {"component": "growth_per_s", "raw": 0.0, "bounds": [0, 0.04],
                       "component_score": 0.0, "scale": "0-1", "growth_basis": "ok"}]}),
        d4_missing(),
        {"dim": "D6", "name": "reverse_ratio", "source": "tracks",
         "raw": {"reverse_ratio": None}, "inmv": None, "direction": "forward",
         "state": "missing", "local_eligible": False, "scoring_eligible": False,
         "missing_reason": {"layer": "quality",
                            "detail": "zero_observation: no movement to classify"}},
        d7_pending(),
        d_pending("D2", "flow_ratio"),
        d_pending("D5", "resultant_R"),
    ]
    sets = {"A": list(A_SET), "V": ["D1", "D3"], "V_score": ["D1", "D3"],
            "critical": ["D1", "D3", "D6"]}
    cov = {"valid_over_applicable": "2/7", "scoring_over_valid": "2/2", "min_valid_domains": 4}
    return metrics, sets, cov


def expect_qualification(status: str, raw_gate: str, sets: dict[str, Any],
                         cov: dict[str, Any], critical: list[str]) -> str:
    """最终资格断言口径（与接口文档示例 B/C 一致，raw_gate 参与门控）。

    - raw_gate=fault：门控级不可用，最终资格只能是 not_evaluable；
    - raw_gate=unavailable：原始门控不可得 → V 为空则 not_evaluable，
      V 非空（如关键域降级/域数不足）则 candidate_not_met；
    - raw_gate=partial/computable：candidate_met 需 critical ⊆ V_score 且
      |V_score| ≥ 最少有效域数（真实 M4 候选门槛），否则 candidate_not_met；
    - 质量级不可评估（V 为空：标定无效/无观测/故障）→ not_evaluable。
    """
    if status in ("fault", "no_data"):
        return "not_evaluable"
    vs = set(sets.get("V_score") or [])
    v = set(sets.get("V") or [])
    if raw_gate == "fault":
        return "not_evaluable"
    if raw_gate == "unavailable":
        return "not_evaluable" if not v else "candidate_not_met"
    if status == "not_evaluable":
        return "not_evaluable" if not v else "candidate_not_met"
    if set(critical) <= vs and len(vs) >= int(cov["min_valid_domains"]):
        return "candidate_met"
    return "candidate_not_met"


def finish_ok(w: dict[str, Any], metrics: list[dict[str, Any]], sets: dict[str, Any],
              cov: dict[str, Any], end_count: int, peak_headcount: int,
              area: float = 120.0, coverage: float = 0.97) -> dict[str, Any]:
    """组装 ok 窗口：counts 与 D1 同一峰值口径；资格按已签认合同推导。"""
    w["metrics"] = metrics
    w["diagnostics"] = [d8_diag()]
    w["domain_sets"] = sets
    w["coverage"] = cov
    w["counts"].update({
        "headcount": end_count,
        "area_m2": area,
        "frames_valid": int(coverage * w["counts"]["frames_total"]),
        "peak_headcount": peak_headcount,
        "peak_density": round(peak_headcount / area, 4) if area else None,
    })
    w["raw_gate_state"] = "partial"
    w["final_qualification"] = expect_qualification(
        "ok", "partial", sets, cov, sets["critical"])
    w["quality"] = {
        "usable": True, "valid_frame_coverage": coverage, "det_coverage": "N/A",
        "track_obs_to_det_ratio": 0.802,
        "track_obs_to_det_ratio_semantics": "observation_ratio_not_recall",
        "calibration": {"valid": True, "source": "synthetic", "version": "syn-calib-0.1", "reason": None},
    }
    return w


def gen_zone_windows(session: str, zone: str, scope_id: str, cfg: dict[str, Any],
                     config_version: str, rules_version: str, n: int,
                     kind: str) -> dict[int, list[tuple[int, dict[str, Any]]]]:
    """返回 {index: [(revision, payload), ...]}；冲突对与归档 revision 用。"""
    out: dict[int, list[tuple[int, dict[str, Any]]]] = {}
    area = 120.0
    degraded_idx = 5 if n > 5 else -1
    for i in range(n):
        w = base_window(session, zone, scope_id, i, 1, cfg, config_version, rules_version)
        if kind == "corridor":
            peak_density = 2.10  # 饱和界内：INMV=100（saturated）
            end_count = 180
            metrics, sets, cov = corridor_metrics(peak_density)
            peak_headcount = round(peak_density * area)
        else:
            end_count = 8 + (i % 5)
            peak_density = round((end_count + 4 + (i % 3)) / area, 4)
            metrics, sets, cov = ok_metrics_open(end_count, peak_density)
            peak_headcount = round(peak_density * area)
        if i == 0:
            # 真实零值窗口：全零帧级序列，peak_density=0.0（正密度矛盾消除）。
            # 适用/关键域身份按区域类型保留（corridor 不得套用 open 集合）。
            if kind == "corridor":
                metrics, sets, cov = zero_corridor_metrics()
            else:
                metrics, sets, cov = ok_metrics_open(0, 0.0, zero_window=True)
            finish_ok(w, metrics, sets, cov, 0, 0, area=area)
        elif i == 2 and n > 4:
            # not_evaluable：标定无效（与接口文档示例 B 同型）
            w["status"] = "not_evaluable"
            w["raw_gate_state"] = "unavailable"
            w["final_qualification"] = "not_evaluable"
            w["not_evaluable_reason"] = {"layer": "quality", "detail": "calibration_invalid: no_calibration"}
            w["metrics"] = [
                {"dim": "D1", "name": "peak_density", "source": "dets",
                 "raw": {"peak_per_m2": None, "mean_per_m2": None, "unit": "person/m2"},
                 "inmv": None, "direction": "forward", "state": "missing",
                 "local_eligible": False, "scoring_eligible": False,
                 "missing_reason": {"layer": "quality", "detail": "calibration_invalid: no_calibration"}},
                d4_missing(),
            ]
            w["diagnostics"] = [d8_diag()]
            w["domain_sets"] = {"A": sets["A"], "V": [], "V_score": [], "critical": sets["critical"]}
            w["coverage"] = cov
            w["counts"].update({"headcount": 9, "area_m2": area, "frames_valid": 285,
                                "peak_headcount": None, "peak_density": None})
            w["quality"] = {
                "usable": False, "valid_frame_coverage": 0.95, "det_coverage": "N/A",
                "track_obs_to_det_ratio": 0.79,
                "track_obs_to_det_ratio_semantics": "observation_ratio_not_recall",
                "calibration": {"valid": False, "source": None, "version": None, "reason": "no_calibration"},
            }
            w["trend"] = {"slope_per_min": 0.3, "unit": "person/min", "coverage": 0.95, "coverage_gated": True}
        elif i == 3 and n > 4:
            # fault：设备故障（第四态）；无有效观测 → 末次观测身份显式 null
            w["status"] = "fault"
            w["raw_gate_state"] = "fault"
            w["final_qualification"] = "not_evaluable"
            w["window_id"]["last_valid_frame"] = None
            w["window_id"]["last_valid_ts"] = None
            w["device_fault"] = {"component": "decoder", "detail": "synthetic: frame decode stall"}
            w["metrics"], w["diagnostics"] = [], []
            w["domain_sets"] = {"A": sets["A"], "V": [], "V_score": [], "critical": sets["critical"]}
            w["coverage"] = cov
            w["counts"].update({"headcount": None, "area_m2": None, "frames_valid": 0,
                                "peak_headcount": None, "peak_density": None})
            w["quality"] = {"usable": False, "valid_frame_coverage": 0.0, "det_coverage": "N/A",
                            "track_obs_to_det_ratio": None,
                            "track_obs_to_det_ratio_semantics": "observation_ratio_not_recall",
                            "calibration": {"valid": False, "source": None, "version": None, "reason": "device_fault"}}
        elif i == 4 and n > 6:
            # no_data：观测缺失（null，不补零；末次观测身份显式 null，不以末帧冒充）
            w["status"] = "no_data"
            w["raw_gate_state"] = "unavailable"
            w["final_qualification"] = "not_evaluable"
            w["window_id"]["last_valid_frame"] = None
            w["window_id"]["last_valid_ts"] = None
            w["metrics"], w["diagnostics"] = [], []
            w["domain_sets"] = {"A": sets["A"], "V": [], "V_score": [], "critical": sets["critical"]}
            w["coverage"] = cov
            w["counts"].update({"headcount": None, "area_m2": None, "frames_valid": None,
                                "frames_total": None, "peak_headcount": None, "peak_density": None})
            w["quality"] = {"usable": False, "valid_frame_coverage": None, "det_coverage": "N/A",
                            "track_obs_to_det_ratio": None,
                            "track_obs_to_det_ratio_semantics": "observation_ratio_not_recall",
                            "calibration": {"valid": False, "source": None, "version": None, "reason": "no_observation"}}
        elif i == degraded_idx:
            # degraded D1（接口文档示例 C 同型）：可展示、不入 V/V_score、候选资格不足
            w["status"] = "not_evaluable"
            w["raw_gate_state"] = "unavailable"
            w["final_qualification"] = "candidate_not_met"
            w["not_evaluable_reason"] = {
                "layer": "eligibility",
                "detail": "candidate_min_valid_domains_not_met: |V_score|=2 < min_valid_domains=4; critical D1 degraded (local_eligible only)",
            }
            d1 = d1_metric(1.85, round(11 / area, 4), degraded=True)
            keep = [m for m in metrics if m["dim"] in ("D3", "D4")]
            w["metrics"] = [d1] + keep + [d7_pending(), d_pending("D2", "flow_ratio"), d_pending("D5", "resultant_R")]
            w["diagnostics"] = [d8_diag()]
            w["domain_sets"] = {"A": sets["A"], "V": ["D3", "D4"], "V_score": ["D3", "D4"],
                                "critical": sets["critical"]}
            w["coverage"] = {"valid_over_applicable": "2/6", "scoring_over_valid": "2/2", "min_valid_domains": 4}
            w["counts"].update({"headcount": 11, "area_m2": area, "frames_valid": 264,
                                "peak_headcount": round(1.85 * area), "peak_density": 1.85})
            w["quality"] = {
                "usable": True, "valid_frame_coverage": 0.88, "det_coverage": "N/A",
                "track_obs_to_det_ratio": 0.79,
                "track_obs_to_det_ratio_semantics": "observation_ratio_not_recall",
                "calibration": {"valid": True, "source": "synthetic", "version": "syn-calib-0.1",
                                "reason": "partial_exclusion_degraded"},
                "degraded_dims": ["D1"],
            }
        elif i == 6 and n > 7:
            # 历史明细未知：窗口存在但评估明细未保存（回放置未知，非空集合）
            w["detail_missing"] = True
            finish_ok(w, metrics, sets, cov, end_count, peak_headcount, area=area)
            w["metrics"], w["diagnostics"] = [], []
            w["domain_sets"] = {"A": sets["A"], "V": None, "V_score": None, "critical": sets["critical"]}
            w["detail_note"] = "历史评估明细未保存：V/V_score 与域级资格未知（不可用占位），非真实空集合"
        elif i == 7 and n > 8:
            # revision 更新：rev1 归档 + rev2 当前。
            # 峰值口径保持不变（修订改变末帧人数，不改变窗口峰值），
            # 两 revision 的 counts 与 D1 各自一致；新查询可见新 revision。
            finish_ok(w, metrics, sets, cov, 16, peak_headcount, area=area)
            rev1 = json.loads(json.dumps(w))
            rev1["window_id"]["revision"] = 1
            rev1["counts"]["headcount"] = 8
            rev1["generated_at"] -= 1
            out.setdefault(i, []).append((1, rev1))
            w["window_id"]["revision"] = 2
            w["generated_at"] += 1
        else:
            finish_ok(w, metrics, sets, cov, end_count, peak_headcount, area=area)
        out.setdefault(i, []).append((w["window_id"]["revision"], w))
    return out


# ---------- 逐窗口一致性断言（生成后自动校验，供测试复用） ----------

def validate_window(payload: dict[str, Any]) -> list[str]:
    """逐窗口一致性校验：返回违规列表（空 = 通过）。"""
    errors: list[str] = []
    try:
        check_input_boundary(payload)
        check_window_bounds(payload.get("window_id"), payload.get("window_config"))
        check_domain_sets(payload)
    except (ValueError, TypeError) as e:
        return [f"身份/边界校验失败：{e}"]

    sets = payload.get("domain_sets", {})
    if payload.get("detail_missing"):
        # 明细未知：V/V_score 为未知占位，资格为生产时刻保存值的回放，
        # 不参与集合等式与资格推导断言（历史资格如实回放）
        if payload.get("csi") is not None or payload.get("level") is not None:
            errors.append("明细未知窗口 csi/level 必须 null")
        return errors
    metrics = [m for m in payload.get("metrics", []) if isinstance(m, dict)]
    V = set(sets.get("V") or [])
    VS = set(sets.get("V_score") or [])
    valid_dims = {m.get("dim") for m in metrics if m.get("state") == "valid"}
    if V != valid_dims:
        errors.append(f"V={sorted(V)} 与 valid 状态域 {sorted(valid_dims)} 不一致")
    for m in metrics:
        dim = m.get("dim")
        if dim in VS:
            if m.get("scoring_eligible") is not True:
                errors.append(f"{dim} 在 V_score 中但 scoring_eligible 非 true")
            if m.get("inmv") is None:
                errors.append(f"{dim} 在 V_score 中但无候选分值")
        if m.get("state") == "degraded" and m.get("scoring_eligible"):
            errors.append(f"{dim} 降级但 scoring_eligible 为 true")
        if dim == "D7":
            if m.get("inmv") is not None or m.get("scoring_eligible"):
                errors.append("D7 pending：inmv 必须 null 且 scoring_eligible=false")
    if "D7" in VS or "D8" in VS:
        errors.append("D7/D8 不得进入 V_score")

    counts = payload.get("counts", {})
    status = payload.get("status")
    cov = payload.get("coverage", {})
    expect = expect_qualification(
        status, payload.get("raw_gate_state", ""), sets,
        cov if isinstance(cov, dict) else {"min_valid_domains": 4},
        list(sets.get("critical") or []),
    )
    if payload.get("final_qualification") != expect:
        errors.append(
            f"final_qualification={payload.get('final_qualification')} 与推导 {expect} 不符")
    if status in ("fault", "no_data", "not_evaluable") and payload.get("csi") is not None:
        errors.append("非 ok 窗口 csi 必须 null")

    # counts 与 D1 同一峰值口径
    peak_density = counts.get("peak_density")
    peak_headcount = counts.get("peak_headcount")
    area = counts.get("area_m2")
    d1 = next((m for m in metrics if m.get("dim") == "D1"), None)
    if status == "ok" and d1 is not None and d1.get("state") == "valid":
        raw_peak = (d1.get("raw") or {}).get("peak_per_m2")
        if raw_peak != peak_density:
            errors.append(f"D1 raw.peak_per_m2={raw_peak} 与 counts.peak_density={peak_density} 不一致")
        expect_inmv = inmv_forward_unit(peak_density, 0.2, 2.0)
        if d1.get("inmv") != expect_inmv:
            errors.append(f"D1 inmv={d1.get('inmv')} 与峰值密度推导 {expect_inmv} 不符")
    if peak_density is not None and peak_headcount is not None and area:
        if peak_density != round(peak_headcount / area, 4):
            errors.append("peak_density 与 peak_headcount/area 不符")
    if counts.get("headcount") == 0 and peak_density not in (0.0, 0):
        errors.append("真实零值窗口 peak_density 必须为 0")
    return errors


def validate_dataset(windows: dict[int, list[tuple[int, dict[str, Any]]]]) -> None:
    """全数据集逐窗口断言：生成与测试共用（任何违规直接失败）。"""
    for index, revs in sorted(windows.items()):
        for revision, payload in revs:
            errors = validate_window(payload)
            if errors:
                raise AssertionError(
                    f"窗口 {payload.get('session_id')}/{payload.get('zone_id')}"
                    f"#{index}r{revision} 一致性断言失败：{errors}")


def write_dataset(out_dir: str, *, scale_windows: int = 0, scale_zones: int = 0) -> None:
    if os.path.isdir(out_dir):
        shutil.rmtree(out_dir)
    os.makedirs(out_dir)

    if scale_windows:  # 资源测量用大规模合成集（单会话多区域）
        session = "SCALE"
        for z in range(scale_zones):
            zone = f"Z{z}"
            wins = gen_zone_windows(session, zone, SCOPE_A_ID, CONFIG_A,
                                    "csi-candidate-0.1", "csi-rules-v3.1", scale_windows, "open")
            validate_dataset(wins)
            _write_windows(out_dir, session, zone, wins)
        _write_manifest(out_dir, [{
            "session_id": session, "label": f"合成规模测试会话（{scale_zones} 区域 × {scale_windows} 窗口）",
            "recorded_at": "2026-12-18T00:00:00+08:00", "note": "synthetic 资源测量数据集",
            "time_basis": "video_relative", "run_mode": "replay",
            "zones": [f"Z{z}" for z in range(scale_zones)],
            "scopes": [scope_meta("候选配置 A（10s 窗）", "csi-candidate-0.1", "csi-rules-v3.1", CONFIG_A, SCOPE_A_ID)],
        }])
        return

    # S1/A：scope A 12 窗口 + scope B 同序号 4 窗口（配置身份隔离）
    s1a_a = gen_zone_windows("S1", "A", SCOPE_A_ID, CONFIG_A,
                             "csi-candidate-0.1", "csi-rules-v3.1", 12, "open")
    s1a_b = gen_zone_windows("S1", "A", SCOPE_B_ID, CONFIG_B,
                             "csi-candidate-0.2", "csi-rules-v3.2", 4, "open")
    # S1/B：10 窗口 + index 10 冲突对（同 revision 不同内容）+ index 11 正常最新窗口
    s1b = gen_zone_windows("S1", "B", SCOPE_A_ID, CONFIG_A,
                           "csi-candidate-0.1", "csi-rules-v3.1", 10, "open")
    c1 = base_window("S1", "B", SCOPE_A_ID, 10, 1, CONFIG_A, "csi-candidate-0.1", "csi-rules-v3.1")
    m1, s1, cv1 = ok_metrics_open(3, round((3 + 5) / 120, 4))
    finish_ok(c1, m1, s1, cv1, 3, 8)
    c2 = json.loads(json.dumps(c1))
    c2["counts"]["headcount"] = 99
    # 冲突对两版本各自保持 counts/D1 一致（冲突在于同 revision 异内容本身）
    d2_density = round(99 / 120, 4)
    c2["counts"]["peak_headcount"] = 99
    c2["counts"]["peak_density"] = d2_density
    for m in c2["metrics"]:
        if m.get("dim") == "D1" and m.get("state") == "valid":
            m["raw"]["peak_per_m2"] = d2_density
            m["raw"]["mean_per_m2"] = d2_density
            m["inmv"] = inmv_forward_unit(d2_density, 0.2, 2.0)
    s1b[10] = [(1, c1), (1, c2)]  # 同 revision 不同内容 → 冲突
    c3 = base_window("S1", "B", SCOPE_A_ID, 11, 1, CONFIG_A, "csi-candidate-0.1", "csi-rules-v3.1")
    m3, s3, cv3 = ok_metrics_open(12, round((12 + 5) / 120, 4))
    finish_ok(c3, m3, s3, cv3, 12, 17)
    s1b[11] = [(1, c3)]
    # S2/A corridor、S2/B open
    s2a = gen_zone_windows("S2", "A", SCOPE_A_ID, CONFIG_A,
                           "csi-candidate-0.1", "csi-rules-v3.1", 8, "corridor")
    s2b = gen_zone_windows("S2", "B", SCOPE_A_ID, CONFIG_A,
                           "csi-candidate-0.1", "csi-rules-v3.1", 8, "open")

    for wins in (s1a_a, s1a_b, s1b, s2a, s2b):
        validate_dataset(wins)
    _write_windows(out_dir, "S1", "A", s1a_a)
    _write_windows(out_dir, "S1", "A", s1a_b)
    _write_windows(out_dir, "S1", "B", s1b)
    _write_windows(out_dir, "S2", "A", s2a)
    _write_windows(out_dir, "S2", "B", s2b)

    manifest_sessions = [
        {
            "session_id": "S1", "label": "合成会话 S1（W2 服务联调）",
            "recorded_at": "2026-12-18T10:00:00+08:00",
            "note": "两区域 × 12 窗口：真实零值/四态/degraded/明细未知/revision 更新/冲突对（synthetic/debug）",
            "time_basis": "video_relative", "run_mode": "replay",
            "zones": ["A", "B"],
            "scopes": [
                scope_meta("候选配置 A（10s 窗）", "csi-candidate-0.1", "csi-rules-v3.1", CONFIG_A, SCOPE_A_ID),
                # 配置 B 仅区域 A 产出了结果：区域发现按配置身份区分，不得
                # 借会话级清单把无结果区域混进该身份视图（否则同窗判定被破坏）
                scope_meta("候选配置 B（8s 窗，同序号不同配置身份）", "csi-candidate-0.2",
                           "csi-rules-v3.2", CONFIG_B, SCOPE_B_ID, zones=["A"]),
            ],
        },
        {
            "session_id": "S2", "label": "合成会话 S2（走廊 + 开放区）",
            "recorded_at": "2026-12-18T11:00:00+08:00",
            "note": "corridor 区域含 D6；8 窗口（synthetic/debug）",
            "time_basis": "video_relative", "run_mode": "replay",
            "zones": ["A", "B"],
            "scopes": [
                scope_meta("候选配置 A（10s 窗）", "csi-candidate-0.1", "csi-rules-v3.1", CONFIG_A, SCOPE_A_ID),
            ],
        },
    ]
    _write_manifest(out_dir, manifest_sessions)


def scope_meta(label: str, config_version: str, rules_version: str,
               cfg: dict[str, Any], scope_id: str,
               zones: list[str] | None = None) -> dict[str, Any]:
    meta = {
        "scope_id": scope_id, "label": label,
        "config_version": config_version,
        "rules_config_version": rules_version,
        "window_config": dict(cfg),
    }
    if zones is not None:
        meta["zones"] = list(zones)
    return meta


def _write_windows(out_dir: str, session: str, zone: str,
                   wins: dict[int, list[tuple[int, dict[str, Any]]]]) -> None:
    zdir = os.path.join(out_dir, session, zone)
    os.makedirs(zdir, exist_ok=True)
    for index, revs in sorted(wins.items()):
        for seq, (revision, payload) in enumerate(revs):
            # 文件名必须含 scope 身份：同区域同序号的不同配置身份不能互相覆盖
            scope_tag = payload["scope_id"].split("-")[-1][:8]
            suffix = "" if seq == len(revs) - 1 else f".r{revision}"
            path = os.path.join(zdir, f"w_{index:04d}.{scope_tag}{suffix}.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=1)


def _write_manifest(out_dir: str, sessions: list[dict[str, Any]]) -> None:
    with open(os.path.join(out_dir, "sessions.json"), "w", encoding="utf-8") as f:
        json.dump({"sessions": sessions}, f, ensure_ascii=False, indent=1)


def main() -> None:
    ap = argparse.ArgumentParser(description="生成 W2 服务端合成数据集（synthetic/debug）")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "server-data"))
    ap.add_argument("--windows", type=int, default=0, help=">0 时生成资源测量用大规模数据集")
    ap.add_argument("--zones", type=int, default=4, help="大规模数据集区域数")
    args = ap.parse_args()
    write_dataset(args.out, scale_windows=args.windows, scale_zones=args.zones)
    print(f"合成数据集已写入 {os.path.abspath(args.out)}")


if __name__ == "__main__":
    main()
