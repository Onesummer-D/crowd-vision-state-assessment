# -*- coding: utf-8 -*-
"""CSI M3 INMV 归一化模块（PR #23 签认终审 ACCEPT · M3 第一批限定实施）。

授权范围（《PR #23 签认终审 ACCEPT》§三 + docs/CSI指标公式对照.md v4）：
- 仅实现 D1/D3/D4/D6 候选归一化纯函数、集合级只读消费入口及相关测试；
- D2/D5/D7 强制 pending/missing，D8 仅诊断；不产生 CSI 或 level；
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
  后等权候选合成；缺任意成分 → D3 整体 missing；保留成分原始值、
  归一化值、单位、参考界及权重快照；预留成分级异常证据所需信息，
  本轮不实现机制 2 触发与下限映射。
- D4 速度（person_median_mps，m/s）：阶段参考偏离率
  clip((μ−v)/μ, 0, 1) × 100；μ 有限且 > 0；参考与当前统计口径、
  空间、阶段和用途必须匹配，参考须具备版本与已准入证据；缺参考
  或参考不匹配 → missing；区分正常通行、正常排队、稳定观演三种
  参考准入语义；本轮仅消费显式外部参考，不实现参考采集或准入算法。
- D6 通道秩序（reverse_ratio，[0,1]）：正向；仅明确单向主方向的
  corridor；主方向存在不等于已证明单向通行；双向或方向属性未知
  时不评分。

P0.3 资格边界（集合级只读消费入口 evaluate_scores）：
- M4 原始 valid_set 是归一化资格的上界；M3 不得恢复原始门控未通过
  的指标；D2/D5/D7 强制 pending/missing，D8 仅诊断；
- 最终 V_score 必须是原始 V 的子集；输出各域缺失原因、参考配置
  版本与归一化参数快照；fault 不生成分值；不产生 CSI 或 level。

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

# ---- D4 参考准入语义（区分正常通行/正常排队/稳定观演，禁止混用）----------
D4_SEMANTICS = ("normal_circulation", "normal_queuing", "stable_viewing")
D4_SCOPE_KEYS = ("caliber", "space", "phase", "purpose")

# ---- D3 成分口径 ---------------------------------------------------------
D3_COMPONENTS = ("N_stag", "growth_per_s")
D3_COMPONENT_UNITS = {"N_stag": "人", "growth_per_s": "人/s"}

# ---- D6 单向准入断言（显式字符串，缺省不评分）---------------------------
D6_SINGLE = "single_main_direction"


def _is_finite_num(v):
    """严格有限数：拒绝布尔、非数值类型、NaN 与 Inf。"""
    return isinstance(v, (int, float)) and not isinstance(v, bool) \
        and math.isfinite(v)


def _missing(domain, reason):
    return {"domain": domain, "score": None, "missing": True,
            "reason": reason, "raw": None, "normalized": None,
            "snapshot": None}


def _validate_scalar(domain, value, unit, lo=None, hi=None):
    """原始标量校验：返回结构化错误原因串，合法返回 None。

    lo/hi 为物理范围闭区间端点（None 表示不限制）；None 不按 0 处理。"""
    if value is None:
        return (f"value_missing: {domain} 原始值为 None"
                f"（不可评估，禁止按 0 归一）")
    if not _is_finite_num(value):
        return (f"value_invalid: {domain} 原始值非法（须为有限数，"
                f"拒绝布尔/NaN/Inf/非法类型）：{value!r}")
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
    low, high = float(bound["low"]), float(bound["high"])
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

    返回 (score, saturated)；saturated ∈ {None, "low", "high"}。
    真实零值按公式计算（不强制结果为 0）。"""
    t = (x - low) / (high - low)
    if t <= 0.0:
        return 0.0, "low"
    if t >= 1.0:
        return 100.0, "high"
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
    score, sat = _positive_normalize(float(value), low, high)
    return {"domain": domain, "score": score, "missing": False,
            "reason": None, "raw": float(value), "normalized": score,
            "snapshot": {"direction": "positive",
                         "reference_bounds": {"low": low, "high": high},
                         "unit": unit, "saturated": sat}}


def score_d1(value, reference):
    """D1 密度正向归一化（peak_per_m2，人/m²）。

    value：非负有限数（真实零值按公式计算；None 不按 0）；
    reference：{"low": L, "high": U, "unit": "人/m²"}，显式注入。"""
    return _score_positive("D1", value, reference,
                           unit=cr.DOMAIN_UNITS["D1"], lo=0.0)


def _validate_n_stag(v):
    """N_stag：非负整数（拒绝布尔、负值、非整数、NaN/Inf）。"""
    if v is None:
        return "value_missing: D3.N_stag 为 None（成分缺失，不按 0）"
    if isinstance(v, bool) or not isinstance(v, (int, float)) \
            or not math.isfinite(v):
        return (f"value_invalid: D3.N_stag={v!r} 非法（须为非负整数，"
                f"拒绝布尔/NaN/Inf/非法类型）")
    if not float(v).is_integer():
        return f"value_invalid: D3.N_stag={v!r} 非法（须为整数人数）"
    if v < 0:
        return f"value_out_of_range: D3.N_stag={v!r}（人，须非负）"
    return None


def _validate_d3_weights(weights):
    """D3 合成权重校验：默认等权 1/2（候选）；显式注入须合法且和为 1。"""
    if weights is None:
        return {"N_stag": 0.5, "growth_per_s": 0.5}, None
    if not isinstance(weights, dict):
        return None, "reference_invalid: D3 合成权重须为字典或 None（默认等权）"
    wn, wg = weights.get("N_stag"), weights.get("growth_per_s")
    for tag, v in (("N_stag", wn), ("growth_per_s", wg)):
        if not _is_finite_num(v) or not 0.0 < v < 1.0:
            return None, (f"reference_invalid: D3 权重 {tag}={v!r} 非法"
                          f"（须在 (0,1) 开区间，拒绝布尔/NaN/Inf）")
    if abs(float(wn) + float(wg) - 1.0) > 1e-9:
        return None, ("reference_invalid: D3 合成权重和须为 1"
                      f"（等权候选 0.5/0.5），实际 {wn!r}+{wg!r}")
    return {"N_stag": float(wn), "growth_per_s": float(wg)}, None


def score_d3(components, reference, weights=None):
    """D3 滞留域内合成：两成分分别正向归一化后加权合成（默认等权）。

    components：{"N_stag": 非负整数（人）, "growth_per_s": 有限数
        （人/s，允许负增长=衰减）}；缺任意成分 → D3 整体 missing；
    reference：{"N_stag": {low,high,unit}, "growth_per_s":
        {low,high,unit}}（成分级参考界，全部显式注入）；
    weights：可选，默认等权 1/2（候选，未冻结）。

    输出保留成分原始值、归一化值、单位、参考界及权重快照，并预留
    成分级异常证据所需信息（本轮不实现机制 2 触发与下限映射）。"""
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
        score_c, sat = _positive_normalize(float(v), low, high)
        f = score_c / 100.0    # 成分归一化值为 0–1，加权合成后再 ×100
        comp_raw[c] = float(v)
        comp_norm[c] = f
        snaps[c] = {"raw": float(v), "normalized": f, "unit": unit,
                    "reference_bounds": {"low": low, "high": high},
                    "saturated": sat, "weight": w[c]}
    composite = w["N_stag"] * comp_norm["N_stag"] \
        + w["growth_per_s"] * comp_norm["growth_per_s"]
    score = 100.0 * composite
    return {"domain": "D3", "score": score, "missing": False,
            "reason": None, "raw": comp_raw,
            "normalized": {"N_stag": comp_norm["N_stag"],
                           "growth_per_s": comp_norm["growth_per_s"],
                           "composite": score},
            "snapshot": {"direction": "positive（成分级分别归一化后合成）",
                         "components": snaps, "weights": dict(w),
                         "component_evidence_reserved": True,
                         "note": "成分级异常证据信息已预留；机制 2 触发与"
                                 "下限映射不在本批（M3 第一批限定实施）"}}


def _validate_d4_reference(reference, current_scope):
    """D4 阶段参考校验：合法返回 None，非法返回结构化原因。

    参考必须显式外部提供并具备：mu（有限且 > 0）、单位一致、版本留痕、
    已准入证据（admission.basis 区分正常通行/正常排队/稳定观演、
    evidence 非空留痕）、口径四要素（统计口径/空间/阶段/用途）；当前
    窗口口径必须与参考完全匹配。本轮不实现参考采集或准入算法。"""
    if reference is None:
        return "reference_missing: D4 阶段参考未提供（缺参考不伪造，不评分）"
    if not isinstance(reference, dict):
        return f"reference_invalid: D4 参考须为字典，实际 {reference!r}"
    mu = reference.get("mu")
    if not _is_finite_num(mu) or mu <= 0:
        return (f"reference_invalid: D4 参考 mu={mu!r} 非法"
                f"（须为有限正数，μ=0/负值/NaN/Inf/布尔均拒绝）")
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
    scope = reference.get("scope")
    if not isinstance(scope, dict):
        return ("reference_invalid: D4 参考缺口径四要素 scope"
                "（统计口径/空间/阶段/用途须齐全）")
    for k in D4_SCOPE_KEYS:
        if not isinstance(scope.get(k), str) or not scope[k].strip():
            return (f"reference_invalid: D4 参考 scope[{k!r}] 缺失或非法"
                    f"（统计口径/空间/阶段/用途须为非空字符串）")
    if scope["purpose"] != basis:
        return ("reference_invalid: D4 参考 scope.purpose 与准入语义 basis "
                "不一致（稳定观演参考不得套用于通行判读等）")
    if current_scope is None:
        return ("reference_scope_mismatch: 当前窗口口径未提供（统计口径/空间/"
                "阶段/用途须与参考匹配方可评分）")
    if not isinstance(current_scope, dict) \
            or any(current_scope.get(k) != scope[k] for k in D4_SCOPE_KEYS):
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
    mu = float(reference["mu"])
    # clip((μ−v)/μ, 0, 1)×100 ≡ 对 (μ−v) 在 [0, μ] 上做正向映射
    score, sat = _positive_normalize(mu - float(value), 0.0, mu)
    return {"domain": "D4", "score": score, "missing": False,
            "reason": None, "raw": float(value), "normalized": score,
            "snapshot": {"direction": "reverse（阶段参考偏离率）",
                         "formula": "clip((mu-v)/mu, 0, 1) * 100",
                         "mu": mu,
                         "reference_version": reference["version"],
                         "reference_admission": dict(reference["admission"]),
                         "reference_scope": dict(reference["scope"]),
                         "unit": cr.DOMAIN_UNITS["D4"],
                         "saturated": sat}}


def score_d6(value, reference, direction_admission=None):
    """D6 通道秩序正向归一化（reverse_ratio ∈ [0,1]）。

    仅明确单向主方向的 corridor 评分（direction_admission 须为显式
    断言 "single_main_direction"）；双向或方向属性未知时不评分——
    主方向存在不等于已证明单向通行。"""
    if direction_admission != D6_SINGLE:
        return _missing("D6",
                          "direction_not_admitted: D6 仅评分明确单向主方向"
                          " corridor；实际准入状态 "
                          f"{direction_admission!r}（双向/未知/未断言均不评分）")
    return _score_positive("D6", value, reference,
                           unit=cr.DOMAIN_UNITS["D6"], lo=0.0, hi=1.0)


def evaluate_scores(gating, indicator_states=None, references=None,
                    current_scopes=None, domain_context=None):
    """M3 集合级只读消费入口（P0.3 资格边界）。

    gating：csi_quality_gate.evaluate_gating 输出（只读，M4 原始
        valid_set 是归一化资格上界）；fault 不生成分值；
    indicator_states：与 gate 同构的指标状态（只读，取原始值/成分）；
    references：显式注入参考配置
        {"config_version": str,
         "bounds": {"D1": 界, "D3": {"N_stag": 界, "growth_per_s": 界},
                    "D6": 界},
         "D4": 阶段参考, "d3_weights": 可选}；
    current_scopes：{"D4": 口径四要素}；domain_context：{"D6":
        {"direction_admission": "single_main_direction"}} 等显式上下文。

    返回 {"output_state", "scores", "V_score", "missing",
          "reference_config_version", "normalization_snapshot",
          "diagnostic_only", "csi", "level", "eligibility_note"}；
    V_score ⊆ gating["valid_set"]；csi/level 恒 None；D2/D5/D7 强制
    pending/missing；D8 仅诊断；不产生 CSI 或 level，不宣称整体可评估。
    """
    if not isinstance(gating, dict) or "output_state" not in gating \
            or "valid_set" not in gating:
        raise ValueError("evaluate_scores: gating 须为 "
                         "csi_quality_gate.evaluate_gating 输出")
    out = {"output_state": gating["output_state"], "scores": {},
           "V_score": [], "missing": [], "reference_config_version": None,
           "normalization_snapshot": {},
           "diagnostic_only": {"D8": "diagnostic_only（M3 不消费趋势域）"},
           "csi": None, "level": None}
    state = gating["output_state"]
    if state == "fault":
        out["eligibility_note"] = "fault 不生成分值（M3 资格边界）"
        return out

    raw_v = list(gating.get("valid_set") or [])
    raw_v_set = set(raw_v)
    reason_map = {}
    for m in gating.get("missing") or []:
        if isinstance(m, dict) and m.get("domain"):
            reason_map[m["domain"]] = m.get("reason")
    refs = references if isinstance(references, dict) else None
    version = refs.get("config_version") if refs else None
    out["reference_config_version"] = version
    states = indicator_states if isinstance(indicator_states, dict) else {}
    scopes = current_scopes if isinstance(current_scopes, dict) else {}
    ctx = domain_context if isinstance(domain_context, dict) else {}
    bounds = (refs or {}).get("bounds") or {}

    def _attach(res):
        if res["snapshot"] is not None:
            res["snapshot"]["reference_config_version"] = version
        return res

    for d in cr.SCORING_DOMAINS:
        if d in PENDING_DOMAINS:
            # 强制 pending/missing：不评分、不得借归一化恢复资格
            res = _missing(d, PENDING_DOMAINS[d])
            out["scores"][d] = res
            out["missing"].append({"domain": d, "reason": res["reason"]})
            continue
        if d not in raw_v_set:
            res = _missing(d, "eligibility: 不在 M4 原始 valid_set"
                              "（归一化资格上界），M3 不得恢复门控未通过"
                              f"指标；M4 原因={reason_map.get(d)}")
            out["scores"][d] = res
            out["missing"].append({"domain": d, "reason": res["reason"]})
            continue
        st = states.get(d) or {}
        if d == "D1":
            res = score_d1(st.get("value"), bounds.get("D1"))
        elif d == "D3":
            res = score_d3(st.get("components"), bounds.get("D3"),
                           (refs or {}).get("d3_weights"))
        elif d == "D4":
            res = score_d4(st.get("value"), (refs or {}).get("D4"),
                           scopes.get("D4"))
        elif d == "D6":
            res = score_d6(st.get("value"), bounds.get("D6"),
                           (ctx.get("D6") or {}).get("direction_admission"))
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
    if not set(out["V_score"]) <= raw_v_set:
        raise AssertionError("V_score 必须是 M4 原始 valid_set 的子集")
    out["eligibility_note"] = (
        "V_score ⊆ M4 原始 valid_set；归一化参考无效域已退出 V_score；"
        "M3 不产生 CSI/level，不宣称整体状态可评估；正式评分许可仍由"
        " M2/M4（formal_scoring_permitted=false）控制")
    return out
