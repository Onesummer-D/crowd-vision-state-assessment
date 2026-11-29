# -*- coding: utf-8 -*-
"""CSI M2 适用性决策用例回归（8 组 10 fixture：m2-01..08，m2-06 三子例）。

依据 docs/CSIM2四轴与适用性规则表.md（v3）与
docs/CSIM2M4决策用例fixture规格.md（v1）。断言实际输出结构
（适用集合/关键集合/结构不适用/配置未就绪/非法配置/主方向生效），
不得仅检查标记存在。

用法（仓库根目录）：
    python code/tests/test_csi_m2_applicability.py
"""
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import csi_applicability as m2     # noqa: E402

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
        check(f"{cid} 不变量：关键集合 ⊆ 适用集合 ∪ 未就绪",
              all(c in r["applicable"] or any(
                  e["domain"] == c for e in r["config_not_ready"])
                  for c in r["critical"]))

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

    print(f"\nM2 用例 {'全部通过' if not FAILS else '失败'}："
          f"{len(files)} fixture + 2 负向")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
