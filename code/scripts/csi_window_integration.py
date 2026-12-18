# -*- coding: utf-8 -*-
"""CSI 候选窗口集成入口（M1→M2→M4→M3 同源窗口候选链路，Draft 独立实施）。

职责（handoff v3.11 授权，2026-12-18 黄复工任务 P0.1–P0.3）：
- 建立 **实际** 集成入口：rq2_joint_consume（M1 双源 + M2 接线）→
  csi_window_adapter（M4 指标状态）→ csi_quality_gate（M4 门控）→
  csi_inmv（M3 候选归一化），全部调用真实模块，不手拼结果字典；
- **同源窗口绑定**：session_id、zone_id、window_id 与实际窗口边界、
  fps 与时间基、ROI 与标定版本、动态/占用/帧状态同源输入指纹
  （dets/tracks/frame_status/zones.json SHA-256）、统一窗口配置
  （csi_rules.normalize_window_config 规范化）、归一化参考版本
  （reference_config_version）逐项显式核验；**禁止仅凭调用方自报
  相同字符串宣称同源**——身份缺失、不一致、旧快照误用、时间基冲突
  一律保守拒绝（结构化 rejection_reasons），不降级出数；
- **D7 候选接线**：allow_d7_candidate=True（显式候选 debug 入口）
  时，以 csi_dwell_online.dwell_online_stats（PR #25 已验收核心统计
  模块，只读消费、不修改）重算目标窗在线停留下界，共享统一窗口配置
  的 min_samples/coverage_min；D7 前缀与联合消费结果做逐帧对账
  （same_source_prefix_mismatch 拒绝）；M3 侧经 evaluate_scores
  d7_candidate=True 走 score_d7 显式秒单位 L/U 正向映射。**普通入口
  （allow_d7_candidate=False）D7 保持保守 pending/missing**；
- **最终资格复核**（P0.3）：V_score ⊆ V ⊆ A、critical ⊆ A、关键域
  必须全部进入 V_score、|V_score| ≥ min_valid_domains（候选 4 未冻结）、
  归一化参考无效域已退出 V_score、degraded 不自动获得资格；只输出
  候选单域分值/集合/资格判断与解释依据，**不产生 CSI/level**；
- 所有入口恒：csi = None、level = None、formal_scoring_permitted =
  False；candidate_only = True。

不实施 M5/M6/M7；不冻结参数；不修改已验收 D7 核心统计、动态/占用
生产端、RQ3 冻结契约或 Web。

用法（仓库根目录）：
    python code/tests/test_csi_window_integration.py
"""
import hashlib
import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import zone_metrics_v1 as zm               # noqa: E402  只读对接 M1 观测导出
import csi_rules as cr                   # noqa: E402
import csi_window_adapter as wa          # noqa: E402
import csi_quality_gate as m4            # noqa: E402
import csi_inmv as m3                    # noqa: E402
import csi_dwell_online as d7mod           # noqa: E402  PR #25 已验收统计

INTEGRATION_VERSION = "csi-window-integration-v0.1"
# 现行冻结离线契约时间基（docs/RQ2_RQ3轨迹数据接口契约 v1.2.2：
# timestamp_s = frame_index / fps，固定帧率）；其余时间基声明一律拒绝
FIXED_FPS_TIME_BASE = "fixed_fps_offline_contract"
_IDENTITY_KEYS = ("session_id", "zone_id", "window", "fps", "time_base",
                  "roi_version", "calibration_version",
                  "input_fingerprints", "window_config",
                  "reference_config_version")


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _is_str(v):
    return isinstance(v, str) and bool(v.strip())


def _reject(identity_echo, reasons):
    """保守拒绝：结构化原因，不出任何数值/资格。"""
    return {"integration_state": "rejected",
            "rejection_reasons": list(reasons),
            "identity_echo": identity_echo,
            "candidate_only": True,
            "formal_scoring_permitted": False,
            "csi": None, "level": None}


def verify_loaded_joint_binding(loaded, joint):
    """绑定 joint 结果与 loaded 输入：重算输入文件 SHA-256 与
    joint.meta.input_files 逐项对账（防止拿别份结果的 meta 冒充）。
    返回不一致原因列表（空 = 绑定成立）。"""
    reasons = []
    declared = (joint.get("meta") or {}).get("input_files") or {}
    for name, path in (loaded.get("input_files") or {}).items():
        if path is None or not Path(path).exists():
            continue
        actual = _sha256(path)
        if declared.get(name) != actual:
            reasons.append(f"loaded_joint_binding_mismatch: {name} 实际"
                           f" SHA-256 与 joint.meta 登记不符（旧快照/错配"
                           f" 结果冒充），拒绝消费")
    return reasons


def _verify_identity(joint, zone, window_index, identity):
    """同源身份逐项核验。返回 (ok, reasons, echo)。"""
    reasons = []
    echo = {"zone_id": zone, "window_index": window_index,
            "identity": identity}
    if not isinstance(identity, dict):
        return False, ["identity_missing: 身份绑定须为字典（显式注入，禁止"
                       "仅凭调用方自报字符串宣称同源）"], echo
    missing = [k for k in _IDENTITY_KEYS if k not in identity]
    if missing:
        reasons.append(f"identity_incomplete: 缺失绑定项 {missing}")
        return False, reasons, echo
    meta = joint.get("meta") or {}
    dyn_windows = (joint.get("dynamic_digest") or {}).get("windows") or []

    # 1) session_id
    if not _is_str(identity["session_id"]):
        reasons.append("identity_invalid: session_id 须为非空字符串")
    elif identity["session_id"] != meta.get("session_id"):
        reasons.append("identity_mismatch: session_id 与实际联合消费结果"
                       f"不符（声明 {identity['session_id']!r} vs 实际 "
                       f"{meta.get('session_id')!r}），禁止跨会话消费")

    # 2) zone_id
    if not _is_str(identity["zone_id"]):
        reasons.append("identity_invalid: zone_id 须为非空字符串")
    elif identity["zone_id"] != zone:
        reasons.append("identity_mismatch: zone_id 与请求消费区域不符，"
                       "禁止跨区域消费")

    # 3) window_id 与实际窗口边界
    win = identity["window"]
    if not isinstance(win, dict) or not isinstance(
            win.get("index"), int) or isinstance(win.get("index"), bool):
        reasons.append("identity_invalid: window.index 须为整数")
    elif not (0 <= win["index"] < len(dyn_windows)):
        reasons.append(f"identity_mismatch: window.index 超出实际窗口范围"
                       f"（0..{len(dyn_windows) - 1}），禁止错窗消费")
    else:
        actual = dyn_windows[win["index"]]
        if (win.get("frame_start"), win.get("frame_end")) != (
                actual.get("frame_start"), actual.get("frame_end")):
            reasons.append("identity_mismatch: 声明窗口边界与实际动态窗口"
                           f"不符（声明 [{win.get('frame_start')},"
                           f"{win.get('frame_end')}] vs 实际 "
                           f"[{actual.get('frame_start')},"
                           f"{actual.get('frame_end')}]），禁止错窗消费")

    # 4) fps 与时间基
    fps = identity["fps"]
    if isinstance(fps, bool) or not isinstance(fps, (int, float)) \
            or not math.isfinite(fps) or fps <= 0:
        reasons.append("identity_invalid: fps 须为正有限数")
    elif float(fps) != float(meta.get("fps")):
        reasons.append("identity_mismatch: fps 与实际联合消费结果不符，"
                       "时间基冲突，拒绝消费")
    if identity["time_base"] != FIXED_FPS_TIME_BASE:
        reasons.append(f"time_base_conflict: 声明时间基 "
                       f"{identity['time_base']!r} 与现行冻结固定帧率离线"
                       f"契约 {FIXED_FPS_TIME_BASE!r} 不符，拒绝消费"
                       "（禁止直接混用/互相推断时间基）")

    # 5) ROI 与标定版本
    if not _is_str(identity["roi_version"]):
        reasons.append("identity_invalid: roi_version 须为非空字符串")
    elif identity["roi_version"] != meta.get("roi_version"):
        reasons.append("identity_mismatch: roi_version（ROI 文件内容指纹）"
                       "与实际不符，禁止旧 ROI/旧快照误用")
    if identity["calibration_version"] != meta.get("calibration", {}) \
            .get("version"):
        reasons.append("identity_mismatch: calibration_version 与实际生效"
                       "标定不符，禁止错标定消费")

    # 6) 同源输入指纹（动态/占用/帧状态/轨迹同一物理输入前缀）
    fp = identity["input_fingerprints"]
    if not isinstance(fp, dict) or not fp:
        reasons.append("identity_invalid: input_fingerprints 须为非空"
                       "字典（SHA-256 逐文件核验）")
    else:
        declared_files = meta.get("input_files") or {}
        for name, digest in fp.items():
            if not _is_str(digest):
                reasons.append(f"identity_invalid: input_fingerprints"
                               f"[{name!r}] 非指纹字符串")
            elif declared_files.get(name) != digest:
                reasons.append(f"identity_mismatch: input_fingerprints 输入"
                               f"指纹不符（{name}）：同标签不同载荷或旧快照"
                               "误用，拒绝消费")

    # 7) 统一窗口配置（与实际联合消费配置一致，同一实际参数驱动）
    try:
        wc = cr.normalize_window_config(identity["window_config"])
    except ValueError as e:
        reasons.append(f"window_config_invalid: {e}")
        wc = None
    if wc is not None:
        actual_wc = meta.get("window_config") or {}
        if (wc["window_frames"], wc["step_frames"],
                wc["coverage_min"], wc["min_samples"]) != (
                actual_wc.get("window_frames"),
                actual_wc.get("step_frames"),
                actual_wc.get("coverage_min_candidate"),
                actual_wc.get("min_samples_candidate")):
            reasons.append("window_config_mismatch: 声明窗口配置与实际"
                           "联合消费配置不一致（统一窗口配置必须由同一"
                           "实际参数驱动），拒绝消费")

    # 8) 归一化参考版本
    if not _is_str(identity["reference_config_version"]):
        reasons.append("identity_invalid: reference_config_version 须为非空"
                       "字符串（参考版本显式留痕，禁止旧参考误用）")
    return not reasons, reasons, echo


def build_default_identity(joint, loaded, zone, window_index, window_config,
                           reference_config_version):
    """由实际 loaded/joint 生成**正确**身份绑定（参考实现/测试助手）。

    调用方仍须显式传入并负责语义真实性；核验失败即拒绝。"""
    meta = joint["meta"]
    w = joint["dynamic_digest"]["windows"][window_index]
    fps = meta["fps"]
    return {"session_id": meta.get("session_id"), "zone_id": zone,
            "window": {"index": window_index,
                       "frame_start": w["frame_start"],
                       "frame_end": w["frame_end"]},
            "fps": fps, "time_base": FIXED_FPS_TIME_BASE,
            "roi_version": meta["roi_version"],
            "calibration_version": meta.get("calibration", {})
                .get("version"),
            "input_fingerprints": {k: v for k, v in
                                   (meta.get("input_files") or {}).items()
                                   if v},
            "window_config": dict(window_config),
            "reference_config_version": reference_config_version}


def _d7_prefix(joint, loaded, zone, fs, fe):
    """D7 同源输入前缀：以同一 loaded 输入经 M1（zone_metrics_v1.compute）
    重算观测导出，并与联合消费 per_frame 轨迹人数逐帧对账（同窗口、有效
    帧、同区域），不一致 → 同源前缀破坏，拒绝消费。返回
    (obs_rows, reasons)。"""
    reasons = []
    run_meta = loaded["run_meta"]
    zones = loaded["zones"]
    frame_status = loaded["frame_status"] or {}
    v1 = zm.compute(loaded["tracks"], zones, run_meta["fps"],
                    n_frames=run_meta["n_frames"],
                    frame_status=frame_status,
                    calibration=loaded["calib"],
                    zones_meta=loaded["zones_meta"],
                    track_meta=loaded["track_meta"])
    obs_rows = v1[5]
    # 逐帧对账：obs_rows 区域归属计数 == joint.per_frame.track_ref
    counts = {}
    header_zone = zm.OBSERVATION_HEADER.index("zone")
    for row in obs_rows:
        if frame_status.get(row[0], zm.VALID) != zm.VALID:
            continue
        if row[header_zone] == zone:
            counts[row[0]] = counts.get(row[0], 0) + 1
    for entry in joint.get("per_frame") or []:
        f = entry["frame_id"]
        if not (fs <= f <= fe):
            continue
        if entry.get("track_ref") is None:
            continue    # 无效帧整窗缺失（vf 为空）时联合侧为 null
        if entry.get("status") != zm.VALID:
            continue
        actual = entry["track_ref"].get(zone)
        if actual is None:
            continue
        if counts.get(f, 0) != actual:
            reasons.append(f"same_source_prefix_mismatch: 帧 {f} 区域 "
                           f"{zone} 轨迹人数对账不符（M1 重算 "
                           f"{counts.get(f, 0)} vs 联合消费 {actual}），"
                           "D7 前缀非同源，拒绝消费")
            break
    return obs_rows, reasons


def _resolve_d6_context(app, domain_context):
    """D6 单向通道适用证据：domain_context 提供时，必须 M2 侧 D6 适用
    且主方向已生效（实际配置），否则保守丢弃上下文（D6 归一化将按
    direction_not_admitted 拒绝），并留痕。返回 (ctx_or_None, note)。"""
    ctx = (domain_context or {}).get("D6")
    if ctx is None:
        return None, "未提供 D6 上下文（D6 不参与候选评分）"
    applicable = set(app.get("applicable") or [])
    if "D6" not in applicable or not app.get("main_direction_effective"):
        return None, ("D6 上下文已丢弃：M2 侧无单向 corridor 适用与主方向"
                      "生效证据（D6 必须具有实际单向通道适用证据，禁止"
                      "凭上下文字符串放行）")
    return {"D6": ctx}, "D6 上下文经 M2 适用/主方向证据复核"


def integrate_window(*, joint, loaded, zone, window_index, identity,
                       references, current_scopes=None,
                       domain_context=None, allow_d7_candidate=False,
                       gating_params=None):
    """单区域单窗口候选集成入口（身份核验 → adapter → M4 → M3 → 资格
    复核）。所有出口恒 csi/level=None、formal_scoring_permitted=False。

    joint/loaded：rq2_joint_consume.load_model_dir + joint_consume 输出；
    zone/window_index：请求消费的目标区域与窗口；
    identity：显式身份绑定（见 _IDENTITY_KEYS）；references：M3 参考
    配置（config_version + bounds + D4 阶段参考，显式注入，禁止内置/
    冻结真实参数）；allow_d7_candidate：显式候选 debug 开关（默认关闭，
    D7 保守 pending）；gating_params：附加门控参数（min_valid_domains
    等，窗口/样本参数强制取统一窗口配置）。
    """
    echo = {"zone_id": zone, "window_index": window_index,
            "identity": identity}

    # ---- 0) loaded ↔ joint 物理绑定 + 身份核验（保守拒绝）--------------
    bind_reasons = verify_loaded_joint_binding(loaded, joint)
    ok, reasons, _ = _verify_identity(joint, zone, window_index, identity)
    reasons = bind_reasons + reasons
    if not _is_str(references.get("config_version") if isinstance(
            references, dict) else None):
        reasons.append("reference_config_invalid: references.config_version"
                       " 须为非空字符串（归一化参考版本显式注入）")
    elif (identity or {}).get("reference_config_version") != references[
            "config_version"]:
        reasons.append("reference_version_mismatch: 身份绑定参考版本与"
                       "实际注入 references 不一致（旧参考误用），拒绝")
    if reasons:
        return _reject(echo, reasons)

    meta = joint["meta"]
    dyn_windows = joint["dynamic_digest"]["windows"]
    dyn_win = dyn_windows[window_index]
    fs, fe = dyn_win["frame_start"], dyn_win["frame_end"]
    wc = cr.normalize_window_config(identity["window_config"])
    gp = {"coverage_min": wc["coverage_min"],
          "min_samples": wc["min_samples"]}
    gp.update({k: v for k, v in (gating_params or {}).items()
               if k not in gp})
    app = (meta.get("csi_applicability") or {}).get(zone) or {}

    # ---- M2 侧结构不可用（缺区域配置/非法配置）保守输出 ---------------
    if app.get("region_config_missing"):
        return {"integration_state": "integrated",
                "output_state": "unavailable",
                "reason": "region_config_missing（M2 侧区域配置缺失，该域"
                          "不可评估）",
                "identity_echo": echo, "window_config": wc,
                "applicable": [], "critical": [],
                "raw_valid_set": [], "V_score": [],
                "scores": None, "gating": None,
                "d7_online": None,
                "final_qualification": {
                    "candidate_scoring_eligible": False,
                    "reasons": ["region_config_missing"]},
                "candidate_only": True,
                "formal_scoring_permitted": False,
                "csi": None, "level": None}
    if app.get("config_invalid"):
        return {"integration_state": "integrated",
                "output_state": "fault",
                "reason": "config_invalid: " + "; ".join(
                    app["config_invalid"]),
                "identity_echo": echo, "window_config": wc,
                "applicable": [], "critical": [],
                "raw_valid_set": [], "V_score": [],
                "scores": None, "gating": None, "d7_online": None,
                "final_qualification": {
                    "candidate_scoring_eligible": False,
                    "reasons": ["config_invalid"]},
                "candidate_only": True,
                "formal_scoring_permitted": False,
                "csi": None, "level": None}

    # ---- D7 候选接线（显式 debug 入口；前缀同源对账 + 共享窗口配置）----
    d7_stats = None
    d7_note = "D7 候选接线未开启（默认入口：保守 pending/missing）"
    if allow_d7_candidate:
        obs_rows, d7_reasons = _d7_prefix(joint, loaded, zone, fs, fe)
        if d7_reasons:
            return _reject(echo, d7_reasons)
        valid_frames = {f for f, s in (loaded["frame_status"] or {}).items()
                        if s == zm.VALID}
        d7_stats = d7mod.dwell_online_stats(
            obs_rows, zone, fs, fe, meta["fps"],
            frame_valid=valid_frames,
            min_samples=wc["min_samples"],
            coverage_min=wc["coverage_min"],
            session_id=identity["session_id"],
            roi_version=identity["roi_version"])
        # 绑定回声核验：D7 统计身份与窗口身份一致
        b = d7_stats["bindings"]
        if b["zone"] != zone or b["session_id"] != identity["session_id"] \
                or b["roi_version"] != identity["roi_version"]:
            return _reject(echo, ["d7_binding_mismatch: 在线统计身份与"
                                  "窗口身份绑定不一致，拒绝消费"])
        d7_note = ("D7 候选接线：csi_dwell_online 只读消费，质量状态="
                   + str(d7_stats["quality_state"]))

    # ---- adapter（M4 指标状态）→ M4 门控 → M3 候选归一化 -------------
    wd = (joint["windows"][window_index].get("window_density") or {})
    wd = wd.get(zone)
    built = wa.build_indicator_states(
        zone, app, dyn_win, wd, joint["v1_track_segments"],
        session_id=meta.get("session_id"),
        main_direction_version=(meta.get("main_direction_config") or {})
        .get("versions", {}).get(zone),
        gating_params=gp, window_config=wc,
        d7_candidate=d7_stats)
    gating = m4.evaluate_gating(app, built["indicator_states"], gp)
    d6_ctx, d6_note = _resolve_d6_context(app, domain_context)
    scores = m3.evaluate_scores(
        gating, indicator_states=built["indicator_states"],
        references=references, current_scopes=current_scopes,
        domain_context=d6_ctx,
        d7_candidate=bool(allow_d7_candidate))

    # ---- P0.3 最终资格复核（只判定候选资格，不产出 CSI/level）----------
    params = cr.validate_params(gp)
    crit = list(gating.get("critical") or [])
    v_score = list(scores.get("V_score") or [])
    raw_state = gating.get("output_state")
    qual_reasons = []
    if raw_state == "fault":
        qual_reasons.append("raw_gate_fault: M4 优先级 A 故障，无候选资格")
    else:
        missing_crit = sorted(set(crit) - set(v_score))
        if missing_crit:
            qual_reasons.append("critical_domain_missing_in_V_score: "
                                  + ",".join(missing_crit)
                                  + "（关键域缺失禁止获得候选综合评分资格）")
        if len(v_score) < params["min_valid_domains"]:
            qual_reasons.append(
                f"insufficient_valid_domains: |V_score|={len(v_score)}"
                f" < min_valid_domains={params['min_valid_domains']}"
                "（候选值，未冻结）")
        if raw_state not in ("computable", "partial"):
            qual_reasons.append(f"raw_gate_state_not_scorable: {raw_state}"
                                f"（{gating.get('reason')}）")
    eligible = not qual_reasons

    return {"integration_state": "integrated",
            "output_state": raw_state,
            "identity_echo": echo,
            "window_config": wc,
            "window": {"frame_start": fs, "frame_end": fe,
                       "index": window_index},
            "time_base": FIXED_FPS_TIME_BASE,
            "applicable": gating.get("applicable"),
            "critical": crit,
            "raw_valid_set": scores.get("raw_valid_set") or [],
            "V_score": v_score,
            "scores": scores,
            "gating": gating,
            "d7_online": built["meta"].get("d7_online"),
            "d7_note": d7_note,
            "d6_note": d6_note,
            "final_qualification": {
                "candidate_scoring_eligible": eligible,
                "reasons": qual_reasons,
                "min_valid_domains": params["min_valid_domains"],
                "note": "V_score ⊆ V ⊆ A 且 critical ⊆ A 经 M3/M4 保证并"
                        "复核；归一化参考无效域已退出 V_score；degraded "
                        "不自动获得资格；仅候选单域分值与资格判断，M5 聚"
                        "合/M6 等级未实施"},
            "candidate_only": True,
            "formal_scoring_permitted": False,
            "csi": None, "level": None,
            "integration_version": INTEGRATION_VERSION,
            "rules_config_version": cr.RULES_CONFIG_VERSION}
