# -*- coding: utf-8 -*-
"""CSI M1→M2→M4 窗口指标适配模块（PR #22 复审 P0.3 新增，轻量适配）。

职责：把 M1 真实窗口输出（occupancy 统一窗口密度 + 动态窗口指标 + v1
可靠停留段）逐域适配为 M4 的 indicator_states，**不重新计算已验收密度、
不补 0、不虚构可靠性、不提前归一化或合成 D3**：

- D1 密度：consumes window_density（peak_per_m2、scoring_eligible、
  原因；统一路径输出，禁止从图像人数重算）；
- D2 流量：confirmed 流量（in/out_confirmed 合计，人/s）；
- D3 滞留：**N_stag 与 growth_per_s 分列原始成分**（M4 只查成分
  输入及质量，归一化与合成属 M3）；growth 未形成（首窗/前窗不可用）
  → 成分不完整 → missing（原因 = growth_basis）；
- D4 速度：person_median_mps（含 n_persons 样本数）；
- D5 方向集中度：resultant_R（含 n_moving_pairs）；
- D6 逆向比例：reverse_ratio（仅 corridor 声明主方向时存在）；
- D7 停留：**保守缺失**（dwell_online_basis_pending，scoring_eligible
  =false）——完整驻留段存在时空因果问题，仅 offline_dwell_diagnostic
  （区域过滤、明确标注离线诊断）可用，正式评分待在线口径会签；
- D8 仅诊断信息（trend），不入评分状态。

缺少可靠字段或必要条件时明确 missing（带原因码），不补 0。
输出保留原始值、单位、样本数、原因、区域/会话/窗口及配置版本。

链路（外部区域配置 → M2 适用性 → M1 动态计算 → 本适配 → M4 门控）：
    app = csi_applicability.evaluate_applicability(zone_cfg, signoffs)
    cfg = zone_metrics_dynamic.DynamicConfig(
            fps=fps, window_frames=..., step_frames=...,
            coverage_min=..., min_samples=...,
            main_directions={zone: app["main_direction_effective"]["vector"]})
    dyn = zone_metrics_dynamic.compute_dynamic(obs_rows, track_rows,
            frame_rows, zone_names, summary_rows, quality, cfg)
    wd  = zone_metrics_occupancy.apply_window_scoring_gate(
            zone_metrics_occupancy.window_density(
                occ["zones"][zone]["density"], valid_frames), cov, cov_min)
    states = csi_window_adapter.build_indicator_states(
            zone, app, dyn_window, wd, track_rows, session_id=...)
    gating = csi_quality_gate.evaluate_gating(app, states, gating_params)

用法（仓库根目录）：
    python code/tests/test_csi_m1_m2_m4_wiring.py
"""
import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import csi_rules as cr               # noqa: E402

# v1 驻留段 dwell_status 可靠口径（estimated 不得作为可靠停留下界）
RELIABLE_DWELL_STATUS = ("observed", "lower_bound")


def _finite(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) \
        and math.isfinite(v)


def offline_dwell_diagnostic(track_rows, zone, frame_start, frame_end):
    """**离线诊断**（不参与正式评分）：窗口 [frame_start, frame_end] 内
    指定区域的可靠口径（dwell_status ∈ observed/lower_bound）中位停留。

    按**区域过滤**（本轮裁定 §一：原实现未按 zone 过滤）；使用完整驻留
    段时长与最终质量状态，仅用于明确标注的离线诊断，**禁止**作为窗口
    评分输入（不得仅截断结束时间后继承最终质量状态）。历史窗口的正式
    输出不得随未来输入变化——正式 D7 评分输入采用保守缺失方案
    （dwell_online_basis_pending，见 build_indicator_states）。

    返回 (median, n)；无可靠段 → (None, 0)。"""
    dwells = []
    for r in track_rows:
        # track_rows: (tid, zone, frames, dwell, entered, exited,
        #              start, end, enter_class, exit_class, dwell_status)
        if r[1] != zone:
            continue
        if r[10] not in RELIABLE_DWELL_STATUS:
            continue
        if r[7] < frame_start or r[6] > frame_end:
            continue
        if _finite(r[3]):
            dwells.append(r[3])
    if not dwells:
        return None, 0
    vals = sorted(dwells)
    mid = len(vals) // 2
    med = vals[mid] if len(vals) % 2 else (vals[mid - 1] + vals[mid]) / 2.0
    return med, len(vals)


def _state(status, reason=None, value=None, eligible=False,
           components=None, unit=None, samples=None):
    st = {"status": status, "reason": reason, "value": value,
          "scoring_eligible": eligible}
    if components is not None:
        st["components"] = components
    if unit is not None:
        st["unit"] = unit
    if samples is not None:
        st["samples"] = samples
    return st


def build_indicator_states(zone, applicability, dyn_window,
                           window_density, track_rows,
                           session_id=None, main_direction_version=None,
                           gating_params=None, window_config=None,
                           d7_candidate=None):
    """逐域消费真实 M1 窗口输出，构造 M4 indicator_states。

    zone：区域名；applicability：M2 该区域输出；dyn_window：
    compute_dynamic 的单个窗口 dict；window_density：occupancy 统一
    窗口密度（window_density + apply_window_scoring_gate 输出，允许
    None）；track_rows：v1 驻留段（仅供 offline_dwell_diagnostic 离线
    诊断，正式 D7 为保守缺失）；session_id / main_direction_version：
    留痕元数据；gating_params：记录候选配置版本一致性；
    window_config：共享规范化窗口配置（window_frames/step_frames/
    coverage_min/min_samples，csi_rules.normalize_window_config 输出）；
    d7_candidate：可选——csi_dwell_online.dwell_online_stats 单窗输出
    （候选 debug 入口接线，PR #25 已验收模块的只读消费）。**默认 None
    保持保守行为**（D7 恒 missing/dwell_online_basis_pending）；仅当
    调用方显式提供已验收在线统计结果、且其结果自身质量门控通过时，
    D7 才以 valid 候选态进入指标状态；不合格/缺失一律保守 missing 并
    携带结构化质量原因，不补 0。

    窗口级资格剥夺（本轮裁定 §三）：窗口不可用（usable=False）或
    valid_frame_coverage < coverage_min 时，**全部域** scoring_eligible
    强制 false（保留实测值与原因，适配器不得将不可靠窗口标记为
    valid 资格）。

    返回 {"indicator_states": {D1..D7}, "meta": {...}}；meta 保留原始
    值、单位、样本数、原因、区域/会话/窗口与配置版本。
    """
    app = applicability or {}
    z_win = (dyn_window or {}).get("zones", {}).get(zone, {})
    flow = z_win.get("flow")
    stagnation = z_win.get("stagnation")
    speed = z_win.get("speed")
    direction = z_win.get("direction")
    physical_ok = z_win.get("physical_ok")
    coverage = dyn_window.get("coverage")
    fs, fe = dyn_window.get("frame_start"), dyn_window.get("frame_end")
    params = cr.validate_params(gating_params) if gating_params \
        else cr.validate_params(None)

    states = {}

    # ---- D1 密度（统一路径窗口密度：不重算、不补 0）----------------------
    wd = window_density
    if wd is None or wd.get("peak_per_m2") is None:
        states["D1"] = _state(
            "missing", (wd or {}).get("reason") or "density_unavailable",
            unit=cr.DOMAIN_UNITS["D1"])
    elif wd.get("degraded_lower_bound"):
        states["D1"] = _state(
            "degraded", "partial_exclusion_lower_bound",
            value=wd["peak_per_m2"], eligible=False,
            unit=cr.DOMAIN_UNITS["D1"])
    else:
        states["D1"] = _state(
            "valid", wd.get("reason"), value=wd["peak_per_m2"],
            eligible=wd.get("scoring_eligible") is True,
            unit=cr.DOMAIN_UNITS["D1"],
            samples=wd.get("reliable_frame_counts"))

    # ---- D2 流量（confirmed 合计，人/s）---------------------------------
    if flow is None:
        states["D2"] = _state("missing", "flow_unavailable",
                              unit=cr.DOMAIN_UNITS["D2"])
    else:
        q = flow.get("q_in_confirmed_per_s")
        qo = flow.get("q_out_confirmed_per_s")
        n_conf = (flow.get("in_confirmed", 0) or 0) \
            + (flow.get("out_confirmed", 0) or 0)
        if _finite(q) and _finite(qo):
            states["D2"] = _state(
                "valid", None, value=round(q + qo, 6), eligible=True,
                unit=cr.DOMAIN_UNITS["D2"], samples=n_conf)
        else:
            states["D2"] = _state("missing", "flow_unavailable",
                                  unit=cr.DOMAIN_UNITS["D2"])

    # ---- D3 滞留（N_stag 与 growth_per_s 分列成分，M4 不合成）-----------
    if stagnation is None:
        states["D3"] = _state("missing", "stagnation_unavailable",
                              unit=cr.DOMAIN_UNITS["D3"])
    else:
        n_stag = stagnation.get("N_stag")
        growth = stagnation.get("growth_per_s")
        if _finite(n_stag) and _finite(growth):
            states["D3"] = _state(
                "valid", None, value=None, eligible=True,
                components={"N_stag": n_stag, "growth_per_s": growth},
                unit=cr.DOMAIN_UNITS["D3"],
                samples=stagnation.get("in_zone_total"))
        else:
            states["D3"] = _state(
                "missing",
                "growth_" + str(stagnation.get("growth_basis"))
                if _finite(n_stag) else "stagnation_unavailable",
                components={"N_stag": n_stag if _finite(n_stag) else None,
                            "growth_per_s": growth
                            if _finite(growth) else None},
                unit=cr.DOMAIN_UNITS["D3"])

    # ---- D4 速度（person_median_mps）-----------------------------------
    if speed is None or speed.get("person_median_mps") is None:
        reason = "insufficient_samples" if physical_ok \
            else "calibration_invalid"
        states["D4"] = _state("missing", reason,
                              unit=cr.DOMAIN_UNITS["D4"],
                              samples=(speed or {}).get("n_persons"))
    else:
        states["D4"] = _state(
            "valid", None, value=speed["person_median_mps"], eligible=True,
            unit=cr.DOMAIN_UNITS["D4"], samples=speed.get("n_persons"))

    # ---- D5 方向集中度（resultant_R，独立于主方向）----------------------
    if direction is None or direction.get("resultant_R") is None:
        states["D5"] = _state(
            "missing", "insufficient_samples" if physical_ok
            else "calibration_invalid",
            unit=cr.DOMAIN_UNITS["D5"],
            samples=(direction or {}).get("n_moving_pairs"))
    else:
        states["D5"] = _state(
            "valid", None, value=direction["resultant_R"], eligible=True,
            unit=cr.DOMAIN_UNITS["D5"],
            samples=direction.get("n_moving_pairs"))

    # ---- D6 逆向比例（仅 corridor 声明主方向；缺失原因继承 M2 未就绪）----
    not_ready = {e["domain"]: e["reason"]
                 for e in (app.get("config_not_ready") or [])}
    if direction is None or direction.get("reverse_ratio") is None:
        states["D6"] = _state(
            "missing", not_ready.get("D6") or "insufficient_samples",
            unit=cr.DOMAIN_UNITS["D6"],
            samples=(direction or {}).get("n_moving_pairs"))
    else:
        states["D6"] = _state(
            "valid", None, value=direction["reverse_ratio"], eligible=True,
            unit=cr.DOMAIN_UNITS["D6"],
            samples=direction.get("n_moving_pairs"))

    # ---- D7 停留（默认保守缺失；候选 debug 入口显式接线在线统计）------
    # 完整驻留段存在时空因果问题（未按区域过滤、使用完整段时长与最终
    # 质量状态，可能引入窗口结束后的观测）。**默认**（d7_candidate=None）
    # 正式评分输入一律 missing + dwell_online_basis_pending，
    # scoring_eligible=false；完整段仅用于 offline_dwell_diagnostic
    # （区域过滤、明确标注的离线诊断），不得仅截断结束时间后继承最终
    # 质量状态。
    # 候选接线（d7_candidate 为 dwell_online_stats 输出时）：该模块自身
    # 已做前缀因果性与质量门控（quality_state/绑定/样本数/覆盖），此处
    # 只读消费其结果——quality_state="ok" 且中位下界有限 → valid 候选
    # （真实零值 0.0 与 None 区分由该模块保证）；否则保守 missing，原因
    # 携带其质量状态（不补 0、不放宽门槛）。
    d7_online = None
    if d7_candidate is None:
        states["D7"] = _state("missing", "dwell_online_basis_pending",
                              unit=cr.DOMAIN_UNITS["D7"], samples=0)
    else:
        d7_online = {
            "quality_state": d7_candidate.get("quality_state"),
            "n_persons": d7_candidate.get("n_persons"),
            "n_excluded": len(d7_candidate.get("excluded") or []),
            "coverage": d7_candidate.get("coverage"),
            "candidate_only": d7_candidate.get("candidate_only"),
            "config_version": (d7_candidate.get("config_snapshot") or {})
                .get("config_version"),
            "note": "csi_dwell_online（PR #25 已验收）只读消费；调用方须"
                    "保证 zone/window/fps/session/ROI 身份绑定一致"}
        med = d7_candidate.get("median_lower_bound_s")
        if d7_candidate.get("quality_state") == "ok" and _finite(med):
            states["D7"] = _state(
                "valid", None, value=med, eligible=True,
                unit=cr.DOMAIN_UNITS["D7"],
                samples=d7_candidate.get("n_persons"))
        else:
            states["D7"] = _state(
                "missing",
                "dwell_online_" + str(d7_candidate.get("quality_state")),
                unit=cr.DOMAIN_UNITS["D7"],
                samples=d7_candidate.get("n_persons") or 0)

    # ---- 窗口级资格剥夺（低覆盖/不可用窗口不得标记 valid 资格）----------
    window_ok = dyn_window.get("usable") is not False and (
        coverage is None or coverage >= params["coverage_min"])
    if not window_ok:
        for st in states.values():
            st["scoring_eligible"] = False

    meta = {
        "zone": zone,
        "session_id": session_id,
        "window": {"frame_start": fs, "frame_end": fe,
                   "valid_frame_coverage": coverage,
                   "usable": dyn_window.get("usable")},
        "main_direction_version": main_direction_version,
        "rules_config_version": cr.RULES_CONFIG_VERSION,
        "window_config": dict(window_config or {}),
        "window_ok": window_ok,
        "gating_params": {
            "coverage_min": params["coverage_min"],
            "min_samples": params["min_samples"],
            "min_valid_domains": params["min_valid_domains"],
            "mech2_candidate_lines": params["mech2_candidate_lines"],
            "high_density_threshold": params["high_density_threshold"],
        },
        "calibration": (dyn_window.get("calibration") or {}),
        "d7_online": d7_online,
        "d8": {"status": "diagnostic_only",
               "reason": "topology_pending_signoff",
               "trend_realtime": {
                   z: (t or {}).get("metric") for z, t in
                   ((dyn_window.get("trend_realtime") or {}).items())}},
    }
    return {"indicator_states": states, "meta": meta}
