# -*- coding: utf-8 -*-
"""CSI M3 INMV 归一化决策用例（PR #23 签认终审 ACCEPT · M3 第一批限定实施）。

依据：《PR #23 签认终审 ACCEPT》§三/§四、docs/CSI指标公式对照.md v4
（附录 B.2/B.4、附录 C.1）、docs/RQ2第三批CSI工程拆分.md §〇.1。

保留原工程拆分 M3 的 n01–n06（中点 50、饱和 0/100、方向按矩阵、
U≤L 非法拒绝、None 与真实零值、参数注入生效），并补充签认终审要求：
- D1 真实 0 与 None 区别；
- D3 合成 62.5 / 高滞留负增长 50 / 饱和 100 / 缺一成分 missing；
- D4 零速度 100 / 低于参考 ≈91.67 / 高于参考 0 / μ=0 / 缺参考 /
  参考口径不符（含三种准入语义区分）；
- D6 零 / 1 / 比例越界 / 单向与双向（方向未知）通道；
- L=U、参考界倒置、NaN/Inf、非法类型、错误单位；
- 显式参数注入生效（禁止内置默认参考值）；
- 集合级资格边界：原始有效域因参考缺失退出 V_score；原始无资格及
  配置未就绪域不得被重新纳入；D2/D5/D7/D8 不进入候选评分结果；
  fault 不生成分值；V_score ⊆ M4 原始 valid_set；csi/level 恒 null。

每组附可复核手算依据（分数 = 100 × clip((x − L)/(U − L), 0, 1)，
D4 为 clip((μ−v)/μ, 0, 1) × 100）。用法（仓库根目录）：
    python code/tests/test_csi_inmv.py
"""
import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import csi_inmv as m3                # noqa: E402
import csi_quality_gate as m4        # noqa: E402
import csi_rules as cr               # noqa: E402

FAILS = []


def check(name, cond, detail=""):
    if cond:
        print(f"[PASS] {name}")
    else:
        FAILS.append(name)
        print(f"[FAIL] {name} {detail}")


def close(a, b, tol=1e-9):
    return a is not None and math.isclose(a, b, rel_tol=0.0, abs_tol=tol)


# ---- 参考界（候选值，仅测试注入，非正式标定）-----------------------------
D1_REF = {"low": 0.0, "high": 4.0, "unit": "人/m²"}
D1_REF_ALT = {"low": 2.0, "high": 6.0, "unit": "人/m²"}
D3_REF = {"N_stag": {"low": 2.0, "high": 10.0, "unit": "人"},
          "growth_per_s": {"low": 0.0, "high": 1.0, "unit": "人/s"}}
D3_REF_NEG = {"N_stag": {"low": 2.0, "high": 10.0, "unit": "人"},
              "growth_per_s": {"low": -0.5, "high": 1.0, "unit": "人/s"}}
D6_REF = {"low": 0.0, "high": 0.5, "unit": "[0,1]"}


def d4_ref(mu=1.2, basis="normal_circulation", purpose=None,
           scope=None):
    return {"mu": mu, "unit": "m/s", "version": "phase-ref-candidate-v0.1",
            "admission": {"basis": basis,
                          "evidence": "P1-P6 受控采集准入记录（候选）"},
            "scope": scope or {"caliber": "person_median_mps",
                               "space": "west_open",
                               "phase": "live",
                               "purpose": purpose or basis}}


D4_SCOPE = {"caliber": "person_median_mps", "space": "west_open",
            "phase": "live", "purpose": "normal_circulation"}


def main():
    # == n01 中点 → 50 =====================================================
    # 手算：L=0, U=4, x=2 → 100×(2−0)/(4−0) = 50
    r = m3.score_d1(2.0, D1_REF)
    check("n01 中点 50", not r["missing"] and close(r["score"], 50.0),
          str(r))

    # == n02 越界饱和 100/0（含上下界端点）=================================
    # 手算：x=6 ≥ U=4 → 100；x=−2 物理拒绝（非负校验，先于饱和）；
    # x=0（真实零值）→ 100×(0−0)/4 = 0
    r = m3.score_d1(6.0, D1_REF)
    check("n02 上界饱和 100",
          not r["missing"] and r["score"] == 100.0
          and r["snapshot"]["saturated"] == "high", str(r))
    r = m3.score_d1(0.0, D1_REF)
    check("n02 下界 0（饱和 low 标记）",
          not r["missing"] and r["score"] == 0.0
          and r["snapshot"]["saturated"] == "low", str(r))
    r = m3.score_d1(-2.0, D1_REF)
    check("n02 负值物理拒绝（人/m² 非负）",
          r["missing"] and "value_out_of_range" in r["reason"], str(r))

    # == n03 方向按矩阵（D1/D3/D6 正向、D4 反向偏离率）=====================
    # 手算 D4：μ=1.2, v=0.6 → 100×(1.2−0.6)/1.2 = 50（v 减半 → 50）
    r = m3.score_d4(0.6, d4_ref(), D4_SCOPE)
    check("n03 D4 反向偏离率（v 低于 μ 一半 → 50）",
          not r["missing"] and close(r["score"], 50.0)
          and r["snapshot"]["direction"].startswith("reverse"), str(r))
    # D1/D3/D6 方向快照均为正向
    r = m3.score_d1(2.0, D1_REF)
    check("n03 D1 正向", r["snapshot"]["direction"] == "positive", str(r))
    r = m3.score_d6(0.3, D6_REF, "single_main_direction")
    check("n03 D6 正向", r["snapshot"]["direction"] == "positive", str(r))
    r = m3.score_d3({"N_stag": 6, "growth_per_s": 0.5}, D3_REF)
    check("n03 D3 成分级正向",
          r["snapshot"]["direction"].startswith("positive"), str(r))

    # == n04 U≤L 非法拒绝（L=U 与倒置）===================================
    # 手算依据：参考界有限且 U>L，L=U/倒置均拒绝评分 → missing
    for bad, tag in (({"low": 1.0, "high": 1.0, "unit": "人/m²"}, "L=U"),
                     ({"low": 4.0, "high": 0.0, "unit": "人/m²"}, "倒置")):
        r = m3.score_d1(2.0, bad)
        check(f"n04 {tag} 拒绝评分",
              r["missing"] and "reference_invalid" in r["reason"], str(r))

    # == n05 None 与真实零值混合 ==========================================
    # None 不按 0 → missing；真实零值按公式（见 n02 下界 0）
    r = m3.score_d1(None, D1_REF)
    check("n05 None 不按 0（missing）",
          r["missing"] and "value_missing" in r["reason"], str(r))
    r = m3.score_d1(0.0, D1_REF)
    check("n05 真实零值按公式给分（0，区别于 None）",
          not r["missing"] and r["score"] == 0.0, str(r))

    # == n06 显式参数注入生效（禁止内置默认参考值）========================
    # 同一原始值、不同参考界 → 不同分值；无参考 → missing（无内置值）
    # 手算：x=4, [0,4] → 100；x=4, [2,6] → 100×(4−2)/(6−2) = 50
    a = m3.score_d1(4.0, D1_REF)
    b = m3.score_d1(4.0, D1_REF_ALT)
    check("n06 注入界 [0,4] → 100",
          not a["missing"] and a["score"] == 100.0, str(a))
    check("n06 注入界 [2,6] → 50（参数注入生效）",
          not b["missing"] and close(b["score"], 50.0), str(b))
    r = m3.score_d1(2.0, None)
    check("n06 未注入参考 → missing（无内置默认值）",
          r["missing"] and "reference" in r["reason"], str(r))

    # == D1 真实 0 与 None 区别（终审补充）===============================
    # L=1.5 时：x=0 → clip 下界饱和 0（L 负责表达"空场不关注"）；
    # None → missing 不生成分数。手算：100×(0−1.5)/(4−1.5) = −60 → 0
    ref = {"low": 1.5, "high": 4.0, "unit": "人/m²"}
    r = m3.score_d1(0.0, ref)
    check("D1 真实零值按公式（低于 L → 0 分，非 missing）",
          not r["missing"] and r["score"] == 0.0, str(r))
    r = m3.score_d1(None, ref)
    check("D1 None 与真实零值区别（None → missing）",
          r["missing"] and r["score"] is None, str(r))

    # == D3 域内合成（附录 B.2/B.4 手算）=================================
    # 合成 62.5：N_stag=8 → (8−2)/8=0.75；growth=0.5 → 0.5；
    #            等权 0.5×0.75+0.5×0.5=0.625 → 62.5
    r = m3.score_d3({"N_stag": 8, "growth_per_s": 0.5}, D3_REF)
    check("D3 合成 62.5（附录 B.2 手算）",
          not r["missing"] and close(r["score"], 62.5)
          and close(r["normalized"]["N_stag"], 0.75)
          and close(r["normalized"]["growth_per_s"], 0.5)
          and r["snapshot"]["weights"] == {"N_stag": 0.5,
                                           "growth_per_s": 0.5}, str(r))
    # 高滞留负增长 50：N_stag=20 → clip((20−2)/8)=1.0；
    #                 growth=−0.2，界 [0,1] → clip 到 0；
    #                 0.5×1+0.5×0=0.5 → 50（附录 B.4，允许负增长的口径）
    r = m3.score_d3({"N_stag": 20, "growth_per_s": -0.2}, D3_REF)
    check("D3 高滞留负增长 50（附录 B.4 手算，growth 界 [0,1]）",
          not r["missing"] and close(r["score"], 50.0), str(r))
    # 同一输入、growth 界 [−0.5,1] → f_g=(−0.2+0.5)/1.5=0.2 → 60
    r = m3.score_d3({"N_stag": 20, "growth_per_s": -0.2}, D3_REF_NEG)
    check("D3 负增长参考界含负值 → f_g=0.2 → 60",
          not r["missing"] and close(r["score"], 60.0), str(r))
    # 饱和：N_stag=15、growth=2.0 → 双双 1 → 100
    r = m3.score_d3({"N_stag": 15, "growth_per_s": 2.0}, D3_REF)
    check("D3 饱和 100（两成分均越上界）",
          not r["missing"] and r["score"] == 100.0, str(r))
    # 缺一成分 → D3 整体 missing（申报书"不以 0 值代替缺失值"）
    for comp, tag in (({"N_stag": 8, "growth_per_s": None}, "growth None"),
                      ({"N_stag": None, "growth_per_s": 0.5}, "N_stag None"),
                      ({"N_stag": 8}, "缺 growth 键")):
        r = m3.score_d3(comp, D3_REF)
        check(f"D3 缺一成分（{tag}）→ 整体 missing",
              r["missing"] and "component_missing" in r["reason"], str(r))
    # N_stag 非负整数校验；growth 允许负但拒绝 NaN/布尔
    r = m3.score_d3({"N_stag": -1, "growth_per_s": 0.5}, D3_REF)
    check("D3 N_stag 负值拒绝", r["missing"], str(r))
    r = m3.score_d3({"N_stag": 2.5, "growth_per_s": 0.5}, D3_REF)
    check("D3 N_stag 非整数拒绝", r["missing"], str(r))
    r = m3.score_d3({"N_stag": True, "growth_per_s": 0.5}, D3_REF)
    check("D3 N_stag 布尔拒绝", r["missing"], str(r))
    r = m3.score_d3({"N_stag": 8, "growth_per_s": float("nan")}, D3_REF)
    check("D3 growth NaN 拒绝", r["missing"], str(r))
    # 成分级证据信息预留（快照含成分原始值/界/权重，机制 2 不触发）
    r = m3.score_d3({"N_stag": 8, "growth_per_s": 0.5}, D3_REF)
    check("D3 快照保留成分原始值/界/单位/权重（证据预留）",
          r["snapshot"]["component_evidence_reserved"] is True
          and r["snapshot"]["components"]["N_stag"]["raw"] == 8.0
          and r["snapshot"]["components"]["N_stag"]["unit"] == "人"
          and "机制 2" in r["snapshot"]["note"], str(r))

    # == D4 阶段参考偏离率（附录 C.1 手算）==============================
    # 零速度：v=0, μ=1.2 → (1.2−0)/1.2=1 → 100（有效低速，滞留风险高）
    r = m3.score_d4(0.0, d4_ref(), D4_SCOPE)
    check("D4 零速度 → 100（手算 (μ−0)/μ=1）",
          not r["missing"] and r["score"] == 100.0, str(r))
    # 低于参考：v=0.1, μ=1.2 → 1.1/1.2≈0.916667 → 91.666…
    r = m3.score_d4(0.1, d4_ref(), D4_SCOPE)
    check("D4 低于参考 → ≈91.67（手算 1.1/1.2×100）",
          not r["missing"] and close(r["score"], 100.0 * 1.1 / 1.2,
                                     tol=1e-6), str(r))
    # 高于参考：v=1.25, μ=1.2 → 负 → clip 0
    r = m3.score_d4(1.25, d4_ref(), D4_SCOPE)
    check("D4 高于参考 → 0（不关注）",
          not r["missing"] and r["score"] == 0.0
          and r["snapshot"]["saturated"] == "low", str(r))
    # v=μ（≈参考）→ 0：稳定观演参考下 v≈μ → 低风险
    r = m3.score_d4(1.2, d4_ref(), D4_SCOPE)
    check("D4 v=μ → 0（与参考持平）",
          not r["missing"] and r["score"] == 0.0, str(r))
    # μ=0 拒绝
    r = m3.score_d4(0.5, d4_ref(mu=0.0), D4_SCOPE)
    check("D4 μ=0 拒绝评分", r["missing"]
          and "mu" in r["reason"], str(r))
    # μ 负值/NaN 同样拒绝
    r = m3.score_d4(0.5, d4_ref(mu=float("inf")), D4_SCOPE)
    check("D4 μ=Inf 拒绝评分", r["missing"], str(r))
    # 缺参考 → missing 不伪造
    r = m3.score_d4(0.5, None, D4_SCOPE)
    check("D4 缺参考 → missing（不伪造分值）",
          r["missing"] and "reference_missing" in r["reason"], str(r))
    # 参考口径不符（空间/阶段/用途不匹配）→ missing
    bad_scope = dict(D4_SCOPE, phase="exit")
    r = m3.score_d4(0.5, d4_ref(), bad_scope)
    check("D4 参考口径不符（phase 不匹配）→ missing",
          r["missing"] and "scope_mismatch" in r["reason"], str(r))
    r = m3.score_d4(0.5, d4_ref(), None)
    check("D4 当前口径未提供 → missing",
          r["missing"] and "scope_mismatch" in r["reason"], str(r))
    # 准入语义区分：稳定观演参考不得套用于正常通行判读
    # （basis=stable_viewing 而当前 purpose=normal_circulation）
    r = m3.score_d4(0.15, d4_ref(basis="stable_viewing"), D4_SCOPE)
    check("D4 稳定观演参考 × 通行用途 → missing（语义区分）",
          r["missing"], str(r))
    # 稳定观演场景自身：v=0.15, μ=0.15 → 0（低风险，附录 C.1 手算）
    scope_view = dict(D4_SCOPE, purpose="stable_viewing")
    r = m3.score_d4(0.15, d4_ref(mu=0.15, basis="stable_viewing",
                                 purpose="stable_viewing"), scope_view)
    check("D4 稳定观演 v≈μ → 0（非风险，口径正确）",
          not r["missing"] and r["score"] == 0.0, str(r))
    # 缺准入证据/版本 → missing
    ref = d4_ref()
    del ref["admission"]
    r = m3.score_d4(0.5, ref, D4_SCOPE)
    check("D4 缺准入证据 → missing", r["missing"], str(r))
    ref = d4_ref()
    ref["version"] = ""
    r = m3.score_d4(0.5, ref, D4_SCOPE)
    check("D4 缺版本留痕 → missing", r["missing"], str(r))
    # 空场无样本：None → missing 不补 0
    r = m3.score_d4(None, d4_ref(), D4_SCOPE)
    check("D4 空场 None → missing（不补 0）",
          r["missing"] and "value_missing" in r["reason"], str(r))

    # == D6 通道秩序（正向，[0,1]）=======================================
    # 单向 corridor：x=0 → 0；x=0.5=U → 100；x=1 物理越界（>1? 不，1 ≤ 1）
    r = m3.score_d6(0.0, D6_REF, "single_main_direction")
    check("D6 零 → 0（完全有序）", not r["missing"]
          and r["score"] == 0.0, str(r))
    r = m3.score_d6(0.5, D6_REF, "single_main_direction")
    check("D6 1（界上限处 → 100 饱和）", not r["missing"]
          and r["score"] == 100.0, str(r))
    r = m3.score_d6(1.2, D6_REF, "single_main_direction")
    check("D6 比例越界（>1）物理拒绝",
          r["missing"] and "value_out_of_range" in r["reason"], str(r))
    r = m3.score_d6(-0.1, D6_REF, "single_main_direction")
    check("D6 比例越界（<0）物理拒绝", r["missing"], str(r))
    # 双向通道 / 方向未知 / 未断言 → 不评分
    for adm, tag in (("bidirectional", "双向通道"),
                     ("unknown", "方向属性未知"),
                     (None, "未显式断言单向")):
        r = m3.score_d6(0.4, D6_REF, adm)
        check(f"D6 {tag} → 不评分",
              r["missing"] and "direction_not_admitted" in r["reason"],
              str(r))

    # == 非法类型 / NaN / Inf / 错误单位（严格校验）=======================
    for bad, tag in ((float("nan"), "NaN"), (float("inf"), "Inf"),
                     ("2.0", "字符串"), (True, "布尔")):
        r = m3.score_d1(bad, D1_REF)
        check(f"D1 非法输入 {tag} → missing",
              r["missing"] and "value_invalid" in r["reason"], str(r))
    # 错误单位
    bad = {"low": 0.0, "high": 4.0, "unit": "m/s"}
    r = m3.score_d1(2.0, bad)
    check("D1 参考界单位错误 → missing",
          r["missing"] and "unit" in r["reason"], str(r))
    bad = {"low": float("nan"), "high": 4.0, "unit": "人/m²"}
    r = m3.score_d1(2.0, bad)
    check("D1 参考界 NaN → missing", r["missing"], str(r))
    bad = {"low": 0.0, "high": float("inf"), "unit": "人/m²"}
    r = m3.score_d1(2.0, bad)
    check("D1 参考界 Inf → missing", r["missing"], str(r))
    bad = {"low": 0.0, "high": 0.4, "unit": "人/m²"}
    r = m3.score_d6(0.2, bad, "single_main_direction")
    check("D6 参考界单位错误 → missing", r["missing"], str(r))

    # == 集合级只读消费入口（P0.3 资格边界）==============================
    app = {"applicable": ["D1", "D3", "D4", "D6"], "critical": ["D1", "D6"],
           "config_not_ready": [], "formal_scoring_permitted": False,
           "topology_pending_signoff": True,
           "rules_config_version": "csi-rules-v3.1"}
    states_all = {
        "D1": {"status": "valid", "reason": None, "value": 2.0,
               "scoring_eligible": True},
        "D2": {"status": "valid", "reason": None, "value": 1.0,
               "scoring_eligible": False},
        "D3": {"status": "valid", "reason": None, "value": None,
               "components": {"N_stag": 8, "growth_per_s": 0.5},
               "scoring_eligible": True},
        "D4": {"status": "valid", "reason": None, "value": 0.6,
               "scoring_eligible": True},
        "D5": {"status": "valid", "reason": None, "value": 0.5,
               "scoring_eligible": False},
        "D6": {"status": "valid", "reason": None, "value": 0.3,
               "scoring_eligible": True},
        "D7": {"status": "missing", "reason": "dwell_online_basis_pending",
               "value": None, "scoring_eligible": False},
    }
    refs = {"config_version": "inmv-refs-candidate-v0.1",
            "bounds": {"D1": D1_REF, "D3": D3_REF, "D6": D6_REF},
            "D4": d4_ref()}
    g = m4.evaluate_gating(app, states_all,
                           dict(cr.DEFAULT_PARAMS))
    check("集合级前置：M4 gate 正常输出且 V 为原始上界",
          g["output_state"] == "computable"
          and set(g["valid_set"]) == {"D1", "D3", "D4", "D6"}, str(g))
    r = m3.evaluate_scores(g, states_all, refs,
                           current_scopes={"D4": D4_SCOPE},
                           domain_context={"D6": {
                               "direction_admission":
                               "single_main_direction"}})
    # 手算：D1 x=2,[0,4]→50；D3 62.5；D4 v=0.6,μ=1.2→50；D6 x=0.3,[0,0.5]→60
    check("集合级四域全部入 V_score",
          r["V_score"] == ["D1", "D3", "D4", "D6"], str(r["V_score"]))
    check("集合级手算分值（50/62.5/50/60）",
          close(r["scores"]["D1"]["score"], 50.0)
          and close(r["scores"]["D3"]["score"], 62.5)
          and close(r["scores"]["D4"]["score"], 50.0)
          and close(r["scores"]["D6"]["score"], 60.0),
          str({d: r["scores"][d]["score"] for d in r["V_score"]}))
    check("集合级 csi/level 恒 null", r["csi"] is None
          and r["level"] is None)
    check("集合级 V_score ⊆ 原始 valid_set",
          set(r["V_score"]) <= set(g["valid_set"]))
    check("集合级参考配置版本留痕",
          r["reference_config_version"] == "inmv-refs-candidate-v0.1"
          and r["normalization_snapshot"]["D1"]["reference_config_version"]
          == "inmv-refs-candidate-v0.1", str(r["reference_config_version"]))
    check("集合级 D8 仅诊断（不入评分结果）",
          "D8" in r["diagnostic_only"] and "D8" not in r["scores"])

    # 原始有效域因参考缺失退出 V_score（终审：退出而非恢复资格）
    g2 = m4.evaluate_gating(app, states_all, dict(cr.DEFAULT_PARAMS))
    r2 = m3.evaluate_scores(g2, states_all, None)
    check("参考缺失：原始有效域全部退出 V_score（不得生成分数）",
          r2["V_score"] == [] and all(
              r2["scores"][d]["missing"] for d in ("D1", "D3", "D4", "D6")),
          str(r2["V_score"]))
    # D6 方向未断言 → 退出 V_score；D4 口径未提供 → 退出 V_score
    r3 = m3.evaluate_scores(g, states_all, refs)
    check("D4 当前口径未提供 → 退出 V_score",
          "D4" not in r3["V_score"]
          and r3["scores"]["D4"]["missing"], str(r3["V_score"]))
    check("D6 方向未显式断言 → 退出 V_score",
          "D6" not in r3["V_score"]
          and r3["scores"]["D6"]["missing"], str(r3["V_score"]))

    # 原始无资格（D2/D5 资格 false）及配置未就绪域不得被重新纳入
    app2 = {"applicable": ["D1", "D2", "D3", "D4", "D5", "D6", "D7"],
            "critical": ["D1"], "config_not_ready":
            [{"domain": "D5", "reason": "direction_pending_signoff"}],
            "formal_scoring_permitted": False,
            "topology_pending_signoff": True,
            "rules_config_version": "csi-rules-v3.1"}
    states2 = dict(states_all)
    states2["D2"] = {"status": "valid", "reason": None, "value": 1.0,
                     "scoring_eligible": False}
    g4 = m4.evaluate_gating(app2, states2, dict(cr.DEFAULT_PARAMS))
    check("前置：D2 资格 false / D5 配置未就绪均不在原始 V",
          "D2" not in g4["valid_set"] and "D5" not in g4["valid_set"],
          str(g4["valid_set"]))
    r4 = m3.evaluate_scores(g4, states2, refs,
                            current_scopes={"D4": D4_SCOPE},
                            domain_context={"D6": {
                                "direction_admission":
                                "single_main_direction"}})
    check("原始无资格/未就绪域不被 M3 重新纳入（D2/D5 强制 pending）",
          r4["scores"]["D2"]["missing"]
          and "pending_signoff" in r4["scores"]["D2"]["reason"]
          and r4["scores"]["D5"]["missing"]
          and "pending_signoff" in r4["scores"]["D5"]["reason"]
          and "D2" not in r4["V_score"] and "D5" not in r4["V_score"],
          str({d: r4["scores"][d]["reason"] for d in ("D2", "D5")}))
    check("D7 会签前恒 missing（不进入候选评分结果）",
          r4["scores"]["D7"]["missing"]
          and "dwell_online_basis_pending" in r4["scores"]["D7"]["reason"]
          and "D7" not in r4["V_score"], str(r4["scores"]["D7"]))
    check("缺失原因结构化输出（每域有 reason）",
          all(m["reason"] for m in r4["missing"]), str(r4["missing"]))

    # fault 不生成分值
    states_bad = dict(states_all)
    states_bad["D1"] = {"status": "valid", "reason": None, "value": -1.0,
                        "scoring_eligible": True}
    g5 = m4.evaluate_gating(app, states_bad, dict(cr.DEFAULT_PARAMS))
    check("前置：非法原始值 → M4 fault",
          g5["output_state"] == "fault", str(g5.get("fault_reasons")))
    r5 = m3.evaluate_scores(g5, states_bad, refs,
                            current_scopes={"D4": D4_SCOPE},
                            domain_context={"D6": {
                                "direction_admission":
                                "single_main_direction"}})
    check("fault 不生成分值（scores 空、V_score 空、csi/level null）",
          r5["scores"] == {} and r5["V_score"] == []
          and r5["csi"] is None and r5["level"] is None, str(r5))

    # gating 结构非法 → 显式拒绝（不静默）
    try:
        m3.evaluate_scores({"output_state": "computable"})
        check("gating 缺 valid_set 显式拒绝", False, "未抛错")
    except ValueError:
        check("gating 缺 valid_set 显式拒绝", True)

    # == 汇总 =============================================================
    print(f"\n共 {len(FAILS)} 项失败" if FAILS else "\n全部通过")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
