# -*- coding: utf-8 -*-
"""CSI M4 质量门控决策用例回归（16 fixture：m4-01..16）。

依据 docs/CSIM4质量门控规则表.md（v3）、
docs/CSIM2M4决策用例fixture规格.md（v1）与 PR #22 复审 P0.1。
断言实际错误输出（输出态、原因码、有效集合实际成员、触发证据、
density_hint 由正式 gate 入口直接产出、csi/level 为 null），不得仅
检查质量标记存在或只断言集合数量。

PR #22 复审整改（P0.1）：
- 有效集合 V 采用统一可靠资格（适用 ∧ 配置就绪 ∧ valid ∧ 资格严格
  true ∧ 原始值/成分有限完整）；valid 但资格 false/配置未就绪不得入 V；
- 有效集合为空无条件不可评估（empty_valid_set）；
- m4-12：正式 gate 入口直接产出 density_hint（不再调用 helper）；
- 新增 m4-15（valid 但资格 false）/ m4-16（valid 但配置未就绪）隔离
  反例；机制 2 按指标域及单位独立配置候选阈值。

用法（仓库根目录）：
    python code/tests/test_csi_m4_quality_gate.py
"""
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import csi_quality_gate as m4      # noqa: E402

FIX = Path(__file__).resolve().parent / "fixtures" / "csi_m4_cases"
FAILS = []


def check(name, cond, detail=""):
    if cond:
        print(f"[PASS] {name}")
    else:
        FAILS.append(name)
        print(f"[FAIL] {name} {detail}")


def main():
    files = sorted(FIX.glob("*.json"))
    check("fixture 数量（16 个：m4-01..16）", len(files) == 16,
          str([p.name for p in files]))
    for fp in files:
        case = json.loads(fp.read_text(encoding="utf-8"))
        cid = case["case_id"]
        exp = case["expected"]
        # 正式 gate 入口直接判定（density_hint 由入口产出，不另调 helper）
        r = m4.evaluate_gating(case["applicability"],
                               case["indicator_states"],
                               case["gating_params"])

        check(f"{cid} 输出态={exp['output_state']}",
              r["output_state"] == exp["output_state"],
              f"got {r['output_state']} reason={r.get('reason')}")
        if "reason" in exp:
            check(f"{cid} 原因码={exp['reason']}",
                  r.get("reason") == exp["reason"],
                  f"got {r.get('reason')}")
        if "n_valid" in exp:
            check(f"{cid} 有效集合大小={exp['n_valid']}",
                  len(r["valid_set"]) == exp["n_valid"],
                  f"got {len(r['valid_set'])} {r['valid_set']}")
        if "valid_set" in exp:
            check(f"{cid} 有效集合实际成员",
                  r["valid_set"] == exp["valid_set"],
                  f"got {r['valid_set']}")
        if "missing" in exp:
            got = {(m["domain"], m["reason"]) for m in r["missing"]}
            want = {(m["domain"], m["reason"]) for m in exp["missing"]}
            check(f"{cid} missing 明细", got == want,
                  f"got {got}")
        if "degraded" in exp:
            got = {(m["domain"], m["reason"]) for m in r["degraded"]}
            want = {(m["domain"], m["reason"]) for m in exp["degraded"]}
            check(f"{cid} degraded 明细", got == want, f"got {got}")
        if "fault_contains" in exp:
            check(f"{cid} fault 原因",
                  any(exp["fault_contains"] in f
                      for f in r.get("fault_reasons", [])),
                  str(r.get("fault_reasons")))
        if "mech3_fired" in exp:
            m3 = (r["trigger_evidence"] or {}).get("mechanism3")
            check(f"{cid} 机制3 触发={exp['mech3_fired']}",
                  (m3 is not None and m3.get("fired") is True)
                  == exp["mech3_fired"],
                  f"got {m3}")
        if "density_hint" in exp:
            h = r.get("density_hint")
            check(f"{cid} 正式入口直接产出独立密度提示",
                  h is not None and h["density"] == exp["density_hint"]
                  and "M5/M6" in h["note"], str(h))
        if exp.get("csi_null"):
            check(f"{cid} csi/level 恒 null（M4 不做评分/等级）",
                  r["csi"] is None and r["level"] is None)

        # 通用不变量：fault/unavailable 不产生分值；degraded 不入 V；
        # valid 但资格 false / 配置未就绪不入 V
        if exp["output_state"] in ("fault", "unavailable"):
            check(f"{cid} 不变量：无分值输出",
                  r["csi"] is None and r["level"] is None)
        vd = {m["domain"] for m in r["degraded"]}
        check(f"{cid} 不变量：degraded 不入有效集合",
              not (vd & set(r["valid_set"])))
        nr = {e["domain"] for e in r["config_not_ready"]}
        check(f"{cid} 不变量：配置未就绪不入有效集合",
              not (nr & set(r["valid_set"])))
        vset = set(r["valid_set"])
        elig_false = {d for d, s in case["indicator_states"].items()
                      if s.get("status") == "valid"
                      and s.get("scoring_eligible") is not True}
        check(f"{cid} 不变量：valid 但资格非 true 不入有效集合",
              not (elig_false & vset))

    # 负向：指标状态非法值 → 统一结构化 fault（禁止静默截断）
    r = m4.evaluate_gating(
        {"applicable": ["D1"], "critical": ["D1"],
         "config_not_ready": []},
        {"D1": {"status": "weird", "reason": None, "value": 1.0,
                "scoring_eligible": True}})
    check("负向：非法状态 → fault", r["output_state"] == "fault"
          and any("D1" in f for f in r.get("fault_reasons", [])),
          str(r.get("fault_reasons")))
    # 负向：门控参数非法（负数阈值/未知配置项）→ 统一结构化 fault
    r = m4.evaluate_gating({"applicable": ["D1"], "critical": ["D1"],
                            "config_not_ready": []},
                           {"D1": {"status": "valid", "reason": None,
                                   "value": 1.0, "scoring_eligible": True}},
                           {"min_valid_domains": -1})
    check("负向：非法门控参数 → fault", r["output_state"] == "fault"
          and any("min_valid_domains" in f
                  for f in r.get("fault_reasons", [])),
          str(r.get("fault_reasons")))
    r = m4.evaluate_gating({"applicable": ["D1"], "critical": ["D1"],
                            "config_not_ready": []},
                           {"D1": {"status": "valid", "reason": None,
                                   "value": 1.0, "scoring_eligible": True}},
                           {"coverage_min": 1.5})
    check("负向：coverage_min 越界(0,1] → fault",
          r["output_state"] == "fault"
          and any("coverage_min" in f for f in r.get("fault_reasons", [])),
          str(r.get("fault_reasons")))
    r = m4.evaluate_gating({"applicable": ["D1"], "critical": ["D1"],
                            "config_not_ready": []},
                           {"D1": {"status": "valid", "reason": None,
                                   "value": 1.0, "scoring_eligible": True}},
                           {"unknown_key": 1})
    check("负向：未知配置项 → fault",
          r["output_state"] == "fault"
          and any("unknown_key" in f for f in r.get("fault_reasons", [])),
          str(r.get("fault_reasons")))
    # 负向：scoring_eligible 非布尔（禁止 bool("false") 宽松转换）→ fault
    r = m4.evaluate_gating({"applicable": ["D1"], "critical": ["D1"],
                            "config_not_ready": []},
                           {"D1": {"status": "valid", "reason": None,
                                   "value": 1.0,
                                   "scoring_eligible": "false"}})
    check("负向：scoring_eligible 非布尔 → fault（禁宽松转换）",
          r["output_state"] == "fault"
          and any("scoring_eligible" in f
                  for f in r.get("fault_reasons", [])),
          str(r.get("fault_reasons")))
    # 负向：契约硬失败原因 → 优先级 A fault
    r = m4.evaluate_gating(
        {"applicable": ["D1"], "critical": ["D1"], "config_not_ready": []},
        {"D1": {"status": "valid", "reason": None, "value": 1.0,
                "scoring_eligible": True}},
        fault_reasons=["frame_status_incomplete"])
    check("负向：契约硬失败 → fault", r["output_state"] == "fault"
          and "frame_status_incomplete" in r["fault_reasons"])

    # 机制 2：valid 关键异常触发，degraded/低覆盖（资格 false）/配置未
    # 就绪不触发；候选阈值按指标域及单位独立配置
    LINES = {"D1": {"low": None, "high": 5.0, "unit": "人/m²"}}
    r = m4.evaluate_gating(
        {"applicable": ["D1", "D2"], "critical": ["D1"],
         "config_not_ready": []},
        {"D1": {"status": "valid", "reason": None, "value": 9.9,
                "scoring_eligible": True},
         "D2": {"status": "valid", "reason": None, "value": 1.0,
                "scoring_eligible": True}},
        {"mech2_candidate_lines": LINES, "min_valid_domains": 2})
    m2e = r["trigger_evidence"]["mechanism2"]
    check("机制2：valid 关键异常触发证据（按域+单位）",
          m2e is not None and m2e["domain"] == "D1"
          and m2e["value"] == 9.9 and m2e["direction"] == "high"
          and m2e["unit"] == "人/m²", str(m2e))
    r = m4.evaluate_gating(
        {"applicable": ["D1", "D2"], "critical": ["D1"],
         "config_not_ready": []},
        {"D1": {"status": "degraded", "reason": "lower_bound",
                "value": 9.9, "scoring_eligible": False},
         "D2": {"status": "valid", "reason": None, "value": 1.0,
                "scoring_eligible": True}},
        {"mech2_candidate_lines": LINES, "min_valid_domains": 2})
    check("机制2：degraded 下界不触发",
          r["trigger_evidence"]["mechanism2"] is None)
    r = m4.evaluate_gating(
        {"applicable": ["D1", "D2"], "critical": ["D1"],
         "config_not_ready": []},
        {"D1": {"status": "valid", "reason": "low_window_coverage",
                "value": 9.9, "scoring_eligible": False},
         "D2": {"status": "valid", "reason": None, "value": 1.0,
                "scoring_eligible": True}},
        {"mech2_candidate_lines": LINES, "min_valid_domains": 2})
    check("机制2：低覆盖（资格 false）不触发",
          r["trigger_evidence"]["mechanism2"] is None)
    r = m4.evaluate_gating(
        {"applicable": ["D1", "D2"], "critical": ["D1"],
         "config_not_ready": [
             {"domain": "D1", "reason": "direction_pending_signoff"}]},
        {"D1": {"status": "valid", "reason": None, "value": 9.9,
                "scoring_eligible": True},
         "D2": {"status": "valid", "reason": None, "value": 1.0,
                "scoring_eligible": True}},
        {"mech2_candidate_lines": LINES, "min_valid_domains": 2})
    check("机制2：配置未就绪不触发",
          r["trigger_evidence"]["mechanism2"] is None)
    # 机制 2：D3 尚无合成标量（仅成分）时不虚构异常分值
    r = m4.evaluate_gating(
        {"applicable": ["D1", "D3"], "critical": ["D1", "D3"],
         "config_not_ready": []},
        {"D1": {"status": "valid", "reason": None, "value": 1.0,
                "scoring_eligible": True},
         "D3": {"status": "valid", "reason": None, "value": None,
                "components": {"N_stag": 50, "growth_per_s": 0.9},
                "scoring_eligible": True}},
        {"mech2_candidate_lines": {"D3": {"low": None, "high": 0.5,
                                          "unit": "人 与 人/s"}},
         "min_valid_domains": 2})
    check("机制2：D3 未合成不虚构异常分值",
          r["trigger_evidence"]["mechanism2"] is None)
    check("D3 成分完整且 valid → 入有效集合（不合成、不归一化）",
          r["valid_set"] == ["D1", "D3"]
          and r["output_state"] == "computable", str(r["valid_set"]))
    # 机制 2：跨域阈值独立配置（D1 越线不套用 D6 的逆向比例阈值）
    r = m4.evaluate_gating(
        {"applicable": ["D1", "D2"], "critical": ["D1"],
         "config_not_ready": []},
        {"D1": {"status": "valid", "reason": None, "value": 0.9,
                "scoring_eligible": True},
         "D2": {"status": "valid", "reason": None, "value": 1.0,
                "scoring_eligible": True}},
        {"mech2_candidate_lines": {"D6": {"low": None, "high": 0.5,
                                          "unit": "[0,1]"}},
         "min_valid_domains": 2})
    check("机制2：阈值按域独立（D6 线不套 D1）",
          r["trigger_evidence"]["mechanism2"] is None)
    # 有效集合为空 → 无条件不可评估
    r = m4.evaluate_gating(
        {"applicable": ["D1", "D2"], "critical": ["D1"],
         "config_not_ready": []},
        {"D1": {"status": "missing", "reason": "low_window_coverage",
                "value": None, "scoring_eligible": False},
         "D2": {"status": "missing", "reason": "tracks_insufficient",
                "value": None, "scoring_eligible": False}})
    check("有效集合为空 → unavailable（empty_valid_set）",
          r["output_state"] == "unavailable"
          and r.get("reason") == "empty_valid_set", str(r.get("reason")))

    print(f"\nM4 用例 {'全部通过' if not FAILS else '失败'}："
          f"{len(files)} fixture + 13 负向/机制专项")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
