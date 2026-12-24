# -*- coding: utf-8 -*-
"""CSI M7 可解释候选结果输出模块（handoff v3.36 授权 M7-P1 正式实施）。

职责（PR #33 M7-P1 授权书 §三–§七，2026-12-24）：

- **只读组装** M1–M6 同一次真实窗口链路的既有产物，输出单窗口候选解释
  JSON（schema `csi-result-candidate/0.2`）；**禁止新增评分算法、重新计算
  权重或修改候选等级确认逻辑**——全部数值来自 trusted_consume →
  integrate_window → aggregate_candidate → LevelTracker.consume 的
  实际返回，M7 仅做一致性核验、保守派生（如局部展示资格）与结构化表达；
- **可信薄编排入口** `ExplainContext.consume`：trusted_consume 实际构造
  joint/loaded → integrate_window →（静态配置身份绑定核验）→
  aggregate_candidate（可信显式配置）→ LevelTracker.consume（每窗口
  仅一次状态消费）→ assemble_explanation；不凭裸 identity_echo 相同认定
  任意外部字典可信——joint/loaded 须带可信印记且摘要核验通过
  （integrate_window 前置核验 + 本模块 assemble 前复核）；
- **静态配置与跟踪器隔离**：ExplainContext 绑定完整静态配置身份
  （ROI/标定/参考配置版本与内容摘要/实际门控参数/机制 2 静态下限/
  M6 等级配置/D6 方向与准入/D7 候选开关/窗口配置与规则版本，
  排除每窗动态触发结果、确认计数、生成时间及窗口序号）；首次消费后
  身份固化，后续消费身份不符即显式拒绝（要求建立新上下文/独立跟踪器），
  **禁止跨配置继承确认计数**；不为此修改已验收 M6（M6 自身作用域对账
  保持生效）；
- **revision / generated_at 由可信调用侧显式提供**，先完成严格校验
  （revision 正整数、generated_at 有限 Unix 时间），再进入有状态消费；
  同窗修订不自动计为新的确认窗口（同窗同内容经 M6 幂等重放，不重复
  计数；同窗不同内容 M6 保守打断）；
- **机制 3 三层分列**：M4 实际 mechanism3.fired（触发证据）、M4 实际
  density_hint（未产生保持 null）、M7 经核验的 human_review 表达；
  M7 不重新生成密度触发证据，只核验既有真实证据（usable 严格 true、
  覆盖达标、标定有效、D1∈V 且观测可靠非 degraded、密度与候选线及多层
  产物一致、身份/配置/证据一致、无结构矛盾或拒绝型污染证据）；
  A1/A2（critical_domain_not_valid）与 B 型（computable/partial 仅
  fired）允许即时表达；B2（insufficient_valid_domains 仅 fired）保守
  暂不发布；empty_valid_set / unmatched_computable_conditions 无实测
  映射，保守不发布；禁止直接提升 debug_evidence、禁止从候选综合分值或
  high 等级反向生成异常提示、禁止生成管理处置建议；
- **当前/历史发布规则**：仅可信 M5 聚合（aggregated）且 M6 当前有效
  （evaluated/idempotent_replay）同时成立才发布当前候选分值与等级；
  M6 rejected/interrupted/not_evaluable 或旧窗结果不得将 M5 数值发布
  为当前候选分值；历史等级单列（last_known_level）；机制 2 完整透传
  实际触发域/候选线/下限/多触发及最大适用下限，未评估或未聚合时不
  声称已施加约束；正式 csi/level 恒 null；
- **局部展示资格（local_eligible）保守派生**：实际 adapter `_state`
  不生产 local_eligible（M7-P0.5 已登记），M7 依据真实局部观测与
  已会签展示语义派生——原始值真实有效（valid）→ 可展示；可靠 degraded
  下界 → 可展示但不入 V/V_score；无真实原始证据（missing/不适用/
  配置未就绪）→ 保守关闭并明确原因；禁止将 V 或 scoring_eligible
  直接等同 local_eligible；
- **结果四态**：ok（实际候选评估完成，含合法 partial 与等级 pending）/
  not_evaluable（质量、关键域或最终资格不足）/ fault（实际系统或结果
  异常）/ no_data（服务侧识别，M7 不伪造窗口身份、不生成 no_data）；
  集成拒绝（身份错配等）不生成伪造窗口载荷，显式 ExplainError；
- 输出与输入隔离（全部深拷贝），经严格 JSON allow_nan=False 出口守卫。

域级解释（合同 §五.D）：每域保留原始指标及单位、局部展示资格、原始
门控资格（∈V）、最终评分资格（∈V_score）、INMV、归一化参考与实际
解释快照、适用性/质量/归一化三层原因；D1 peak_per_m2 为主标量
（mean 仅实际存在时辅助展示）；D3 两成分原始值/参考界/0–1 成分分值/
域内权重/0–100 域级分值完整保留且只占一个聚合分母席位；D4 速度、
阶段参考速度、偏离率与域级分值分列；D6 无量纲口径；D7 默认 pending
与显式候选接线严格区分；D2/D5 保持 pending；D8 diagnostic_only；
n_excluded_pairs 等未生产字段保持 PENDING，不填造数据。

PENDING（如实登记，不自行扩大范围）：D1 mean 辅助展示口径之外的
生产接线、D2/D5 生产实现、D7 正式接线、B2 型提示发布策略（待会签）、
empty_valid_set / unmatched_computable_conditions 分支实测映射、
n_excluded_pairs / det_coverage（N/A 语义）生产值、scope 生成
（仍归 Web 服务端）。

用法（仓库根目录，测试驱动）：
    python code/tests/test_csi_explain.py
"""
import copy
import json
import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import csi_rules as cr                     # noqa: E402
import csi_window_integration as wi        # noqa: E402
import csi_aggregate as m5                 # noqa: E402
import csi_level as m6                     # noqa: E402

# ---- 候选解释输出版本（随合同复审递增）----------------------------------
EXPLAIN_SCHEMA_VERSION = "csi-result-candidate/0.2"
EXPLAIN_CONTRACT_VERSION = "csi-candidate-contract-0.2"
EXPLAIN_MODULE_VERSION = "csi-explain-v1"

_GATE_STATES = ("computable", "partial", "unavailable", "fault")
_M6_CURRENT_STATES = ("evaluated", "idempotent_replay")


class ExplainError(ValueError):
    """M7 解释组装的显式结构化拒绝（身份/配置/证据不一致、非法参数、
    集成拒绝等）——不生成伪造窗口载荷，不静默放行。"""


def _strict_positive_int(name, v):
    """正整数：拒绝布尔/非整数/NaN/Inf（不静默截断）。"""
    if isinstance(v, bool):
        raise ExplainError(f"{name}={v!r} 非法（须为正整数，拒绝布尔）")
    if isinstance(v, int):
        n = v
    elif isinstance(v, float):
        if not (math.isfinite(v) and v.is_integer()):
            raise ExplainError(f"{name}={v!r} 非法（须为正整数，拒绝截断）")
        n = int(v)
    else:
        raise ExplainError(f"{name}={v!r} 非法（须为正整数）")
    if n < 1:
        raise ExplainError(f"{name}={v!r} 非法（须 ≥ 1）")
    return n


def _strict_unix_time(name, v):
    """Unix 时间（秒）：有限数且 ≥ 0，拒绝布尔/NaN/Inf。"""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ExplainError(f"{name}={v!r} 非法（须为有限 Unix 时间，拒绝"
                           "布尔/非数值）")
    try:
        f = float(v)
    except OverflowError:
        raise ExplainError(f"{name}={v!r} 超出浮点表示范围，拒绝")
    if not math.isfinite(f) or f < 0:
        raise ExplainError(f"{name}={v!r} 非法（须为有限且 ≥ 0 的 Unix"
                           "时间，拒绝 NaN/Inf/负值）")
    return f


def _strict_finite(name, v, lo=None, hi=None):
    """有限实数（拒绝布尔/NaN/Inf），可选范围。"""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ExplainError(f"{name}={v!r} 非法（须为有限实数）")
    try:
        f = float(v)
    except OverflowError:
        raise ExplainError(f"{name}={v!r} 超出浮点表示范围，拒绝")
    if not math.isfinite(f):
        raise ExplainError(f"{name}={v!r} 非有限值（拒绝 NaN/Inf）")
    if lo is not None and f < lo:
        raise ExplainError(f"{name}={v!r} 越界（须 ≥ {lo}）")
    if hi is not None and f > hi:
        raise ExplainError(f"{name}={v!r} 越界（须 ≤ {hi}）")
    return f


def _canonical(obj):
    """规范序列化（sort_keys + allow_nan=False，用于身份比对）。"""
    return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False)


def _is_finite_num(v):
    return (not isinstance(v, bool)) and isinstance(v, (int, float)) \
        and math.isfinite(float(v))


# =========================================================================
# 静态配置身份（§B4：完整静态配置摘要，排除每窗动态触发结果/确认计数/
# 生成时间/窗口序号）
# =========================================================================
def _static_identity_core(*, joint, out, gating_params, mech2_floors,
                          level_config, allow_d7):
    """上下文绑定的静态配置身份核心（同版本不同静态配置必须可隔离）。"""
    meta = joint.get("meta") or {}
    ref = out.get("reference_config") or {}
    cfg = m6.validate_level_config(level_config)
    return {"roi_version": meta.get("roi_version"),
            "calibration_version": (meta.get("calibration") or {}).get(
                "version"),
            "reference_config_version": ref.get("config_version"),
            "reference_config_digest": ref.get("digest"),
            "gating_params": copy.deepcopy(gating_params),
            "mech2_floors": copy.deepcopy(mech2_floors),
            "level_config": {k: cfg[k] for k in
                             ("config_version", "caution_min", "high_min",
                              "confirm_windows")},
            "allow_d7_candidate": allow_d7 is True,
            "window_config": copy.deepcopy(out.get("window_config")),
            "rules_config_version": out.get("rules_config_version")}


# =========================================================================
# 一致性核验（独立组装入口的必需核验；ExplainContext 在有状态消费前
# 预先执行，避免消费后才发现矛盾）
# =========================================================================
def _verify_inputs(*, joint, loaded, out, m5_result, m6_result):
    """返回结构化不一致原因列表（空 = 核验通过）。"""
    reasons = []

    def _bad(msg):
        reasons.append(msg)

    # ---- 集成输出本体 ----------------------------------------------------
    if not isinstance(out, dict):
        return ["integration_out_invalid: 集成输出须为字典"]
    if out.get("integration_state") != "integrated":
        _bad(f"integration_rejected: integration_state="
             f"{out.get('integration_state')!r}（集成拒绝/错配结果不得生成"
             "解释载荷，禁止伪造窗口身份）")
        return reasons
    if out.get("raw_gate_state") not in _GATE_STATES \
            or out.get("output_state") not in _GATE_STATES:
        _bad(f"gate_state_invalid: raw={out.get('raw_gate_state')!r}/"
             f"state={out.get('output_state')!r}")
    if out.get("candidate_only") is not True:
        _bad("candidate_only_contract: candidate_only 须为严格 True")
    if out.get("formal_scoring_permitted") is not False:
        _bad("formal_contract: formal_scoring_permitted 须为严格 False")
    if out.get("csi") is not None or out.get("level") is not None:
        _bad("formal_output_leak: 集成输出 csi/level 须为 None")

    # ---- joint/loaded 可信来源复核（独立组装入口不凭裸 echo 可信）------
    if not isinstance(joint, dict) or not isinstance(loaded, dict):
        _bad("joint_loaded_invalid: joint/loaded 须为 trusted_consume 实际"
             "构造输出（字典）")
        return reasons
    for tag, fn in (("trusted_stamp", wi._verify_trusted_stamp),
                    ("loaded_joint_binding",
                     lambda j: wi.verify_loaded_joint_binding(loaded, j)),
                    ("loaded_payload", lambda j: wi._verify_loaded_payload(
                        loaded, j))):
        try:
            errs = fn(joint)
        except (TypeError, ValueError) as e:
            errs = [f"{tag}_error: {e}"]
        for e in errs:
            _bad(f"{tag}: {e}")

    # ---- 身份回声 ↔ 实际产物 --------------------------------------------
    meta = joint.get("meta") or {}
    echo = out.get("identity_echo") or {}
    win = out.get("window") or {}
    ident = echo.get("identity") or {}
    if not _is_finite_num(ident.get("fps")) or ident.get("fps") <= 0:
        _bad("identity_fps_invalid: 身份 fps 非法")
    elif meta.get("fps") is not None and ident["fps"] != meta.get("fps"):
        _bad("identity_fps_mismatch: 身份 fps 与 joint.meta 实际消费 fps"
             " 不符")
    if ident.get("session_id") != meta.get("session_id"):
        _bad("identity_session_mismatch: 身份会话与 joint.meta 实际消费"
             "会话不符（禁止跨会话消费）")
    dyn = (joint.get("dynamic_digest") or {}).get("windows") or []
    # M2 提前出口无顶层窗口快照：以身份绑定的完整窗口核验实际动态窗口
    win_ref = win if isinstance(win.get("index"), int) else ident.get(
        "window")
    idx = win_ref.get("index") if isinstance(win_ref, dict) else None
    if not isinstance(idx, int) or isinstance(idx, bool) \
            or not (0 <= idx < len(dyn)):
        _bad(f"window_index_invalid: {idx!r}（超出实际窗口范围）")
    else:
        dw = dyn[idx]
        if not isinstance(win_ref, dict) or (win_ref.get("frame_start"),
                                              win_ref.get("frame_end")) != (
                dw.get("frame_start"), dw.get("frame_end")):
            _bad("window_boundary_mismatch: 输出/身份窗口边界与实际动态"
                 "窗口不符（旧窗/错配窗口不得组装）")
        if echo.get("window_index") != idx:
            _bad("echo_window_mismatch: 身份回声窗口索引与输出窗口不一致")
    if out.get("raw_gate_state") == "fault":
        return reasons    # fault 出口无 adapter 产物，以下快照核验不适用

    # ---- 两键快照与真实窗口产物及可信显式配置严格绑定 -------------------
    gating = out.get("gating")
    snap = out.get("indicator_states_snapshot")
    ameta = out.get("adapter_meta")
    if gating is None:
        if snap is not None or ameta is not None:
            _bad("snapshot_without_gating: adapter 未执行的出口（M2 提前"
                 "返回）不得携带指标快照（禁止伪造空指标快照）")
        return reasons
    if not isinstance(snap, dict) or not all(
            d in snap for d in cr.SCORING_DOMAINS):
        _bad("indicator_states_invalid: 指标状态快照缺失/非完整"
             f"（须含 {cr.SCORING_DOMAINS}）")
    if not isinstance(ameta, dict):
        _bad("adapter_meta_invalid: adapter 元数据快照缺失/非法")
    else:
        aw = ameta.get("window") or {}
        if (aw.get("frame_start"), aw.get("frame_end")) != (
                win.get("frame_start"), win.get("frame_end")):
            _bad("adapter_window_mismatch: adapter_meta 窗口帧区间与输出"
                 "窗口不一致（两键快照须与真实窗口产物严格绑定）")
        if ameta.get("zone") != ident.get("zone_id"):
            _bad("adapter_zone_mismatch: adapter_meta 区域与身份绑定区域"
                 "不一致")
        if ameta.get("session_id") != ident.get("session_id"):
            _bad("adapter_session_mismatch: adapter_meta 会话与身份绑定"
                 "会话不一致")

    # ---- 集合结构一致性（V_score ⊆ V ⊆ A；关键有效域不得缺席 V_score）------
    ap_s = set(out.get("applicable") or [])
    v_s = set(out.get("raw_valid_set") or [])
    vs_s = set(out.get("V_score") or [])
    cr_s = set(out.get("critical") or [])
    if not (vs_s <= v_s <= ap_s):
        _bad("domain_sets_inconsistent: V_score ⊆ V ⊆ A 结构矛盾"
             "（拼接/剥离载荷，禁止组装）")
    if not cr_s <= ap_s:
        _bad("critical_not_in_applicable: critical ⊆ A 结构矛盾"
             "（拼接载荷，禁止组装）")
    fq_eligible = (out.get("final_qualification") or {}).get(
        "candidate_scoring_eligible") is True
    if fq_eligible and not cr_s <= vs_s:
        _bad("critical_missing_in_vscore: 自报候选资格成立但关键域缺席"
             " V_score（结构矛盾拼接，禁止组装；usable=false 等资格"
             "剥夺场景不触发本核验）")

    # ---- M5/M6 与同一集成输出的成对关系（None = 消费前预核验，跳过）------
    if m5_result is None and m6_result is None:
        return reasons
    if not isinstance(m5_result, dict):
        _bad("m5_invalid: M5 结果须为字典（实际 aggregate_candidate"
             " 输出）")
    else:
        if copy.deepcopy(m5_result.get("identity_echo")) != \
                copy.deepcopy(out.get("identity_echo")):
            _bad("m5_identity_mismatch: M5 身份回声与集成输出不一致"
                 "（非同一实际窗口结果）")
        if copy.deepcopy(m5_result.get("window")) != copy.deepcopy(win):
            _bad("m5_window_mismatch: M5 窗口快照与集成输出不一致"
                 "（错配窗口不得组装）")
        ge = (gating.get("trigger_evidence") or {}).get("mechanism3")
        ex = (m5_result.get("existing_evidence") or {}).get("mechanism3")
        if ex is not None and copy.deepcopy(ex) != copy.deepcopy(ge):
            _bad("m5_evidence_pollution: M5 既有机制 3 证据与 M4 实际"
                 "触发证据不一致（拼接/污染证据，禁止成为可信提示依据）")
        if (m5_result.get("existing_evidence") or {}).get(
                "density_hint") is not None and copy.deepcopy(
                m5_result["existing_evidence"].get("density_hint")) != \
                copy.deepcopy(gating.get("density_hint")):
            _bad("m5_hint_pollution: M5 透传 density_hint 与 M4 实际字段"
                 "不一致（拼接证据，拒绝组装）")
    if not isinstance(m6_result, dict):
        _bad("m6_invalid: M6 结果须为字典（实际 LevelTracker.consume"
             " 输出）")
    else:
        wt = m6_result.get("window") or {}
        if wt and (wt.get("index"), wt.get("frame_start"),
                   wt.get("frame_end")) != (win.get("index"),
                                              win.get("frame_start"),
                                              win.get("frame_end")):
            _bad("m6_window_mismatch: M6 窗口留痕与集成输出窗口不一致"
                 "（错配窗口不得组装）")
    return reasons


def _verify_mechanism3(out, joint, m5_result, m6_result, win, ident):
    """机制 3 既有真实证据的同源核验（M7 不重新生成密度触发证据）。

    返回 (evidence_checked, recommended, checks, note)：
    - evidence_checked：严格布尔，仅当实际 fired 触发证据存在且完成
      本核验时为 True；
    - recommended：严格布尔，三层映射（§2.2）：A1/A2 分支
      （critical_domain_not_valid）与 B 型（computable/partial 仅
      fired，允许缺 hint）核验全部通过 → True；B2 分支
      （insufficient_valid_domains）保守暂不发布；无实测映射分支保守
      不发布；任何核验未通过 → False。
    """
    gating = out.get("gating") or {}
    m3ev = (gating.get("trigger_evidence") or {}).get("mechanism3")
    hint = gating.get("density_hint")
    fired = isinstance(m3ev, dict) and m3ev.get("fired") is True
    if not fired:
        return False, False, {}, ("无机制 3 实际触发证据：人工核查提示"
                                  "关闭（不从候选综合分值或 high 等级"
                                  "反向生成异常提示）")
    ameta = out.get("adapter_meta") or {}
    aw = ameta.get("window") or {}
    snap = out.get("indicator_states_snapshot") or {}
    d1s = snap.get("D1") or {}
    scores = (out.get("scores") or {}).get("scores") or {}
    d1_score = scores.get("D1") or {}
    wc = out.get("window_config") or {}
    cal = ameta.get("calibration") or {}
    raw_state = out.get("raw_gate_state")
    idx = win.get("index")
    wd = None
    try:
        wd = ((joint.get("windows") or [])[idx].get("window_density")
              or {}).get(ident.get("zone_id"))
    except (IndexError, TypeError, AttributeError):
        wd = None
    cov = aw.get("valid_frame_coverage")
    density = m3ev.get("density")
    d1_adapter = d1s.get("value")
    checks = {
        "usable_strict_true": aw.get("usable") is True,
        "coverage_finite_meets_shared_threshold": _is_finite_num(cov)
        and cov >= wc.get("coverage_min"),
        "calibration_valid": cal.get("valid") is True,
        "d1_in_raw_valid_set": "D1" in (out.get("raw_valid_set") or []),
        "d1_observation_reliable_not_degraded":
            d1s.get("status") == "valid",
        "density_matches_adapter_d1":
            _is_finite_num(density) and _is_finite_num(d1_adapter)
            and float(density) == float(d1_adapter),
        "density_matches_m1_window_density":
            wd is None or wd.get("peak_per_m2") is None
            or (_is_finite_num(density)
                and float(density) == float(wd["peak_per_m2"])),
        "density_matches_scored_raw":
            d1_score.get("missing") is not False
            or not _is_finite_num(d1_score.get("raw"))
            or (_is_finite_num(density)
                and float(density) == float(d1_score["raw"])),
        "cross_layer_evidence_consistent":
            ((m5_result.get("existing_evidence") or {}).get("mechanism3")
             is None or copy.deepcopy(
                 (m5_result.get("existing_evidence") or {})
                 .get("mechanism3")) == copy.deepcopy(m3ev)),
        "no_rejection_pollution":
            not any(("reconciliation" in r or "mismatch" in r)
                    for r in (m6_result.get("rejection_reasons") or [])),
        "threshold_matches_trusted_line":
            _is_finite_num(m3ev.get("threshold")),
    }
    failed = sorted(k for k, v in checks.items() if v is not True)
    reason = gating.get("reason")
    if failed:
        return True, False, checks, ("机制 3 实际触发证据存在，但 M7 独立"
                                     "核验未通过（" + ",".join(failed)
                                     + "）：保守不发布人工核查提示")
    if reason == "critical_domain_not_valid":
        return True, True, checks, ("机制 3 即时人工核查提示（A1/A2 分支："
                                    "可靠 D1 异常证据 ∧ 全局质量合格，"
                                    "其他关键域缺失导致不能聚合；不等普通"
                                    "等级确认，不提升 debug_evidence）")
    if raw_state in ("computable", "partial"):
        return True, True, checks, ("机制 3 即时人工核查提示（B 型：仅"
                                    "fired 证据、经全部核验；density_hint "
                                    "未产生保持 null 不吞证据；不等普通"
                                    "等级确认）")
    if reason == "insufficient_valid_domains":
        return True, False, checks, ("B2 保守策略：M4 原始有效域不足"
                                     "（insufficient_valid_domains），仅"
                                     "fired、无 density_hint，保守暂不"
                                     "发布，待会签策略")
    return True, False, checks, ("该 M4 分支（empty_valid_set / "
                                 "unmatched_computable_conditions）无实测"
                                 "映射（静态源码分析范围），保守不发布")


# =========================================================================
# 逐域解释（§五.D）
# =========================================================================
_PENDING_SCORE_DOMAINS = ("D2", "D5")   # 合同：生产未接入，恒 pending


def _local_eligibility(state, adapter_status, adapter_reason):
    """局部展示资格保守派生（adapter 不生产 local_eligible，M7 依据
    真实局部观测与已会签展示语义派生；禁止等同 V/scoring_eligible）。"""
    if state == "pending":
        return False, ("生产未接入（合同 pending 语义），保守关闭展示"
                       "资格")
    if state == "not_applicable":
        return False, "结构不适用（M2），无可展示局部观测"
    if state == "config_not_ready":
        return False, ("配置未就绪（M2），无真实原始证据，保守关闭展示"
                       "资格")
    if adapter_status == "valid":
        return True, "原始值真实有效（adapter valid），可局部展示"
    if adapter_status == "degraded":
        return True, ("可靠下界口径（degraded）可展示，但不进入 "
                      "V/V_score")
    return False, (adapter_reason or "无真实原始证据（missing/未知），"
                   "保守关闭展示资格并明确缺失原因")


def _domain_record(d, *, out, joint, gating, applicable, not_ready,
                   snap, ameta, m5_result):
    """单域解释记录：原始指标及单位、三层资格、INMV、归一化快照、
    三层原因（数值全部直读实际产物，不重新计算）。"""
    st = (snap or {}).get(d) or {}
    scores_map = (out.get("scores") or {}).get("scores") or {}
    sc = scores_map.get(d)              # M3 实际评分记录（可能缺失）
    g_missing = {m.get("domain"): m.get("reason")
                 for m in (gating or {}).get("missing") or []}
    g_degraded = {m.get("domain"): m for m in (gating or {}).get(
        "degraded") or []}
    adapter_status = st.get("status")
    in_a = d in applicable

    # ---- state（已会签措辞；raw computable ≠ 最终可评估）-----------------
    # D2/D5 生产未接入：仅在 adapter 实际执行（存在真实原始观测状态）时
    # 标 pending；M2/fault 提前出口（adapter 未执行）随结构走 not_applicable
    if not in_a:
        state = "not_applicable"
    elif d in _PENDING_SCORE_DOMAINS and adapter_status is not None:
        state = "pending"          # D2/D5 恒 pending，不产出分值
    elif d in not_ready:
        state = "config_not_ready"
    elif adapter_status == "degraded" or d in g_degraded:
        state = "degraded"
    elif adapter_status == "valid":
        state = "valid"
    else:
        state = "missing"

    local_ok, local_reason = _local_eligibility(state, adapter_status,
                                                st.get("reason"))
    unit = st.get("unit") or cr.DOMAIN_UNITS.get(d)

    # ---- 三层原因 ---------------------------------------------------------
    app_reason = None
    if not in_a:
        app_reason = "not_applicable（M2 结构不适用）"
    elif d in not_ready:
        app_reason = not_ready[d]
    qual_reason = st.get("reason")
    if state == "pending" and qual_reason is None:
        qual_reason = "D2/D5 生产未接入（合同 pending 语义），不产出分值"
    if d in g_degraded and qual_reason is None:
        qual_reason = (g_degraded[d].get("reason")
                       or "partial_exclusion_lower_bound")
    if (ameta or {}).get("window", {}).get("usable") is False \
            and state != "not_applicable":
        qual_reason = (qual_reason + "；" if qual_reason else "") + \
            "窗口不可用（usable=false），全部域评分资格被剥夺"
    norm_reason = (sc or {}).get("reason") if (sc or {}).get(
        "missing") else None

    # ---- 原始指标块（按域分列，峰值/成分/参考速度等口径完整保留）----------
    raw = {"unit": unit, "samples": st.get("samples")}
    idx = (out.get("window") or {}).get("index")
    zone = ((out.get("identity_echo") or {}).get("identity") or {}).get(
        "zone_id")
    wd = None
    try:
        wd = ((joint.get("windows") or [])[idx].get("window_density")
              or {}).get(zone)
    except (IndexError, TypeError, AttributeError):
        wd = None
    if d == "D1":
        # peak_per_m2 为评分主标量；mean 仅实际存在时辅助展示
        raw.update({"peak_per_m2": st.get("value"),
                    "mean_per_m2": (wd or {}).get("mean_per_m2"),
                    "mean_note": ("mean 仅在实际存在时辅助展示，不参与"
                                  "归一化")})
    elif d == "D3":
        comps = {}
        if sc and not sc.get("missing"):
            scomps = ((sc.get("snapshot") or {}).get("components") or {})
            for c in ("N_stag", "growth_per_s"):
                cc = scomps.get(c) or {}
                comps[c] = {"raw": cc.get("raw"), "unit": cc.get("unit"),
                            "normalized_0_1": cc.get("normalized"),
                            "weight": cc.get("weight"),
                            "reference_bounds": cc.get("reference_bounds")}
        else:
            comps = {c: {"raw": (st.get("components") or {}).get(c),
                         "unit": cr.DOMAIN_UNITS.get(c),
                         "normalized_0_1": None, "weight": None,
                         "reference_bounds": None}
                     for c in ("N_stag", "growth_per_s")}
            for c in ("N_stag", "growth_per_s"):
                if (sc or {}).get("snapshot") and c in (
                        (sc.get("snapshot") or {}).get("components") or {}):
                    cc = sc["snapshot"]["components"][c]
                    comps[c] = {"raw": cc.get("raw"),
                                "unit": cc.get("unit"),
                                "normalized_0_1": cc.get("normalized"),
                                "weight": cc.get("weight"),
                                "reference_bounds": cc.get(
                                    "reference_bounds")}
        raw.update({"components": comps,
                    "domain_score_0_100": (sc or {}).get("score"),
                    "single_denominator_seat": True,
                    "note": ("D3 两成分只占一个聚合分母席位；缺成分走 M3 "
                             "保守 missing 规则（整体 missing，不按 0 "
                             "计）")})
    elif d == "D4":
        mu = ((sc or {}).get("snapshot") or {}).get("mu")
        dev = None
        if sc and not sc.get("missing") and _is_finite_num(
                sc.get("normalized")):
            dev = sc["normalized"] / 100.0   # 由实际归一化值换算，非重算
        raw.update({"person_median_mps": st.get("value"),
                    "phase_reference_mps": mu,
                    "deviation_ratio_0_1": dev,
                    "note": ("速度、阶段参考速度与偏离率分列；偏离率由"
                             "实际 M3 归一化值换算（未重新计算）")})
    elif d == "D6":
        raw.update({"reverse_ratio": st.get("value"),
                    "dimensionless": True,
                    "note": "逆向比例为无量纲口径（界 [0,1]）"})
    elif d == "D7":
        d7o = (ameta or {}).get("d7_online")
        raw.update({"median_lower_bound_s": st.get("value"),
                    "wiring": ("explicit_candidate" if d7o else
                               "default_pending"),
                    "online_stats": copy.deepcopy(d7o),
                    "note": ("默认入口保守 pending（dwell_online_basis_"
                             "pending）；显式候选接线时在线统计为实际"
                             "留痕")})
    elif d == "D2":
        raw.update({"q_in_out_confirmed_per_s": st.get("value"),
                    "note": "D2 保持 pending（未接入生产），不产出分值"})
    elif d == "D5":
        raw.update({"resultant_R": st.get("value"),
                    "note": "D5 保持 pending（未接入生产），不产出分值"})

    inmv = (sc or {}).get("score") if (sc and sc.get("missing") is False) \
        else None
    return {"dim": d,
            "state": state,
            "raw": raw,
            "local_eligible": local_ok,
            "local_eligible_reason": local_reason,
            "scoring_eligible": st.get("scoring_eligible"),
            "scoring_eligible_note": ("adapter 原始层资格留痕，不等同最终"
                                      "评分资格（V_score）"),
            "raw_gate_eligible": d in (out.get("raw_valid_set") or []),
            "final_scoring_eligible": d in (out.get("V_score") or []),
            "is_critical": d in (out.get("critical") or []),
            "inmv": inmv,
            "normalization": copy.deepcopy((sc or {}).get("snapshot")),
            "reasons": {"applicability": app_reason,
                        "quality": qual_reason,
                        "normalization": norm_reason}}


# =========================================================================
# 只读组装（独立组装入口：限可信执行上下文，含完整一致性核验）
# =========================================================================
def assemble_explanation(*, joint, loaded, integration_out, m5_result,
                         m6_result, revision, generated_at,
                         gating_params=None, allow_d7_candidate=False,
                         window_index=None):
    """M7 候选解释结果只读组装（schema `csi-result-candidate/0.2`）。

    入参为同一次真实窗口链路的产物（trusted_consume → integrate_window
    → aggregate_candidate → LevelTracker.consume）；本入口对中间结果做
    一致性核验（同源身份、配置绑定、两键快照绑定、跨层证据一致、有限
    数值），任何不符显式 ExplainError，不生成伪造窗口载荷。数值一律
    透传实际产物精度，不二次舍入、不重算权重、不重跑等级确认。
    """
    rev = _strict_positive_int("revision", revision)
    gen = _strict_unix_time("generated_at", generated_at)
    if not isinstance(allow_d7_candidate, bool):
        raise ExplainError("allow_d7_candidate 须为严格布尔（普通入口"
                           "False 保守 pending / 显式候选接线 True）")
    reasons = _verify_inputs(joint=joint, loaded=loaded,
                             out=integration_out, m5_result=m5_result,
                             m6_result=m6_result)
    if reasons:
        raise ExplainError("；".join(reasons))

    out = integration_out
    joint = copy.deepcopy(joint)      # 输出与输入隔离
    meta = joint.get("meta") or {}
    echo = out.get("identity_echo") or {}
    ident = echo.get("identity") or {}
    zone = ident.get("zone_id")
    win = copy.deepcopy(out.get("window"))
    if not isinstance(win, dict):
        # M2 提前出口（region_config_missing/config_invalid）不携带窗口
        # 快照：窗口身份取自实际动态窗口产物（请求索引须显式提供）
        if isinstance(window_index, bool) \
                or not isinstance(window_index, int):
            raise ExplainError("window_index_invalid: M2 提前出口缺失窗口"
                               "快照，须显式提供请求窗口索引（严格整数）")
        dyn = (joint.get("dynamic_digest") or {}).get("windows") or []
        if not (0 <= window_index < len(dyn)):
            raise ExplainError(f"window_index_out_of_range: {window_index}"
                               f"（实际窗口范围 0..{len(dyn) - 1}）")
        dw0 = dyn[window_index]
        win = {"index": window_index,
               "frame_start": dw0.get("frame_start"),
               "frame_end": dw0.get("frame_end")}
    idx, fs, fe = win["index"], win["frame_start"], win["frame_end"]
    fps = _strict_finite("fps", meta.get("fps"), lo=1e-9)
    gating = copy.deepcopy(out.get("gating"))
    snap = copy.deepcopy(out.get("indicator_states_snapshot"))
    ameta = copy.deepcopy(out.get("adapter_meta"))
    fq = copy.deepcopy(out.get("final_qualification") or {})
    scores = copy.deepcopy(out.get("scores"))
    agg = copy.deepcopy(m5_result)
    lv = copy.deepcopy(m6_result)

    # ---- 身份与时间（时间身份沿用已会签口径：视频相对 + Unix 生成）------
    frame_status = loaded.get("frame_status") or {}
    last_valid = max((f for f, st in frame_status.items()
                      if st == "valid" and fs <= f <= fe), default=None)
    # last_valid 仅来自本窗口实际有效观测；缺失为 null，禁止复制末帧
    window_id = {"index": idx, "revision": rev,
                 "frame_start": fs, "frame_end": fe,
                 "start_ts": fs / fps, "end_ts": fe / fps,
                 "last_valid_frame": last_valid,
                 "last_valid_ts": None if last_valid is None
                 else last_valid / fps}
    wc = copy.deepcopy(out.get("window_config"))

    # ---- 窗口质量（adapter 未执行出口回退实际动态窗口产物）---------------
    if ameta is not None:
        qwin = ameta.get("window") or {}
        qcal = copy.deepcopy(ameta.get("calibration"))
    else:
        dw = ((joint.get("dynamic_digest") or {}).get("windows")
              or [])[idx]
        qwin = {"usable": dw.get("usable"),
                "valid_frame_coverage": dw.get("coverage")}
        qcal = copy.deepcopy(dw.get("calibration"))
    usable = qwin.get("usable")
    cal_valid = (qcal or {}).get("valid")

    # ---- 五态分列 ---------------------------------------------------------
    raw_gate = out.get("raw_gate_state")
    eligible = fq.get("candidate_scoring_eligible")
    if eligible is True:
        final_qual = "candidate_met"
    elif raw_gate == "fault":
        final_qual = "not_evaluable"
    elif ameta is None or usable is not True or cal_valid is not True:
        # 质量不可证/标定无效/窗口不可用：质量层不可评估
        final_qual = "not_evaluable"
    else:
        final_qual = "candidate_not_met"
    aggregate_state = agg.get("aggregate_state")
    evaluation_state = lv.get("evaluation_state")
    if raw_gate == "fault":
        status = "fault"
    elif aggregate_state == "aggregated" \
            and evaluation_state in _M6_CURRENT_STATES:
        status = "ok"
    else:
        status = "not_evaluable"

    # ---- 当前候选分值/等级发布规则（§B3）---------------------------------
    current_ok = aggregate_state == "aggregated" \
        and evaluation_state in _M6_CURRENT_STATES
    base_pub = agg.get("csi_base_candidate") if current_ok else None
    adj_pub = agg.get("csi_adjusted_candidate") if current_ok else None
    for tag, v in (("csi_base_candidate", base_pub),
                   ("csi_adjusted_candidate", adj_pub)):
        if v is not None:
            _strict_finite(tag, v, 0.0, 100.0)
    level_pub = lv.get("level_candidate") if current_ok else None
    confirmed_pub = lv.get("confirmed_level_candidate") if current_ok \
        else None

    # ---- 域集合（仅 D1–D7；D8 独立诊断）----------------------------------
    domain_sets = {"A": copy.deepcopy(out.get("applicable") or []),
                   "V": copy.deepcopy(out.get("raw_valid_set") or []),
                   "V_score": copy.deepcopy(out.get("V_score") or []),
                   "critical": copy.deepcopy(out.get("critical") or [])}
    for tag, s in domain_sets.items():
        if any(d not in cr.SCORING_DOMAINS for d in s):
            raise ExplainError(f"domain_sets.{tag} 含 D1–D7 以外成员"
                               "（D8 不得进入评分集合）")

    # ---- 逐域解释 ---------------------------------------------------------
    app_map = ((meta.get("csi_applicability") or {}).get(zone)) or {}
    not_ready = {e.get("domain"): e.get("reason")
                 for e in app_map.get("config_not_ready") or []}
    applicable = domain_sets["A"]
    metrics = [_domain_record(d, out=out, joint=joint, gating=gating,
                              applicable=applicable, not_ready=not_ready,
                              snap=snap, ameta=ameta, m5_result=agg)
               for d in cr.SCORING_DOMAINS]
    diagnostics = []
    if ameta is not None:
        d8 = copy.deepcopy(ameta.get("d8"))
        if isinstance(d8, dict):
            d8["dim"] = "D8"
            d8["note"] = ("D8 恒 diagnostic_only：不入 A/V/V_score，不参与"
                          " denominator 与任何聚合")
            diagnostics.append(d8)

    # ---- 机制 3 三层分列与经核验 human_review -----------------------------
    evidence_checked, hr_recommended, checks, hr_note = _verify_mechanism3(
        out, joint, agg, lv, win, ident)

    # ---- 机制 2 完整透传（未评估/未聚合不声称已施加约束）-------------------
    mechanism2 = copy.deepcopy(agg.get("mechanism2"))

    # ---- 静态配置身份（§B4 七项；scope 仍由 Web 服务端生成）----------------
    ref = copy.deepcopy(out.get("reference_config") or {})
    m2s = mechanism2.get("config_snapshot") or {}
    lv_cfg = lv.get("config_snapshot") or {}
    md_cfg = meta.get("main_direction_config") or {}
    d7o = (ameta or {}).get("d7_online")
    config_identity = {
        "roi_version": meta.get("roi_version"),
        "calibration": {"version": (meta.get("calibration") or {}).get(
                          "version"),
                      "sha256": (meta.get("calibration") or {}).get(
                          "sha256"),
                      "raw_version": (meta.get("calibration") or {}).get(
                          "raw_version")},
        "reference_config": ref,
        "gating_params": {"declared": copy.deepcopy(gating_params),
                          "effective": copy.deepcopy(
                              (ameta or {}).get("gating_params")),
                          "candidate_test_labeled": (
                              gating_params or {}).get(
                              "candidate_test_labeled")},
        "mechanism2": {"enabled": mechanism2.get("enabled") is True,
                       "config_version": mechanism2.get("config_version"),
                       "static_lines": {d: {"trigger_normalized_min":
                                            l.get("trigger_normalized_min"),
                                            "floor": l.get("floor")}
                                        for d, l in (m2s.get("lines")
                                                     or {}).items()
                                        if isinstance(l, dict)}
                       if mechanism2.get("enabled") is True else None},
        "level_config": {"config_version": lv_cfg.get(
                             "level_config_version"),
                         "caution_min": lv_cfg.get("caution_min"),
                         "high_min": lv_cfg.get("high_min"),
                         "confirm_windows": lv_cfg.get("confirm_windows")},
        "d6_direction": {"direction_config_digest":
                         wi.direction_config_digest(joint, zone),
                         "main_direction_version": (md_cfg.get("versions")
                                                    or {}).get(zone),
                         "note": copy.deepcopy(out.get("d6_note"))},
        "d7_candidate": {"allow_d7_candidate": allow_d7_candidate,
                         "stats_config_version": (d7o or {}).get(
                             "config_version") if isinstance(d7o, dict)
                         else None},
        "window_config": wc,
        "rules_config_version": out.get("rules_config_version"),
        "integration_version": out.get("integration_version"),
        "scope_note": ("scope 仍由 Web 服务端生成；本摘要为候选扩展载荷"
                       "附加静态身份，不改变已会签 scope 三项配置身份"
                       "（config_version/rules_config_version/"
                       "window_config）定义"),
    }

    # ---- 组装结果（数据身份固定块严格沿用已会签 Web v0.3 字段）-----------
    result = {
        "schema_version": EXPLAIN_SCHEMA_VERSION,
        "contract_version": EXPLAIN_CONTRACT_VERSION,
        "explain_module_version": EXPLAIN_MODULE_VERSION,
        "status": status,
        "data_origin": "synthetic",
        "run_mode": "replay",
        "purpose": "candidate",
        "formal_scoring_permitted": False,
        "candidate_only": True,
        "csi": None,
        "level": None,
        "csi_null_reason": "formal_scoring_pending_signoff",
        "session_id": meta.get("session_id"),
        "zone_id": zone,
        "window_id": window_id,
        "time_basis": "video_relative",
        "generated_at": gen,
        "fps": fps,
        "window_length": fe - fs + 1,
        "step_frames": wc.get("step_frames"),
        "window_config": wc,
        "rules_config_version": out.get("rules_config_version"),
        "integration_version": out.get("integration_version"),
        "aggregation_rule_version": agg.get("aggregation_rule_version"),
        "level_rule_module_version": lv_cfg.get("level_rule_module_version"),
        "raw_gate_state": raw_gate,
        "final_qualification": final_qual,
        "aggregate_state": aggregate_state,
        "evaluation_state": evaluation_state,
        "status_note": ("ok=实际候选评估完成（含合法 partial 与等级 "
                        "pending）；not_evaluable=质量/关键域/最终资格不足；"
                        "fault=实际系统或结果异常；no_data 由服务侧识别"
                        "（M7 不伪造窗口身份）"),
        "candidate_qualification": {
            "candidate_scoring_eligible": fq.get(
                "candidate_scoring_eligible"),
            "min_valid_domains": fq.get("min_valid_domains"),
            "reasons": copy.deepcopy(fq.get("reasons") or []),
            "note": fq.get("note")},
        "domain_sets": domain_sets,
        "domain_sets_note": ("真实空集合（[]，确无成员）≠ null（未评估/"
                             "不可得）≠ debug 留痕；D8 独立诊断不进入"
                             "评分集合"),
        "metrics": metrics,
        "diagnostics": diagnostics,
        "aggregation": {
            "aggregate_state": aggregate_state,
            "csi_base_candidate": base_pub,
            "base_unrounded": agg.get("base_unrounded") if current_ok
            else None,
            "csi_adjusted_candidate": adj_pub,
            "participants": copy.deepcopy(agg.get("participants")),
            "weights": copy.deepcopy(
                (agg.get("weights_snapshot") or {}).get("weights")),
            "normalized_weights": copy.deepcopy(
                (agg.get("weights_snapshot") or {}).get(
                    "normalized_weights")),
            "denominator": agg.get("denominator"),
            "publish_rule": ("仅可信 M5 聚合（aggregated）且 M6 当前有效"
                           "（evaluated/idempotent_replay）同时成立才发布"
                           "当前候选分值；M6 rejected/interrupted/"
                           "not_evaluable 或旧窗结果一律 null（历史单列）；"
                           "未舍入值直传，不二次舍入")},
        "level_block": {
            "level_candidate": level_pub,
            "confirmed_level_candidate": confirmed_pub,
            "confirmation": copy.deepcopy(lv.get("confirmation")),
            "last_known_level": copy.deepcopy(lv.get("last_known_level")),
            "degraded": lv.get("degraded"),
            "window_end_s": lv.get("window_end_s"),
            "rejection_reasons": copy.deepcopy(lv.get("rejection_reasons")
                                               or []),
            "tracker_state_unchanged": lv.get("tracker_state_unchanged"),
            "human_review_note": copy.deepcopy(lv.get("human_review_note")),
            "mechanism2": mechanism2},
        "mechanism3": {
            "fired": copy.deepcopy(((gating or {}).get("trigger_evidence")
                                    or {}).get("mechanism3")),
            "density_hint": copy.deepcopy((gating or {}).get(
                "density_hint")),
            "note": ("三层分列：M4 fired（触发证据）/ M4 density_hint"
                     "（未产生保持 null）/ M7 human_review（经核验表达）；"
                     "M7 不重新生成密度触发证据")} ,
        "human_review": {
            "evidence_checked": evidence_checked,
            "recommended": hr_recommended,
            "note": hr_note,
            "verification": checks,
            "level_confirmation_recommended":
                lv.get("human_review_recommended") is True,
            "level_confirmation_note": ("普通 M6 候选等级人工确认建议单独"
                                        "表达（来源 M6 human_review_"
                                        "recommended 严格布尔，语义=已确认且"
                                        "非拒绝），与机制 3 即时提示分列"),
            "policy_note": ("禁止直接提升 debug_evidence；禁止从候选综合"
                            "分值或 high 等级反向生成异常提示；不生成"
                            "人流管理处置建议")},
        "quality": {
            "usable": usable,
            "valid_frame_coverage": qwin.get("valid_frame_coverage"),
            "calibration": qcal,
            "det_coverage": "N/A",
            "det_coverage_semantics": ("无人工 GT，口径不可用（非 null 非"
                                       "数）；n_excluded_pairs 等排除留痕"
                                       "计数未生产，保持 PENDING 不伪造"),
            "track_obs_to_det_ratio": (joint.get("ratio") or {}).get(
                "track_obs_to_det_ratio"),
            "track_obs_to_det_ratio_semantics": "observation_ratio_not_"
                                                "recall"},
        "config_identity": config_identity,
        "pending_fields": ["n_excluded_pairs（未生产，禁止填造）",
                           "det_coverage 生产值（当前 N/A 语义）",
                           "D2/D5 生产分值（保持 pending）",
                           "D7 正式接线（候选 debug 入口以外）",
                           "D8 评分（恒 diagnostic_only）",
                           "B2 型机制 3 提示发布策略（待会签）",
                           "scope 生成（Web 服务端职责）"],
    }
    try:
        json.dumps(result, sort_keys=True, ensure_ascii=False,
                   allow_nan=False)
    except (TypeError, ValueError) as e:
        raise ExplainError(f"output_not_serializable: M7 输出含非法/非有限"
                           f"内容（{e}），拒绝发布（不转发污染内容）")
    return result


# =========================================================================
# 可信薄编排入口（封闭执行上下文：静态配置身份 + 单跟踪器绑定）
# =========================================================================
class ExplainContext:
    """M7 可信调用上下文（handoff v3.36 授权 §四）。

    绑定完整静态配置身份（可信显式配置：等级配置 / 机制 2 静态下限 /
    预期门槛 / 门控参数 / D7 候选开关）与**一个** M6 LevelTracker：
    - 每次 consume 实际执行 trusted_consume → integrate_window →
      aggregate_candidate → tracker.consume → assemble_explanation，
      保留同一次真实集成、聚合、确认执行结果；M6 每个窗口仅消费一次
      （本入口每窗单次调用，同窗修订经 M6 幂等重放不重复计数）；
    - 首次成功消费后静态配置身份固化；后续消费身份不符**先验拒绝**
      （在任何有状态消费之前），要求调用方按新配置实例化独立上下文/
      跟踪器——禁止跨配置继承确认计数（不为此修改已验收 M6，M6 自身
      作用域对账保持生效）；
    - revision / generated_at 由可信调用侧显式提供，先严格校验再进入
      有状态消费；集成拒绝（身份错配等）显式 ExplainError，
      不生成伪造窗口载荷。

    线程/进程安全：同实例串行使用（M6 跟踪器为有状态模块）。
    """

    def __init__(self, level_config, *, mech2_floors=None,
                 expected_min_valid_domains=None, gating_params=None,
                 allow_d7_candidate=False):
        if not isinstance(allow_d7_candidate, bool):
            raise ExplainError("allow_d7_candidate 候选开关仅严格布尔"
                               " True/False 有效（拒绝字符串/整数等非法"
                               "类型）")
        self._cfg_norm = m6.validate_level_config(level_config)
        self._floors = copy.deepcopy(mech2_floors)
        self._mvd = expected_min_valid_domains
        self._gating_params = copy.deepcopy(gating_params)
        self._allow_d7 = allow_d7_candidate
        self._tracker = m6.LevelTracker(dict(self._cfg_norm))
        self._identity_key = None

    @property
    def tracker(self):
        """只读暴露底层 M6 跟踪器（测试/诊断用；消费仍须经 consume，
        保证单次消费纪律与身份绑定）。"""
        return self._tracker

    def consume(self, *, model_dir, zone, window_index, identity,
                references, revision, generated_at,
                current_scopes=None, domain_context=None, zones_path=None,
                calib_path=None, coverage_min=0.8, window_frames=300,
                step_frames=300, zone_cfgs=None, min_samples=None):
        """消费单窗口（可信编排：见类文档）。返回 M7 候选解释结果
        （JSON allow_nan=False 可序列化；正式字段恒 null）。"""
        # ---- 0) revision / generated_at 先验校验（有状态消费之前）------
        rev = _strict_positive_int("revision", revision)
        gen = _strict_unix_time("generated_at", generated_at)

        # ---- 1) 可信构造（trusted_consume 实际构造 joint/loaded）-------
        loaded, joint = wi.trusted_consume(
            model_dir, zones_path=zones_path, calib_path=calib_path,
            coverage_min=coverage_min, window_frames=window_frames,
            step_frames=step_frames, zone_cfgs=zone_cfgs,
            min_samples=min_samples)

        # ---- 2) 真实窗口集成（身份核验 → adapter → M4 → M3 → 资格复核）--
        out = wi.integrate_window(
            joint=joint, loaded=loaded, zone=zone,
            window_index=window_index, identity=identity,
            references=references, current_scopes=current_scopes,
            domain_context=domain_context,
            allow_d7_candidate=self._allow_d7,
            gating_params=self._gating_params)
        if out.get("integration_state") == "rejected":
            raise ExplainError("integration_rejected: " + "；".join(
                out.get("rejection_reasons") or ["未知原因"])
                + "（保守拒绝，不生成伪造窗口载荷）")

        # ---- 3) 静态配置身份绑定核验（任何有状态消费之前）----------------
        core = _static_identity_core(
            joint=joint, out=out, gating_params=self._gating_params,
            mech2_floors=self._floors, level_config=self._cfg_norm,
            allow_d7=self._allow_d7)
        key = _canonical(core)
        if self._identity_key is None:
            self._identity_key = key
        elif key != self._identity_key:
            raise ExplainError("static_config_changed: 本次调用静态配置"
                               "身份与上下文首次绑定不符（ROI/标定/参考"
                               "配置版本或内容摘要/门控参数/机制 2 静态"
                               "下限/M6 等级配置/D7 候选开关/窗口配置或"
                               "规则版本之一变化）——禁止跨配置继承确认"
                               "计数；请按新配置实例化独立 ExplainContext/"
                               "跟踪器（M6 跟踪器状态未被改变）")

        # ---- 4) 消费前一致性预核验（避免消费后才发现矛盾）--------------
        pre = _verify_inputs(joint=joint, loaded=loaded, out=out,
                             m5_result=None, m6_result=None)
        if pre:
            raise ExplainError("；".join(pre))

        # ---- 5) 实际聚合（可信显式配置透传，不重算）----------------------
        agg = m5.aggregate_candidate(
            copy.deepcopy(out), mech2_floors=copy.deepcopy(self._floors),
            expected_min_valid_domains=self._mvd)

        # ---- 6) M6 有状态消费（每窗口仅一次；同窗修订不重复计数）--------
        lv = self._tracker.consume(
            copy.deepcopy(out), agg, mech2_floors=copy.deepcopy(
                self._floors),
            expected_min_valid_domains=self._mvd)

        # ---- 7) M7 只读组装（含跨层一致性核验与出口守卫）----------------
        return assemble_explanation(
            joint=joint, loaded=loaded, integration_out=out,
            m5_result=agg, m6_result=lv, revision=rev, generated_at=gen,
            gating_params=self._gating_params,
            allow_d7_candidate=self._allow_d7, window_index=window_index)
