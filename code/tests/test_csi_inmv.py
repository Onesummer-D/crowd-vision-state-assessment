# -*- coding: utf-8 -*-
"""CSI M3 INMV 归一化决策用例（PR #24 复审 ADJUST 限定整改版）。

依据：《PR #23 签认终审 ACCEPT》§三/§四、《PR #24 M3 独立复审裁定》
ADJUST P0.1–P0.3、docs/CSI指标公式对照.md v4（附录 B.2/B.4、C.1）、
docs/RQ2第三批CSI工程拆分.md §〇.1。

用例分组：
- n01–n06（保留原工程拆分）：中点 50、饱和 0/100、方向按矩阵、
  U≤L 非法拒绝、None 与真实零值、参数注入生效；
- 四域手算：D1 真实 0 与 None；D3 合成 62.5/负增长 50/界含负值 60/
  饱和 100/缺一成分；D4 零速度 100/低于参考 ≈91.67/高于参考 0/v=μ→0
  及三种准入语义（正常通行/正常排队/稳定观演）；
- D6：零/界上限/真实比例 1 端点/比例越界/上下文合同（corridor+
  已配置主方向+单向断言）；
- P0.2 数值闭包反例（独立复审复现项）：超大整数不触发 OverflowError、
  极端参考界不产生 NaN、x=0 按公式给分、D3 权重总和 >1 拒绝、
  非法嵌套配置类型显式拒绝、成功输出可 json.dumps(allow_nan=False)
  且有限 ∈ [0,100]；
- P0.1/P0.3 集合级资格边界（部分经 M2/M4 真实接线，未动 signoff
  开关）：结构硬校验、资格复核矛盾拒绝（旧 gate 配新状态）、原始 V
  含 D2/D5 仍强制 pending、fault 无分值、unavailable 保留单域候选
  诊断、V_score ⊆ 原始 V、参考配置版本留痕、开放区 D6 结构不适用与
  通道区 D6 上下文缺失保守拒绝。

各组附可复核手算依据。用法（仓库根目录）：
    python code/tests/test_csi_inmv.py
"""
import json
import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import csi_applicability as m2      # noqa: E402
import csi_inmv as m3               # noqa: E402
import csi_quality_gate as m4       # noqa: E402
import csi_rules as cr              # noqa: E402

FAILS = []


def check(name, cond, detail=""):
    if cond:
        print(f"[PASS] {name}")
    else:
        FAILS.append(name)
        print(f"[FAIL] {name} {detail}")


def close(a, b, tol=1e-9):
    return a is not None and math.isclose(a, b, rel_tol=0.0, abs_tol=tol)


# ---- 参考界（候选/合成值，仅测试注入，非正式标定）-------------------------
D1_REF = {"low": 0.0, "high": 4.0, "unit": "人/m²"}
D1_REF_ALT = {"low": 2.0, "high": 6.0, "unit": "人/m²"}
D3_REF = {"N_stag": {"low": 2.0, "high": 10.0, "unit": "人"},
          "growth_per_s": {"low": 0.0, "high": 1.0, "unit": "人/s"}}
D3_REF_NEG = {"N_stag": {"low": 2.0, "high": 10.0, "unit": "人"},
              "growth_per_s": {"low": -0.5, "high": 1.0, "unit": "人/s"}}
D6_REF = {"low": 0.0, "high": 0.5, "unit": "[0,1]"}
D6_CTX = {"zone_type": "corridor",
          "main_direction": "configured_single",
          "direction_admission": "single_main_direction"}
EXTREME_REF = {"low": -1.7e308, "high": 1.7e308, "unit": "人/m²"}
# 合成候选参考声明（candidate/synthetic 标注：外部声明不冒充真实采集验证）
SYN = "synthetic candidate（合成候选参考，非真实采集验证）"


def d4_ref(mu=1.2, basis="normal_circulation", purpose=None,
           scope=None):
    return {"mu": mu, "unit": "m/s", "version": "phase-ref-synthetic-v0.1",
            "admission": {"basis": basis, "evidence": SYN},
            "scope": scope or {"caliber": "person_median_mps",
                               "space": "west_open",
                               "phase": "live",
                               "purpose": purpose or basis}}


D4_SCOPE = {"caliber": "person_median_mps", "space": "west_open",
            "phase": "live", "purpose": "normal_circulation"}


def refs_full():
    return {"config_version": "inmv-refs-synthetic-v0.1",
            "bounds": {"D1": D1_REF, "D3": D3_REF, "D6": D6_REF},
            "D4": d4_ref()}


def main():
    # == n01 中点 → 50 =====================================================
    # 手算：L=0, U=4, x=2 → 100×(2−0)/(4−0) = 50
    r = m3.score_d1(2.0, D1_REF)
    check("n01 中点 50", not r["missing"] and close(r["score"], 50.0), str(r))

    # == n02 越界饱和 100/0 =================================================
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
    # 手算 D4：μ=1.2, v=0.6 → 100×(1.2−0.6)/1.2 = 50
    r = m3.score_d4(0.6, d4_ref(), D4_SCOPE)
    check("n03 D4 反向偏离率（v 低于 μ 一半 → 50）",
          not r["missing"] and close(r["score"], 50.0)
          and r["snapshot"]["direction"].startswith("reverse"), str(r))
    r = m3.score_d1(2.0, D1_REF)
    check("n03 D1 正向", r["snapshot"]["direction"] == "positive", str(r))
    r = m3.score_d6(0.3, D6_REF, D6_CTX)
    check("n03 D6 正向", r["snapshot"]["direction"] == "positive", str(r))
    r = m3.score_d3({"N_stag": 6, "growth_per_s": 0.5}, D3_REF)
    check("n03 D3 成分级正向",
          r["snapshot"]["direction"].startswith("positive"), str(r))

    # == n04 U≤L 非法拒绝（L=U 与倒置）====================================
    for bad, tag in (({"low": 1.0, "high": 1.0, "unit": "人/m²"}, "L=U"),
                     ({"low": 4.0, "high": 0.0, "unit": "人/m²"}, "倒置")):
        r = m3.score_d1(2.0, bad)
        check(f"n04 {tag} 拒绝评分",
              r["missing"] and "reference_invalid" in r["reason"], str(r))

    # == n05 None 与真实零值 ================================================
    r = m3.score_d1(None, D1_REF)
    check("n05 None 不按 0（missing）",
          r["missing"] and "value_missing" in r["reason"], str(r))
    r = m3.score_d1(0.0, D1_REF)
    check("n05 真实零值按公式给分（0，区别于 None）",
          not r["missing"] and r["score"] == 0.0, str(r))

    # == n06 显式参数注入生效 ==============================================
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

    # == D1 真实 0 与 None 区别 ============================================
    # 手算：L=1.5 时 x=0 → 100×(0−1.5)/(4−1.5) = −60 → clip 0（L 表达
    # "空场不关注"，按公式给 0 分而非 missing）
    ref = {"low": 1.5, "high": 4.0, "unit": "人/m²"}
    r = m3.score_d1(0.0, ref)
    check("D1 真实零值按公式（低于 L → 0 分，非 missing）",
          not r["missing"] and r["score"] == 0.0, str(r))
    r = m3.score_d1(None, ref)
    check("D1 None 与真实零值区别（None → missing）",
          r["missing"] and r["score"] is None, str(r))

    # == D3 域内合成（附录 B.2/B.4 手算）=================================
    # 62.5：N_stag=8 → (8−2)/8=0.75；growth=0.5 → 0.5；
    #       等权 0.5×0.75+0.5×0.5=0.625 → 62.5
    r = m3.score_d3({"N_stag": 8, "growth_per_s": 0.5}, D3_REF)
    check("D3 合成 62.5（附录 B.2 手算）",
          not r["missing"] and close(r["score"], 62.5)
          and close(r["normalized"]["N_stag"], 0.75)
          and close(r["normalized"]["growth_per_s"], 0.5)
          and r["snapshot"]["weights"] == {"N_stag": 0.5,
                                           "growth_per_s": 0.5}, str(r))
    # 高滞留负增长 50（界 [0,1]）：N_stag=20 → 1.0；growth=−0.2 → 0；
    #                            0.5×1+0.5×0=0.5 → 50（附录 B.4）
    r = m3.score_d3({"N_stag": 20, "growth_per_s": -0.2}, D3_REF)
    check("D3 高滞留负增长 50（附录 B.4 手算）",
          not r["missing"] and close(r["score"], 50.0), str(r))
    # 同一输入、growth 界 [−0.5,1] → f_g=(−0.2+0.5)/1.5=0.2 → 60
    r = m3.score_d3({"N_stag": 20, "growth_per_s": -0.2}, D3_REF_NEG)
    check("D3 负增长参考界含负值 → f_g=0.2 → 60",
          not r["missing"] and close(r["score"], 60.0), str(r))
    r = m3.score_d3({"N_stag": 15, "growth_per_s": 2.0}, D3_REF)
    check("D3 饱和 100（两成分均越上界）",
          not r["missing"] and r["score"] == 100.0, str(r))
    # 显式权重注入（合同合法）：w=0.25/0.75，快照保留实际使用权重
    # 手算：N_stag=8 → 0.75，growth=0.5 → 0.5；
    #       0.25×0.75+0.75×0.5=0.1875+0.375=0.5625 → 56.25
    r = m3.score_d3({"N_stag": 8, "growth_per_s": 0.5}, D3_REF,
                    weights={"N_stag": 0.25, "growth_per_s": 0.75})
    check("D3 显式权重 0.25/0.75 → 56.25（快照保留实际权重）",
          not r["missing"] and close(r["score"], 56.25)
          and r["snapshot"]["weights"] == {"N_stag": 0.25,
                                           "growth_per_s": 0.75}, str(r))
    # 缺一成分 → 整体 missing（申报书"不以 0 值代替缺失值"）
    for comp, tag in (({"N_stag": 8, "growth_per_s": None}, "growth None"),
                      ({"N_stag": None, "growth_per_s": 0.5}, "N_stag None"),
                      ({"N_stag": 8}, "缺 growth 键")):
        r = m3.score_d3(comp, D3_REF)
        check(f"D3 缺一成分（{tag}）→ 整体 missing",
              r["missing"] and "component_missing" in r["reason"], str(r))
    r = m3.score_d3({"N_stag": -1, "growth_per_s": 0.5}, D3_REF)
    check("D3 N_stag 负值拒绝", r["missing"], str(r))
    r = m3.score_d3({"N_stag": 2.5, "growth_per_s": 0.5}, D3_REF)
    check("D3 N_stag 非整数拒绝", r["missing"], str(r))
    r = m3.score_d3({"N_stag": True, "growth_per_s": 0.5}, D3_REF)
    check("D3 N_stag 布尔拒绝", r["missing"], str(r))
    r = m3.score_d3({"N_stag": 8, "growth_per_s": float("nan")}, D3_REF)
    check("D3 growth NaN 拒绝", r["missing"], str(r))
    # 成分级证据信息预留 + 尺度标注（0–1 成分 / 0–100 域分值）
    r = m3.score_d3({"N_stag": 8, "growth_per_s": 0.5}, D3_REF)
    check("D3 快照尺度标注（成分 0–1、域分值 0–100）与证据预留",
          r["snapshot"]["component_evidence_reserved"] is True
          and r["snapshot"]["component_scale"].startswith("0–1")
          and r["snapshot"]["composite_scale"].startswith("0–100")
          and r["snapshot"]["components"]["N_stag"]["scale"] == "0–1（成分级）"
          and r["snapshot"]["components"]["N_stag"]["raw"] == 8
          and r["snapshot"]["components"]["N_stag"]["unit"] == "人"
          and "机制 2" in r["snapshot"]["note"], str(r))

    # == D4 阶段参考偏离率（附录 C.1 手算 + 三种准入语义）================
    r = m3.score_d4(0.0, d4_ref(), D4_SCOPE)
    check("D4 零速度 → 100（手算 (μ−0)/μ=1）",
          not r["missing"] and r["score"] == 100.0, str(r))
    r = m3.score_d4(0.1, d4_ref(), D4_SCOPE)
    check("D4 低于参考 → ≈91.67（手算 1.1/1.2×100）",
          not r["missing"] and close(r["score"], 100.0 * 1.1 / 1.2,
                                     tol=1e-6), str(r))
    r = m3.score_d4(1.25, d4_ref(), D4_SCOPE)
    check("D4 高于参考 → 0（不关注）",
          not r["missing"] and r["score"] == 0.0
          and r["snapshot"]["saturated"] == "low", str(r))
    r = m3.score_d4(1.2, d4_ref(), D4_SCOPE)
    check("D4 v=μ → 0（与参考持平）",
          not r["missing"] and r["score"] == 0.0, str(r))
    # 正常排队语义：μ=0.3, v=0.1 → (0.3−0.1)/0.3≈0.666667 → ≈66.67
    q_scope = dict(D4_SCOPE, purpose="normal_queuing")
    r = m3.score_d4(0.1, d4_ref(mu=0.3, basis="normal_queuing",
                                purpose="normal_queuing"), q_scope)
    check("D4 正常排队语义（μ=0.3, v=0.1 → ≈66.67）",
          not r["missing"]
          and close(r["score"], 100.0 * 0.2 / 0.3, tol=1e-6), str(r))
    # 稳定观演语义：v=0.15, μ=0.15 → 0（低风险，附录 C.1）
    v_scope = dict(D4_SCOPE, purpose="stable_viewing")
    r = m3.score_d4(0.15, d4_ref(mu=0.15, basis="stable_viewing",
                                 purpose="stable_viewing"), v_scope)
    check("D4 稳定观演 v≈μ → 0（非风险）",
          not r["missing"] and r["score"] == 0.0, str(r))
    # 语义区分：稳定观演参考 × 通行用途 → missing
    r = m3.score_d4(0.15, d4_ref(basis="stable_viewing"), D4_SCOPE)
    check("D4 稳定观演参考 × 通行用途 → missing（语义区分）",
          r["missing"], str(r))
    # μ=0 / Inf 拒绝；缺参考不伪造
    r = m3.score_d4(0.5, d4_ref(mu=0.0), D4_SCOPE)
    check("D4 μ=0 拒绝评分", r["missing"] and "mu" in r["reason"], str(r))
    r = m3.score_d4(0.5, d4_ref(mu=float("inf")), D4_SCOPE)
    check("D4 μ=Inf 拒绝评分", r["missing"], str(r))
    r = m3.score_d4(0.5, None, D4_SCOPE)
    check("D4 缺参考 → missing（不伪造分值）",
          r["missing"] and "reference_missing" in r["reason"], str(r))
    # 口径校验：caliber 必须 person_median_mps；phase 必须 entry/live/exit
    bad_cal = dict(D4_SCOPE, caliber="pair_p90_mps")
    r = m3.score_d4(0.5, d4_ref(), bad_cal)
    check("D4 当前口径 caliber 错误 → missing",
          r["missing"] and "caliber" in r["reason"], str(r))
    bad_ph = dict(D4_SCOPE, phase="midnight")
    r = m3.score_d4(0.5, d4_ref(), bad_ph)
    check("D4 当前口径 phase 非法 → missing",
          r["missing"] and "phase" in r["reason"], str(r))
    ref_bad = d4_ref()
    ref_bad["scope"] = dict(ref_bad["scope"], caliber="pair_p90_mps")
    r = m3.score_d4(0.5, ref_bad, D4_SCOPE)
    check("D4 参考口径 caliber 错误 → missing", r["missing"], str(r))
    # 参考与当前不匹配（phase/space/purpose）
    bad_scope = dict(D4_SCOPE, phase="exit")
    r = m3.score_d4(0.5, d4_ref(), bad_scope)
    check("D4 参考口径不符（phase 不匹配）→ missing",
          r["missing"] and "scope_mismatch" in r["reason"], str(r))
    r = m3.score_d4(0.5, d4_ref(), None)
    check("D4 当前口径未提供 → missing",
          r["missing"] and "scope_mismatch" in r["reason"], str(r))
    # 缺准入证据/版本 → missing
    ref = d4_ref()
    del ref["admission"]
    r = m3.score_d4(0.5, ref, D4_SCOPE)
    check("D4 缺准入证据 → missing", r["missing"], str(r))
    ref = d4_ref()
    ref["version"] = ""
    r = m3.score_d4(0.5, ref, D4_SCOPE)
    check("D4 缺版本留痕 → missing", r["missing"], str(r))
    r = m3.score_d4(None, d4_ref(), D4_SCOPE)
    check("D4 空场 None → missing（不补 0）",
          r["missing"] and "value_missing" in r["reason"], str(r))

    # == D6 通道秩序（正向，[0,1]，上下文合同）============================
    r = m3.score_d6(0.0, D6_REF, D6_CTX)
    check("D6 零 → 0（完全有序）", not r["missing"]
          and r["score"] == 0.0, str(r))
    r = m3.score_d6(0.25, D6_REF, D6_CTX)
    check("D6 0.25（界 [0,0.5] 中点）→ 50",
          not r["missing"] and close(r["score"], 50.0), str(r))
    r = m3.score_d6(0.5, D6_REF, D6_CTX)
    check("D6 0.5（界上限处）→ 100 饱和",
          not r["missing"] and r["score"] == 100.0, str(r))
    r = m3.score_d6(1.0, D6_REF, D6_CTX)
    check("D6 真实比例 1 端点 → 100 饱和（超界合法端点）",
          not r["missing"] and r["score"] == 100.0, str(r))
    r = m3.score_d6(1.2, D6_REF, D6_CTX)
    check("D6 比例越界（>1）物理拒绝",
          r["missing"] and "value_out_of_range" in r["reason"], str(r))
    r = m3.score_d6(-0.1, D6_REF, D6_CTX)
    check("D6 比例越界（<0）物理拒绝", r["missing"], str(r))
    # 上下文合同缺项即保守拒绝（双向/未知/缺信息不评分）
    bad_ctxs = [(None, "上下文缺失"),
                ({}, "空上下文"),
                ({"main_direction": "configured_single",
                  "direction_admission": "single_main_direction"},
                 "缺 corridor 声明"),
                ({"zone_type": "corridor",
                  "direction_admission": "single_main_direction"},
                 "缺已配置主方向"),
                ({"zone_type": "corridor",
                  "main_direction": "configured_single"},
                 "缺单向准入断言"),
                ({"zone_type": "open",
                  "main_direction": "configured_single",
                  "direction_admission": "single_main_direction"},
                 "声明为 open 区域"),
                ({"zone_type": "corridor",
                  "main_direction": "unknown",
                  "direction_admission": "single_main_direction"},
                 "主方向未知"),
                ({"zone_type": "corridor",
                  "main_direction": "configured_single",
                  "direction_admission": "bidirectional"}, "双向通道")]
    for ctx, tag in bad_ctxs:
        r = m3.score_d6(0.4, D6_REF, ctx)
        check(f"D6 {tag} → 保守拒绝评分",
              r["missing"] and "direction_not_admitted" in r["reason"],
              str(r))

    # == 非法类型 / NaN / Inf / 错误单位 ==================================
    for bad, tag in ((float("nan"), "NaN"), (float("inf"), "Inf"),
                     ("2.0", "字符串"), (True, "布尔")):
        r = m3.score_d1(bad, D1_REF)
        check(f"D1 非法输入 {tag} → missing",
              r["missing"] and "value_invalid" in r["reason"], str(r))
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
    r = m3.score_d6(0.2, bad, D6_CTX)
    check("D6 参考界单位错误 → missing", r["missing"], str(r))

    # == P0.2 数值闭包反例（独立复审复现项）===============================
    # 1) math.isfinite(10**400) OverflowError 复现与修复：模块判定为
    #    有限且端点比较兜住，不抛异常、按饱和给 100
    try:
        math.isfinite(10 ** 400)
        finite_ok = False
    except OverflowError:
        finite_ok = True
    check("P0.2 复现：math.isfinite(10**400) 原生抛 OverflowError",
          finite_ok)
    r = m3.score_d1(10 ** 400, D1_REF)
    check("P0.2 超大整数 D1 → 100 饱和（无未处理异常）",
          not r["missing"] and r["score"] == 100.0, str(r))
    r = m3.score_d3({"N_stag": 10 ** 400, "growth_per_s": 0.5}, D3_REF)
    check("P0.2 超大整数 D3 N_stag → 成分饱和 1 → 75（无异常）",
          not r["missing"] and close(r["score"], 75.0), str(r))
    # 2) 极端参考界 L=-1.7e308, U=1.7e308：x=U 不再产生 NaN → 100；
    #    x=0 按公式 → 50（修复"x=0 被错误映射为 0"）
    r = m3.score_d1(1.7e308, EXTREME_REF)
    check("P0.2 极端参考界 x=U → 100（不产生 NaN）",
          not r["missing"] and r["score"] == 100.0
          and math.isfinite(r["score"]), str(r))
    r = m3.score_d1(0.0, EXTREME_REF)
    check("P0.2 极端参考界 x=0 → 50（按公式，不再被错误映射为 0/NaN）",
          not r["missing"] and close(r["score"], 50.0), str(r))
    r = m3.score_d1(8.5e307, EXTREME_REF)
    check("P0.2 极端参考界 x=8.5e307 → 75（手算 (8.5e307+1.7e308)/3.4e308）",
          not r["missing"] and close(r["score"], 75.0), str(r))
    # 3) D3 权重 0.5000000004 + 0.5 总和 >1 → 拒绝（无容差放行）
    r = m3.score_d3({"N_stag": 15, "growth_per_s": 2.0}, D3_REF,
                    weights={"N_stag": 0.5000000004, "growth_per_s": 0.5})
    check("P0.2 权重和 1.0000000004 → 拒绝（禁止容差放行 >1）",
          r["missing"] and "reference_invalid" in r["reason"], str(r))
    r = m3.score_d3({"N_stag": 15, "growth_per_s": 2.0}, D3_REF,
                    weights={"N_stag": 0.6, "growth_per_s": 0.4})
    check("P0.2 合法权重 0.6/0.4 双饱和 → 恰好 100（有限 ∈ [0,100]）",
          not r["missing"] and r["score"] == 100.0, str(r))
    # 4) 非法嵌套配置类型 → 显式 ValueError（集合级，见下节）
    # 5) 成功输出可序列化且有限 ∈ [0,100]
    ok_results = [
        m3.score_d1(2.0, D1_REF),
        m3.score_d3({"N_stag": 8, "growth_per_s": 0.5}, D3_REF),
        m3.score_d4(0.6, d4_ref(), D4_SCOPE),
        m3.score_d6(0.3, D6_REF, D6_CTX),
        m3.score_d1(1.7e308, EXTREME_REF),
    ]
    ser_ok = True
    finite_bounded = True
    for res in ok_results:
        try:
            json.dumps(res, allow_nan=False)
        except ValueError:
            ser_ok = False
        if res["missing"] or not math.isfinite(res["score"]) \
                or not 0.0 <= res["score"] <= 100.0:
            finite_bounded = False
    check("P0.2 成功输出 json.dumps(allow_nan=False) 可序列化", ser_ok)
    check("P0.2 全部成功输出有限且严格 ∈ [0,100]", finite_bounded)

    # == 集合级：构造合法的 M4 gate 快照（手工最小 gate）=================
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
    g = m4.evaluate_gating(app, states_all, dict(cr.DEFAULT_PARAMS))
    check("集合级前置：M4 gate computable 且 V={D1,D3,D4,D6}",
          g["output_state"] == "computable"
          and set(g["valid_set"]) == {"D1", "D3", "D4", "D6"},
          str(g["valid_set"]))
    r = m3.evaluate_scores(g, states_all, refs_full(),
                           current_scopes={"D4": D4_SCOPE},
                           domain_context={"D6": D6_CTX})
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
    check("集合级保留 A/critical/原始 V/raw_gate_state 分列",
          r["applicable"] == g["applicable"]
          and r["critical"] == g["critical"]
          and r["raw_valid_set"] == g["valid_set"]
          and r["raw_gate_state"] == "computable"
          and r["output_state"] == "computable", str(r["raw_valid_set"]))
    check("集合级参考配置版本一致留痕",
          r["reference_config_version"] == "inmv-refs-synthetic-v0.1"
          and all(s["reference_config_version"] == "inmv-refs-synthetic-v0.1"
                  for s in r["normalization_snapshot"].values()),
          str(r["reference_config_version"]))
    check("集合级 D8 仅诊断（不入评分结果）",
          "D8" in r["diagnostic_only"] and "D8" not in r["scores"])
    # 集合级成功输出整体可序列化（allow_nan=False）
    try:
        json.dumps(r, allow_nan=False)
        ser = True
    except ValueError:
        ser = False
    check("P0.2 集合级输出 json.dumps(allow_nan=False) 可序列化", ser)

    # 参考缺失：原始有效域全部退出 V_score
    r2 = m3.evaluate_scores(g, states_all, None)
    check("参考缺失：原始有效域全部退出 V_score",
          r2["V_score"] == [] and all(
              r2["scores"][d]["missing"] for d in ("D1", "D3", "D4", "D6")),
          str(r2["V_score"]))
    # D4 口径未提供 / D6 上下文缺失 → 退出 V_score
    r3 = m3.evaluate_scores(g, states_all, refs_full())
    check("D4 当前口径未提供 → 退出 V_score",
          "D4" not in r3["V_score"] and r3["scores"]["D4"]["missing"],
          str(r3["V_score"]))
    check("D6 上下文缺失 → 保守拒绝并退出 V_score",
          "D6" not in r3["V_score"]
          and r3["scores"]["D6"]["missing"]
          and "direction_not_admitted" in r3["scores"]["D6"]["reason"],
          str(r3["scores"]["D6"]))

    # 原始无资格（D2）与配置未就绪（D5）不被重新纳入（真实 M4 前置）
    app2 = {"applicable": ["D1", "D2", "D3", "D4", "D5", "D6", "D7"],
            "critical": ["D1"], "config_not_ready":
            [{"domain": "D5", "reason": "direction_pending_signoff"}],
            "formal_scoring_permitted": False,
            "topology_pending_signoff": True,
            "rules_config_version": "csi-rules-v3.1"}
    g4 = m4.evaluate_gating(app2, states_all, dict(cr.DEFAULT_PARAMS))
    check("前置：D2 资格 false / D5 配置未就绪均不在原始 V",
          "D2" not in g4["valid_set"] and "D5" not in g4["valid_set"],
          str(g4["valid_set"]))
    r4 = m3.evaluate_scores(g4, states_all, refs_full(),
                            current_scopes={"D4": D4_SCOPE},
                            domain_context={"D6": D6_CTX})
    check("原始无资格/未就绪域不被 M3 重新纳入（D2/D5 强制 pending）",
          r4["scores"]["D2"]["missing"]
          and "pending_signoff" in r4["scores"]["D2"]["reason"]
          and r4["scores"]["D5"]["missing"]
          and "pending_signoff" in r4["scores"]["D5"]["reason"]
          and "D2" not in r4["V_score"] and "D5" not in r4["V_score"],
          str({d: r4["scores"][d]["reason"] for d in ("D2", "D5")}))
    check("D5 未会签映射强制 pending（不因配置未就绪恢复评分）",
          r4["scores"]["D5"]["missing"]
          and "pending_signoff" in r4["scores"]["D5"]["reason"],
          str(r4["scores"]["D5"]))
    # 区分验证：适用集合内、非 pending 域（D3）因降级未入 V → eligibility 原因
    states_deg = dict(states_all)
    states_deg["D3"] = {"status": "degraded", "reason": "low_coverage",
                        "value": None,
                        "components": {"N_stag": 8, "growth_per_s": 0.5},
                        "scoring_eligible": True}
    g_deg = m4.evaluate_gating(app2, states_deg, dict(cr.DEFAULT_PARAMS))
    check("前置：D3 degraded 不在原始 V",
          "D3" not in g_deg["valid_set"], str(g_deg["valid_set"]))
    r_deg = m3.evaluate_scores(g_deg, states_deg, refs_full(),
                               current_scopes={"D4": D4_SCOPE},
                               domain_context={"D6": D6_CTX})
    check("缺失原因区分：适用但降级未入 V → eligibility（保留 M4 原因）",
          r_deg["scores"]["D3"]["missing"]
          and "eligibility" in r_deg["scores"]["D3"]["reason"]
          and "low_coverage" in r_deg["scores"]["D3"]["reason"],
          str(r_deg["scores"]["D3"]))
    check("D7 会签前恒 missing（不进入候选评分结果）",
          r4["scores"]["D7"]["missing"]
          and "dwell_online_basis_pending" in r4["scores"]["D7"]["reason"]
          and "D7" not in r4["V_score"], str(r4["scores"]["D7"]))
    check("缺失原因结构化输出（每域有 reason）",
          all(m["reason"] for m in r4["missing"]), str(r4["missing"]))

    # 反例：原始 V 实际包含 D2/D5/D7 时仍强制 pending、不得评分
    app_p = {"applicable": ["D1", "D2", "D5", "D7"],
             "critical": ["D1"], "config_not_ready": [],
             "formal_scoring_permitted": False,
             "topology_pending_signoff": True,
             "rules_config_version": "csi-rules-v3.1"}
    states_p = {
        "D1": {"status": "valid", "reason": None, "value": 2.0,
               "scoring_eligible": True},
        # 模拟上游异常：D2/D5/D7 被放入原始 V（M3 必须拒绝恢复评分）
        "D2": {"status": "valid", "reason": None, "value": 1.0,
               "scoring_eligible": True},
        "D5": {"status": "valid", "reason": None, "value": 0.5,
               "scoring_eligible": True},
        "D7": {"status": "valid", "reason": None, "value": 30.0,
               "scoring_eligible": True},
    }
    g_p = m4.evaluate_gating(app_p, states_p, dict(cr.DEFAULT_PARAMS))
    r_p = m3.evaluate_scores(g_p, states_p, refs_full())
    check("反例：原始 V 含 D2/D5/D7 仍强制 pending/missing、不入 V_score",
          all(r_p["scores"][d]["missing"] and "pending" in
              r_p["scores"][d]["reason"] or "dwell" in
              r_p["scores"][d]["reason"] for d in ("D2", "D5", "D7"))
          and r_p["V_score"] == ["D1"], str(r_p["V_score"]))

    # fault 不生成分值
    states_bad = dict(states_all)
    states_bad["D1"] = {"status": "valid", "reason": None, "value": -1.0,
                        "scoring_eligible": True}
    g5 = m4.evaluate_gating(app, states_bad, dict(cr.DEFAULT_PARAMS))
    check("前置：非法原始值 → M4 fault",
          g5["output_state"] == "fault", str(g5.get("fault_reasons")))
    r5 = m3.evaluate_scores(g5, states_bad, refs_full(),
                            current_scopes={"D4": D4_SCOPE},
                            domain_context={"D6": D6_CTX})
    check("fault 不生成分值（scores 空、V_score 空、csi/level null）",
          r5["scores"] == {} and r5["V_score"] == []
          and r5["csi"] is None and r5["level"] is None, str(r5))

    # unavailable 保留符合资格的单域候选诊断，但无 CSI/level
    app_u = {"applicable": ["D1", "D2", "D3", "D4", "D5", "D6", "D7"],
             "critical": ["D1", "D6"], "config_not_ready": [],
             "formal_scoring_permitted": False,
             "topology_pending_signoff": True,
             "rules_config_version": "csi-rules-v3.1"}
    states_u = dict(states_all)
    states_u["D6"] = {"status": "missing", "reason": "main_direction_gone",
                      "value": None, "scoring_eligible": False}
    g_u = m4.evaluate_gating(app_u, states_u, dict(cr.DEFAULT_PARAMS))
    check("前置：关键 D6 缺失 → M4 unavailable",
          g_u["output_state"] == "unavailable", str(g_u.get("reason")))
    r_u = m3.evaluate_scores(g_u, states_u, refs_full(),
                             current_scopes={"D4": D4_SCOPE})
    check("unavailable 保留符合资格单域候选诊断（D1 有分）但 csi/level null",
          "D1" in r_u["V_score"]
          and close(r_u["scores"]["D1"]["score"], 50.0)
          and r_u["csi"] is None and r_u["level"] is None
          and r_u["raw_gate_state"] == "unavailable", str(r_u["V_score"]))

    # 资格复核矛盾：旧 gate 配新状态 → ValueError
    states_new = dict(states_all)
    states_new["D1"] = {"status": "degraded", "reason": "low_coverage",
                        "value": 2.0, "scoring_eligible": True}
    try:
        m3.evaluate_scores(g, states_new, refs_full(),
                           current_scopes={"D4": D4_SCOPE},
                           domain_context={"D6": D6_CTX})
        check("P0.1 旧 gate 配新状态（degraded）→ ValueError", False, "未抛错")
    except ValueError:
        check("P0.1 旧 gate 配新状态（degraded）→ ValueError", True)
    states_new2 = dict(states_all)
    states_new2["D6"] = {"status": "valid", "reason": None, "value": 0.3,
                         "scoring_eligible": False}
    try:
        m3.evaluate_scores(g, states_new2, refs_full(),
                           current_scopes={"D4": D4_SCOPE},
                           domain_context={"D6": D6_CTX})
        check("P0.1 旧 gate 配新状态（资格 false）→ ValueError", False,
              "未抛错")
    except ValueError:
        check("P0.1 旧 gate 配新状态（资格 false）→ ValueError", True)
    states_new3 = dict(states_all)
    del states_new3["D4"]
    try:
        m3.evaluate_scores(g, states_new3, refs_full(),
                           current_scopes={"D4": D4_SCOPE},
                           domain_context={"D6": D6_CTX})
        check("P0.1 valid_set 域缺指标状态 → ValueError", False, "未抛错")
    except ValueError:
        check("P0.1 valid_set 域缺指标状态 → ValueError", True)

    # P0.1 结构硬校验反例（非法 → ValueError）
    struct_cases = [
        (dict(app, output_state="weird"), states_all, "非法 output_state"),
        (dict(app, applicable="D1"), states_all, "applicable 非列表"),
        (dict(app, applicable=["D1", "D1", "D3", "D4", "D6"]),
         states_all, "applicable 重复域"),
        (dict(app, applicable=["D1", "D3", "D4", "D9"]),
         states_all, "applicable 未知域"),
        (dict(app, critical=["D9"]), states_all, "critical 未知域"),
        (dict(app, critical=["D6"], applicable=["D1", "D3", "D4"]),
         states_all, "critical ⊄ applicable"),
        (dict(app, valid_set=["D1", "D9"]), states_all, "valid_set 非法成员"),
        (dict(app, valid_set=["D1", "D3", "D4", "D6", "D2"]),
         states_all, "valid_set ⊄ applicable"),
        (dict(app, config_not_ready=[{"domain": "D1", "reason": "x"}]),
         states_all, "配置未就绪域进入 V"),
        (dict(app), {"D1": 5}, "指标状态非字典"),
    ]
    for i, (gg, st, tag) in enumerate(struct_cases):
        gg = dict(gg)
        gg.setdefault("output_state", "computable")
        gg.setdefault("valid_set", ["D1", "D3", "D4", "D6"])
        try:
            m3.evaluate_scores(gg, st, refs_full(),
                               current_scopes={"D4": D4_SCOPE},
                               domain_context={"D6": D6_CTX})
            check(f"P0.1 结构校验：{tag} → ValueError", False, "未抛错")
        except ValueError:
            check(f"P0.1 结构校验：{tag} → ValueError", True)

    # P0.2/P0.3 参考配置结构反例（非法 → ValueError）
    try:
        m3.evaluate_scores(g, states_all,
                           {"bounds": {"D1": D1_REF}},
                           current_scopes={"D4": D4_SCOPE},
                           domain_context={"D6": D6_CTX})
        check("P0.3 缺 reference_config_version → ValueError", False, "未抛错")
    except ValueError:
        check("P0.3 缺 reference_config_version → ValueError", True)
    try:
        m3.evaluate_scores(g, states_all,
                           {"config_version": "  "},
                           current_scopes={"D4": D4_SCOPE},
                           domain_context={"D6": D6_CTX})
        check("P0.3 空 reference_config_version → ValueError", False, "未抛错")
    except ValueError:
        check("P0.3 空 reference_config_version → ValueError", True)
    try:
        m3.evaluate_scores(g, states_all,
                           {"config_version": "v", "bounds": [1, 2]},
                           current_scopes={"D4": D4_SCOPE},
                           domain_context={"D6": D6_CTX})
        check("P0.2 bounds 非字典 → ValueError", False, "未抛错")
    except ValueError:
        check("P0.2 bounds 非字典 → ValueError", True)
    try:
        m3.evaluate_scores(g, states_all, refs_full(),
                           current_scopes={"D4": D4_SCOPE},
                           domain_context={"D6": "single"})
        check("P0.2 D6 context 非字典 → ValueError", False, "未抛错")
    except ValueError:
        check("P0.2 D6 context 非字典 → ValueError", True)
    try:
        m3.evaluate_scores(g, "not-states", refs_full(),
                           current_scopes={"D4": D4_SCOPE},
                           domain_context={"D6": D6_CTX})
        check("P0.2 indicator_states 非字典 → ValueError", False, "未抛错")
    except ValueError:
        check("P0.2 indicator_states 非字典 → ValueError", True)

    # == P0.3.7 真实 M2/M4 接线资格边界（未动 signoff 开关）===============
    def zone_cfg(zone_type, **kw):
        z = {"zone_type": zone_type, "bottleneck": "false",
             "activity_phase": "live", "mode": "debug",
             "region_purpose": "waiting", "main_directions": None}
        z.update(kw)
        return z

    md_cfg = {"vector": [1.0, 0.0], "version": "md-synthetic-v0.1"}
    refs_o = refs_full()

    # 开放区：D6 结构不适用（不得借 M3 改变原始适用集合）
    app_o = m2.evaluate_applicability(zone_cfg("open"))
    check("接线：open 区 M2 适用集合不含 D6",
          "D6" not in app_o["applicable"]
          and app_o["not_applicable"][0]["domain"] == "D6", str(app_o))
    st_o = {
        "D1": {"status": "valid", "reason": None, "value": 2.0,
               "scoring_eligible": True},
        "D3": {"status": "valid", "reason": None, "value": None,
               "components": {"N_stag": 8, "growth_per_s": 0.5},
               "scoring_eligible": True},
        "D4": {"status": "valid", "reason": None, "value": 0.6,
               "scoring_eligible": True},
    }
    g_o = m4.evaluate_gating(app_o, st_o, dict(cr.DEFAULT_PARAMS))
    r_o = m3.evaluate_scores(g_o, st_o, refs_o,
                             current_scopes={"D4": D4_SCOPE})
    check("接线：open 区 D6 结构不适用（not_applicable，不评分）",
          r_o["scores"]["D6"]["missing"]
          and "not_applicable_or_diagnostic" in r_o["scores"]["D6"]["reason"]
          and "D6" not in r_o["V_score"], str(r_o["scores"]["D6"]))
    check("接线：open 区 D1/D3/D4 正常评分",
          set(r_o["V_score"]) == {"D1", "D3", "D4"}, str(r_o["V_score"]))

    # 通道区（已配置主方向）：D6 适用且入 V；
    # 提供上下文 → 评分；不提供 → 保守拒绝退出 V_score
    app_c = m2.evaluate_applicability(
        zone_cfg("corridor", main_directions=md_cfg))
    check("接线：单向 corridor M2 适用集合含 D6 且无未就绪",
          "D6" in app_c["applicable"]
          and not any(e["domain"] == "D6"
                      for e in app_c["config_not_ready"]), str(app_c))
    st_c = {
        "D1": {"status": "valid", "reason": None, "value": 2.0,
               "scoring_eligible": True},
        "D3": {"status": "valid", "reason": None, "value": None,
               "components": {"N_stag": 8, "growth_per_s": 0.5},
               "scoring_eligible": True},
        "D4": {"status": "valid", "reason": None, "value": 0.6,
               "scoring_eligible": True},
        "D6": {"status": "valid", "reason": None, "value": 0.3,
               "scoring_eligible": True},
    }
    g_c = m4.evaluate_gating(app_c, st_c, dict(cr.DEFAULT_PARAMS))
    check("接线：corridor gate 原始 V 含 D6",
          "D6" in g_c["valid_set"], str(g_c["valid_set"]))
    r_c1 = m3.evaluate_scores(g_c, st_c, refs_o,
                              current_scopes={"D4": D4_SCOPE},
                              domain_context={"D6": D6_CTX})
    check("接线：corridor + 上下文 → D6 评分入 V_score（手算 60）",
          "D6" in r_c1["V_score"]
          and close(r_c1["scores"]["D6"]["score"], 60.0),
          str(r_c1["scores"]["D6"]))
    r_c2 = m3.evaluate_scores(g_c, st_c, refs_o,
                              current_scopes={"D4": D4_SCOPE})
    check("接线：corridor 缺 D6 上下文 → 保守拒绝、退出 V_score",
          "D6" not in r_c2["V_score"]
          and "direction_not_admitted" in r_c2["scores"]["D6"]["reason"],
          str(r_c2["scores"]["D6"]))
    # 通道区（未配置主方向）：D6 配置未就绪，不入 V、不评分
    app_cb = m2.evaluate_applicability(zone_cfg("corridor"))
    check("接线：corridor 缺主方向 → M2 登记未就绪",
          any(e["domain"] == "D6" and e["reason"] ==
              "main_direction_unconfigured"
              for e in app_cb["config_not_ready"]), str(app_cb))
    g_cb = m4.evaluate_gating(app_cb, st_c, dict(cr.DEFAULT_PARAMS))
    check("接线：未配置主方向 corridor 原始 V 不含 D6",
          "D6" not in g_cb["valid_set"], str(g_cb["valid_set"]))
    r_cb = m3.evaluate_scores(g_cb, st_c, refs_o,
                              current_scopes={"D4": D4_SCOPE},
                              domain_context={"D6": D6_CTX})
    check("接线：配置未就绪 D6 不被 M3 恢复（eligibility 原因）",
          r_cb["scores"]["D6"]["missing"]
          and "eligibility" in r_cb["scores"]["D6"]["reason"],
          str(r_cb["scores"]["D6"]))

    # == 汇总 =============================================================
    print(f"\n共 {len(FAILS)} 项失败" if FAILS else "\n全部通过")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
