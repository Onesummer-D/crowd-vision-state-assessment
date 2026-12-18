"""W2 服务端合成数据集生成器（synthetic/debug，符合 v0.3 候选合同）。

覆盖场景（任务书 P0.1）：
1. 两个会话 × 每会话两个区域；2. 多窗口；3. 四态 ok/not_evaluable/no_data/fault；
4. 真实零值（headcount=0）与 null 区分；5. degraded 可展示但无评分资格；
6. 历史资格完整（随窗口保存 replay）与 detail_missing（明细未知）；
7. 同窗口序号不同配置身份（独立 scope）；8. revision 更新（归档旧 revision）
   与同 revision 不同内容冲突对。

数据身份：全部 synthetic / replay / candidate|debug，csi=null、level=null、
formal_scoring_permitted=false；不读取真实 M7/历史算法产物/原始视频。
INMV 为预先核验的合成常量（与接口文档示例 A/C 手算一致），生成器不做归一化。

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
from typing import Any

FPS = 30.0

CONFIG_A = {"window_frames": 300, "step_frames": 300, "min_samples": 200, "coverage_min": 0.8, "fps": FPS}
CONFIG_B = {"window_frames": 240, "step_frames": 240, "min_samples": 160, "coverage_min": 0.8, "fps": FPS}


def scope_id_of(config_version: str, rules_version: str, window_config: dict[str, Any]) -> str:
    blob = json.dumps(
        {"config_version": config_version, "rules_config_version": rules_version,
         "window_config": window_config},
        ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    )
    return "sc-" + hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


SCOPE_A_ID = scope_id_of("csi-candidate-0.1", "csi-rules-v3.1", CONFIG_A)
SCOPE_B_ID = scope_id_of("csi-candidate-0.2", "csi-rules-v3.2", CONFIG_B)

A_SET = ["D1", "D2", "D3", "D4", "D5", "D6", "D7"]
A_OPEN = ["D1", "D2", "D3", "D4", "D5", "D7"]


def ts(frame: int) -> float:
    return round(frame / FPS, 6)


def window_id(index: int, revision: int, step: int) -> dict[str, Any]:
    start = index * step
    end = start + step - 1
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


def base_window(session: str, zone: str, scope_id: str, index: int, revision: int,
                cfg: dict[str, Any], config_version: str, rules_version: str,
                status: str = "ok") -> dict[str, Any]:
    step = int(cfg["step_frames"])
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
        "window_id": window_id(index, revision, step),
        "time_basis": "video_relative",
        "generated_at": 1766000000 + index * 15 + revision,
        "csi": None, "csi_null_reason": "formal_scoring_pending_signoff",
        "level": None,
        "human_review": {"evidence_checked": False, "recommended": False,
                         "note": "无可靠异常证据：不得因候选分数自行产生人工核查提示"},
        "device_fault": None,
        "counts": {"headcount": None, "area_m2": None, "frames_valid": None,
                   "frames_total": int(cfg["window_frames"]), "peak_density": None},
    }


def ok_metrics_open(headcount: int, d1_degraded: bool = False) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    """open 区域 ok 窗口的域明细（INMV 为预先核验常量）。"""
    metrics = [
        metric_ok("D1", "peak_density",
                  {"peak_per_m2": 1.85, "mean_per_m2": 1.42, "unit": "person/m2"},
                  91.666667, "forward",
                  {"normalization": {"L": 0.2, "U": 2.0, "saturated": False, "basis": "candidate_P10_P90"}}),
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


def finish_ok(w: dict[str, Any], metrics: list[dict[str, Any]], sets: dict[str, Any],
              cov: dict[str, Any], headcount: int, area: float = 120.0,
              coverage: float = 0.97) -> dict[str, Any]:
    w["metrics"] = metrics
    w["diagnostics"] = [d8_diag()]
    w["domain_sets"] = sets
    w["coverage"] = cov
    w["raw_gate_state"] = "partial"
    w["final_qualification"] = "candidate_met"
    w["counts"].update({
        "headcount": headcount, "area_m2": area,
        "frames_valid": int(coverage * w["counts"]["frames_total"]),
        "peak_density": round(headcount / area, 4) if headcount else 0.0,
    })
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
    degraded_idx = 5 if n > 5 else -1
    for i in range(n):
        w = base_window(session, zone, scope_id, i, 1, cfg, config_version, rules_version)
        if kind == "corridor":
            metrics, sets, cov = ok_metrics_open(10)
            metrics.insert(3, metric_ok("D6", "reverse_ratio", {"reverse_ratio": 0.18},
                                        18.0, "forward",
                                        {"normalization": {"L": 0.0, "U": 1.0, "basis": "candidate_unit_interval"}}))
            sets = {"A": list(A_SET), "V": ["D1", "D3", "D4", "D6"], "V_score": ["D1", "D3", "D4", "D6"],
                    "critical": ["D1", "D3", "D6"]}
            cov = {"valid_over_applicable": "4/7", "scoring_over_valid": "4/4", "min_valid_domains": 4}
            metrics[0]["raw"]["peak_per_m2"] = 2.10
        else:
            metrics, sets, cov = ok_metrics_open(10)
        if i == 0:
            finish_ok(w, metrics, sets, cov, 0)  # 真实零值窗口
            w["counts"]["peak_density"] = 0.0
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
                {"dim": "D4", "name": "speed", "source": "tracks",
                 "raw": {"person_median_mps": None, "unit": "m/s"},
                 "inmv": None, "direction": "reverse", "state": "missing",
                 "local_eligible": False, "scoring_eligible": False,
                 "missing_reason": {"layer": "quality", "detail": "calibration_invalid: absolute_speed_unavailable"}},
            ]
            w["diagnostics"] = [d8_diag()]
            w["domain_sets"] = {"A": sets["A"], "V": [], "V_score": [], "critical": sets["critical"]}
            w["coverage"] = cov
            w["counts"].update({"headcount": 9, "area_m2": 120.0, "frames_valid": 285,
                                "peak_density": None})  # 标定无效：物理密度缺失（null）
            w["quality"] = {
                "usable": False, "valid_frame_coverage": 0.95, "det_coverage": "N/A",
                "track_obs_to_det_ratio": 0.79,
                "track_obs_to_det_ratio_semantics": "observation_ratio_not_recall",
                "calibration": {"valid": False, "source": None, "version": None, "reason": "no_calibration"},
            }
            w["trend"] = {"slope_per_min": 0.3, "unit": "person/min", "coverage": 0.95, "coverage_gated": True}
        elif i == 3 and n > 4:
            # fault：设备故障（第四态）
            w["status"] = "fault"
            w["raw_gate_state"] = "fault"
            w["final_qualification"] = "not_evaluable"
            w["device_fault"] = {"component": "decoder", "detail": "synthetic: frame decode stall"}
            w["metrics"], w["diagnostics"] = [], []
            w["domain_sets"] = {"A": sets["A"], "V": [], "V_score": [], "critical": sets["critical"]}
            w["counts"].update({"headcount": None, "area_m2": None, "frames_valid": 0, "peak_density": None})
            w["quality"] = {"usable": False, "valid_frame_coverage": 0.0, "det_coverage": "N/A",
                            "track_obs_to_det_ratio": None,
                            "track_obs_to_det_ratio_semantics": "observation_ratio_not_recall",
                            "calibration": {"valid": False, "source": None, "version": None, "reason": "device_fault"}}
        elif i == 4 and n > 6:
            # no_data：观测缺失（null，不补零）
            w["status"] = "no_data"
            w["raw_gate_state"] = "unavailable"
            w["final_qualification"] = "not_evaluable"
            w["metrics"], w["diagnostics"] = [], []
            w["domain_sets"] = {"A": sets["A"], "V": [], "V_score": [], "critical": sets["critical"]}
            w["counts"].update({"headcount": None, "area_m2": None, "frames_valid": None,
                                "frames_total": None, "peak_density": None})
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
            d1 = metric_ok("D1", "peak_density",
                           {"peak_per_m2": 1.85, "mean_per_m2": 1.42, "unit": "person/m2",
                            "peak_basis": "reliable_lower_bound"},
                           None, "forward")
            d1["state"] = "degraded"
            d1["scoring_eligible"] = False
            d1["degraded_reason"] = {"layer": "quality",
                                     "detail": "partial_exclusion：raw peak 按可靠下界口径给出；降级展示、不入评分"}
            keep = [m for m in metrics if m["dim"] in ("D3", "D4")]
            w["metrics"] = [d1] + keep + [d7_pending(), d_pending("D2", "flow_ratio"), d_pending("D5", "resultant_R")]
            w["diagnostics"] = [d8_diag()]
            w["domain_sets"] = {"A": sets["A"], "V": ["D3", "D4"], "V_score": ["D3", "D4"],
                                "critical": sets["critical"]}
            w["coverage"] = {"valid_over_applicable": "2/6", "scoring_over_valid": "2/2", "min_valid_domains": 4}
            w["counts"].update({"headcount": 11, "area_m2": 120.0, "frames_valid": 264,
                                "peak_density": 1.85})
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
            finish_ok(w, metrics, sets, cov, 6)
            w["metrics"], w["diagnostics"] = [], []
            w["domain_sets"] = {"A": sets["A"], "V": None, "V_score": None, "critical": sets["critical"]}
            w["detail_note"] = "历史评估明细未保存：V/V_score 与域级资格未知（不可用占位），非真实空集合"
        elif i == 7 and n > 8:
            # revision 更新：rev1 归档 + rev2 当前（rev2 人数不同 → 新查询可见新 revision）
            finish_ok(w, metrics, sets, cov, 16)
            rev1 = json.loads(json.dumps(w))
            rev1["window_id"]["revision"] = 1
            rev1["counts"]["headcount"] = 8
            out.setdefault(i, []).append((1, rev1))
            w["window_id"]["revision"] = 2
            w["counts"]["headcount"] = 16
            w["generated_at"] += 1
        else:
            finish_ok(w, metrics, sets, cov, 8 + (i % 5))
        out.setdefault(i, []).append((w["window_id"]["revision"], w))
    return out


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
            _write_windows(out_dir, session, zone, wins)
        _write_manifest(out_dir, [{
            "session_id": session, "label": f"合成规模测试会话（{scale_zones} 区域 × {scale_windows} 窗口）",
            "recorded_at": "2026-12-18T00:00:00+08:00", "note": "synthetic 资源测量数据集",
            "time_basis": "video_relative", "run_mode": "replay",
            "scopes": [scope_meta("候选配置 A（10s 窗）", "csi-candidate-0.1", "csi-rules-v3.1", CONFIG_A, SCOPE_A_ID)],
        }])
        return

    manifest_sessions = [
        {
            "session_id": "S1", "label": "合成会话 S1（W2 服务联调）",
            "recorded_at": "2026-12-18T10:00:00+08:00",
            "note": "两区域 × 12 窗口：真实零值/四态/degraded/明细未知/revision 更新/冲突对（synthetic/debug）",
            "time_basis": "video_relative", "run_mode": "replay",
            "scopes": [
                scope_meta("候选配置 A（10s 窗）", "csi-candidate-0.1", "csi-rules-v3.1", CONFIG_A, SCOPE_A_ID),
                scope_meta("候选配置 B（8s 窗，同序号不同配置身份）", "csi-candidate-0.2", "csi-rules-v3.2", CONFIG_B, SCOPE_B_ID),
            ],
        },
        {
            "session_id": "S2", "label": "合成会话 S2（走廊 + 开放区）",
            "recorded_at": "2026-12-18T11:00:00+08:00",
            "note": "corridor 区域含 D6；8 窗口（synthetic/debug）",
            "time_basis": "video_relative", "run_mode": "replay",
            "scopes": [
                scope_meta("候选配置 A（10s 窗）", "csi-candidate-0.1", "csi-rules-v3.1", CONFIG_A, SCOPE_A_ID),
            ],
        },
    ]

    # S1/A：scope A 12 窗口 + scope B 同序号 4 窗口（配置身份隔离）
    _write_windows(out_dir, "S1", "A",
                   gen_zone_windows("S1", "A", SCOPE_A_ID, CONFIG_A,
                                    "csi-candidate-0.1", "csi-rules-v3.1", 12, "open"))
    _write_windows(out_dir, "S1", "A",
                   gen_zone_windows("S1", "A", SCOPE_B_ID, CONFIG_B,
                                    "csi-candidate-0.2", "csi-rules-v3.2", 4, "open"))
    # S1/B：10 窗口 + index 10 冲突对（同 revision 不同内容）+ index 11 缺文件（no_data 缺口）
    s1b = gen_zone_windows("S1", "B", SCOPE_A_ID, CONFIG_A,
                           "csi-candidate-0.1", "csi-rules-v3.1", 10, "open")
    c1 = base_window("S1", "B", SCOPE_A_ID, 10, 1, CONFIG_A, "csi-candidate-0.1", "csi-rules-v3.1")
    finish_ok(c1, *ok_metrics_open(10), headcount=3)
    c2 = json.loads(json.dumps(c1))
    c2["counts"]["headcount"] = 99
    s1b[10] = [(1, c1), (1, c2)]  # 同 revision 不同内容 → 冲突
    # index 11 为正常最新窗口：冲突窗口仍可下钻查询，但 latest 不被冲突毒化
    c3 = base_window("S1", "B", SCOPE_A_ID, 11, 1, CONFIG_A, "csi-candidate-0.1", "csi-rules-v3.1")
    finish_ok(c3, *ok_metrics_open(10), headcount=12)
    s1b[11] = [(1, c3)]
    _write_windows(out_dir, "S1", "B", s1b)
    # S2/A corridor、S2/B open
    _write_windows(out_dir, "S2", "A",
                   gen_zone_windows("S2", "A", SCOPE_A_ID, CONFIG_A,
                                    "csi-candidate-0.1", "csi-rules-v3.1", 8, "corridor"))
    _write_windows(out_dir, "S2", "B",
                   gen_zone_windows("S2", "B", SCOPE_A_ID, CONFIG_A,
                                    "csi-candidate-0.1", "csi-rules-v3.1", 8, "open"))
    _write_manifest(out_dir, manifest_sessions)


def scope_meta(label: str, config_version: str, rules_version: str,
               cfg: dict[str, Any], scope_id: str) -> dict[str, Any]:
    return {
        "scope_id": scope_id, "label": label,
        "config_version": config_version,
        "rules_config_version": rules_version,
        "window_config": dict(cfg),
    }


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
