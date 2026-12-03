# -*- coding: utf-8 -*-
"""CSI M3 INMV 归一化决策用例（PR #24 第二轮复审 ADJUST 最小收尾版）。

依据：《PR #23 签认终审 ACCEPT》§三/§四、《PR #24 M3 独立复审裁定》
ADJUST 两轮整改、docs/CSI指标公式对照.md v4（附录 B.2/B.4、C.1）、
docs/RQ2第三批CSI工程拆分.md §〇.1。

用例分组：
- n01–n06（保留原工程拆分）：中点 50、饱和 0/100、方向按矩阵、
  U≤L 非法拒绝、None 与真实零值、参数注入生效；
- 四域手算：D1 真实 0 与 None；D3 合成 62.5/负增长 50/界含负值 60/
  饱和 100/缺一成分/显式权重；D4 零速度 100/低于参考 ≈91.67/高于
  参考 0/v=μ→0 及三种准入语义；D6 零/中点/界上限/真实比例 1 端点/
  比例越界/上下文合同；
- P0.2 数值闭包：极端有限浮点跨度缩放（x=U→100 无 NaN、x=0→50）、
  权重总和 >1 拒绝、成功输出 json.dumps(allow_nan=False)；
- P0.B 第二轮闭包：超大整数原始值/L/U/μ 结构化拒绝（10**400 不作
  成功饱和验收依据）、不可哈希域成员/非法空容器（None）显式拒绝、
  D4 附加 NaN 字段不得进入成功输出；
- P0.A 原始单位合同：D1 原始单位错误/缺单位、D3 复合单位错误 →
  结构化拒绝评分（不得将参考单位正确视为原始单位正确）；合法空
  适用集合（unavailable + A/V/critical 均空）；先适用后 pending：
  开放区 D6 结构不适用、entry 通行区 D7 诊断口径；
- P0.1/P0.3 集合级资格边界（部分经 M2/M4 真实接线，未动 signoff
  开关）：结构硬校验、资格复核矛盾拒绝、原始 V 含 D2/D5/D7 仍强制
  pending（先断言入 V 再断言不入 V_score）、fault 无分值、unavailable
  单域候选诊断、V_score ⊆ 原始 V、参考版本留痕。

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


def st(status="valid", value=None, eligible=True, reason=None,
       components=None):
    """构造携带真实单位的合成指标状态（禁止默认单位填充掩盖缺失）。"""
    return {"status": status, "reason": reason, "value": value,
            "components": components, "scoring_eligible": eligible}


def stu(domain, **kw):
    """按域附带 cr.DOMAIN_UNITS 真实单位的状态。"""
    s = st(**kw)
    s["unit"] = cr.DOMAIN_UNITS[domain]
    return s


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
HUGE = 10 ** 400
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


def base_states():
    """集合级合成状态全集（显式携带真实单位）。"""
    return {
        "D1": stu("D1", value=2.0),
        "D2": stu("D2", value=1.0, eligible=False),
        "D3": stu("D3", components={"N_stag": 8, "growth_per_s": 0.5}),
        "D4": stu("D4", value=0.6),
        "D5": stu("D5", value=0.5, eligible=False),
        "D6": stu("D6", value=0.3),
        "D7": stu("D7", status="missing", eligible=False,
                  reason="dwell_online_basis_pending"),
    }


APP = {"applicable": ["D1", "D3", "D4", "D6"], "critical": ["D1", "D6"],
       "config_not_ready": [], "formal_scoring_permitted": False,
       "topology_pending_signoff": True,
       "rules_config_version": "csi-rules-v3.1"}


def expect_value_error(fn, name):
    try:
        fn()
        check(name, False, "未抛错")
    except ValueError:
        check(name, True)


def main():
    # == n01 中点 → 50 =====================================================
    r = m3.score_d1(2.0, D1_REF)
    check("n01 中点 50（100×(2−0)/(4−0)）", not r["missing"]
          and close(r["score"], 50.0), str(r))

    # == n02 越界饱和 100/0 =================================================
    r = m3.score_d1(6.0, D1_REF)
    check("n02 上界饱和 100",
          not r["missing"] and r["score"] == 100.0
          and r["snapshot"]["saturated"] == "high", str(r))
    r = m3.score_d1(0.0, D1_REF)
    check("n02 下界 0（真实零值按公式，饱和 low 标记）",
          not r["missing"] and r["score"] == 0.0
          and r["snapshot"]["saturated"] == "low", str(r))
    r = m3.score_d1(-2.0, D1_REF)
    check("n02 负值物理拒绝（人/m² 非负）",
          r["missing"] and "value_out_of_range" in r["reason"], str(r))

    # == n03 方向按矩阵 =====================================================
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

    # == n04 U≤L 非法拒绝 ==================================================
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
    a = m3.score_d1(4.0, D1_REF)
    b = m3.score_d1(4.0, D1_REF_ALT)
    check("n06 注入界 [0,4] → 100", not a["missing"]
          and a["score"] == 100.0, str(a))
    check("n06 注入界 [2,6] → 50", not b["missing"]
          and close(b["score"], 50.0), str(b))
    r = m3.score_d1(2.0, None)
    check("n06 未注入参考 → missing（无内置默认值）",
          r["missing"] and "reference" in r["reason"], str(r))

    # == D1 真实 0 与 None 区别 ============================================
    ref = {"low": 1.5, "high": 4.0, "unit": "人/m²"}
    r = m3.score_d1(0.0, ref)
    check("D1 真实零值按公式（低于 L → 0 分，非 missing）",
          not r["missing"] and r["score"] == 0.0, str(r))
    r = m3.score_d1(None, ref)
    check("D1 None → missing（与真实零值区别）",
          r["missing"] and r["score"] is None, str(r))

    # == D3 域内合成（附录 B.2/B.4 手算）=================================
    r = m3.score_d3({"N_stag": 8, "growth_per_s": 0.5}, D3_REF)
    check("D3 合成 62.5（附录 B.2）",
          not r["missing"] and close(r["score"], 62.5)
          and close(r["normalized"]["N_stag"], 0.75)
          and close(r["normalized"]["growth_per_s"], 0.5), str(r))
    r = m3.score_d3({"N_stag": 20, "growth_per_s": -0.2}, D3_REF)
    check("D3 高滞留负增长 50（附录 B.4，growth 界 [0,1]）",
          not r["missing"] and close(r["score"], 50.0), str(r))
    r = m3.score_d3({"N_stag": 20, "growth_per_s": -0.2}, D3_REF_NEG)
    check("D3 负增长界含负值 → f_g=0.2 → 60",
          not r["missing"] and close(r["score"], 60.0), str(r))
    r = m3.score_d3({"N_stag": 15, "growth_per_s": 2.0}, D3_REF)
    check("D3 饱和 100", not r["missing"] and r["score"] == 100.0, str(r))
    r = m3.score_d3({"N_stag": 8, "growth_per_s": 0.5}, D3_REF,
                    weights={"N_stag": 0.25, "growth_per_s": 0.75})
    check("D3 显式权重 0.25/0.75 → 56.25（快照保留实际权重）",
          not r["missing"] and close(r["score"], 56.25)
          and r["snapshot"]["weights"] == {"N_stag": 0.25,
                                           "growth_per_s": 0.75}, str(r))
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
    r = m3.score_d3({"N_stag": 8, "growth_per_s": 0.5}, D3_REF)
    check("D3 快照尺度标注与成分证据预留",
          r["snapshot"]["component_evidence_reserved"] is True
          and r["snapshot"]["component_scale"].startswith("0–1")
          and r["snapshot"]["composite_scale"].startswith("0–100")
          and r["snapshot"]["components"]["N_stag"]["raw"] == 8
          and r["snapshot"]["components"]["N_stag"]["unit"] == "人"
          and "机制 2" in r["snapshot"]["note"], str(r))

    # == D4 阶段参考偏离率（附录 C.1 + 三种准入语义）=====================
    r = m3.score_d4(0.0, d4_ref(), D4_SCOPE)
    check("D4 零速度 → 100", not r["missing"] and r["score"] == 100.0,
          str(r))
    r = m3.score_d4(0.1, d4_ref(), D4_SCOPE)
    check("D4 低于参考 → ≈91.67（1.1/1.2×100）",
          not r["missing"] and close(r["score"], 100.0 * 1.1 / 1.2,
                                     tol=1e-6), str(r))
    r = m3.score_d4(1.25, d4_ref(), D4_SCOPE)
    check("D4 高于参考 → 0",
          not r["missing"] and r["score"] == 0.0
          and r["snapshot"]["saturated"] == "low", str(r))
    r = m3.score_d4(1.2, d4_ref(), D4_SCOPE)
    check("D4 v=μ → 0", not r["missing"] and r["score"] == 0.0, str(r))
    q_scope = dict(D4_SCOPE, purpose="normal_queuing")
    r = m3.score_d4(0.1, d4_ref(mu=0.3, basis="normal_queuing",
                                purpose="normal_queuing"), q_scope)
    check("D4 正常排队语义（μ=0.3, v=0.1 → ≈66.67）",
          not r["missing"] and close(r["score"], 100.0 * 0.2 / 0.3,
                                     tol=1e-6), str(r))
    v_scope = dict(D4_SCOPE, purpose="stable_viewing")
    r = m3.score_d4(0.15, d4_ref(mu=0.15, basis="stable_viewing",
                                 purpose="stable_viewing"), v_scope)
    check("D4 稳定观演 v≈μ → 0（非风险）",
          not r["missing"] and r["score"] == 0.0, str(r))
    r = m3.score_d4(0.15, d4_ref(basis="stable_viewing"), D4_SCOPE)
    check("D4 稳定观演参考 × 通行用途 → missing（语义区分）",
          r["missing"], str(r))
    r = m3.score_d4(0.5, d4_ref(mu=0.0), D4_SCOPE)
    check("D4 μ=0 拒绝", r["missing"] and "mu" in r["reason"], str(r))
    r = m3.score_d4(0.5, d4_ref(mu=float("inf")), D4_SCOPE)
    check("D4 μ=Inf 拒绝", r["missing"], str(r))
    r = m3.score_d4(0.5, None, D4_SCOPE)
    check("D4 缺参考 → missing", r["missing"]
          and "reference_missing" in r["reason"], str(r))
    bad_cal = dict(D4_SCOPE, caliber="pair_p90_mps")
    r = m3.score_d4(0.5, d4_ref(), bad_cal)
    check("D4 当前 caliber 错误 → missing",
          r["missing"] and "caliber" in r["reason"], str(r))
    bad_ph = dict(D4_SCOPE, phase="midnight")
    r = m3.score_d4(0.5, d4_ref(), bad_ph)
    check("D4 当前 phase 非法 → missing",
          r["missing"] and "phase" in r["reason"], str(r))
    ref_bad = d4_ref()
    ref_bad["scope"] = dict(ref_bad["scope"], caliber="pair_p90_mps")
    r = m3.score_d4(0.5, ref_bad, D4_SCOPE)
    check("D4 参考 caliber 错误 → missing", r["missing"], str(r))
    bad_scope = dict(D4_SCOPE, phase="exit")
    r = m3.score_d4(0.5, d4_ref(), bad_scope)
    check("D4 参考口径不符 → missing",
          r["missing"] and "scope_mismatch" in r["reason"], str(r))
    r = m3.score_d4(0.5, d4_ref(), None)
    check("D4 当前口径未提供 → missing",
          r["missing"] and "scope_mismatch" in r["reason"], str(r))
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
    # P0.B.4：附加 NaN 字段不得进入成功输出（快照仅复制已校验字段）
    ref = d4_ref()
    ref["note"] = float("nan")
    ref["admission"]["extra"] = float("inf")
    ref["scope"]["comment"] = {"unhashable": [1]}
    r = m3.score_d4(0.6, ref, D4_SCOPE)
    try:
        json.dumps(r, allow_nan=False)
        ser = True
    except ValueError:
        ser = False
    check("P0.B D4 附加 NaN/Inf/非 JSON 字段不进入成功输出（可序列化）",
          not r["missing"] and close(r["score"], 50.0) and ser
          and set(r["snapshot"]["reference_admission"])
          == {"basis", "evidence"}
          and set(r["snapshot"]["reference_scope"]) == set(m3.D4_SCOPE_KEYS),
          str(r["snapshot"]))

    # == D6 通道秩序 ========================================================
    r = m3.score_d6(0.0, D6_REF, D6_CTX)
    check("D6 零 → 0", not r["missing"] and r["score"] == 0.0, str(r))
    r = m3.score_d6(0.25, D6_REF, D6_CTX)
    check("D6 0.25（中点）→ 50", not r["missing"]
          and close(r["score"], 50.0), str(r))
    r = m3.score_d6(0.5, D6_REF, D6_CTX)
    check("D6 0.5（界上限）→ 100 饱和",
          not r["missing"] and r["score"] == 100.0, str(r))
    r = m3.score_d6(1.0, D6_REF, D6_CTX)
    check("D6 真实比例 1 端点 → 100 饱和",
          not r["missing"] and r["score"] == 100.0, str(r))
    r = m3.score_d6(1.2, D6_REF, D6_CTX)
    check("D6 越界（>1）物理拒绝",
          r["missing"] and "value_out_of_range" in r["reason"], str(r))
    r = m3.score_d6(-0.1, D6_REF, D6_CTX)
    check("D6 越界（<0）物理拒绝", r["missing"], str(r))
    bad_ctxs = [(None, "上下文缺失"), ({}, "空上下文"),
                ({"main_direction": "configured_single",
                  "direction_admission": "single_main_direction"},
                 "缺 corridor 声明"),
                ({"zone_type": "corridor",
                  "direction_admission": "single_main_direction"},
                 "缺已配置主方向"),
                ({"zone_type": "corridor",
                  "main_direction": "configured_single"}, "缺单向断言"),
                ({"zone_type": "open", "main_direction": "configured_single",
                  "direction_admission": "single_main_direction"},
                 "声明为 open"),
                ({"zone_type": "corridor", "main_direction": "unknown",
                  "direction_admission": "single_main_direction"},
                 "主方向未知"),
                ({"zone_type": "corridor", "main_direction":
                  "configured_single", "direction_admission":
                  "bidirectional"}, "双向通道")]
    for ctx, tag in bad_ctxs:
        r = m3.score_d6(0.4, D6_REF, ctx)
        check(f"D6 {tag} → 保守拒绝",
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

    # == P0.2 数值闭包（极端有限浮点，保留算法）=========================
    r = m3.score_d1(1.7e308, EXTREME_REF)
    check("P0.2 极端参考界 x=U → 100（无 NaN）",
          not r["missing"] and r["score"] == 100.0, str(r))
    r = m3.score_d1(0.0, EXTREME_REF)
    check("P0.2 极端参考界 x=0 → 50（按公式）",
          not r["missing"] and close(r["score"], 50.0), str(r))
    r = m3.score_d1(8.5e307, EXTREME_REF)
    check("P0.2 极端参考界 x=8.5e307 → 75",
          not r["missing"] and close(r["score"], 75.0), str(r))
    r = m3.score_d3({"N_stag": 15, "growth_per_s": 2.0}, D3_REF,
                    weights={"N_stag": 0.5000000004, "growth_per_s": 0.5})
    check("P0.2 权重和 1.0000000004 → 拒绝",
          r["missing"] and "reference_invalid" in r["reason"], str(r))
    r = m3.score_d3({"N_stag": 15, "growth_per_s": 2.0}, D3_REF,
                    weights={"N_stag": 0.6, "growth_per_s": 0.4})
    check("P0.2 合法权重双饱和 → 恰好 100",
          not r["missing"] and r["score"] == 100.0, str(r))

    # == P0.B 超大整数统一结构化拒绝（不作为成功饱和验收依据）===========
    try:
        math.isfinite(HUGE)
        check("P0.B 复现：math.isfinite(10**400) 原生抛 OverflowError",
              False)
    except OverflowError:
        check("P0.B 复现：math.isfinite(10**400) 原生抛 OverflowError", True)
    r = m3.score_d1(HUGE, D1_REF)
    check("P0.B 超大整数原始值 → 结构化拒绝（不饱和成功、无异常）",
          r["missing"] and "value_unrepresentable" in r["reason"], str(r))
    r = m3.score_d3({"N_stag": HUGE, "growth_per_s": 0.5}, D3_REF)
    check("P0.B 超大整数 N_stag → 结构化拒绝", r["missing"]
          and "value_unrepresentable" in r["reason"], str(r))
    r = m3.score_d1(2.0, {"low": 0, "high": HUGE, "unit": "人/m²"})
    check("P0.B 超大整数参考界 high → 结构化拒绝",
          r["missing"] and "reference_invalid" in r["reason"], str(r))
    r = m3.score_d1(2.0, {"low": -HUGE, "high": 4.0, "unit": "人/m²"})
    check("P0.B 超大整数参考界 low → 结构化拒绝", r["missing"], str(r))
    r = m3.score_d4(0.5, d4_ref(mu=HUGE), D4_SCOPE)
    check("P0.B 超大整数 μ → 结构化拒绝", r["missing"]
          and "reference_invalid" in r["reason"], str(r))
    r = m3.score_d3({"N_stag": 8, "growth_per_s": 0.5}, D3_REF,
                    weights={"N_stag": HUGE, "growth_per_s": 1 - HUGE})
    check("P0.B 超大整数权重 → 结构化拒绝", r["missing"], str(r))

    # == 纯函数成功输出可序列化且有限 ∈ [0,100] ==========================
    ok_results = [m3.score_d1(2.0, D1_REF),
                  m3.score_d3({"N_stag": 8, "growth_per_s": 0.5}, D3_REF),
                  m3.score_d4(0.6, d4_ref(), D4_SCOPE),
                  m3.score_d6(0.3, D6_REF, D6_CTX),
                  m3.score_d1(1.7e308, EXTREME_REF)]
    ser_ok = True
    bounded = True
    for res in ok_results:
        try:
            json.dumps(res, allow_nan=False)
        except ValueError:
            ser_ok = False
        if res["missing"] or not math.isfinite(res["score"]) \
                or not 0.0 <= res["score"] <= 100.0:
            bounded = False
    check("成功输出 json.dumps(allow_nan=False) 可序列化", ser_ok)
    check("成功输出有限且严格 ∈ [0,100]", bounded)

    # == 集合级：正常四域评分 =============================================
    states_all = base_states()
    g = m4.evaluate_gating(APP, states_all, dict(cr.DEFAULT_PARAMS))
    check("集合级前置：M4 computable 且 V={D1,D3,D4,D6}",
          g["output_state"] == "computable"
          and set(g["valid_set"]) == {"D1", "D3", "D4", "D6"},
          str(g["valid_set"]))
    r = m3.evaluate_scores(g, states_all, refs_full(),
                           current_scopes={"D4": D4_SCOPE},
                           domain_context={"D6": D6_CTX})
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
    check("集合级 A/critical/原始 V/raw_gate_state 分列",
          r["applicable"] == g["applicable"]
          and r["critical"] == g["critical"]
          and r["raw_valid_set"] == g["valid_set"]
          and r["raw_gate_state"] == "computable", str(r["raw_valid_set"]))
    check("集合级参考版本一致留痕",
          r["reference_config_version"] == "inmv-refs-synthetic-v0.1"
          and all(s["reference_config_version"] == "inmv-refs-synthetic-v0.1"
                  for s in r["normalization_snapshot"].values()))
    check("集合级 D8 仅诊断", "D8" in r["diagnostic_only"]
          and "D8" not in r["scores"])
    try:
        json.dumps(r, allow_nan=False)
        ser = True
    except ValueError:
        ser = False
    check("集合级输出 json.dumps(allow_nan=False) 可序列化", ser)

    # 参考缺失：原始有效域全部退出 V_score
    r2 = m3.evaluate_scores(g, states_all, None)
    check("参考缺失：原始有效域全部退出 V_score",
          r2["V_score"] == [] and all(
              r2["scores"][d]["missing"] for d in ("D1", "D3", "D4", "D6")),
          str(r2["V_score"]))
    r3 = m3.evaluate_scores(g, states_all, refs_full())
    check("D4 口径未提供 → 退出 V_score",
          "D4" not in r3["V_score"] and r3["scores"]["D4"]["missing"],
          str(r3["V_score"]))
    check("D6 上下文缺失 → 保守拒绝并退出 V_score",
          "D6" not in r3["V_score"]
          and "direction_not_admitted" in r3["scores"]["D6"]["reason"])

    # == 终审最小修正：references.bounds 显式区分 ========================
    # 缺键、合法空字典与非法类型（[]、False、0、显式 None）显式区分，
    # 禁止 or {} 静默吞非法配置
    gB = m4.evaluate_gating(APP, states_all, dict(cr.DEFAULT_PARAMS))
    for bad in ([], False, 0, None):
        refs_bad = refs_full()
        refs_bad["bounds"] = bad
        expect_value_error(
            lambda rb=refs_bad: m3.evaluate_scores(
                gB, states_all, rb, current_scopes={"D4": D4_SCOPE},
                domain_context={"D6": D6_CTX}),
            f"终审修正：bounds={bad!r}（非法类型）→ ValueError")
    refs_ok_empty = refs_full()
    refs_ok_empty["bounds"] = {}
    r_ok_empty = m3.evaluate_scores(gB, states_all, refs_ok_empty,
                                    current_scopes={"D4": D4_SCOPE},
                                    domain_context={"D6": D6_CTX})
    check("终审修正：bounds 合法空字典 → bounds 内域退出 V_score（D4 参考不在 bounds 内仍评分）",
          set(r_ok_empty["V_score"]) == {"D4"}
          and all(r_ok_empty["scores"][d]["missing"]
                  for d in ("D1", "D3", "D6")),
          str(r_ok_empty["V_score"]))
    refs_no_key = refs_full()
    del refs_no_key["bounds"]
    r_no_key = m3.evaluate_scores(gB, states_all, refs_no_key,
                                  current_scopes={"D4": D4_SCOPE},
                                  domain_context={"D6": D6_CTX})
    check("终审修正：bounds 缺键 → 同合法空字典语义（D4 仍评分）",
          set(r_no_key["V_score"]) == {"D4"}
          and all(r_no_key["scores"][d]["missing"]
                  for d in ("D1", "D3", "D6")),
          str(r_no_key["V_score"]))

    # == P0.A 原始单位合同 ================================================
    st_badunit = base_states()
    st_badunit["D1"] = dict(stu("D1", value=2.0), unit="m/s")
    g_u1 = m4.evaluate_gating(APP, st_badunit, dict(cr.DEFAULT_PARAMS))
    r_u1 = m3.evaluate_scores(g_u1, st_badunit, refs_full(),
                              current_scopes={"D4": D4_SCOPE},
                              domain_context={"D6": D6_CTX})
    check("P0.A D1 原始单位错误 → 结构化拒绝评分（不依赖参考单位）",
          "D1" not in r_u1["V_score"] and r_u1["scores"]["D1"]["missing"]
          and "unit_mismatch" in r_u1["scores"]["D1"]["reason"],
          str(r_u1["scores"]["D1"]))
    st_nounit = base_states()
    st_nounit["D1"] = st(value=2.0)    # 显式缺单位（禁止默认填充）
    g_u2 = m4.evaluate_gating(APP, st_nounit, dict(cr.DEFAULT_PARAMS))
    r_u2 = m3.evaluate_scores(g_u2, st_nounit, refs_full(),
                              current_scopes={"D4": D4_SCOPE},
                              domain_context={"D6": D6_CTX})
    check("P0.A D1 缺原始单位 → 结构化拒绝评分",
          r_u2["scores"]["D1"]["missing"]
          and "unit_missing" in r_u2["scores"]["D1"]["reason"],
          str(r_u2["scores"]["D1"]))
    st_d3unit = base_states()
    st_d3unit["D3"] = dict(stu("D3", components={"N_stag": 8,
                                                 "growth_per_s": 0.5}),
                           unit="人")
    g_u3 = m4.evaluate_gating(APP, st_d3unit, dict(cr.DEFAULT_PARAMS))
    r_u3 = m3.evaluate_scores(g_u3, st_d3unit, refs_full(),
                              current_scopes={"D4": D4_SCOPE},
                              domain_context={"D6": D6_CTX})
    check("P0.A D3 复合单位错误 → 结构化拒绝评分（现行 adapter 复合单位）",
          r_u3["scores"]["D3"]["missing"]
          and "unit_mismatch" in r_u3["scores"]["D3"]["reason"],
          str(r_u3["scores"]["D3"]))

    # == P0.A 合法空适用集合 ==============================================
    g_empty = {"output_state": "unavailable", "applicable": [],
               "critical": [], "valid_set": [], "config_not_ready": [],
               "missing": [{"domain": "D1", "reason": "empty_applicable_set"}],
               "degraded": []}
    r_e = m3.evaluate_scores(g_empty, {}, refs_full())
    check("P0.A 合法空适用集合（unavailable）→ 空评分集合、无分值/CSI/level",
          r_e["V_score"] == [] and r_e["scores"] == {}
          and r_e["csi"] is None and r_e["level"] is None
          and r_e["raw_gate_state"] == "unavailable", str(r_e["V_score"]))
    g_empty2 = dict(g_empty, output_state="computable")
    expect_value_error(
        lambda: m3.evaluate_scores(g_empty2, {}, refs_full()),
        "P0.A 空适用集合 + computable → ValueError（不放宽检查）")

    # 原始无资格（D2）/配置未就绪（D5）/降级（D3）资格边界
    app2 = {"applicable": ["D1", "D2", "D3", "D4", "D5", "D6", "D7"],
            "critical": ["D1"], "config_not_ready":
            [{"domain": "D5", "reason": "direction_pending_signoff"}],
            "formal_scoring_permitted": False,
            "topology_pending_signoff": True,
            "rules_config_version": "csi-rules-v3.1"}
    g4 = m4.evaluate_gating(app2, states_all, dict(cr.DEFAULT_PARAMS))
    check("前置：D2 资格 false / D5 未就绪不在原始 V",
          "D2" not in g4["valid_set"] and "D5" not in g4["valid_set"],
          str(g4["valid_set"]))
    r4 = m3.evaluate_scores(g4, states_all, refs_full(),
                            current_scopes={"D4": D4_SCOPE},
                            domain_context={"D6": D6_CTX})
    check("D2/D5 强制 pending 不被恢复",
          r4["scores"]["D2"]["missing"]
          and "pending_signoff" in r4["scores"]["D2"]["reason"]
          and r4["scores"]["D5"]["missing"]
          and "pending_signoff" in r4["scores"]["D5"]["reason"]
          and "D2" not in r4["V_score"] and "D5" not in r4["V_score"])
    check("D7 会签前恒 missing",
          r4["scores"]["D7"]["missing"]
          and "dwell_online_basis_pending" in r4["scores"]["D7"]["reason"]
          and "D7" not in r4["V_score"])
    states_deg = base_states()
    states_deg["D3"] = stu("D3", status="degraded", reason="low_coverage",
                           components={"N_stag": 8, "growth_per_s": 0.5})
    g_deg = m4.evaluate_gating(app2, states_deg, dict(cr.DEFAULT_PARAMS))
    check("前置：D3 degraded 不在原始 V",
          "D3" not in g_deg["valid_set"], str(g_deg["valid_set"]))
    r_deg = m3.evaluate_scores(g_deg, states_deg, refs_full(),
                               current_scopes={"D4": D4_SCOPE},
                               domain_context={"D6": D6_CTX})
    check("缺失原因区分：适用但降级 → eligibility（保留 M4 原因）",
          r_deg["scores"]["D3"]["missing"]
          and "eligibility" in r_deg["scores"]["D3"]["reason"]
          and "low_coverage" in r_deg["scores"]["D3"]["reason"],
          str(r_deg["scores"]["D3"]))

    # 强制 pending 强化：先断言原始 V 实际包含 D2/D5/D7，
    # 再断言归一化后均不入 V_score（无布尔优先级歧义）
    app_p = {"applicable": ["D1", "D2", "D5", "D7"], "critical": ["D1"],
             "config_not_ready": [], "formal_scoring_permitted": False,
             "topology_pending_signoff": True,
             "rules_config_version": "csi-rules-v3.1"}
    states_p = {
        "D1": stu("D1", value=2.0),
        "D2": stu("D2", value=1.0),
        "D5": stu("D5", value=0.5),
        "D7": stu("D7", value=30.0),
    }
    g_p = m4.evaluate_gating(app_p, states_p, dict(cr.DEFAULT_PARAMS))
    check("强制 pending 前置：D2/D5/D7 实际进入原始 V",
          {"D1", "D2", "D5", "D7"} == set(g_p["valid_set"]),
          str(g_p["valid_set"]))
    r_p = m3.evaluate_scores(g_p, states_p, refs_full())
    pend_ok = True
    for d, kw in (("D2", "pending_signoff"), ("D5", "pending_signoff"),
                  ("D7", "dwell_online_basis_pending")):
        s = r_p["scores"][d]
        if not (s["missing"] and kw in s["reason"]):
            pend_ok = False
    check("强制 pending：D2/D5/D7 均 missing 且不入 V_score",
          pend_ok and set(r_p["V_score"]) == {"D1"},
          str({d: r_p["scores"][d]["reason"] for d in ("D2", "D5", "D7")}))

    # fault 不生成分值
    states_bad = base_states()
    states_bad["D1"] = stu("D1", value=-1.0)
    g5 = m4.evaluate_gating(APP, states_bad, dict(cr.DEFAULT_PARAMS))
    check("前置：非法原始值 → M4 fault",
          g5["output_state"] == "fault", str(g5.get("fault_reasons")))
    r5 = m3.evaluate_scores(g5, states_bad, refs_full(),
                            current_scopes={"D4": D4_SCOPE},
                            domain_context={"D6": D6_CTX})
    check("fault 不生成分值", r5["scores"] == {}
          and r5["V_score"] == [] and r5["csi"] is None
          and r5["level"] is None, str(r5))

    # unavailable 保留单域候选诊断
    app_u = {"applicable": ["D1", "D2", "D3", "D4", "D5", "D6", "D7"],
             "critical": ["D1", "D6"], "config_not_ready": [],
             "formal_scoring_permitted": False,
             "topology_pending_signoff": True,
             "rules_config_version": "csi-rules-v3.1"}
    states_u = base_states()
    states_u["D6"] = stu("D6", status="missing",
                         reason="main_direction_gone", eligible=False,
                         value=None)
    g_u = m4.evaluate_gating(app_u, states_u, dict(cr.DEFAULT_PARAMS))
    check("前置：关键 D6 缺失 → M4 unavailable",
          g_u["output_state"] == "unavailable", str(g_u.get("reason")))
    r_u = m3.evaluate_scores(g_u, states_u, refs_full(),
                             current_scopes={"D4": D4_SCOPE})
    check("unavailable 保留单域候选诊断（D1 有分）但 csi/level null",
          "D1" in r_u["V_score"]
          and close(r_u["scores"]["D1"]["score"], 50.0)
          and r_u["csi"] is None and r_u["level"] is None
          and r_u["raw_gate_state"] == "unavailable", str(r_u["V_score"]))

    # 资格复核矛盾：旧 gate 配新状态 → ValueError
    states_new = base_states()
    states_new["D1"] = stu("D1", status="degraded", reason="low_coverage")
    expect_value_error(
        lambda: m3.evaluate_scores(g, states_new, refs_full(),
                                   current_scopes={"D4": D4_SCOPE},
                                   domain_context={"D6": D6_CTX}),
        "P0.1 旧 gate 配新状态（degraded）→ ValueError")
    states_new2 = base_states()
    states_new2["D6"] = stu("D6", eligible=False)
    expect_value_error(
        lambda: m3.evaluate_scores(g, states_new2, refs_full(),
                                   current_scopes={"D4": D4_SCOPE},
                                   domain_context={"D6": D6_CTX}),
        "P0.1 旧 gate 配新状态（资格 false）→ ValueError")
    states_new3 = base_states()
    del states_new3["D4"]
    expect_value_error(
        lambda: m3.evaluate_scores(g, states_new3, refs_full(),
                                   current_scopes={"D4": D4_SCOPE},
                                   domain_context={"D6": D6_CTX}),
        "P0.1 valid_set 域缺指标状态 → ValueError")

    # 结构硬校验反例（非法 → ValueError）
    struct_cases = [
        (dict(APP, output_state="weird"), "非法 output_state"),
        (dict(APP, applicable="D1"), "applicable 非列表"),
        (dict(APP, applicable=["D1", "D1", "D3", "D4", "D6"]),
         "applicable 重复域"),
        (dict(APP, applicable=["D1", "D3", "D4", "D9"]), "未知域"),
        (dict(APP, critical=["D9"]), "critical 未知域"),
        (dict(APP, critical=["D6"], applicable=["D1", "D3", "D4"]),
         "critical ⊄ applicable"),
        (dict(APP, valid_set=["D1", "D9"]), "valid_set 非法成员"),
        (dict(APP, valid_set=["D1", "D3", "D4", "D6", "D2"]),
         "valid_set ⊄ applicable"),
        (dict(APP, config_not_ready=[{"domain": "D1", "reason": "x"}]),
         "配置未就绪域进入 V"),
        (dict(APP, config_not_ready=None), "config_not_ready 为 None"),
        (dict(APP, config_not_ready=[{"domain": ["D1"], "reason": "x"}]),
         "config_not_ready 不可哈希域"),
        (dict(APP, config_not_ready=[{"domain": "D1"}]),
         "config_not_ready 缺 reason"),
        (dict(APP, config_not_ready=[{"domain": "D1", "reason": "a"},
                                     {"domain": "D1", "reason": "b"}]),
         "config_not_ready 重复域"),
        (dict(APP, missing="x"), "missing 错误类型"),
        (dict(APP, missing=[{"domain": {"x": 1}}]), "missing 不可哈希域"),
        (dict(APP, degraded=None), "degraded 为 None"),
        (dict(APP, degraded=[{"reason": "y"}]), "degraded 缺 domain"),
    ]
    for gg, tag in struct_cases:
        gg = dict(gg)
        gg.setdefault("output_state", "computable")
        gg.setdefault("valid_set", ["D1", "D3", "D4", "D6"])
        gg.setdefault("missing", [])
        gg.setdefault("degraded", [])
        expect_value_error(
            lambda gg=gg: m3.evaluate_scores(gg, base_states(), refs_full(),
                                             current_scopes={"D4": D4_SCOPE},
                                             domain_context={"D6": D6_CTX}),
            f"P0.1/P0.B 结构校验：{tag} → ValueError")

    # P0.2/P0.3 参考配置结构反例
    expect_value_error(
        lambda: m3.evaluate_scores(g, base_states(),
                                   {"bounds": {"D1": D1_REF}},
                                   current_scopes={"D4": D4_SCOPE},
                                   domain_context={"D6": D6_CTX}),
        "P0.3 缺 reference_config_version → ValueError")
    expect_value_error(
        lambda: m3.evaluate_scores(g, base_states(),
                                   {"config_version": "  "},
                                   current_scopes={"D4": D4_SCOPE},
                                   domain_context={"D6": D6_CTX}),
        "P0.3 空 reference_config_version → ValueError")
    expect_value_error(
        lambda: m3.evaluate_scores(g, base_states(),
                                   {"config_version": "v", "bounds": [1, 2]},
                                   current_scopes={"D4": D4_SCOPE},
                                   domain_context={"D6": D6_CTX}),
        "P0.2 bounds 非字典 → ValueError")
    expect_value_error(
        lambda: m3.evaluate_scores(g, base_states(), refs_full(),
                                   current_scopes={"D4": D4_SCOPE},
                                   domain_context={"D6": "single"}),
        "P0.2 D6 context 非字典 → ValueError")
    expect_value_error(
        lambda: m3.evaluate_scores(g, "not-states", refs_full(),
                                   current_scopes={"D4": D4_SCOPE},
                                   domain_context={"D6": D6_CTX}),
        "P0.2 indicator_states 非字典 → ValueError")

    # == P0.3.7 真实 M2/M4 接线资格边界（未动 signoff 开关）===============
    def zone_cfg(zone_type, **kw):
        z = {"zone_type": zone_type, "bottleneck": "false",
             "activity_phase": "live", "mode": "debug",
             "region_purpose": "waiting", "main_directions": None}
        z.update(kw)
        return z

    md_cfg = {"vector": [1.0, 0.0], "version": "md-synthetic-v0.1"}

    # 开放区：D6 结构不适用（先判定适用集合；不改变原始适用集合）
    app_o = m2.evaluate_applicability(zone_cfg("open"))
    check("接线：open 区适用集合不含 D6（结构不适用）",
          "D6" not in app_o["applicable"]
          and app_o["not_applicable"][0]["domain"] == "D6", str(app_o))
    st_o = {"D1": stu("D1", value=2.0),
            "D3": stu("D3", components={"N_stag": 8, "growth_per_s": 0.5}),
            "D4": stu("D4", value=0.6)}
    g_o = m4.evaluate_gating(app_o, st_o, dict(cr.DEFAULT_PARAMS))
    r_o = m3.evaluate_scores(g_o, st_o, refs_full(),
                             current_scopes={"D4": D4_SCOPE})
    check("接线：open 区 D6 结构不适用（not_applicable，不评分）",
          r_o["scores"]["D6"]["missing"]
          and "not_applicable_or_diagnostic" in r_o["scores"]["D6"]["reason"]
          and "D6" not in r_o["V_score"], str(r_o["scores"]["D6"]))
    check("接线：open 区 D6 登记 not_applicable_or_diagnostic、不进 missing",
          any(e["domain"] == "D6"
              for e in r_o["not_applicable_or_diagnostic"])
          and not any(e["domain"] == "D6" for e in r_o["missing"]),
          str(r_o["not_applicable_or_diagnostic"]) + " | " + str(r_o["missing"]))
    check("接线：open 区 D1/D3/D4 正常评分",
          set(r_o["V_score"]) == {"D1", "D3", "D4"}, str(r_o["V_score"]))

    # 通道区：配/缺主方向、给/缺 D6 上下文
    app_c = m2.evaluate_applicability(
        zone_cfg("corridor", main_directions=md_cfg))
    check("接线：单向 corridor 适用集合含 D6 且无未就绪",
          "D6" in app_c["applicable"]
          and not any(e["domain"] == "D6"
                      for e in app_c["config_not_ready"]), str(app_c))
    st_c = {"D1": stu("D1", value=2.0),
            "D3": stu("D3", components={"N_stag": 8, "growth_per_s": 0.5}),
            "D4": stu("D4", value=0.6), "D6": stu("D6", value=0.3)}
    g_c = m4.evaluate_gating(app_c, st_c, dict(cr.DEFAULT_PARAMS))
    check("接线：corridor 原始 V 含 D6", "D6" in g_c["valid_set"],
          str(g_c["valid_set"]))
    r_c1 = m3.evaluate_scores(g_c, st_c, refs_full(),
                              current_scopes={"D4": D4_SCOPE},
                              domain_context={"D6": D6_CTX})
    check("接线：corridor + 上下文 → D6 评分入 V_score（手算 60）",
          "D6" in r_c1["V_score"]
          and close(r_c1["scores"]["D6"]["score"], 60.0),
          str(r_c1["scores"]["D6"]))
    r_c2 = m3.evaluate_scores(g_c, st_c, refs_full(),
                              current_scopes={"D4": D4_SCOPE})
    check("接线：corridor 缺 D6 上下文 → 保守拒绝、退出 V_score",
          "D6" not in r_c2["V_score"]
          and "direction_not_admitted" in r_c2["scores"]["D6"]["reason"])
    app_cb = m2.evaluate_applicability(zone_cfg("corridor"))
    check("接线：corridor 缺主方向 → M2 登记未就绪",
          any(e["domain"] == "D6" and e["reason"] ==
              "main_direction_unconfigured"
              for e in app_cb["config_not_ready"]), str(app_cb))
    g_cb = m4.evaluate_gating(app_cb, st_c, dict(cr.DEFAULT_PARAMS))
    r_cb = m3.evaluate_scores(g_cb, st_c, refs_full(),
                              current_scopes={"D4": D4_SCOPE},
                              domain_context={"D6": D6_CTX})
    check("接线：配置未就绪 D6 不被 M3 恢复（eligibility 原因）",
          r_cb["scores"]["D6"]["missing"]
          and "eligibility" in r_cb["scores"]["D6"]["reason"],
          str(r_cb["scores"]["D6"]))

    # entry 通行区：D7（及 D3）按诊断口径剔除 → 先适用集合判定
    app_en = m2.evaluate_applicability(
        zone_cfg("open", activity_phase="entry",
                 region_purpose="circulation"))
    check("接线：entry 通行区 M2 诊断口径剔除 D3/D7",
          "D7" not in app_en["applicable"]
          and any(e["domain"] == "D7"
                  for e in app_en["diagnostic_only"]), str(app_en))
    st_en = {"D1": stu("D1", value=2.0), "D4": stu("D4", value=0.6)}
    g_en = m4.evaluate_gating(app_en, st_en, dict(cr.DEFAULT_PARAMS))
    r_en = m3.evaluate_scores(g_en, st_en, refs_full(),
                              current_scopes={"D4": D4_SCOPE})
    check("接线：entry 通行区 D7 → not_applicable_or_diagnostic（非 pending）",
          r_en["scores"]["D7"]["missing"]
          and "not_applicable_or_diagnostic"
          in r_en["scores"]["D7"]["reason"], str(r_en["scores"]["D7"]))
    check("接线：entry 通行区 D7 登记 not_applicable_or_diagnostic、不进 missing",
          any(e["domain"] == "D7"
              for e in r_en["not_applicable_or_diagnostic"])
          and not any(e["domain"] == "D7" for e in r_en["missing"]),
          str(r_en["not_applicable_or_diagnostic"]) + " | " + str(r_en["missing"]))

    # == 汇总 =============================================================
    print(f"\n共 {len(FAILS)} 项失败" if FAILS else "\n全部通过")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
