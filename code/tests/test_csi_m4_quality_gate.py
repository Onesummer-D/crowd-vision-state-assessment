# -*- coding: utf-8 -*-
"""CSI M4 质量门控决策用例回归（14 fixture：m4-01..14）。

依据 docs/CSIM4质量门控规则表.md（v3）与
docs/CSIM2M4决策用例fixture规格.md（v1）。断言实际错误输出（输出态、
原因码、valid 集合、触发证据、csi/level 为 null），不得仅检查质量
标记存在。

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
    check("fixture 数量（14 个：m4-01..14）", len(files) == 14,
          str([p.name for p in files]))
    for fp in files:
        case = json.loads(fp.read_text(encoding="utf-8"))
        cid = case["case_id"]
        exp = case["expected"]
        r = m4.evaluate_gating(case["applicability"],
                               case["indicator_states"],
                               case["gating_params"])
        if case.get("use_hint"):
            r = m4.density_hint_if_orphan(r)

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
            check(f"{cid} 独立密度提示另列",
                  h is not None and h["density"] == exp["density_hint"]
                  and "M5/M6" in h["note"], str(h))
        if exp.get("csi_null"):
            check(f"{cid} csi/level 恒 null（M4 不做评分/等级）",
                  r["csi"] is None and r["level"] is None)

        # 通用不变量：fault/unavailable 不产生分值；degraded 不入 V
        if exp["output_state"] in ("fault", "unavailable"):
            check(f"{cid} 不变量：无分值输出",
                  r["csi"] is None and r["level"] is None)
        vd = {m["domain"] for m in r["degraded"]}
        check(f"{cid} 不变量：degraded 不入有效集合",
              not (vd & set(r["valid_set"])))

    # 负向：指标状态非法值显式拒绝（禁止静默截断）
    try:
        m4.evaluate_gating(
            {"applicable": ["D1"], "critical": ["D1"],
             "config_not_ready": []},
            {"D1": {"status": "weird", "reason": None, "value": 1.0,
                    "scoring_eligible": True}})
        check("负向：非法状态拒绝", False, "未抛异常")
    except ValueError as e:
        check("负向：非法状态拒绝", "D1" in str(e), str(e))
    # 负向：门控参数非法（负数阈值）显式拒绝
    try:
        m4.evaluate_gating({"applicable": ["D1"], "critical": ["D1"],
                            "config_not_ready": []},
                           {"D1": {"status": "valid", "reason": None,
                                   "value": 1.0, "scoring_eligible": True}},
                           {"min_valid_domains": -1})
        check("负向：非法门控参数拒绝", False, "未抛异常")
    except ValueError as e:
        check("负向：非法门控参数拒绝", "min_valid_domains" in str(e), str(e))
    # 负向：契约硬失败原因 → 优先级 A fault
    r = m4.evaluate_gating(
        {"applicable": ["D1"], "critical": ["D1"], "config_not_ready": []},
        {"D1": {"status": "valid", "reason": None, "value": 1.0,
                "scoring_eligible": True}},
        fault_reasons=["frame_status_incomplete"])
    check("负向：契约硬失败 → fault", r["output_state"] == "fault"
          and "frame_status_incomplete" in r["fault_reasons"])
    # 机制 2：valid 关键异常触发，degraded 不触发
    r = m4.evaluate_gating(
        {"applicable": ["D1", "D2"], "critical": ["D1"],
         "config_not_ready": []},
        {"D1": {"status": "valid", "reason": None, "value": 9.9,
                "scoring_eligible": True},
         "D2": {"status": "valid", "reason": None, "value": 1.0,
                "scoring_eligible": True}},
        {"extreme_high": 5.0, "min_valid_domains": 2})
    m2e = r["trigger_evidence"]["mechanism2"]
    check("机制2：valid 关键异常触发证据",
          m2e is not None and m2e["domain"] == "D1"
          and m2e["value"] == 9.9 and m2e["direction"] == "high", str(m2e))
    r = m4.evaluate_gating(
        {"applicable": ["D1", "D2"], "critical": ["D1"],
         "config_not_ready": []},
        {"D1": {"status": "degraded", "reason": "lower_bound",
                "value": 9.9, "scoring_eligible": False},
         "D2": {"status": "valid", "reason": None, "value": 1.0,
                "scoring_eligible": True}},
        {"extreme_high": 5.0, "min_valid_domains": 2})
    check("机制2：degraded 下界不触发",
          r["trigger_evidence"]["mechanism2"] is None)

    print(f"\nM4 用例 {'全部通过' if not FAILS else '失败'}："
          f"{len(files)} fixture + 5 负向/机制专项")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
