# -*- coding: utf-8 -*-
"""CSI M4 质量门控模块（PR #22 复审 P0.1 整改版，rq2/csi-m2-m4-v1）。

职责（docs/CSIM4质量门控规则表.md v3 + PR #22 复审 P0.1）：
- 输入 M2 适用性输出 + 各指标质量状态（M1 语义：valid/degraded/missing）
  + 候选门控参数；
- 按门控优先级 A→B→C→D 判定输出态（fault/unavailable/partial/
  computable），未匹配可计算条件默认 unavailable；
- 产出有效集合 V、质量原因码、机制 2/3 候选触发证据；
- **只负责评分资格、有效集合、质量原因及候选触发证据；不计算 CSI 或
  实际人群等级**（csi/level 恒为 null；M3/M5/M6 继续 HOLD）。

PR #22 复审整改要点（P0.1）：
- 有效集合 V 采用**统一可靠资格判定**（五项全满足方可入 V）：
  1) 指标属于适用集合 A；2) 必要配置已就绪（不在 config_not_ready）；
  3) 指标状态为 valid；4) scoring_eligible 为**严格布尔 true**
     （禁止 bool("false") 等宽松转换，非布尔输入按非法拒绝）；
  5) 原始值有限且合法、必需输入成分完整（D3 分别检查 N_stag 与
     growth_per_s 原始输入，M4 不提前归一化或合成）；
- valid 但 value=None、资格 false 或必要配置未就绪的指标一律不得
  进入 V；关键域不可评分 → unavailable；有效集合为空无条件不可评估；
- 校验 A、V、关键集合的唯一性与子集关系（违反 → 优先级 A fault）；
- 机制 2/3 **复用上述可靠资格**：低覆盖、降级（degraded）、配置未
  就绪的指标均不得触发；机制 2 候选阈值按指标域及单位独立配置
  （mech2_candidate_lines），不得用一个原始数值阈值跨密度、滞留与
  逆向比例；未会签方向及尚未形成 D3 合成值时不虚构异常分值；
- 有效高密度与其他关键域缺失并发时，正式 gate 入口（evaluate_gating）
  **直接输出**独立 density_hint，不要求调用方额外调用 helper；
  fault 状态不产生提示证据；CSI 及普通等级保持 null。

三机制（禁止混用）：
1. 机制 1 关键缺失禁止评分（优先级 A/B）；
2. 机制 2 仅可靠 valid 关键指标严重异常触发（degraded 下界不触发）；
3. 机制 3 有效高密度独立立即升级（不被普通平均或持续确认抵消；
   degraded 密度不得作为升级依据）。当前仅输出候选触发证据，不做
   实际等级赋值；最终映射待 M5/M6。

用法（仓库根目录）：
    python code/tests/test_csi_m4_quality_gate.py
"""
import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import csi_rules as cr               # noqa: E402

VALID, DEGRADED, MISSING = "valid", "degraded", "missing"


def _is_finite_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) \
        and math.isfinite(v)


def _norm_states(indicator_states):
    """指标状态结构校验（非法即拒绝，禁止静默截断/宽松转换）。

    scoring_eligible 必须为严格布尔（bool("false") 等宽松转换禁止）；
    D3 允许携带 components={"N_stag", "growth_per_s"} 原始成分（M4 不
    合成，仅查成分完整与质量）。非法 → ValueError（由 evaluate_gating
    适配为优先级 A fault）。"""
    out = {}
    for d in cr.SCORING_DOMAINS:
        s = (indicator_states or {}).get(d)
        if s is None:
            out[d] = {"status": MISSING, "reason": "state_not_provided",
                      "value": None, "components": None,
                      "scoring_eligible": False}
            continue
        st = s.get("status")
        if st not in (VALID, DEGRADED, MISSING):
            raise ValueError(f"{d} 状态非法：{st!r}")
        v = s.get("value")
        if v is not None and not _is_finite_num(v):
            raise ValueError(f"{d} value 非法：{v!r}")
        # 原始值范围校验（本轮裁定 §二）：D1/D2/D4/D7 非负有限；
        # D5/D6 ∈ [0,1]；合法零值接受（真实空场 0、零流量、零比例）。
        # 越界 → 结构化 fault（不进入 V、不触发机制 2/3）。
        if v is not None:
            if d in ("D1", "D2", "D4", "D7") and v < 0:
                raise ValueError(
                    f"{d} 原始值越界：{v!r}（{cr.DOMAIN_UNITS[d]}，须非负）")
            if d in ("D5", "D6") and not (0.0 <= v <= 1.0):
                raise ValueError(
                    f"{d} 原始值越界：{v!r}（比例域，须 ∈ [0,1]）")
        el = s.get("scoring_eligible", False)
        if not isinstance(el, bool):
            raise ValueError(
                f"{d} scoring_eligible 非法：{el!r}（须为严格布尔）")
        comp = s.get("components")
        if comp is not None:
            if not isinstance(comp, dict):
                raise ValueError(f"{d} components 非法：{comp!r}")
            for k, cv in comp.items():
                if cv is None or not _is_finite_num(cv):
                    raise ValueError(f"{d} components[{k!r}] 非法：{cv!r}")
            if d == "D3":
                n_stag = comp.get("N_stag")
                if n_stag is not None and (
                        isinstance(n_stag, bool) or n_stag < 0
                        or not float(n_stag).is_integer()):
                    raise ValueError(
                        f"D3 components['N_stag'] 越界：{n_stag!r}"
                        "（滞留人数须为非负整数）")
                # growth_per_s 允许负数（衰减），只要求有限（上面已校验）
        out[d] = {"status": st, "reason": s.get("reason"), "value": v,
                  "components": comp, "scoring_eligible": el}
    return out


def _components_complete(domain, st):
    """必需输入成分完整性：D3 = N_stag 与 growth_per_s 分别有限；
    其余域 = 标量 value 有限。"""
    if domain == "D3":
        comp = st.get("components") or {}
        return _is_finite_num(comp.get("N_stag")) \
            and _is_finite_num(comp.get("growth_per_s"))
    return _is_finite_num(st.get("value"))


def evaluate_gating(applicability, indicator_states, gating_params=None,
                    fault_reasons=None):
    """M4 门控判定。

    applicability：csi_applicability.evaluate_applicability 输出；
    indicator_states：{D1..D7: {"status", "reason", "value",
        "components"(D3 可选), "scoring_eligible"}}；
    gating_params：csi_rules.DEFAULT_PARAMS 同构（全部参数化，候选值）；
    fault_reasons：调用方契约硬失败原因列表（非空 → 优先级 A）。

    返回 {"output_state", "valid_set", "applicable", "critical", "missing",
          "degraded", "config_not_ready", "trigger_evidence",
          "density_hint", "csi", "level"}；csi/level 恒为 null（M4 不做
          实际评分/等级）。density_hint 由本入口直接产出（有效高密度 ∧
          关键缺失并发时），fault 状态不产生提示证据。
    """
    base = {"valid_set": [], "applicable": [], "critical": [],
            "missing": [], "degraded": [], "config_not_ready": [],
            "trigger_evidence": {"mechanism2": None, "mechanism3": None},
            "density_hint": None, "csi": None, "level": None}

    # ---- 优先级 A：非法输入（非法配置/状态统一结构化 fault）--------------
    try:
        params = cr.validate_params(gating_params)
        states = _norm_states(indicator_states)
    except ValueError as e:
        base["output_state"] = "fault"
        base["fault_reasons"] = list(fault_reasons or []) \
            + [f"invalid_input: {e}"]
        return base
    faults = list(fault_reasons or []) + list(
        (applicability or {}).get("config_invalid") or [])
    if faults:
        base["output_state"] = "fault"
        base["fault_reasons"] = faults
        return base

    app = applicability or {}
    applicable = list(app.get("applicable") or [])
    critical = list(app.get("critical") or [])
    base["applicable"] = applicable
    base["critical"] = critical
    base["config_not_ready"] = list(app.get("config_not_ready") or [])
    # M2 透传（本轮裁定 §二）：正式评分许可、D8 拓扑会签状态与候选规则
    # 版本进入最终门控结果；formal_scoring_permitted 恒 False 期间，
    # computable/partial 仅表示候选计算资格，不代表正式评分授权。
    base["formal_scoring_permitted"] = bool(
        app.get("formal_scoring_permitted"))
    base["topology_pending_signoff"] = bool(
        app.get("topology_pending_signoff", True))
    base["rules_config_version"] = app.get("rules_config_version")
    base["eligibility_note"] = (
        "computable/partial 仅表示当前候选计算资格，不代表正式评分授权"
        "（D8 拓扑/D3 合成/方向口径会签前 formal_scoring_permitted=false）")
    not_ready = {e["domain"]: e["reason"] for e in base["config_not_ready"]}

    # ---- 集合唯一性与子集关系校验（违反 → 优先级 A fault）----------------
    if len(set(applicable)) != len(applicable) \
            or any(d not in cr.SCORING_DOMAINS for d in applicable):
        base["output_state"] = "fault"
        base["fault_reasons"] = [
            "applicability_set_invalid: 适用集合含重复或未知域"]
        return base
    if len(set(critical)) != len(critical) \
            or any(d not in applicable for d in critical):
        base["output_state"] = "fault"
        base["fault_reasons"] = [
            "applicability_set_invalid: 关键集合须为适用集合子集"]
        return base

    # ---- 统一可靠资格与有效集合 V ----------------------------------------
    # 五项：∈A ∧ 配置就绪 ∧ status=valid ∧ scoring_eligible 严格 true ∧
    #       原始值/成分有限完整。valid 但 value=None、资格 false 或配置
    #       未就绪一律不得进入 V。
    def _reliable(d):
        st = states[d]
        return d in applicable and d not in not_ready \
            and st["status"] == VALID and st["scoring_eligible"] is True \
            and _components_complete(d, st)

    for d in applicable:
        st = states[d]
        if d in not_ready:
            # 配置未就绪：保留适用性但不入 V，按 missing 语义登记原因
            base["missing"].append({"domain": d, "reason": not_ready[d]})
        elif st["status"] == VALID and not st["scoring_eligible"]:
            # valid 但评分资格 false（低覆盖等）：不入 V，原因留痕
            base["missing"].append(
                {"domain": d,
                 "reason": st["reason"] or "scoring_eligible_false"})
        elif st["status"] == VALID and not _components_complete(d, st):
            # valid 但原始值缺失/成分不完整：不入 V（禁止补 0）
            base["missing"].append(
                {"domain": d,
                 "reason": st["reason"] or "incomplete_raw_inputs"})
        elif st["status"] == VALID:
            base["valid_set"].append(d)
        elif st["status"] == DEGRADED:
            base["degraded"].append({"domain": d, "reason": st["reason"]})
        else:
            base["missing"].append({"domain": d,
                                    "reason": st["reason"]
                                    or not_ready.get(d)})
    # config_not_ready 域若不在 applicable 中（如 circulation 诊断
    # 剔除的 D3/D7），以 missing 语义登记其原因（M4 v3 §三）
    for d, reason in not_ready.items():
        if d not in applicable and all(m["domain"] != d
                                       for m in base["missing"]):
            base["missing"].append({"domain": d, "reason": reason})

    valid_set = set(base["valid_set"])

    # ---- 机制 2/3 候选触发证据（复用统一可靠资格；degraded/低覆盖/
    #      配置未就绪均不触发；按指标域及单位独立配置候选阈值）-----------
    mech2 = None
    for d in critical:
        if not _reliable(d):
            continue
        line = params["mech2_candidate_lines"].get(d)
        if line is None:
            continue
        v = states[d]["value"]
        if not _is_finite_num(v):
            continue    # 如 D3 尚无合成标量：不虚构异常分值
        if line["low"] is not None and v < line["low"]:
            mech2 = {"domain": d, "value": v, "line": line["low"],
                     "direction": "low", "unit": line["unit"]}
            break
        if line["high"] is not None and v > line["high"]:
            mech2 = {"domain": d, "value": v, "line": line["high"],
                     "direction": "high", "unit": line["unit"]}
            break
    mech3 = None
    if _reliable("D1") and params["high_density_threshold"] is not None \
            and states["D1"]["value"] > params["high_density_threshold"]:
        mech3 = {"fired": True, "density": states["D1"]["value"],
                 "threshold": params["high_density_threshold"],
                 "density_valid": True, "unit": cr.DOMAIN_UNITS["D1"]}
    base["trigger_evidence"]["mechanism2"] = mech2
    base["trigger_evidence"]["mechanism3"] = mech3

    # ---- 优先级 B/C/D ------------------------------------------------------
    if not applicable:
        base["output_state"] = "unavailable"
        base["reason"] = "empty_applicable_set"
        return base
    if not base["valid_set"]:
        base["output_state"] = "unavailable"
        base["reason"] = "empty_valid_set"
        return base
    if not all(d in valid_set for d in critical):
        base["output_state"] = "unavailable"
        base["reason"] = "critical_domain_not_valid"
        # 有效高密度 ∧ 关键域缺失并发：CSI/普通等级保持 null，独立密度
        # 提示由正式 gate 入口直接另列（m4-12；fault 已提前返回）
        if mech3 and mech3.get("fired"):
            base["density_hint"] = _density_hint(mech3)
        return base
    if len(base["valid_set"]) < params["min_valid_domains"]:
        base["output_state"] = "unavailable"
        base["reason"] = "insufficient_valid_domains"
        return base
    non_critical_issue = any(
        m["domain"] not in critical for m in base["missing"]) or \
        base["degraded"]
    if non_critical_issue:
        base["output_state"] = "partial"
        base["reason"] = None
        return base
    if valid_set == set(applicable):
        base["output_state"] = "computable"
        # 机制 3 与完全可算并发：仍只出证据，等级赋值不在 M4
        return base
    base["output_state"] = "unavailable"   # 未匹配可计算条件默认 unavailable
    base["reason"] = "unmatched_computable_conditions"
    # 有效高密度 ∧ 关键缺失并发（unavailable）：独立密度提示直接另列
    if mech3 and mech3.get("fired"):
        base["density_hint"] = _density_hint(mech3)
    return base


def _density_hint(mech3):
    return {"density": mech3["density"], "threshold": mech3["threshold"],
            "unit": mech3.get("unit"),
            "note": "独立密度提示；最终等级映射待 M5/M6"}
