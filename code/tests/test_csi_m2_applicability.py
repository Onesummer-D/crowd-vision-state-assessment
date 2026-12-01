# -*- coding: utf-8 -*-
"""CSI M2 适用性决策用例回归（8 组 10 fixture：m2-01..08，m2-06 三子例）。

依据 docs/CSIM2四轴与适用性规则表.md（v3）、
docs/CSIM2M4决策用例fixture规格.md（v1）与 PR #22 复审 P0.2。
断言实际输出结构（适用集合/关键集合/结构不适用/配置未就绪/非法配置/
主方向生效/D8 诊断口径/系统模式/规则配置版本/方向会签状态），不得仅
检查标记存在。

PR #22 复审整改（P0.2）：
- m2-06c：entry + region_purpose 缺失 → D3/D7 保留适用性并标记
  config_not_ready（不再移出适用集合）；
- 关键集合 ⊆ 适用集合（瓶颈诊断优先于通行区 entry 诊断口径）；
- D8 恒输出 diagnostic_only + topology_pending_signoff；
- mode=formal 不直接等同正式评分许可（formal_scoring_permitted 恒
  False）；主方向零向量/空白版本 → config_invalid。

用法（仓库根目录）：
    python code/tests/test_csi_m2_applicability.py
"""
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import csi_applicability as m2     # noqa: E402
import csi_rules as cr             # noqa: E402

FIX = Path(__file__).resolve().parent / "fixtures" / "csi_m2_cases"
FAILS = []


def check(name, cond, detail=""):
    if cond:
        print(f"[PASS] {name}")
    else:
        FAILS.append(name)
        print(f"[FAIL] {name} {detail}")


def main():
    files = sorted(FIX.glob("*.json"))
    check("fixture 数量（10 个：m2-01..08 含 06 三子例）",
          len(files) == 10, str([p.name for p in files]))
    for fp in files:
        case = json.loads(fp.read_text(encoding="utf-8"))
        cid = case["case_id"]
        exp = case["expected"]
        r = m2.evaluate_applicability(case["zone"], case.get("signoffs"))

        if "config_invalid_contains" in exp:
            check(f"{cid} 非法配置 → config_invalid",
                  any(exp["config_invalid_contains"] in b
                      for b in r["config_invalid"]),
                  str(r["config_invalid"]))
            check(f"{cid} 非法配置 → 无适用集合",
                  r["applicable"] == [] and r["critical"] == [])
            continue

        check(f"{cid} 适用集合",
              r["applicable"] == exp["applicable"],
              f"got {r['applicable']}")
        if "critical" in exp:
            check(f"{cid} 关键集合",
                  r["critical"] == exp["critical"],
                  f"got {r['critical']}")
        if "not_applicable" in exp:
            check(f"{cid} 结构不适用",
                  r["not_applicable"] == exp["not_applicable"],
                  f"got {r['not_applicable']}")
        if "config_not_ready" in exp:
            check(f"{cid} 配置未就绪",
                  r["config_not_ready"] == exp["config_not_ready"],
                  f"got {r['config_not_ready']}")
        if "diagnostic_only" in exp:
            check(f"{cid} 诊断口径集合",
                  r["diagnostic_only"] == exp["diagnostic_only"],
                  f"got {r['diagnostic_only']}")
        if "bottleneck_unconfirmed" in exp:
            check(f"{cid} 瓶颈未确认标注",
                  r["bottleneck_unconfirmed"] is True)
        if "main_direction_effective" in exp:
            check(f"{cid} 主方向实际传入动态计算（含版本）",
                  r["main_direction_effective"]
                  == exp["main_direction_effective"],
                  f"got {r['main_direction_effective']}")

        # 通用不变量：not_applicable 仅限结构原因；D8 恒不入适用集合
        check(f"{cid} 不变量：not_applicable 仅限 structure",
              all(e["reason"] == "structure" for e in r["not_applicable"]))
        check(f"{cid} 不变量：D8 不在适用集合",
              "D8" not in r["applicable"])
        # P0.2：关键集合 ⊆ 适用集合（配置缺失保留适用性，不借剔除规避）
        check(f"{cid} 不变量：关键集合 ⊆ 适用集合",
              all(c in r["applicable"] for c in r["critical"]),
              f"critical={r['critical']} applicable={r['applicable']}")
        # P0.2：D8 显式 diagnostic_only + topology_pending_signoff
        check(f"{cid} 不变量：D8 diagnostic_only + topology_pending_signoff",
              r["d8"] == {"domain": "D8", "status": "diagnostic_only",
                          "reason": "topology_pending_signoff"}
              and r["topology_pending_signoff"] is True)
        # P0.2：输出系统模式/规则配置版本/方向会签状态；formal 输入不
        # 直接等同正式评分许可
        check(f"{cid} 不变量：系统模式与规则配置版本输出",
              r["system_mode"] == case["zone"]["mode"]
              and r["rules_config_version"] == cr.RULES_CONFIG_VERSION)
        check(f"{cid} 不变量：方向会签状态输出",
              r["direction_signoffs"]
              == cr.validate_signoffs(case.get("signoffs")))
        check(f"{cid} 不变量：formal 输入 ≠ 正式评分许可",
              r["formal_scoring_permitted"] is False)

    # 负向：主方向向量非法 → config_invalid
    r = m2.evaluate_applicability(
        {"zone_type": "corridor", "bottleneck": "false",
         "activity_phase": "live", "mode": "formal",
         "region_purpose": None,
         "main_directions": {"vector": [float("inf"), 0],
                             "version": "md-v1"}})
    check("负向：主方向向量非有限 → config_invalid",
          any("main_directions.vector" in b for b in r["config_invalid"]),
          str(r["config_invalid"]))
    r = m2.evaluate_applicability(
        {"zone_type": "corridor", "bottleneck": "false",
         "activity_phase": "live", "mode": "formal",
         "region_purpose": None,
         "main_directions": {"vector": [1, 0], "version": ""}})
    check("负向：主方向版本为空 → config_invalid",
          any("main_directions.version" in b for b in r["config_invalid"]))
    # P0.2 负向：零方向向量 → config_invalid（单主方向须非零有限）
    r = m2.evaluate_applicability(
        {"zone_type": "corridor", "bottleneck": "false",
         "activity_phase": "live", "mode": "formal",
         "region_purpose": None,
         "main_directions": {"vector": [0, 0], "version": "md-v1"}})
    check("负向：主方向零向量 → config_invalid",
          any("main_directions.vector" in b for b in r["config_invalid"]),
          str(r["config_invalid"]))
    # P0.2 负向：非有限向量范数 → config_invalid
    r = m2.evaluate_applicability(
        {"zone_type": "corridor", "bottleneck": "false",
         "activity_phase": "live", "mode": "formal",
         "region_purpose": None,
         "main_directions": {"vector": [float("nan"), 1],
                             "version": "md-v1"}})
    check("负向：主方向 NaN 坐标 → config_invalid",
          any("main_directions.vector" in b for b in r["config_invalid"]),
          str(r["config_invalid"]))
    # 本轮裁定 §三：主方向仅 corridor 生效——open 区域携带主方向属配置
    # 错误，显式拒绝（不得静默忽略，也不得借错误 open 配置操纵 D6）
    r = m2.evaluate_applicability(
        {"zone_type": "open", "bottleneck": "false",
         "activity_phase": "live", "mode": "formal",
         "region_purpose": None,
         "main_directions": {"vector": [1, 0], "version": "md-v1"}})
    check("负向：open 区域配置主方向（仅 corridor 生效）→ config_invalid",
          any("仅 corridor 生效" in b for b in r["config_invalid"])
          and r["applicable"] == [] and r["critical"] == []
          and r["main_direction_effective"] is None,
          str(r["config_invalid"]))
    # 本轮裁定 §二：正式评分许可/会签状态/规则版本随 M2 输出透传（M4
    # 门控结果必须能读到同一实际值）
    r = m2.evaluate_applicability(
        {"zone_type": "corridor", "bottleneck": "false",
         "activity_phase": "live", "mode": "formal",
         "region_purpose": None, "main_directions": None})
    check("透传字段齐备：formal_scoring_permitted/topology_pending_signoff/"
          "rules_config_version",
          r["formal_scoring_permitted"] is False
          and r["topology_pending_signoff"] is True
          and r["rules_config_version"] == cr.RULES_CONFIG_VERSION,
          f"got {r['formal_scoring_permitted']}/"
          f"{r['topology_pending_signoff']}/{r['rules_config_version']}")

    # P0.2：瓶颈 true/unconfirmed 时 D3 保持适用且关键，优先于通行区
    # entry 诊断口径（bottleneck=false 的 circulation 才剔入诊断）
    r = m2.evaluate_applicability(
        {"zone_type": "open", "bottleneck": "true",
         "activity_phase": "entry", "mode": "formal",
         "region_purpose": "circulation", "main_directions": None})
    check("瓶颈 true + 通行区 entry：D3 保持适用且关键（诊断优先）",
          "D3" in r["applicable"] and "D3" in r["critical"]
          and all(e["domain"] != "D3" for e in r["diagnostic_only"]),
          f"applicable={r['applicable']} critical={r['critical']} "
          f"diag={r['diagnostic_only']}")
    r = m2.evaluate_applicability(
        {"zone_type": "open", "bottleneck": "unconfirmed",
         "activity_phase": "entry", "mode": "formal",
         "region_purpose": "circulation", "main_directions": None})
    check("瓶颈 unconfirmed + 通行区 entry：D3 保持适用且关键",
          "D3" in r["applicable"] and "D3" in r["critical"]
          and r["bottleneck_unconfirmed"] is True)
    r = m2.evaluate_applicability(
        {"zone_type": "open", "bottleneck": "false",
         "activity_phase": "entry", "mode": "formal",
         "region_purpose": "circulation", "main_directions": None})
    check("瓶颈 false + 通行区 entry：D3/D7 按诊断口径剔除",
          "D3" not in r["applicable"] and "D7" not in r["applicable"]
          and {e["domain"] for e in r["diagnostic_only"]} == {"D3", "D7"})

    # ---- m2-08 联调（P0.3）：主方向不只验证返回对象，必须实际传入
    #      DynamicConfig 并产生真实动态计算结果 --------------------------
    import tempfile
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import test_csi_m1_m2_m4_wiring as wire   # noqa: E402

    case08 = json.loads((FIX / "m2-08.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as td:
        dets, trks = wire.moving_scene()
        res08, app08, built08, gating08, _ = wire.run_wiring(
            Path(td) / "m2-08", dets, trks,
            zone_cfg=dict(case08["zone"],
                          signoffs=case08.get("signoffs")))
        check("m2-08 联调：主方向实际生效于 DynamicConfig（含版本）",
              app08["main_direction_effective"]
              == case08["expected"]["main_direction_effective"]
              and res08["dynamic_digest"]["config"]["main_directions"]
              .get("A") == [1.0, 0.0],
              str(res08["meta"]["main_direction_config"]))
        st6 = built08["indicator_states"]["D6"]
        check("m2-08 联调：真实动态计算产生实际逆向比例（非预写值）",
              st6["status"] == "valid" and st6["value"] is not None
              and st6["samples"] == 30,
              str(st6))
        # 本轮裁定 §一：D7 保守缺失 → V = 适用集合 − {D7}，门控 partial
        check("m2-08 联调：门控有效集合 = 适用全集 − {D7}，output=partial",
              gating08["valid_set"] == [d for d in app08["applicable"]
                                        if d != "D7"]
              and gating08["output_state"] == "partial",
              f"V={gating08['valid_set']} {gating08['output_state']}")

    print(f"\nM2 用例 {'全部通过' if not FAILS else '失败'}："
          f"{len(files)} fixture + 7 负向/优先级专项 + m2-08 真实接线")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
