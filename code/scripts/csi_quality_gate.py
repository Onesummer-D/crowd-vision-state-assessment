# -*- coding: utf-8 -*-
"""CSI M4 质量门控模块（终审放行实施，rq2/csi-m2-m4-v1）。

职责（docs/CSIM4质量门控规则表.md v3）：
- 输入 M2 适用性输出 + 各指标质量状态（M1 语义：valid/degraded/missing）
  + 候选门控参数；
- 按门控优先级 A→B→C→D 判定输出态（fault/unavailable/partial/
  computable），未匹配可计算条件默认 unavailable；
- 产出有效集合 V（degraded 默认不入 V）、质量原因码、机制 2/3 候选
  触发证据；
- **只负责评分资格、有效集合、质量原因及候选触发证据；不计算 CSI 或
  实际人群等级**（csi/level 恒为 null；M3/M5/M6 继续 HOLD）。

三机制（禁止混用）：
1. 机制 1 关键缺失禁止评分（优先级 A/B）；
2. 机制 2 仅可靠 valid 关键指标严重异常触发（degraded 下界不触发）；
3. 机制 3 有效高密度独立立即升级（不被普通平均或持续确认抵消；
   degraded 密度不得作为升级依据）。当前仅输出候选触发证据，不做
   实际等级赋值；机制 3 与关键域缺失并发时 CSI/等级保持 null，
   独立密度提示另列（density_hint），最终映射待 M5/M6。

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


def _norm_states(indicator_states):
    """指标状态结构校验（非法即拒绝，禁止静默截断）。"""
    out = {}
    for d in cr.SCORING_DOMAINS:
        s = (indicator_states or {}).get(d)
        if s is None:
            out[d] = {"status": MISSING, "reason": "state_not_provided",
                      "value": None, "scoring_eligible": False}
            continue
        st = s.get("status")
        if st not in (VALID, DEGRADED, MISSING):
            raise ValueError(f"{d} 状态非法：{st!r}")
        v = s.get("value")
        if v is not None and (not isinstance(v, (int, float))
                              or isinstance(v, bool)
                              or not math.isfinite(v)):
            raise ValueError(f"{d} value 非法：{v!r}")
        out[d] = {"status": st, "reason": s.get("reason"),
                  "value": v,
                  "scoring_eligible": bool(s.get("scoring_eligible"))}
    return out


def evaluate_gating(applicability, indicator_states, gating_params=None,
                    fault_reasons=None):
    """M4 门控判定。

    applicability：csi_applicability.evaluate_applicability 输出；
    indicator_states：{D1..D7: {"status", "reason", "value",
                                 "scoring_eligible"}}；
    gating_params：csi_rules.DEFAULT_PARAMS 同构（全部参数化，候选值）；
    fault_reasons：调用方契约硬失败原因列表（非空 → 优先级 A）。

    返回 {"output_state", "valid_set", "applicable", "critical", "missing",
          "degraded", "config_not_ready", "trigger_evidence",
          "density_hint", "csi", "level"}；csi/level 恒为 null（M4 不做
          实际评分/等级）。
    """
    params = cr.validate_params(gating_params)
    states = _norm_states(indicator_states)

    base = {"valid_set": [], "applicable": [], "critical": [],
            "missing": [], "degraded": [], "config_not_ready": [],
            "trigger_evidence": {"mechanism2": None, "mechanism3": None},
            "density_hint": None, "csi": None, "level": None}

    # ---- 优先级 A：非法输入 ------------------------------------------------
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
    not_ready = {e["domain"]: e["reason"] for e in base["config_not_ready"]}

    # ---- 有效集合 V：degraded 默认不入 V；config_not_ready 不入 V --------
    for d in applicable:
        st = states[d]
        if st["status"] == VALID:
            base["valid_set"].append(d)
        elif st["status"] == DEGRADED:
            base["degraded"].append({"domain": d,
                                     "reason": st["reason"]})
        else:
            base["missing"].append({"domain": d,
                                    "reason": st["reason"]
                                    or not_ready.get(d)})
    # config_not_ready 域若不在 applicable/missing 中（如 circulation 诊断
    # 剔除的 D3/D7），以 missing 语义登记其原因（M4 v3 §三）
    for d, reason in not_ready.items():
        if d not in applicable and all(m["domain"] != d
                                       for m in base["missing"]):
            base["missing"].append({"domain": d, "reason": reason})

    valid_set = set(base["valid_set"])

    # ---- 机制 2/3 候选触发证据（仅 valid；degraded 不触发）---------------
    mech2, mech3 = None, None
    for d in critical:
        st = states[d]
        if st["status"] != VALID or st["value"] is None:
            continue
        v = st["value"]
        if params["extreme_low"] is not None and v < params["extreme_low"]:
            mech2 = {"domain": d, "value": v, "line": params["extreme_low"],
                     "direction": "low"}
            break
        if params["extreme_high"] is not None \
                and v > params["extreme_high"]:
            mech2 = {"domain": d, "value": v, "line": params["extreme_high"],
                     "direction": "high"}
            break
    d1 = states["D1"]
    if d1["status"] == VALID and d1["value"] is not None \
            and params["high_density_threshold"] is not None \
            and d1["value"] > params["high_density_threshold"]:
        mech3 = {"fired": True, "density": d1["value"],
                 "threshold": params["high_density_threshold"],
                 "density_valid": True}
    base["trigger_evidence"]["mechanism2"] = mech2
    base["trigger_evidence"]["mechanism3"] = mech3

    # ---- 优先级 B/C/D ------------------------------------------------------
    critical_valid = all(d in valid_set for d in critical)
    if not applicable:
        base["output_state"] = "unavailable"
        base["reason"] = "empty_applicable_set"
        return base
    if not critical_valid:
        base["output_state"] = "unavailable"
        base["reason"] = "critical_domain_not_valid"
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
        return base
    if valid_set == set(applicable):
        base["output_state"] = "computable"
        # 机制 3 与完全可算并发：仍只出证据，等级赋值不在 M4
        return base
    base["output_state"] = "unavailable"   # 未匹配可计算条件默认 unavailable
    base["reason"] = "unmatched_computable_conditions"
    return base


def density_hint_if_orphan(gating_result):
    """机制 3 并发关键缺失（m4-12）：CSI/普通等级保持 null，独立密度
    提示另列。返回补充了 density_hint 的结果副本（不修改入参）。"""
    r = dict(gating_result)
    m3 = (r.get("trigger_evidence") or {}).get("mechanism3")
    if m3 and m3.get("fired") and r.get("output_state") in (
            "fault", "unavailable"):
        r = dict(r)
        r["density_hint"] = {"density": m3["density"],
                             "threshold": m3["threshold"],
                             "note": "独立密度提示；最终等级映射待 M5/M6"}
    return r
