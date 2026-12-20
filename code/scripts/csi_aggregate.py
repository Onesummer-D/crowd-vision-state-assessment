# -*- coding: utf-8 -*-
"""CSI 候选综合评分模块（M5，handoff v3.22 正式授权限定实施）。

只读消费 csi_window_integration.integrate_window 实际输出（v0.4，M1→M2
→M4→M3→M5 单向流），**不得**凭 raw_gate_state=computable 或调用方自报
资格布尔值直接聚合：

P0.1 同源结果消费与最终资格复核
  - integration_state / raw_gate_state / output_state 合法且一致；
  - V_score ⊆ V(M4 原始 valid_set) ⊆ A(applicable) ⊆ 评分域，
    Critical ⊆ A，集合元素唯一且域编号合法；
  - 所有关键域进入 V_score，|V_score| ≥ min_valid_domains（沿用共享
    配置，当前候选硬性下限 4，不允许降低）；
  - V_score 与 M3 实际评分结果（scores 逐域）、归一化快照参考版本、
    参考配置及窗口身份一致（旧窗口/错配集合/伪造资格结构化拒绝）；
  - 参与分值全部为有限 0–100 实数，严格拒绝布尔、NaN/Inf、不可表示
    超大整数与越界值；
  - D2/D5 保持 pending、D8 保持 diagnostic_only、D7 仅经 #28 已验收
    显式候选入口（V_score 中 D7 只可能来自该入口）——M5 不恢复资格；
  - 任何关键域缺失、有效域不足、身份矛盾、集成拒绝或全局质量故障
    → 不产出候选综合分值（机制 1 优先）。

P0.2 候选综合聚合（已签认等权候选方案）
  CSI_base = Σ(wᵢ × zᵢ) / Σwᵢ，求和范围仅 V_score；缺失域不补 0、
  不参与分母；D3 成分合成后只占一个评分域。保留参与域与原始候选分
  值、实际/归一化权重、实际分母、未舍入基础分值、同源窗口与参考配置
  快照、聚合规则版本与不可聚合原因。权重结构预留配置能力，本轮仅验
  收等权方案，不引入 AHP 或其他权重方法。

P0.3 机制 2 候选下限（默认关闭）
  CSI_adjusted = max(CSI_base, 所有适用触发下限)。仅允许在明确标注的
  合成候选测试入口（独立版本化配置 candidate_test_labeled 严格 True）
  启用归一化关键域候选触发线及下限：**仅 V_score ∩ Critical 中的可靠
  关键指标可触发**（非关键域候选线明确标注不适用、不得触发；D2/D5
  pending、D8 diagnostic_only 禁止配置）；阈值等号语义显式约定为 ≥；
  多个触发全部记录并取最大适用下限；基础与约束后分值分别保留；原始单
  位证据与归一化证据独立记录。共享 min_valid_domains 仅在
  final_qualification 留痕（来源为上游共享配置，本模块不声称独立重算
  原始配置）；受信任调用侧可经 expected_min_valid_domains 提供显式预
  期门槛对账（默认与当前候选 4 一致，合法提高应可复现）。机制 3 仅
  透传既有可靠证据，不根据候选综合分值自行产生管理提示，不实施等级
  确认（M6）；不将 M4 首个触发证据冒充完整多触发证据。

输出边界：候选综合分值仅使用独立字段 csi_base_candidate /
csi_adjusted_candidate，不覆盖现有正式结果字段；所有入口 csi=null、
level=null、formal_scoring_permitted=false、candidate_only=true。

M6（等级确认/持续确认）与 M7（可解释输出）PENDING，见输出
m6_m7_pending。
"""
import copy
import json
import math

import csi_rules as cr

# ---- 聚合规则版本（留痕，随配置变更升级）--------------------------------
AGGREGATE_VERSION = "csi-aggregate-v1"

# 当前候选最终有效域数硬性下限（与 #28 集成共享口径，不允许降低）
CANDIDATE_MIN_VALID_DOMAINS = 4

_GATE_STATES = ("computable", "partial", "unavailable", "fault")
_SCORABLE_STATES = ("computable", "partial")
_PENDING_DOMAINS = ("D2", "D5")     # 保持 pending，禁止参与
_DIAGNOSTIC_DOMAINS = ("D8",)       # diagnostic_only，禁止参与


def _strict_num(name, v, lo=None, hi=None):
    """严格实数：拒绝布尔、非数值、NaN/Inf、不可表示超大整数与
    越界值。返回 float；非法抛 ValueError。"""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ValueError(f"{name}={v!r} 非法（须为实数，拒绝布尔/非数值）")
    try:
        f = float(v)
    except OverflowError:
        raise ValueError(f"{name}={v!r} 超出浮点表示范围，结构化拒绝")
    if not math.isfinite(f):
        raise ValueError(f"{name}={v!r} 非有限值（拒绝 NaN/Inf）")
    if lo is not None and f < lo:
        raise ValueError(f"{name}={v!r} 越界（须 ≥ {lo}）")
    if hi is not None and f > hi:
        raise ValueError(f"{name}={v!r} 越界（须 ≤ {hi}）")
    return f


def _strict_positive_int(name, v, floor=1):
    """合法正整数：拒绝布尔、非整数、NaN/inf 与 <floor（不静默截断）。"""
    if isinstance(v, bool):
        raise ValueError(f"{name}={v!r} 非法（须为正整数，拒绝布尔）")
    if isinstance(v, int):
        n = v
    elif isinstance(v, float):
        if not (math.isfinite(v) and v.is_integer()):
            raise ValueError(f"{name}={v!r} 非法（须为正整数，拒绝截断）")
        n = int(v)
    else:
        raise ValueError(f"{name}={v!r} 非法（须为正整数）")
    if n < floor:
        raise ValueError(f"{name}={v!r} 非法（须 ≥ {floor}）")
    return n


def _domain_list(name, value, allow_empty):
    """集合结构硬校验：须为列表、成员为合法评分域（非空字符串）、
    元素唯一（拒绝重复域）。返回列表副本。"""
    if not isinstance(value, list):
        raise ValueError(f"{name} 须为列表，实际 {type(value).__name__}")
    if not value and not allow_empty:
        raise ValueError(f"{name} 为空集合（该上下文不允许空）")
    seen = set()
    for d in value:
        if not isinstance(d, str) or d not in cr.SCORING_DOMAINS:
            raise ValueError(f"{name} 含非法域 {d!r}（须 ∈ 评分域 "
                             f"{cr.SCORING_DOMAINS}）")
        if d in seen:
            raise ValueError(f"{name} 含重复域 {d!r}")
        seen.add(d)
    return list(value)


def _validate_floors(mech2_floors):
    """机制 2 候选下限配置结构校验（默认 None=关闭）。

    仅允许明确标注的合成候选测试入口：candidate_test_labeled 须为严格
    True；独立版本化（config_version 非空串）；下限结构
    {域: {"trigger_normalized_min": t, "floor": f}}，t/f 为 [0,100] 有限
    实数（拒绝布尔/NaN/Inf/超大整数）；D8 诊断域与未定义域显式拒绝。
    非法一律 ValueError（显式拒绝，不静默忽略）。"""
    if mech2_floors is None:
        return None
    if not isinstance(mech2_floors, dict):
        raise ValueError("mech2_floors 须为字典或 None")
    if mech2_floors.get("candidate_test_labeled") is not True:
        raise ValueError("机制 2 候选下限仅在 candidate_test_labeled 严格 "
                         "True 的明确标注合成候选测试入口启用（默认关闭）")
    version = mech2_floors.get("config_version")
    if not isinstance(version, str) or not version.strip():
        raise ValueError("mech2_floors.config_version 必须为非空字符串"
                         "（独立版本化留痕）")
    floors = mech2_floors.get("floors")
    if not isinstance(floors, dict):
        raise ValueError("mech2_floors.floors 须为字典")
    norm = {}
    for d, line in floors.items():
        if d not in cr.SCORING_DOMAINS:
            raise ValueError(f"mech2_floors 含未定义域 {d!r}")
        if d in _DIAGNOSTIC_DOMAINS:
            raise ValueError(f"mech2_floors 含诊断域 {d!r}"
                             "（D8 diagnostic_only，禁止参与）")
        if d in _PENDING_DOMAINS:
            raise ValueError(f"mech2_floors 含 pending 域 {d!r}"
                             "（D2/D5 保持 pending，禁止配置机制 2 候选"
                             "下限）")
        if not isinstance(line, dict):
            raise ValueError(f"mech2_floors[{d!r}] 须为字典")
        t = _strict_num(f"mech2_floors[{d}].trigger_normalized_min",
                        line.get("trigger_normalized_min"), 0.0, 100.0)
        f = _strict_num(f"mech2_floors[{d}].floor",
                        line.get("floor"), 0.0, 100.0)
        norm[d] = {"trigger_normalized_min": t, "floor": f}
    return {"config_version": version, "floors": norm}


def _base_out():
    return {"aggregate_state": "not_aggregated",
            "aggregation_rule_version": AGGREGATE_VERSION,
            "csi_base_candidate": None,
            "csi_adjusted_candidate": None,
            "not_aggregated_reasons": [],
            "participants": [],
            "critical": [],
            "final_qualification": None,
            "denominator": 0,
            "weights_snapshot": {"scheme": "equal（已签认候选基线，权重"
                                           "结构预留配置能力，本轮仅等权）",
                                 "weights": {},
                                 "normalized_weights": {}},
            "mechanism2": {"enabled": False, "config_version": None,
                           "rule": "CSI_adjusted = max(CSI_base, 各适用触发"
                                   "下限)；仅 V_score ∩ Critical 可靠关键"
                                   "指标可触发；阈值等号语义 ≥；多触发全部"
                                   "记录取最大适用下限",
                           "triggers": [], "not_applicable": [],
                           "applied_floor": None,
                           "constraint_applied": False,
                           "config_snapshot": None},
            "existing_evidence": None,
            "window": None, "identity_echo": None, "reference_config": None,
            "integration_version": None,
            "rules_config_version": None,
            "candidate_only": True,
            "formal_scoring_permitted": False,
            "csi": None, "level": None,
            "m6_m7_pending": [
                "M6 等级确认与持续确认（3-out-of-3 候选/恢复逻辑，待授权）",
                "M7 可解释输出（待授权）",
                "机制 3 管理提示不根据候选综合分值自行产生（本轮仅透传"
                "既有可靠证据）"]}


def _qualification_recheck(out, expected_mvd):
    """P0.1 同源复核 + 限定 B 交叉对账：返回 (ok, reasons, context)。

    仅接受 integrate_window 实际输出（integration_state=integrated）；
    任何关键域缺失、有效域不足、身份矛盾、集成拒绝或全局质量故障均
    不得产生候选综合分值。复核条件全部由本模块从输出结构重算，不凭
    调用方自报资格布尔值放行（final_qualification 布尔仅作一致性对账，
    且必须与实际重算一致）。交叉对账（限定 B）：顶层 critical / raw gate
    / V_score 不得与实际 gating、M3 结果矛盾——禁止修改顶层字段绕过
    实际 M4/M3 结果。共享 min_valid_domains 仅在 final_qualification
    留痕（来源为上游共享配置，本模块不声称独立重算原始配置），与受
    信任调用侧显式预期门槛 expected_mvd 对账。"""
    reasons = []
    ctx = {}

    def _bad(msg):
        reasons.append(msg)

    if not isinstance(out, dict):
        return False, ["integration_output_invalid: 输入须为字典"
                       "（integrate_window 实际输出）"], ctx
    if out.get("integration_state") != "integrated":
        _bad(f"integration_not_integrated: integration_state="
             f"{out.get('integration_state')!r}（仅消费实际集成成功输出；"
             "集成拒绝不得聚合）")
    raw = out.get("raw_gate_state")
    state = out.get("output_state")
    if raw not in _GATE_STATES or state not in _GATE_STATES:
        _bad(f"raw_gate_state_invalid: raw={raw!r}/state={state!r}"
             f"（须 ∈ {_GATE_STATES}）")
    elif raw != state:
        _bad(f"gate_state_inconsistent: raw_gate_state={raw!r} 与 "
             f"output_state={state!r} 不一致")
    if state not in _SCORABLE_STATES:
        _bad(f"raw_gate_not_scorable: {state!r}（全局质量故障/不可用，"
             "机制 1 优先，禁止产出候选综合分值）")
    if out.get("candidate_only") is not True:
        _bad("candidate_only_contract: candidate_only 须为严格 True")
    if out.get("formal_scoring_permitted") is not False:
        _bad("formal_contract: formal_scoring_permitted 须为严格 False")
    if out.get("csi") is not None or out.get("level") is not None:
        _bad("formal_output_leak: csi/level 须为 None（候选入口不得产出"
             "正式结果字段）")

    # ---- 集合结构（V_score ⊆ V ⊆ A，Critical ⊆ A，唯一性/合法性）------
    try:
        applicable = _domain_list("applicable", out.get("applicable"),
                                  allow_empty=False)
        raw_v = _domain_list("raw_valid_set", out.get("raw_valid_set"),
                             allow_empty=True)
        v_score = _domain_list("V_score", out.get("V_score"),
                               allow_empty=True)
        critical = _domain_list("critical", out.get("critical"),
                                allow_empty=True)
    except ValueError as e:
        _bad(f"set_structure_invalid: {e}")
        return False, reasons, ctx
    if not set(critical) <= set(applicable):
        _bad("critical_not_subset_of_applicable: Critical ⊄ A")
    if not set(raw_v) <= set(applicable):
        _bad("valid_set_not_subset_of_applicable: V ⊄ A")
    if not set(v_score) <= set(raw_v):
        _bad("v_score_not_subset_of_valid_set: V_score ⊄ V（错配集合，"
             "不得聚合）")
    bad_pending = [d for d in _PENDING_DOMAINS if d in v_score] + \
        [d for d in _DIAGNOSTIC_DOMAINS if d in v_score]
    if bad_pending:
        _bad(f"pending_or_diagnostic_in_v_score: {bad_pending}（D2/D5 "
             "保持 pending、D8 diagnostic_only，禁止参与候选聚合）")

    # ---- 窗口/身份/参考配置一致性（旧窗口与伪造资格反例）--------------
    window = out.get("window")
    if not isinstance(window, dict) \
            or isinstance(window.get("frame_start"), bool) \
            or not isinstance(window.get("frame_start"), int) \
            or isinstance(window.get("frame_end"), bool) \
            or not isinstance(window.get("frame_end"), int) \
            or isinstance(window.get("index"), bool) \
            or not isinstance(window.get("index"), int) \
            or window["frame_start"] > window["frame_end"]:
        _bad(f"window_identity_invalid: window={window!r}（帧区间/索引"
             "非法，旧窗口结果不得聚合）")
        window = None
    echo = out.get("identity_echo")
    if not isinstance(echo, dict) \
            or not isinstance(echo.get("zone_id"), str) \
            or not echo.get("zone_id") \
            or isinstance(echo.get("window_index"), bool) \
            or not isinstance(echo.get("window_index"), int):
        _bad(f"identity_echo_invalid: {echo!r}（身份回声缺失/非法）")
        echo = None
    if window is not None and echo is not None \
            and echo["window_index"] != window["index"]:
        _bad(f"window_echo_mismatch: 身份回声窗口 {echo['window_index']} "
             f"与输出窗口 {window['index']} 不一致（旧窗口/错配窗口结果）")
    ref = out.get("reference_config")
    if not isinstance(ref, dict) \
            or not isinstance(ref.get("config_version"), str) \
            or not ref.get("config_version") \
            or not isinstance(ref.get("digest"), str) \
            or not ref.get("digest"):
        _bad(f"reference_config_invalid: {ref!r}（参考配置快照缺失/非法）")
        ref = None

    # ---- 限定 B1：嵌套身份与参考身份交叉对账（完整窗口帧边界/窗口配置/
    # 时间基/参考版本与内容摘要，帧号及索引严格非负整数）--------------
    ident = echo.get("identity") if isinstance(echo, dict) else None
    if not isinstance(ident, dict):
        _bad("identity_nested_invalid: identity_echo.identity 缺失/非法"
             "（嵌套区域身份不得缺失）")
        ident = None
    else:
        if not isinstance(ident.get("session_id"), str) \
                or not ident.get("session_id"):
            _bad("identity_session_invalid: 嵌套身份 session_id 缺失/非法")
        if ident.get("zone_id") != (echo or {}).get("zone_id"):
            _bad("identity_zone_mismatch: 嵌套身份 zone_id 与身份回声"
                 "不一致（嵌套区域身份错配）")
        iw = ident.get("window")
        if not isinstance(iw, dict) \
                or isinstance(iw.get("index"), bool) \
                or not isinstance(iw.get("index"), int) \
                or isinstance(iw.get("frame_start"), bool) \
                or not isinstance(iw.get("frame_start"), int) \
                or isinstance(iw.get("frame_end"), bool) \
                or not isinstance(iw.get("frame_end"), int) \
                or iw["index"] < 0 or iw["frame_start"] < 0 \
                or iw["frame_end"] < iw["frame_start"]:
            _bad(f"identity_window_invalid: 嵌套身份完整窗口 {iw!r} 非法"
                 "（索引/帧号须为严格非负整数）")
        elif window is not None and (
                iw["index"] != window["index"]
                or iw["frame_start"] != window["frame_start"]
                or iw["frame_end"] != window["frame_end"]):
            _bad("identity_window_mismatch: 嵌套身份完整窗口帧边界与顶层"
                 "窗口不一致（旧窗口/错配窗口结果不得聚合）")
        wc_top = out.get("window_config")
        if not isinstance(wc_top, dict) or not wc_top:
            _bad("window_config_invalid: 共享窗口配置快照缺失/非法")
            wc_top = None
        if ident.get("window_config") != wc_top:
            _bad("window_config_mismatch: 嵌套身份窗口配置与顶层快照"
                 "不一致（共享配置一致性对账失败）")
        tb_top = out.get("time_base")
        if not tb_top or not isinstance(tb_top, (str, dict)):
            _bad("time_base_invalid: 时间基快照缺失/非法")
            tb_top = None
        if ident.get("time_base") != tb_top:
            _bad("time_base_mismatch: 嵌套身份时间基与顶层快照不一致")
        if not isinstance(ident.get("reference_config_version"), str) \
                or not ident.get("reference_config_version"):
            _bad("identity_ref_version_invalid: 嵌套身份参考配置版本留痕"
                 "缺失/非法")
        elif ref is not None \
                and ident["reference_config_version"] != \
                ref.get("config_version"):
            _bad("identity_ref_version_mismatch: 嵌套身份参考配置版本与"
                 "顶层参考快照不一致（错配参考配置）")
        if not isinstance(ident.get("reference_config_digest"), str) \
                or not ident.get("reference_config_digest"):
            _bad("identity_ref_digest_invalid: 嵌套身份参考配置内容摘要"
                 "缺失/非法")
        elif ref is not None \
                and ident["reference_config_digest"] != ref.get("digest"):
            _bad("identity_ref_digest_mismatch: 嵌套身份参考配置内容摘要"
                 "与顶层参考快照不一致（同版本不同内容不得复用）")

    # ---- 限定 B2：实际 gating 与顶层集合/状态交叉对账（禁止修改顶层
    # critical/raw gate 绕过实际 M4 结果）------------------------------
    gating = out.get("gating")
    if not isinstance(gating, dict):
        _bad("gating_invalid: gating 缺失或非字典（实际 M4 结果）")
        gating = None
    else:
        if gating.get("output_state") != state:
            _bad(f"gating_state_mismatch: 实际 gating.output_state="
                 f"{gating.get('output_state')!r} 与顶层 {state!r} 不一致"
                 "（禁止修改顶层状态绕过实际 M4 结果）")
        for gkey, gval in (("applicable", applicable),
                           ("valid_set", raw_v),
                           ("critical", critical)):
            gv = gating.get(gkey)
            if not isinstance(gv, list) or gv != gval:
                _bad(f"gating_{gkey}_mismatch: 实际 gating.{gkey} 与顶层"
                     f" 不一致（禁止修改顶层集合绕过实际 M4/M3 结果）")

    # ---- M3 实际评分结果一致性（逐域分值 + 归一化快照版本对账）----------
    m3 = out.get("scores")
    version = None
    participants = []
    if not isinstance(m3, dict):
        _bad("scores_invalid: scores 缺失或非字典（M3 实际评分结果）")
    else:
        if m3.get("V_score") != v_score:
            _bad("scores_v_score_mismatch: scores.V_score 与顶层 V_score "
                 "不一致（错配集合/伪造资格）")
        version = m3.get("reference_config_version")
        if not isinstance(version, str) or not version.strip():
            _bad("reference_version_invalid: scores 参考版本留痕缺失")
        if ref is not None and isinstance(version, str) \
                and version != ref.get("config_version"):
            _bad("reference_version_conflict: 顶层参考配置版本与 M3 归一化"
                 "快照版本不一致（错配参考配置）")
        m3_domains = m3.get("scores")
        if not isinstance(m3_domains, dict):
            _bad("scores_map_invalid: scores.scores 缺失或非字典（逐域"
                 "评分结果）")
            m3_domains = {}
        # ---- 限定 B1：M3 状态及集合与顶层/M4 交叉对账 -------------------
        for m3k, tval in (("output_state", state),
                          ("raw_gate_state", state),
                          ("applicable", applicable),
                          ("raw_valid_set", raw_v),
                          ("critical", critical)):
            if m3.get(m3k) != tval:
                _bad(f"m3_{m3k}_mismatch: M3 scores.{m3k} 与顶层/M4 实际"
                     f"结果不一致（{m3.get(m3k)!r} vs {tval!r}，错配输"
                     "入不得聚合）")
        for d in v_score:
            s = m3_domains.get(d)
            tag = f"score[{d}]"
            if not isinstance(s, dict):
                _bad(f"{tag}_invalid: 缺失或非字典")
                continue
            if s.get("domain") != d:
                _bad(f"{tag}_domain_mismatch: 评分记录 domain="
                     f"{s.get('domain')!r} 与实际域编号 {d!r} 不一致")
                continue
            if s.get("missing") is not False or s.get("reason") is not None:
                _bad(f"{tag}_not_valid: missing/reason 与 V_score 成员身份"
                     f"矛盾（{s.get('reason')!r}）")
                continue
            try:
                val = _strict_num(f"{tag}.score", s.get("score"),
                                  0.0, 100.0)
            except ValueError as e:
                _bad(f"{tag}_invalid: {e}（严格拒绝布尔/NaN/Inf/超大"
                     "整数/越界分值）")
                continue
            snap = s.get("snapshot")
            if not isinstance(snap, dict):
                _bad(f"{tag}_snapshot_invalid: 归一化快照缺失")
                continue
            if snap.get("reference_config_version") != version:
                _bad(f"{tag}_snapshot_version_mismatch: 归一化快照参考版本"
                     "与配置版本不一致（错配参考快照）")
                continue
            norm_map = m3.get("normalization_snapshot")
            norm_snap = norm_map.get(d) if isinstance(norm_map, dict) \
                else None
            # 深拷贝比对：v0.4 同进程内两快照共享同一对象（不擅改上游
            # 合同），拷贝后比对可检出跨进程 JSON 往返后的单点篡改
            if copy.deepcopy(norm_snap) != copy.deepcopy(snap):
                _bad(f"{tag}_snapshot_conflict: 同版本但归一化快照内容与 "
                     "normalization_snapshot 不一致（错配快照，拒绝聚合）")
                continue
            if d == "D3":
                scalar_ok = isinstance(s.get("normalized"), dict) \
                    and s["normalized"].get("composite") == s.get("score")
            else:
                scalar_ok = s.get("normalized") == s.get("score")
            if not scalar_ok:
                _bad(f"{tag}_normalized_conflict: 分值与归一化标量不一致"
                     "（0–100 范围内错配分值同样拒绝聚合）")
                continue
            participants.append({"domain": d, "score": s.get("score"),
                                 "score_float": val,
                                 "raw": copy.deepcopy(s.get("raw")),
                                 "raw_unit": snap.get("unit"),
                                 "snapshot": copy.deepcopy(snap)})
        if "D7" in v_score:
            # 限定 B3：依据已验收 adapter，D7 参与时实际候选在线证据必须
            # quality_state=ok 且 candidate_only 严格 True
            d7e = out.get("d7_online")
            if not isinstance(d7e, dict) \
                    or d7e.get("quality_state") != "ok" \
                    or d7e.get("candidate_only") is not True:
                _bad("d7_evidence_invalid: D7 参与 V_score 须具备实际候选"
                     "在线统计证据（quality_state 必须为 ok、candidate_"
                     "only 必须严格 True；仅 #28 已验收显式候选入口可获"
                     "得参与资格，禁止凭空恢复）")

    # ---- 关键域/最少域数/最终资格一致性（重算 + 对账，不信任自报）------
    fq = out.get("final_qualification")
    mvd = None
    eligible_flag = None
    if not isinstance(fq, dict):
        _bad("final_qualification_invalid: 缺失或非字典")
    else:
        eligible_flag = fq.get("candidate_scoring_eligible")
        if not isinstance(eligible_flag, bool):
            _bad(f"final_qualification_flag_invalid: "
                 f"{eligible_flag!r}（须为布尔，禁止自报非布尔资格）")
        try:
            mvd = _strict_positive_int(
                "final_qualification.min_valid_domains",
                fq.get("min_valid_domains"),
                floor=CANDIDATE_MIN_VALID_DOMAINS)
        except ValueError as e:
            _bad(f"min_valid_domains_invalid: {e}（当前候选硬性下限 "
                 f"{CANDIDATE_MIN_VALID_DOMAINS}，不允许降低）")
        if mvd is not None and mvd != expected_mvd:
            _bad(f"min_valid_domains_unexpected: final_qualification 留痕 "
                 f"{mvd} 与受信任调用侧预期门槛 {expected_mvd} 不一致（该"
                 "值来源为上游共享配置，本模块不声称独立重算原始配置，"
                 "不得在本轮擅自变更）")
        if not isinstance(fq.get("reasons"), list):
            _bad("final_qualification_reasons_invalid: reasons 须为列表")
        elif isinstance(eligible_flag, bool):
            # 限定 B2：布尔值与原因一致性（不要求与上下游解释逐字相等）
            if eligible_flag is True and fq["reasons"]:
                _bad("final_qualification_contradiction: candidate_"
                     "scoring_eligible=True 但 reasons 非空（布尔与原因"
                     "矛盾，拒绝聚合）")
            if eligible_flag is False and not fq["reasons"]:
                _bad("final_qualification_contradiction: candidate_"
                     "scoring_eligible=False 但无明确不可评估原因（拒绝"
                     "路径必须带依据）")
    missing_crit = sorted(set(critical) - set(v_score))
    if missing_crit:
        _bad("critical_domain_missing_in_V_score: " + ",".join(missing_crit)
             + "（关键域缺失禁止候选聚合，机制 1 优先）")
    if mvd is not None and len(v_score) < mvd:
        _bad(f"insufficient_valid_domains: |V_score|={len(v_score)} < "
             f"min_valid_domains={mvd}（有效域不足，不聚合）")
    # 自报资格布尔与重算结果必须一致（布尔本身不构成放行依据）
    recomputed = not reasons
    if eligible_flag is not None and eligible_flag is not recomputed:
        _bad(f"final_qualification_forged: 自报 candidate_scoring_eligible"
             f"={eligible_flag} 与同源重算结果 {recomputed} 不一致"
             "（伪造资格，禁止聚合）")

    ctx.update({"applicable": applicable, "raw_valid_set": raw_v,
                "v_score": v_score, "critical": critical,
                "participants": participants, "window": window,
                "identity_echo": echo, "reference_config": ref,
                "reference_version": version, "gating": gating,
                "identity": ident})
    return (not reasons), reasons, ctx


def aggregate_candidate(integration_out, mech2_floors=None,
                        expected_min_valid_domains=None):
    """M5 候选综合评分只读入口。

    integration_out：integrate_window 实际输出（只读，禁止消费调用方
        手拼/篡改结果；结构矛盾一律结构化拒绝，不聚合不出数）；
    mech2_floors：机制 2 候选下限独立版本化配置（默认 None=关闭；仅
        candidate_test_labeled 严格 True 的合成候选测试入口可启用；仅
        V_score ∩ Critical 可靠关键指标可触发，非关键域候选线标注不适
        用，D2/D5/D8 禁止配置）；
    expected_min_valid_domains：受信任调用侧显式预期门槛（严格正整数
        且不得低于候选硬性下限 4；默认 4），与 final_qualification 留痕
        对账——该值来源为上游共享配置，本模块不声称独立重算原始配置。

    返回候选综合聚合结果：聚合成功 aggregate_state="aggregated"，
    csi_base_candidate/csi_adjusted_candidate 为有限 0–100 实数（未舍入
    基础分值独立保留）；不可聚合时 not_aggregated 且全部候选分值为
    None 并给出结构化原因（合法既有异常证据与下限配置启用状态保留，
    但不声称已应用约束）。成功输出保证可 JSON allow_nan=False 序列化。
    任何入口 csi/level 恒 None、formal 恒 False。
    """
    floors = _validate_floors(mech2_floors)
    if expected_min_valid_domains is None:
        expected_mvd = CANDIDATE_MIN_VALID_DOMAINS
    else:
        expected_mvd = _strict_positive_int(
            "expected_min_valid_domains", expected_min_valid_domains,
            floor=CANDIDATE_MIN_VALID_DOMAINS)
    result = _base_out()
    ok, reasons, ctx = _qualification_recheck(integration_out, expected_mvd)
    result["window"] = copy.deepcopy(ctx.get("window"))
    result["identity_echo"] = copy.deepcopy(ctx.get("identity_echo"))
    result["reference_config"] = copy.deepcopy(ctx.get("reference_config"))
    result["critical"] = copy.deepcopy(ctx.get("critical") or [])
    result["final_qualification"] = copy.deepcopy(
        integration_out.get("final_qualification")
        if isinstance(integration_out, dict) else None)
    result["integration_version"] = integration_out.get(
        "integration_version") if isinstance(integration_out, dict) else None
    result["rules_config_version"] = integration_out.get(
        "rules_config_version") if isinstance(integration_out, dict) else None
    gating = ctx.get("gating") if isinstance(
        integration_out, dict) else None
    if isinstance(gating, dict):
        te = gating.get("trigger_evidence")
        if isinstance(te, dict):
            result["existing_evidence"] = {
                **copy.deepcopy(te),
                "note": "机制 2 完整多触发证据见 mechanism2.triggers（M4 "
                        "此处仅首个证据，不得冒充完整证据）；机制 3 仅保留"
                        "既有可靠证据，不根据候选综合分值自行产生管理提示"}
        # 限定 C2：density_hint 只读深拷贝透传（不重新计算机制 3、不生
        # 成新提示）；不可聚合时同样保留既有可靠提示
        dh = gating.get("density_hint")
        if dh is not None:
            if result["existing_evidence"] is None:
                result["existing_evidence"] = {
                    "note": "机制 3 仅保留既有可靠证据，不根据候选综合分"
                            "值自行产生管理提示"}
            result["existing_evidence"]["density_hint"] = \
                copy.deepcopy(dh)
    m2 = result["mechanism2"]
    if floors is not None:
        # 不可聚合时同样保留下限配置启用状态与完整配置快照（含未触发
        # 线），但不评估触发、不声称已应用约束、不生成候选分值
        m2["enabled"] = True
        m2["config_version"] = floors["config_version"]
        m2["config_snapshot"] = {
            "config_version": floors["config_version"],
            "candidate_test_labeled": True,
            "lines": {d: {"trigger_normalized_min": l["trigger_normalized_min"],
                          "floor": l["floor"],
                          "result": "not_evaluated_not_aggregated"}
                      for d, l in floors["floors"].items()}}
    if not ok:
        result["not_aggregated_reasons"] = reasons
        return _finalize_json_safe(result)

    participants = ctx["participants"]
    n = len(participants)
    denom = float(n)     # Σwᵢ：等权候选 w=1，分母=有效集合大小
    base = sum(p["score_float"] for p in participants) / denom
    result["aggregate_state"] = "aggregated"
    result["not_aggregated_reasons"] = []
    result["csi_base_candidate"] = base
    result["denominator"] = n
    result["participants"] = []
    for p in participants:
        entry = {"domain": p["domain"], "score": p["score"],
                 "raw": p["raw"], "raw_unit": p["raw_unit"], "weight": 1,
                 "normalized_weight": 1.0 / n,
                 "score_float": p["score_float"],
                 "snapshot": copy.deepcopy(p["snapshot"])}
        if p["domain"] == "D3" and isinstance(p["snapshot"], dict):
            comps = (p["snapshot"].get("components") or {})
            weights = (p["snapshot"].get("weights") or {})
            entry["components"] = {
                c: {"raw": (comps.get(c) or {}).get("raw"),
                    "unit": (comps.get(c) or {}).get("unit"),
                    "normalized": (comps.get(c) or {}).get("normalized"),
                    "weight": weights.get(c)}
                for c in ("N_stag", "growth_per_s")}
        result["participants"].append(entry)
    result["weights_snapshot"]["weights"] = {p["domain"]: 1
                                             for p in participants}
    result["weights_snapshot"]["normalized_weights"] = {
        p["domain"]: 1.0 / n for p in participants}
    result["base_unrounded"] = base    # 未舍入基础候选分值独立保留

    # ---- 限定 A/P0.3 机制 2 候选下限（默认关闭；仅关键域可触发；≥ 等
    # 号；多触发取最大下限）-----------------------------------------------
    if floors is not None:
        crit_set = set(ctx["critical"])
        by_domain = {p["domain"]: p for p in result["participants"]}
        for d, line in floors["floors"].items():
            status = m2["config_snapshot"]["lines"][d]
            if d not in crit_set:
                status["result"] = "not_applicable_non_critical"
                m2["not_applicable"].append({
                    "domain": d,
                    "reason": "非关键域候选线明确标注不适用，不得触发"
                              "（机制 2 仅允许 V_score ∩ Critical 可靠关"
                              "键指标触发）",
                    **line})
                continue
            if d not in by_domain:
                status["result"] = "domain_not_in_v_score"
                continue
            p = by_domain[d]
            if p["score_float"] >= line["trigger_normalized_min"]:
                status["result"] = "triggered"
                m2["triggers"].append({
                    "domain": d,
                    "normalized_score": p["score"],
                    "raw_value": p["raw"],
                    "raw_unit": p["raw_unit"],
                    "trigger_normalized_min": line["trigger_normalized_min"],
                    "floor": line["floor"],
                    "equality": ">="})
            else:
                status["result"] = "not_triggered"
        if m2["triggers"]:
            m2["applied_floor"] = max(t["floor"] for t in m2["triggers"])
            result["csi_adjusted_candidate"] = max(base, m2["applied_floor"])
            m2["constraint_applied"] = True
        else:
            result["csi_adjusted_candidate"] = base
    else:
        result["csi_adjusted_candidate"] = base
    return _finalize_json_safe(result)


def _finalize_json_safe(result):
    """限定 C 出口守卫：成功/失败输出均须可 JSON allow_nan=False 序列化
    （非法证据明确拒绝，不转发污染内容）；深拷贝已在上游完成，聚合结果
    的后续修改不会反向影响上游输入。"""
    try:
        json.dumps(result, allow_nan=False)
    except (ValueError, TypeError) as e:
        safe = _base_out()
        safe["not_aggregated_reasons"] = [
            f"output_not_serializable: 聚合输出含非法/不可序列化内容（{e}），"
            "结构化拒绝，不转发污染内容"]
        return safe
    return result
