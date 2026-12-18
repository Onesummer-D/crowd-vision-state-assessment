# -*- coding: utf-8 -*-
"""CSI M3 INMV 归一化模块（PR #24 复审 ADJUST 限定整改版）。

授权范围（《PR #23 签认终审 ACCEPT》§三 + 《PR #24 M3 独立复审裁定》
ADJUST 整改 + docs/CSI指标公式对照.md v4）：
- 实现 D1/D3/D4/D6 候选归一化纯函数、集合级只读消费入口及相关测试；
  D7 另提供候选归一化纯函数 score_d7，仅 evaluate_scores 显式
  d7_candidate=True（窗口集成候选 debug 接线入口）时参与评分；
- D2/D5 强制 pending/missing，D8 仅诊断；普通入口 D7 仍强制
  pending/missing（默认行为不变）；不产生 CSI 或 level；
- 不实现聚合、等级映射或正式评分接线；formal_scoring_permitted 仍由
  M2/M4 控制，M3 不做任何正式评分断言。

P0.1 归一化基础：
- 0–100 正向映射 + 饱和：score = 100 × clip((x − L) / (U − L), 0, 1)；
- 参考界 L/U 必须显式注入、有限且 U > L；严格校验 None、非法类型、
  布尔值、NaN、Inf、单位与物理范围；
- 非法或缺失输入不生成分数，该域输出 missing 并记录结构化原因；
- 禁止内置任何未经标定的正式参考值；禁止从当前窗口或独立验收集
  自动拟合参考界（本轮无采集/拟合逻辑）。

四域口径（签认版，全部候选，未冻结）：
- D1 密度（peak_per_m2，人/m²）：正向；原始值非负；真实零值按公式
  计算（空场 0 若处于 [L,U] 内按公式给分，L 的选取负责表达"空场
  不关注"）；None 不按 0。
- D3 滞留（N_stag 人 + growth_per_s 人/s）：两成分分别正向归一化
  （0–1）后等权候选合成（域分值 0–100）；缺任意成分 → D3 整体
  missing；保留成分原始值、归一化值、单位、参考界及权重快照；预留
  成分级异常证据所需信息，本轮不实现机制 2 触发与下限映射。
- D4 速度（person_median_mps，m/s）：阶段参考偏离率
  clip((μ−v)/μ, 0, 1) × 100；μ 有限且 > 0；参考与当前统计口径
  （caliber=person_median_mps）、空间、阶段（entry/live/exit）和用途
  必须匹配，参考须具备版本与已准入证据；缺参考或参考不匹配 →
  missing；区分正常通行、正常排队、稳定观演三种参考准入语义；本轮
  仅消费显式外部参考，不实现参考采集或准入算法。
- D6 通道秩序（reverse_ratio，[0,1]）：正向；仅明确单向主方向的
  corridor；主方向存在不等于已证明单向通行；双向或方向属性未知
  时不评分。

P0.2 数值闭包（PR #24 复审整改）：
- 端点优先比较、区间内部再做浮点比例，极端大整数不触发
  OverflowError；无法可靠计算的极端范围结构化拒绝；
- 全部成功输出有限且严格处于 [0,100]；快照与输出可通过
  json.dumps(..., allow_nan=False) 序列化；
- D3 权重按明确合同严格校验（每权重 ∈ (0,1) 且总和**精确等于** 1，
  禁止容差放行总和 >1 的权重），快照保留实际使用权重。

P0.3 集合级资格边界（evaluate_scores，PR #24 复审整改）：
- 结构硬校验：合法 output_state、集合类型与域成员唯一性、
  V ⊆ A、critical ⊆ A、配置未就绪域不得进入 V（非法 → ValueError）；
- 参与归一化的指标重新核对原始状态（status=valid 且
  scoring_eligible 严格 True），门控结果与传入指标状态矛盾 →
  ValueError（如旧 gate 配新状态）；明确同区域、同窗口、同快照的
  调用契约（绑定身份由调用方保证，M3 不宣称跨窗绑定）；
- 分别保留 A、critical、原始 V（raw_valid_set）、最终 V_score 与
  raw_gate_state；不得将 M4 的 computable 直接解释为归一化后全部
  可算；区分结构不适用、诊断项与缺失项，不改变原始适用集合；
- M4 原始 valid_set 是归一化资格的上界；D2/D5/D7 即使出现在原始 V
  也强制 pending/missing；fault 不生成分值；unavailable 可保留符合
  资格的单域候选诊断，但不得产生 CSI/level；
- reference_config_version 必须为非空字符串并在快照一致留痕；
- V_score ⊆ 原始 V（硬断言）；输出各域缺失原因与归一化参数快照。

P0.A 原始单位合同（PR #24 第二轮复审整改）：evaluate_scores 对进入
原始 valid_set 的已实现域，严格核对原始状态 unit 与 cr.DOMAIN_UNITS
一致（参考单位正确不等于原始单位正确；缺单位/单位错误 → 结构化
拒绝评分）；M4 合法的 empty_applicable_set / unavailable（A、V、
critical 均空）返回空评分集合，不放宽其他非法集合检查；结构不适用
及诊断域先判定适用集合再执行 pending 处理，保留 M4 原始原因。

P0.B 数值与嵌套闭包（第二轮复审整改）：无法安全表示的原始值、参考
参数与权重（超出浮点范围的超大整数）统一结构化拒绝（10**400 不作
为成功饱和输出的验收依据）；config_not_ready/missing/degraded 容器
类型、域成员、必要字段与唯一性显式校验（None、合法空容器与错误类
型区分，禁止 or [] 静默吞掉非法配置）；D4 快照仅复制已校验的必要
字段（admission/scope 子集），未校验的附加 NaN/Inf/非 JSON 值不得
进入成功输出。

用法（仓库根目录）：
    python code/tests/test_csi_inmv.py
"""
import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import csi_rules as cr               # noqa: E402

# ---- D2/D5/D7 强制 pending/missing（M3 不编码未会签/未验收域）----------
PENDING_DOMAINS = {
    "D2": "flow_mapping_pending_signoff（D2 可执行映射未会签，仅诊断）",
    "D5": "direction_mapping_pending_signoff（D5 可执行映射未会签，仅诊断）",
    "D7": "dwell_online_basis_pending（D7 在线口径待独立实现验收，会签前恒 missing）",
}
# D7 候选归一化（窗口集成候选 debug 入口专用，PR #25 在线统计已验收后）：
# 仅 evaluate_scores(d7_candidate=True) 显式开启；普通入口 D7 仍强制 pending。
D7_CANDIDATE_NOTE = ("dwell_online_candidate_wiring（仅候选 debug 接线入口；"
                     "显式秒单位 L/U 正向映射；正式评分未启用）")
SCORED_DOMAINS = ("D1", "D3", "D4", "D6")
_GATE_STATES = ("fault", "unavailable", "partial", "computable")

# ---- D4 参考准入语义（区分正常通行/正常排队/稳定观演，禁止混用）----------
D4_SEMANTICS = ("normal_circulation", "normal_queuing", "stable_viewing")
D4_SCOPE_KEYS = ("caliber", "space", "phase", "purpose")
D4_CALIBER = "person_median_mps"

# ---- D3 成分口径 ---------------------------------------------------------
D3_COMPONENTS = ("N_stag", "growth_per_s")
D3_COMPONENT_UNITS = {"N_stag": "人", "growth_per_s": "人/s"}

# ---- D6 上下文合同（三者缺一不可，缺省保守拒绝评分）----------------------
D6_CONTEXT_REQUIRED = {"zone_type": "corridor",
                       "main_direction": "configured_single",
                       "direction_admission": "single_main_direction"}


def _is_finite_num(v):
    """严格有限数：拒绝布尔、非数值类型、NaN 与 Inf。

    整数精确判定（不转 float，超大整数不触发 OverflowError）。"""
    if isinstance(v, bool):
        return False
    if isinstance(v, int):
        return True
    return isinstance(v, float) and math.isfinite(v)


def _to_float(v):
    """安全转 float：超出浮点范围的整数抛 OverflowError，由调用方
    先行端点比较兜住（见 _positive_normalize）。"""
    return float(v)


def _representable(v):
    """可安全进入浮点运算与 JSON 输出的有限值：拒绝布尔、NaN、Inf 及
    超出浮点表示范围的超大整数（如 10**400——结构化拒绝而非饱和成功）。"""
    if isinstance(v, bool):
        return False
    if isinstance(v, int):
        return abs(v) <= sys.float_info.max
    return isinstance(v, float) and math.isfinite(v)


def _missing(domain, reason):
    return {"domain": domain, "score": None, "missing": True,
            "reason": reason, "raw": None, "normalized": None,
            "snapshot": None}


def _finalize(domain, score, result):
    """数值闭包守卫：成功输出必须有限且严格处于 [0,100]，否则结构化
    拒绝（不得泄漏 NaN/Inf 或越界值，保证 allow_nan=False 可序列化）。"""
    if not isinstance(score, float) or not math.isfinite(score) \
            or not 0.0 <= score <= 100.0:
        return _missing(domain,
                        f"numeric_error: 归一化结果非法或越界（{score!r}），"
                        "结构化拒绝评分")
    result["score"] = score
    return result


def _validate_scalar(domain, value, unit, lo=None, hi=None):
    """原始标量校验：返回结构化错误原因串，合法返回 None。

    lo/hi 为物理范围闭区间端点（None 表示不限制）；None 不按 0 处理。"""
    if value is None:
        return (f"value_missing: {domain} 原始值为 None"
                f"（不可评估，禁止按 0 归一）")
    if not _is_finite_num(value):
        return (f"value_invalid: {domain} 原始值非法（须为有限数，"
                f"拒绝布尔/NaN/Inf/非法类型）：{value!r}")
    if not _representable(value):
        return (f"value_unrepresentable: {domain} 原始值超出浮点表示范围"
                f"（{value!r}），无法可靠归一，结构化拒绝评分")
    if lo is not None and value < lo:
        return f"value_out_of_range: {domain}={value!r}（{unit}，须 ≥ {lo}）"
    if hi is not None and value > hi:
        return f"value_out_of_range: {domain}={value!r}（{unit}，须 ≤ {hi}）"
    return None


def _validate_bounds(bound, expected_unit, label):
    """参考界显式校验：合法返回 (low, high)；非法返回 (None, 原因)。

    L/U 必须显式注入、有限数（拒绝布尔/NaN/Inf）且 U > L；单位必须与
    该域原始字段单位一致；禁止内置默认参考界。"""
    if not isinstance(bound, dict):
        return None, f"reference_invalid: {label} 参考界缺失（须显式注入，禁止内置默认值）"
    for tag in ("low", "high"):
        v = bound.get(tag)
        if v is None:
            return None, f"reference_invalid: {label}.{tag} 缺失（参考界须完整注入）"
        if not _is_finite_num(v):
            return None, (f"reference_invalid: {label}.{tag}={v!r} 非法"
                          f"（须为有限数，拒绝布尔/NaN/Inf）")
        if not _representable(v):
            return None, (f"reference_invalid: {label}.{tag}={v!r} 超出"
                          f"浮点表示范围，无法可靠归一，结构化拒绝评分")
    low, high = _to_float(bound["low"]), _to_float(bound["high"])
    if not low < high:
        return None, (f"reference_invalid: {label} 参考界须 U > L，"
                      f"实际 L={low!r} U={high!r}（L=U 或倒置均拒绝评分）")
    unit = bound.get("unit")
    if unit != expected_unit:
        return None, (f"reference_invalid: {label}.unit 单位错误"
                      f"（须为该域原始字段单位 {expected_unit!r}，实际 {unit!r}）")
    return (low, high), None


def _positive_normalize(x, low, high):
    """0–100 正向映射 + 饱和：100 × clip((x − L)/(U − L), 0, 1)。

    端点优先做精确比较（超大整数/极端浮点不触发 OverflowError/NaN）；
    仅区间内部做浮点比例（此时 x 已被 low/high 夹住，转换安全）；跨度
    溢出时二等比缩放使分母可表示（缩放不改变比值）。返回
    (score, saturated)；saturated ∈ {None, "low", "high"}。
    真实零值按公式计算（不强制结果为 0）。"""
    if x <= low:
        return 0.0, "low"
    if x >= high:
        return 100.0, "high"
    xf = _to_float(x)    # low < x < high，x 在浮点范围内，转换安全
    span = high - low
    if math.isinf(span):
        # 极端参考界（|L|+|U| 超浮点上限）：等比缩放后计算，避免 inf/NaN
        t = (xf / 2.0 - low / 2.0) / (high / 2.0 - low / 2.0)
    else:
        t = (xf - low) / span
    if not math.isfinite(t):
        return float("nan"), None    # 由 _finalize 结构化拒绝，不泄漏
    return 100.0 * t, None


def _score_positive(domain, value, reference, unit, lo=None, hi=None):
    """正向单标量域（D1/D6）归一化：原始值与参考界双校验。"""
    err = _validate_scalar(domain, value, unit, lo=lo, hi=hi)
    if err:
        return _missing(domain, err)
    bounds, berr = _validate_bounds(reference, unit, domain)
    if berr:
        return _missing(domain, berr)
    low, high = bounds
    score, sat = _positive_normalize(value, low, high)
    res = {"domain": domain, "missing": False, "reason": None,
           "raw": value, "normalized": score,
           "snapshot": {"direction": "positive", "scale": "0–100（INMV）",
                        "reference_bounds": {"low": low, "high": high},
                        "unit": unit, "saturated": sat}}
    return _finalize(domain, score, res)


def score_d1(value, reference):
    """D1 密度正向归一化（peak_per_m2，人/m²）。

    value：非负有限数（真实零值按公式计算；None 不按 0）；
    reference：{"low": L, "high": U, "unit": "人/m²"}，显式注入。"""
    return _score_positive("D1", value, reference,
                           unit=cr.DOMAIN_UNITS["D1"], lo=0.0)


def _validate_n_stag(v):
    """N_stag：非负整数（拒绝布尔、负值、非整数、NaN/Inf；超出浮点
    表示范围的超大整数结构化拒绝，不触发 OverflowError）。"""
    if v is None:
        return "value_missing: D3.N_stag 为 None（成分缺失，不按 0）"
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return (f"value_invalid: D3.N_stag={v!r} 非法（须为非负整数，"
                f"拒绝布尔/非法类型）")
    if isinstance(v, float) and not math.isfinite(v):
        return (f"value_invalid: D3.N_stag={v!r} 非法（NaN/Inf 拒绝）")
    if not _representable(v):
        return (f"value_unrepresentable: D3.N_stag={v!r} 超出浮点表示范围，"
                "结构化拒绝评分")
    if isinstance(v, float) and not v.is_integer():
        return f"value_invalid: D3.N_stag={v!r} 非法（须为整数人数）"
    if v < 0:
        return f"value_out_of_range: D3.N_stag={v!r}（人，须非负）"
    return None


def _validate_d3_weights(weights):
    """D3 合成权重合同校验：默认等权 1/2（候选）；显式注入须每权重
    为 (0,1) 内有限数且总和**精确等于** 1（无容差，禁止总和 >1 的
    权重进入合成）。返回 (weights_dict, None) 或 (None, 原因)。"""
    if weights is None:
        return {"N_stag": 0.5, "growth_per_s": 0.5}, None
    if not isinstance(weights, dict):
        return None, "reference_invalid: D3 合成权重须为字典或 None（默认等权）"
    wn, wg = weights.get("N_stag"), weights.get("growth_per_s")
    for tag, v in (("N_stag", wn), ("growth_per_s", wg)):
        if not _is_finite_num(v) or not 0.0 < v < 1.0:
            return None, (f"reference_invalid: D3 权重 {tag}={v!r} 非法"
                          f"（须在 (0,1) 开区间，拒绝布尔/NaN/Inf）")
        if not _representable(v):
            return None, (f"reference_invalid: D3 权重 {tag}={v!r} 超出"
                          f"浮点表示范围，结构化拒绝评分")
    if _to_float(wn) + _to_float(wg) != 1.0:
        return None, ("reference_invalid: D3 合成权重和须精确等于 1"
                      f"（等权候选 0.5/0.5），实际 {wn!r}+{wg!r}"
                      "（禁止容差放行总和大于 1 的权重）")
    return {"N_stag": _to_float(wn), "growth_per_s": _to_float(wg)}, None


def score_d3(components, reference, weights=None):
    """D3 滞留域内合成：两成分分别正向归一化（0–1）后加权合成（0–100）。

    components：{"N_stag": 非负整数（人）, "growth_per_s": 有限数
        （人/s，允许负增长=衰减）}；缺任意成分 → D3 整体 missing；
    reference：{"N_stag": {low,high,unit}, "growth_per_s":
        {low,high,unit}}（成分级参考界，全部显式注入）；
    weights：可选，默认等权 1/2（候选，未冻结；严格合同校验）。

    输出保留成分原始值、归一化值（0–1）、单位、参考界及实际使用权重
    快照（域分值尺度 0–100 明确标注），并预留成分级异常证据所需信息
    （本轮不实现机制 2 触发与下限映射）。"""
    if not isinstance(components, dict):
        return _missing("D3", "value_invalid: D3 components 须为字典"
                             "（含 N_stag 与 growth_per_s 原始成分）")
    if not isinstance(reference, dict):
        return _missing("D3", "reference_invalid: D3 成分级参考界须为字典"
                              "（显式注入，禁止内置默认值）")
    w, werr = _validate_d3_weights(weights)
    if werr:
        return _missing("D3", werr)
    comp_raw, comp_norm, snaps = {}, {}, {}
    for c in D3_COMPONENTS:
        v = components.get(c)
        unit = D3_COMPONENT_UNITS[c]
        if c == "N_stag":
            err = _validate_n_stag(v)
        else:
            # growth_per_s 允许负增长，仅要求有限（拒绝布尔/NaN/Inf）
            err = _validate_scalar("D3.growth_per_s", v, unit)
        if err:
            return _missing("D3", f"component_missing: D3 成分 {c} 不可用，"
                                  f"D3 整体 missing（{err}）")
        bounds, berr = _validate_bounds(reference.get(c), unit, f"D3.{c}")
        if berr:
            return _missing("D3", f"reference_invalid: D3 成分 {c} 参考界"
                                  f"非法，D3 整体 missing（{berr}）")
        low, high = bounds
        score_c, sat = _positive_normalize(v, low, high)
        f = score_c / 100.0    # 成分归一化值尺度 0–1
        comp_raw[c] = v
        comp_norm[c] = f
        snaps[c] = {"raw": v, "normalized": f, "scale": "0–1（成分级）",
                    "unit": unit,
                    "reference_bounds": {"low": low, "high": high},
                    "saturated": sat, "weight": w[c]}
    composite = w["N_stag"] * comp_norm["N_stag"] \
        + w["growth_per_s"] * comp_norm["growth_per_s"]
    score = 100.0 * composite
    res = {"domain": "D3", "missing": False, "reason": None,
           "raw": comp_raw,
           "normalized": {"N_stag": comp_norm["N_stag"], "scale": "0–1",
                          "growth_per_s": comp_norm["growth_per_s"],
                          "scale_growth": "0–1",
                          "composite": score, "scale_composite": "0–100（INMV）"},
           "snapshot": {"direction": "positive（成分级分别归一化后合成）",
                        "components": snaps, "weights": dict(w),
                        "component_scale": "0–1（成分归一化值）",
                        "composite_scale": "0–100（域分值 INMV）",
                        "component_evidence_reserved": True,
                        "note": "成分级异常证据信息已预留；机制 2 触发与"
                                "下限映射不在本批（M3 第一批限定实施）"}}
    return _finalize("D3", score, res)


def _validate_d4_scope(scope, label):
    """D4 口径四要素校验：caliber 必须 person_median_mps；phase 必须
    entry/live/exit；space/purpose 非空字符串。返回原因或 None。"""
    if not isinstance(scope, dict):
        return f"{label} 须为字典（统计口径/空间/阶段/用途四要素）"
    for k in D4_SCOPE_KEYS:
        if not isinstance(scope.get(k), str) or not scope[k].strip():
            return (f"{label}[{k!r}] 缺失或非法"
                    f"（统计口径/空间/阶段/用途须为非空字符串）")
    if scope["caliber"] != D4_CALIBER:
        return (f"{label}.caliber 口径错误（须为 {D4_CALIBER!r}，实际 "
                f"{scope['caliber']!r}）")
    if scope["phase"] not in cr.ACTIVITY_PHASES:
        return (f"{label}.phase 非法（须 ∈ {cr.ACTIVITY_PHASES}，实际 "
                f"{scope['phase']!r}）")
    return None


def _validate_d4_reference(reference, current_scope):
    """D4 阶段参考校验：合法返回 None，非法返回结构化原因。

    参考必须显式外部提供并具备：mu（有限且 > 0）、单位一致、版本留痕、
    已准入证据（admission.basis 区分正常通行/正常排队/稳定观演、
    evidence 非空留痕；外部准入声明不得冒充真实采集验证，合成参考由
    调用方在 version/evidence 明确标注 candidate/synthetic）、口径
    四要素（caliber=person_median_mps、space、phase ∈ entry/live/exit、
    purpose）；当前窗口口径必须与参考完全匹配。本轮不实现参考采集
    或准入算法。"""
    if reference is None:
        return "reference_missing: D4 阶段参考未提供（缺参考不伪造，不评分）"
    if not isinstance(reference, dict):
        return f"reference_invalid: D4 参考须为字典，实际 {reference!r}"
    mu = reference.get("mu")
    if not _is_finite_num(mu) or mu <= 0:
        return (f"reference_invalid: D4 参考 mu={mu!r} 非法"
                f"（须为有限正数，μ=0/负值/NaN/Inf/布尔均拒绝）")
    if not _representable(mu):
        return (f"reference_invalid: D4 参考 mu={mu!r} 超出浮点表示范围，"
                "无法可靠归一，结构化拒绝评分")
    mu = _to_float(mu)
    if reference.get("unit") != cr.DOMAIN_UNITS["D4"]:
        return (f"reference_invalid: D4 参考 unit 错误（须为该域原始字段单位"
                f" {cr.DOMAIN_UNITS['D4']!r}，实际 {reference.get('unit')!r}）")
    version = reference.get("version")
    if not isinstance(version, str) or not version.strip():
        return "reference_invalid: D4 参考缺版本留痕（version 须为非空字符串）"
    admission = reference.get("admission")
    if not isinstance(admission, dict):
        return ("reference_invalid: D4 参考缺已准入证据"
                "（admission={basis, evidence} 须显式提供）")
    basis = admission.get("basis")
    if basis not in D4_SEMANTICS:
        return (f"reference_invalid: D4 参考准入语义未区分/未准入（basis 须"
                f"区分正常通行 normal_circulation / 正常排队 normal_queuing /"
                f" 稳定观演 stable_viewing，实际 {basis!r}）")
    evidence = admission.get("evidence")
    if not isinstance(evidence, str) or not evidence.strip():
        return ("reference_invalid: D4 参考准入证据留痕为空"
                "（evidence 须为非空字符串）")
    err = _validate_d4_scope(reference.get("scope"), "D4 参考 scope")
    if err:
        return f"reference_invalid: {err}"
    scope = reference["scope"]
    if scope["purpose"] != basis:
        return ("reference_invalid: D4 参考 scope.purpose 与准入语义 basis "
                "不一致（稳定观演参考不得套用于通行判读等）")
    if current_scope is None:
        return ("reference_scope_mismatch: 当前窗口口径未提供（统计口径/空间/"
                "阶段/用途须与参考匹配方可评分）")
    err = _validate_d4_scope(current_scope, "当前窗口口径")
    if err:
        return f"reference_scope_mismatch: {err}"
    if any(current_scope[k] != scope[k] for k in D4_SCOPE_KEYS):
        return ("reference_scope_mismatch: 当前窗口口径与参考口径不匹配"
                "（统计口径/空间/阶段/用途必须一致，缺参考或不匹配不评分）")
    return None


def score_d4(value, reference, current_scope=None):
    """D4 速度阶段参考偏离率：100 × clip((μ−v)/μ, 0, 1)（反向）。

    value：person_median_mps（m/s，非负有限；None 不补 0）；
    reference：显式外部阶段参考（mu/单位/版本/准入证据/口径四要素）；
    current_scope：当前窗口口径四要素，须与参考匹配。
    v=0（有效低速）→ 100；v≥μ（不低于参考）→ 0；稳定观演 v≈μ → 0。"""
    err = _validate_scalar("D4", value, cr.DOMAIN_UNITS["D4"], lo=0.0)
    if err:
        return _missing("D4", err)
    err = _validate_d4_reference(reference, current_scope)
    if err:
        return _missing("D4", err)
    mu = _to_float(reference["mu"])
    # clip((μ−v)/μ, 0, 1)×100 ≡ 对 (μ−v) 在 [0, μ] 上做正向映射；
    # 端点优先比较避免超大值减法溢出
    if value >= mu:
        score, sat = 0.0, "low"
    else:
        score, sat = _positive_normalize(mu - _to_float(value), 0.0, mu)
    res = {"domain": "D4", "missing": False, "reason": None,
           "raw": value, "normalized": score,
           "snapshot": {"direction": "reverse（阶段参考偏离率）",
                        "formula": "clip((mu-v)/mu, 0, 1) * 100",
                        "scale": "0–100（INMV）",
                        "mu": mu,
                        "reference_version": reference["version"],
                        # 仅复制已校验的必要字段：未经校验的附加字段
                        # （含 NaN/Inf/非 JSON 值）不得进入成功输出
                        "reference_admission": {
                            "basis": reference["admission"]["basis"],
                            "evidence": reference["admission"]["evidence"]},
                        "reference_scope": {k: reference["scope"][k]
                                            for k in D4_SCOPE_KEYS},
                        "unit": cr.DOMAIN_UNITS["D4"],
                        "saturated": sat}}
    return _finalize("D4", score, res)


def score_d7(value, reference):
    """D7 可靠在线停留下界候选归一化（median_lower_bound_s，秒）。

    正向显式映射 100 × clip((x−L)/(U−L), 0, 1)（候选 debug 接线入口
    专用）：value 为已验收在线统计（csi_dwell_online）的
    median_lower_bound_s（非负有限秒数；真实零值按公式计算，None 不
    按 0）；reference：{"low": L, "high": U, "unit": "s"}，显式注入、
    有限且 U > L，禁止内置/冻结真实参考参数。缺失或非法参考 → 该域
    missing（退出 V_score），不产生评分。未舍入值参与计算。"""
    return _score_positive("D7", value, reference,
                           unit=cr.DOMAIN_UNITS["D7"], lo=0.0)


def score_d6(value, reference, context=None):
    """D6 通道秩序正向归一化（reverse_ratio ∈ [0,1]）。

    context 合同（三者缺一不可，缺省保守拒绝评分）：
      {"zone_type": "corridor",
       "main_direction": "configured_single",
       "direction_admission": "single_main_direction"}
    即：明确 corridor 上下文 + 已配置主方向 + 显式单向通行准入断言。
    主方向存在不等于已证明单向通行；双向或方向属性未知时不评分。"""
    if not isinstance(context, dict):
        return _missing("D6",
                          "direction_not_admitted: D6 上下文缺失（须显式提供"
                          " corridor/已配置主方向/单向准入断言，保守拒绝评分）")
    for k, want in D6_CONTEXT_REQUIRED.items():
        if context.get(k) != want:
            return _missing("D6",
                            f"direction_not_admitted: D6 仅评分明确单向主方向 "
                            f"corridor；{k}={context.get(k)!r}（须 {want!r}；"
                            "双向/未知/缺信息均不评分）")
    return _score_positive("D6", value, reference,
                           unit=cr.DOMAIN_UNITS["D6"], lo=0.0, hi=1.0)


def _validate_domain_list(name, value, allow_empty=True):
    """集合级结构校验：须为列表、成员均为已知评分域且唯一。"""
    if not isinstance(value, list):
        raise ValueError(f"gating.{name} 须为列表，实际 {type(value).__name__}")
    if not allow_empty and not value:
        raise ValueError(f"gating.{name} 不得为空列表")
    if any(not isinstance(d, str) or d not in cr.SCORING_DOMAINS
           for d in value):
        raise ValueError(f"gating.{name} 含未知或非法域成员：{value!r}")
    if len(set(value)) != len(value):
        raise ValueError(f"gating.{name} 含重复域成员：{value!r}")
    return list(value)


def evaluate_scores(gating, indicator_states=None, references=None,
                    current_scopes=None, domain_context=None,
                    d7_candidate=False):
    """M3 集合级只读消费入口（P0.1/P0.3 资格边界，PR #24 复审整改版）。

    gating：csi_quality_gate.evaluate_gating 输出（只读，M4 原始
        valid_set 是归一化资格上界）；结构非法或与指标状态矛盾 →
        ValueError（显式拒绝，不静默）；
    indicator_states：与 gate 同构的指标状态（只读，取原始值/成分）；
        **调用契约：同一区域、同一窗口、同一份门控快照**——gating 与
        indicator_states 必须来自同一次 M4 调用；绑定身份由调用方保证，
        M3 不宣称已完成完整跨窗绑定；
    references：显式注入参考配置
        {"config_version": 非空 str（必须），
         "bounds": {"D1": 界, "D3": {"N_stag": 界, "growth_per_s": 界},
                    "D6": 界},
         "D4": 阶段参考, "d3_weights": 可选}；
    current_scopes：{"D4": 口径四要素}；domain_context：{"D6":
        {"zone_type": "corridor", "main_direction": "configured_single",
         "direction_admission": "single_main_direction"}}；
    d7_candidate：bool，默认 False——D2/D5/D7 强制 pending/missing
        （普通入口行为不变）；**仅显式 True（候选 debug 接线入口）**时
        D7 按已验收在线统计的原始状态走正常归一化流程（单位核对 +
        score_d7 显式秒单位 L/U）；缺参考/非法参考/原始不合格一律
        missing 并退出 V_score，不放宽任何门槛。

    返回 {"output_state"(=raw_gate_state), "raw_gate_state", "applicable",
          "critical", "raw_valid_set", "scores", "V_score", "missing",
          "reference_config_version", "normalization_snapshot",
          "diagnostic_only", "csi", "level", "eligibility_note"}；
    V_score ⊆ 原始 V（硬断言）；csi/level 恒 None；D2/D5/D7 强制
    pending/missing（即使出现在原始 V）；D8 仅诊断；fault 不生成分值；
    unavailable 可保留符合资格的单域候选诊断；不得将 M4 的 computable
    直接解释为归一化后全部可算；不产生 CSI 或 level，不宣称整体可评估。
    """
    if not isinstance(gating, dict):
        raise ValueError("evaluate_scores: gating 须为字典")
    # 整改 B3：候选开关仅严格布尔 True/False 有效（True 为候选 debug
    # 接线入口）；字符串/整数/其他类型显式 ValueError 拒绝（如 "true"/1
    # 不得冒充开启，也不得静默按 False 处理）
    if not isinstance(d7_candidate, bool):
        raise ValueError("evaluate_scores: d7_candidate 须为严格布尔 "
                         "True/False（拒绝字符串/整数等非法类型），实际 "
                         f"{d7_candidate!r}")
    state = gating.get("output_state")
    if state not in _GATE_STATES:
        raise ValueError(f"gating.output_state 非法：{state!r}"
                         f"（须 ∈ {_GATE_STATES}）")

    out = {"output_state": state, "raw_gate_state": state,
           "scores": {}, "V_score": [], "missing": [],
           "not_applicable_or_diagnostic": [],
           "reference_config_version": None,
           "normalization_snapshot": {},
           "diagnostic_only": {"D8": "diagnostic_only（M3 不消费趋势域）"},
           "csi": None, "level": None}

    if state == "fault":
        # fault 不生成分值：M4 故障输出的 applicable/valid_set 为空，
        # 故障语义由 M4 优先级 A 保证，M3 不做集合结构校验，直接返回
        out["eligibility_note"] = "fault 不生成分值（M3 资格边界）"
        return out

    # ---- P0.1.1 集合结构硬校验（非法 → ValueError）----------------------
    # 合法空适用集合：仅允许 M4 的 empty_applicable_set / 其他 unavailable
    # 输出（A、V、critical 均为空）返回空评分集合；不得放宽其他检查
    applicable = _validate_domain_list(
        "applicable", gating.get("applicable"),
        allow_empty=(state == "unavailable"))
    critical = _validate_domain_list("critical", gating.get("critical"))
    raw_v = _validate_domain_list("valid_set", gating.get("valid_set"))
    app_set, crit_set = set(applicable), set(critical)
    if not crit_set <= app_set:
        raise ValueError("gating.critical 须为 applicable 的子集")
    if not set(raw_v) <= app_set:
        raise ValueError("gating.valid_set 须为 applicable 的子集（V ⊆ A）")

    def _entry_list(key, require_reason):
        """config_not_ready / missing / degraded 容器显式校验：区分缺失
        （按空容器）、合法空容器与错误类型/非法成员（禁止 or [] 静默吞
        掉非法配置）；返回 [(domain, reason)]。"""
        if key not in gating:
            return []
        v = gating[key]
        if v is None:
            raise ValueError(f"gating.{key} 为 None（须为列表，显式区分 "
                             f"None、合法空容器与错误类型）")
        if not isinstance(v, list):
            raise ValueError(f"gating.{key} 须为列表，实际 "
                             f"{type(v).__name__}")
        seen = set()
        for e in v:
            if not isinstance(e, dict):
                raise ValueError(f"gating.{key} 成员须为字典，实际 {e!r}")
            d = e.get("domain")
            if not isinstance(d, str) or d not in cr.SCORING_DOMAINS:
                raise ValueError(f"gating.{key} 成员 domain 非法：{d!r}"
                                 f"（须为已知评分域，避免不可哈希成员）")
            if d in seen:
                raise ValueError(f"gating.{key} 成员 domain 重复：{d!r}")
            seen.add(d)
            reason = e.get("reason")
            if require_reason and (not isinstance(reason, str)
                                   or not reason.strip()):
                raise ValueError(f"gating.{key}[{d!r}].reason 缺失或非法"
                                 f"（须为非空字符串）")
        return [(e["domain"], e.get("reason")) for e in v]

    not_ready = _entry_list("config_not_ready", True)
    not_ready_set = {d for d, _ in not_ready}
    if not_ready_set & set(raw_v):
        raise ValueError("配置未就绪域不得进入 valid_set")
    missing_gate = _entry_list("missing", False)
    degraded_gate = _entry_list("degraded", False)
    out["applicable"] = applicable
    out["critical"] = critical
    out["raw_valid_set"] = raw_v

    # ---- 参考配置结构校验（P0.3.1）---------------------------------------
    if references is not None:
        if not isinstance(references, dict):
            raise ValueError("references 须为字典或 None")
        version = references.get("config_version")
        if not isinstance(version, str) or not version.strip():
            raise ValueError("reference_config_version 必须为非空字符串"
                             "（参考配置版本留痕）")
        # 显式区分缺键（按空参考界处理）、合法空字典与非法类型（[]、
        # False、0、显式 None 等一律拒绝，禁止 or {} 静默吞非法配置）
        if "bounds" not in references:
            bounds = {}
        else:
            bounds = references["bounds"]
            if not isinstance(bounds, dict):
                raise ValueError(f"references.bounds 须为字典（显式区分缺键、"
                                 f"合法空字典与非法类型），实际 "
                                 f"{type(bounds).__name__}")
    else:
        version, bounds = None, {}
    out["reference_config_version"] = version

    # ---- 指标状态结构校验（P0.2.4）---------------------------------------
    if indicator_states is not None:
        if not isinstance(indicator_states, dict):
            raise ValueError("indicator_states 须为字典或 None")
        for d, st in indicator_states.items():
            if d in cr.SCORING_DOMAINS and not isinstance(st, dict):
                raise ValueError(f"indicator_states[{d!r}] 须为字典，"
                                 f"实际 {type(st).__name__}")
    states = indicator_states or {}
    if current_scopes is not None and not isinstance(current_scopes, dict):
        raise ValueError("current_scopes 须为字典或 None")
    scopes = current_scopes or {}
    if domain_context is not None and not isinstance(domain_context, dict):
        raise ValueError("domain_context 须为字典或 None")
    ctx = domain_context or {}
    if "D6" in ctx and not isinstance(ctx["D6"], dict):
        raise ValueError("domain_context['D6'] 须为字典")

    if not applicable:
        # M4 合法空适用集合（unavailable 且 A、V、critical 均为空）→ 空
        # 评分集合：不逐域登记 not_applicable_or_diagnostic，不产生
        # 分值/CSI/level；集合与参考结构校验不放宽，仅返回留痕。
        out["eligibility_note"] = ("合法空适用集合：unavailable 且 A/V/"
                                   "critical 均为空（M4 empty_applicable_set"
                                   " 语义），返回空评分集合")
        return out

    # ---- P0.1.2 参与域资格复核 + P0.1.3 矛盾拒绝 -------------------------
    # 重新核对实际参与归一化的指标：status=valid 且 scoring_eligible 严格
    # True；门控结果与传入指标状态明显矛盾（旧 gate 配新状态）→ 拒绝。
    for d in raw_v:
        if d in PENDING_DOMAINS and not (d == "D7" and d7_candidate):
            continue    # 强制 pending，不进入资格复核（亦不得评分）；
        # D7 候选接线时与已实现域同等资格复核（status=valid 且
        # scoring_eligible 严格 True，同快照契约）
        st = states.get(d)
        if not isinstance(st, dict):
            raise ValueError(f"资格复核：valid_set 域 {d} 缺少指标状态"
                             "（gating 与 indicator_states 须为同一份快照）")
        if st.get("status") != "valid" or st.get("scoring_eligible") is not True:
            raise ValueError(f"资格复核矛盾：{d} 在 valid_set 中但指标状态为 "
                             f"status={st.get('status')!r} "
                             f"scoring_eligible={st.get('scoring_eligible')!r}"
                             "（拒绝旧 gate 配新状态等矛盾输入）")

    def _attach(res):
        if res["snapshot"] is not None:
            res["snapshot"]["reference_config_version"] = version
        return res

    reason_map = {}
    for d, rsn in missing_gate:
        reason_map[d] = rsn
    for d, rsn in degraded_gate:
        reason_map.setdefault(d, rsn)

    for d in cr.SCORING_DOMAINS:
        if d not in app_set:
            # 先判定适用集合：结构不适用/诊断项（不改变原始适用集合），
            # 与"适用但缺失"区分；D2/D5/D7 若不在适用集合亦以此登记
            res = _missing(d, "not_applicable_or_diagnostic: 该域不在原始"
                              "适用集合（结构不适用或诊断项），M3 不改变"
                              "原始适用集合")
            out["scores"][d] = res
            # 结构不适用/诊断域单独登记，不进入实际缺失集合（保留适用
            # 集合及域级原因供诊断）
            out["not_applicable_or_diagnostic"].append(
                {"domain": d, "reason": res["reason"]})
            continue
        if d in PENDING_DOMAINS and not (d == "D7" and d7_candidate):
            # 适用集合判定后再执行 pending 处理：强制 pending/missing，
            # 不评分、不得借归一化恢复资格；即使原始 V 实际包含
            # D2/D5/D7 也一律不评分（反例见测试）
            res = _missing(d, PENDING_DOMAINS[d])
            out["scores"][d] = res
            out["missing"].append({"domain": d, "reason": res["reason"]})
            continue
        if d not in set(raw_v):
            # 适用但不在 V=资格/质量缺失（保留 M4 原始原因）
            res = _missing(d, f"eligibility: 适用但未入 M4 原始 valid_set"
                              f"（归一化资格上界），M3 不得恢复门控未通过"
                              f"指标；M4 原因={reason_map.get(d)}")
            out["scores"][d] = res
            out["missing"].append({"domain": d, "reason": res["reason"]})
            continue
        st = states[d]
        # P0.A：原始单位核对（不得将参考单位正确视为原始单位正确）；
        # D3 使用现行 adapter 复合单位及成分结构，不另创新单位协议
        want_unit = cr.DOMAIN_UNITS[d]
        raw_unit = st.get("unit")
        if raw_unit is None:
            res = _missing(d, "unit_missing: 原始状态缺少单位标注"
                              "（调用方须按同快照契约携带 unit），结构化"
                              "拒绝评分")
        elif raw_unit != want_unit:
            res = _missing(d, f"unit_mismatch: 原始状态单位错误（须 "
                              f"{want_unit!r}，实际 {raw_unit!r}），结构化"
                              "拒绝评分")
        elif d == "D1":
            res = score_d1(st.get("value"), bounds.get("D1"))
        elif d == "D3":
            res = score_d3(st.get("components"), bounds.get("D3"),
                           references.get("d3_weights")
                           if references else None)
        elif d == "D4":
            res = score_d4(st.get("value"),
                           references.get("D4") if references else None,
                           scopes.get("D4"))
        elif d == "D6":
            res = score_d6(st.get("value"), bounds.get("D6"), ctx.get("D6"))
        elif d == "D7":
            # 仅 d7_candidate=True（候选 debug 接线入口）可达此处：
            # 显式秒单位 L/U 正向映射；缺参考/非法参考 → missing
            res = score_d7(st.get("value"), bounds.get("D7"))
        else:    # 防御：未定义域不得评分
            res = _missing(d, "domain_not_defined_in_m3: 该域无已会签的"
                              "归一化定义（M3 第一批仅 D1/D3/D4/D6）")
        out["scores"][d] = _attach(res)
        if res["missing"]:
            out["missing"].append({"domain": d, "reason": res["reason"]})
        else:
            out["V_score"].append(d)
            out["normalization_snapshot"][d] = res["snapshot"]
    out["V_score"] = sorted(out["V_score"], key=cr.SCORING_DOMAINS.index)
    # 硬不变量：最终 V_score 必须是原始 V 的子集
    if not set(out["V_score"]) <= set(raw_v):
        raise AssertionError("V_score 必须是 M4 原始 valid_set 的子集")
    out["eligibility_note"] = (
        "raw_gate_state 不直接解释为归一化后全部可算；V_score ⊆ M4 原始 "
        "valid_set；归一化参考无效域已退出 V_score；M3 不产生 CSI/level，"
        "不宣称整体状态可评估；正式评分许可仍由 M2/M4"
        "（formal_scoring_permitted=false）控制；调用契约：同一区域、同一"
        "窗口、同一份门控快照（绑定身份由调用方保证）")
    return out
