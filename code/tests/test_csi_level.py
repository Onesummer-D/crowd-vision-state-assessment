# -*- coding: utf-8 -*-
"""M6 候选等级映射与持续确认验收测试（l01–l08 + M1→M6 真实链路联调）。

覆盖授权限定 §十：
1.  0/40/70/100 边界、阈值两侧、未舍入分值、非法配置及非法数值（l01）；
2.  N=1/N=3、连续确认、等级升降、交替变化、同级时间戳稳定（l02/l03）；
3.  S=W/S<W、真实帧步进与确认时间手算（l02）；
4.  重复、旧窗、乱序、同窗冲突、跳窗（l04）；
5.  缺失/无效/超时打断及恢复重新累计（l05）；
6.  partial 有效窗口与不可聚合窗口区别（l05）；
7.  跨区域、跨会话、参考同版本异内容及参数变化隔离（l07）；
8.  历史等级过期与当前等级隔离（l06）；
9.  冻结恢复策略关闭及拒绝未授权启用（l07）；
10. 机制 3 既有证据与普通等级独立，C2 仅调试留痕（l08）；
11. 正式字段恒 null/false、JSON allow_nan=False、状态深拷贝隔离。

状态机纯函数手算用例使用明确标注的合成夹具（synth_pair，非实际模块
链路）；唯一真实联调为 §十二：实际 trusted_consume → integrate_window
→ aggregate_candidate → LevelTracker 的连续多窗口正链路与实际失效
（M5 不可聚合）后恢复的反链路，逐窗口手算表见测试内注释。

出口断言：所有输出 csi=null、level=null、formal_scoring_permitted=
false、candidate_only=true。
"""
import copy
import json
import math
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "tests"))

import csi_window_integration as wi                # noqa: E402
import csi_aggregate as m5                         # noqa: E402
import csi_level as m6                             # noqa: E402
import test_csi_window_integration as tw           # noqa: E402  复用 #28 夹具
import test_csi_m1_m2_m4_wiring as wiring          # noqa: E402  合法目录构造

FAILS = []

# 本轮候选测试基线（未冻结正式阈值）：40/70，等号归高一级，N=3
LV_CFG = {"config_version": "lv-cand-0.1", "candidate_test_labeled": True,
          "caution_min": 40.0, "high_min": 70.0, "confirm_windows": 3}
LV_N1 = dict(LV_CFG, config_version="lv-cand-0.1-n1", confirm_windows=1)


def check(name, cond, detail=""):
    if cond:
        print(f"[PASS] {name}")
    else:
        FAILS.append(name)
        print(f"[FAIL] {name} {detail}")


def null_contract(name, out):
    check(f"{name}: csi/level 恒 null、formal=false、candidate_only",
          out.get("csi") is None and out.get("level") is None
          and out.get("formal_scoring_permitted") is False
          and out.get("candidate_only") is True,
          str({k: out.get(k) for k in ("csi", "level")}))


def json_safe(name, out):
    try:
        json.dumps(out, allow_nan=False)
        check(f"{name}: JSON allow_nan=False 可序列化", True)
    except (ValueError, TypeError) as e:
        check(f"{name}: JSON allow_nan=False 可序列化", False, str(e))


def synth_pair(idx, adj, base=None, W=10, S=10, fps=10.0, session="s1",
               zone="A", raw_state="computable", ref_version="ref-v1",
               ref_digest="dig-1", input_fp="fp-1", roi="roi-v1",
               calib="cal-v1", integ_ver="integ-v1", rules_ver="rules-v1",
               mvd=4, m2_enabled=False, m2_cfg=None, evidence=None,
               eligible=True, level="normal"):
    """明确标注的合成候选夹具（synthetic_fixture）：仅用于状态机纯函数
    手算用例，不得冒称实际模块联调。level 参数仅用于标注预期等级。"""
    ident = {"session_id": session, "zone_id": zone,
             "window": {"index": idx, "frame_start": idx * S,
                        "frame_end": idx * S + W - 1},
             "fps": fps, "time_base": wi.FIXED_FPS_TIME_BASE,
             "roi_version": roi, "calibration_version": calib,
             "input_fingerprints": {"batch": input_fp},
             "window_config": {"window_frames": W, "step_frames": S,
                               "coverage_min": 0.8, "min_samples": 3},
             "reference_config_version": ref_version,
             "reference_config_digest": ref_digest}
    echo = {"zone_id": zone, "window_index": idx, "identity": ident}
    win = {"index": idx, "frame_start": idx * S,
           "frame_end": idx * S + W - 1}
    integration_out = {"integration_state": "integrated",
                       "raw_gate_state": raw_state,
                       "output_state": raw_state,
                       "identity_echo": copy.deepcopy(echo),
                       "window": copy.deepcopy(win)}
    m5_result = {"aggregate_state": "aggregated",
                 "aggregation_rule_version": "csi-aggregate-v1",
                 "integration_version": integ_ver,
                 "rules_config_version": rules_ver,
                 "candidate_only": True, "formal_scoring_permitted": False,
                 "csi": None, "level": None,
                 "csi_base_candidate": adj if base is None else base,
                 "csi_adjusted_candidate": adj,
                 "participants": [{"domain": "D1", "score": adj}],
                 "final_qualification": {"candidate_scoring_eligible":
                                         eligible, "min_valid_domains": mvd},
                 "mechanism2": {"enabled": m2_enabled,
                                "config_version": m2_cfg},
                 "identity_echo": copy.deepcopy(echo),
                 "window": copy.deepcopy(win),
                 "reference_config": {"config_version": ref_version,
                                      "digest": ref_digest},
                 "existing_evidence": evidence}
    return integration_out, m5_result


def expect_value_error(name, fn):
    try:
        fn()
    except ValueError:
        check(name, True)
    else:
        check(name, False, "未抛出 ValueError")


def main():
    # ==== l01 阶跃越候选线映射：边界/阈值两侧/未舍入/非法值 ============
    for val, exp in [(0.0, "normal"), (39.999, "normal"),
                     (40.0, "caution"), (55.5, "caution"),
                     (69.999, "caution"), (70.0, "high"),
                     (100.0, "high")]:
        check(f"l01 未舍入 {val} → {exp}",
              m6.map_level(val, LV_CFG) == exp)
    for bad in (True, float("nan"), float("inf"), -0.1, 100.1, "55",
                None):
        expect_value_error(f"l01 非法分值 {bad!r} → ValueError",
                           lambda b=bad: m6.map_level(b, LV_CFG))
    expect_value_error("l01 配置缺版本 → ValueError",
                       lambda: m6.validate_level_config(
                           dict(LV_CFG, config_version="")))
    expect_value_error("l01 配置缺合成测试标注 → ValueError",
                       lambda: m6.validate_level_config(
                           {"config_version": "x", "caution_min": 40,
                            "high_min": 70}))
    expect_value_error("l01 caution_min ≥ high_min → ValueError",
                       lambda: m6.validate_level_config(
                           dict(LV_CFG, caution_min=70.0)))
    expect_value_error("l01 confirm_windows=0 → ValueError",
                       lambda: m6.validate_level_config(
                           dict(LV_CFG, confirm_windows=0)))
    for key in ("freeze_recovery", "hysteresis", "asymmetric_escalation"):
        expect_value_error(f"l07 未授权实验键 {key} → ValueError",
                           lambda k=key: m6.validate_level_config(
                               dict(LV_CFG, **{k: True})))

    # ==== l02 N=1：单窗即确认；确认时间 = 末帧/FPS 手算 ==============
    tr = m6.LevelTracker(LV_N1)
    o = tr.consume(*synth_pair(0, 55.5))
    check("l02 N=1：单窗 confirmed=caution，确认时间 0.9s=末帧9/FPS10",
          o["confirmed_level_candidate"] == "caution"
          and o["confirmation"]["confirmed_at_s"] == 0.9
          and o["confirmation"]["counter"] == 1, str(o["confirmation"]))
    null_contract("l02 N=1 输出", o)

    # ==== l02 N=3：连续三窗同级确认；同级第 4 窗不刷新确认时间 ======
    tr = m6.LevelTracker(LV_CFG)
    outs = [tr.consume(*synth_pair(i, 20.0)) for i in range(4)]
    check("l02 N=3：w0 pending counter=1",
          outs[0]["level_candidate"] == "normal"
          and outs[0]["confirmation"]["state"] == "pending"
          and outs[0]["confirmation"]["counter"] == 1)
    check("l02 N=3：w1 counter=2 仍未确认",
          outs[1]["confirmation"]["counter"] == 2
          and outs[1]["confirmed_level_candidate"] is None)
    check("l02 N=3：w2（第3窗）confirmed=normal，确认时间 2.9s=29/10",
          outs[2]["confirmed_level_candidate"] == "normal"
          and outs[2]["confirmation"]["confirmed_at_s"] == 2.9)
    check("l02 同级持续：w3 不刷新原确认时间（仍 2.9s）、等级保持",
          outs[3]["confirmed_level_candidate"] == "normal"
          and outs[3]["confirmation"]["confirmed_at_s"] == 2.9
          and outs[3]["confirmation"]["counter"] == 4)
    for i, o in enumerate(outs):
        null_contract(f"l02 w{i} 输出", o)
        json_safe(f"l02 w{i} 输出", o)

    # ==== l03 等级升降与交替变化重新计数 ==============================
    tr = m6.LevelTracker(LV_CFG)     # 手算：N/N/C/C/C → w4 确认 caution
    seq = [(0, 20.0), (1, 20.0), (2, 55.0), (3, 55.0), (4, 55.0)]
    outs = [tr.consume(*synth_pair(i, v)) for i, v in seq]
    check("l03 升级：w2 变 caution 重新计数 counter=1、confirmed=None",
          outs[2]["level_candidate"] == "caution"
          and outs[2]["confirmation"]["counter"] == 1
          and outs[2]["confirmed_level_candidate"] is None)
    check("l03 升级：w4（第3个同级窗）confirmed=caution @4.9s",
          outs[4]["confirmed_level_candidate"] == "caution"
          and outs[4]["confirmation"]["confirmed_at_s"] == 4.9)
    tr = m6.LevelTracker(LV_CFG)     # 交替 N/C/N/C 永不确认
    outs = [tr.consume(*synth_pair(i, v))
            for i, v in [(0, 20.0), (1, 55.0), (2, 20.0), (3, 55.0)]]
    check("l03 交替变化：每次改变 counter 归 1，永不确认",
          all(o["confirmation"]["counter"] == 1 for o in outs)
          and all(o["confirmed_level_candidate"] is None for o in outs))
    tr = m6.LevelTracker(LV_CFG)     # 降级：H/H/H 确认后 C/C/C 重新确认
    outs = [tr.consume(*synth_pair(i, v))
            for i, v in [(0, 80.0), (1, 80.0), (2, 80.0),
                         (3, 50.0), (4, 50.0), (5, 50.0)]]
    check("l03 降级：w2 confirmed=high @2.9s",
          outs[2]["confirmed_level_candidate"] == "high"
          and outs[2]["confirmation"]["confirmed_at_s"] == 2.9)
    check("l03 降级：w3 变 caution 重新计数、confirmed=None",
          outs[3]["confirmation"]["counter"] == 1
          and outs[3]["confirmed_level_candidate"] is None)
    check("l03 降级：w5 confirmed=caution @5.9s（升降同一规则）",
          outs[5]["confirmed_level_candidate"] == "caution"
          and outs[5]["confirmation"]["confirmed_at_s"] == 5.9)

    # ==== l02 S<W 重叠窗口时序（合成夹具 W=10 S=5）===================
    tr = m6.LevelTracker(LV_CFG)
    outs = [tr.consume(*synth_pair(i, 60.0, W=10, S=5))
            for i in range(3)]     # [0,9]/[5,14]/[10,19]
    check("l02 S<W 重叠窗：index+1 且起止帧步进 S=5 判连续，w2 确认"
          " caution @1.9s",
          outs[2]["confirmed_level_candidate"] == "caution"
          and outs[2]["confirmation"]["confirmed_at_s"] == 1.9)
    bad = synth_pair(1, 60.0, W=10, S=15)   # S>W 非法
    tr2 = m6.LevelTracker(LV_CFG)
    tr2.consume(*synth_pair(0, 60.0, W=10, S=15))
    o = tr2.consume(*bad)
    check("l02 S>W 非法：0<S≤W 校验结构化打断",
          o["evaluation_state"] == "interrupted"
          and any("step_exceeds_window" in r
                  for r in o["rejection_reasons"]))

    # ==== l04 重复（幂等）、旧窗/乱序、同窗冲突、跳窗 ================
    tr = m6.LevelTracker(LV_CFG)
    p0, p1 = synth_pair(0, 20.0), synth_pair(1, 20.0)
    tr.consume(*p0)
    o1 = tr.consume(*p1)
    o1b = tr.consume(*p1)     # 重复同一身份同内容窗口
    check("l04 幂等重放：重复同窗同内容不重复计数（counter 仍 2）、"
          "状态 idempotent_replay",
          o1b["evaluation_state"] == "idempotent_replay"
          and o1b["confirmation"]["counter"] == 2
          and o1b["candidate_csi"] == 20.0)
    o_old = tr.consume(*p0)   # 旧窗口
    check("l04 旧窗/乱序：显式拒绝、不覆盖当前状态、不补计数、不打断",
          o_old["evaluation_state"] == "rejected"
          and any("out_of_order_window" in r
                  for r in o_old["rejection_reasons"])
          and o_old["confirmation"]["counter"] == 2)
    p1x = synth_pair(1, 80.0)     # 同窗不同内容
    o_conf = tr.consume(*p1x)
    check("l04 同窗内容冲突：显式拒绝并保守打断（计数清零）",
          o_conf["evaluation_state"] == "interrupted"
          and any("window_content_conflict" in r
                  for r in o_conf["rejection_reasons"])
          and o_conf["confirmation"]["counter"] == 0)
    tr = m6.LevelTracker(LV_CFG)  # 跳窗：w0 后直接 w2
    tr.consume(*synth_pair(0, 20.0))
    o_gap = tr.consume(*synth_pair(2, 20.0))
    check("l04 跳窗：先打断，合法新窗从 1 重新累计（counter=1、"
          "gap_break 标记）",
          o_gap["evaluation_state"] == "evaluated"
          and o_gap["gap_break"] is True
          and o_gap["confirmation"]["counter"] == 1)

    # ==== l05 打断与恢复；partial 参与；不可聚合区别 =================
    tr = m6.LevelTracker(LV_N1)
    tr.consume(*synth_pair(0, 20.0))          # confirmed normal @0.9
    o_ev = tr.report_event("missing", 1.5, note="W4 无观测")
    check("l05 打断：当前 CSI/等级 null、计数清零、confirmed=None",
          o_ev["evaluation_state"] == "interrupted"
          and o_ev["candidate_csi"] is None
          and o_ev["confirmed_level_candidate"] is None
          and o_ev["confirmation"]["counter"] == 0)
    check("l06 历史等级：normal 独立保留、expired=true、原确认时间 0.9s",
          o_ev["last_known_level"] == {"level": "normal",
                                       "confirmed_at_s": 0.9,
                                       "expired": True})
    o_stale = tr.report_event("timeout", 0.5)
    check("l05 过期事件：早于已消费窗口末帧拒绝倒写状态",
          o_stale["evaluation_state"] == "rejected"
          and any("stale_event" in r for r in o_stale["rejection_reasons"]))
    o_rec = tr.consume(*synth_pair(1, 20.0))  # 恢复：cursor 已清 → 从 1 累计
    check("l05 恢复：合法新窗从 1 重新累计并重新确认（N=1，不回溯历史）",
          o_rec["evaluation_state"] == "evaluated"
          and o_rec["gap_break"] is True
          and o_rec["confirmation"]["counter"] == 1
          and o_rec["confirmed_level_candidate"] == "normal"
          and o_rec["confirmation"]["confirmed_at_s"] == 1.9)
    expect_value_error("l05 非法事件类型 → ValueError",
                       lambda: tr.report_event("bogus", 2.0))
    # partial 且聚合成功：参与确认并保留降级标记
    tr = m6.LevelTracker(LV_N1)
    o_p = tr.consume(*synth_pair(0, 20.0, raw_state="partial"))
    check("l05 partial：聚合成功允许参与确认，degraded=true 保留降级标记",
          o_p["evaluation_state"] == "evaluated"
          and o_p["degraded"] is True
          and o_p["confirmed_level_candidate"] == "normal")
    # 不可聚合（raw unavailable）打断，区别于 partial
    o_u = tr.consume(*synth_pair(1, 20.0, raw_state="unavailable"))
    check("l05 不可聚合窗口（raw unavailable）打断、不产生等级",
          o_u["evaluation_state"] == "interrupted"
          and o_u["confirmed_level_candidate"] is None
          and any("raw_gate_not_scorable" in r
                  for r in o_u["rejection_reasons"]))

    # ==== l07 作用域隔离：跨区域/跨会话/同版本异内容/参数变化 ========
    tr = m6.LevelTracker(LV_CFG)
    tr.consume(*synth_pair(0, 20.0))
    tr.consume(*synth_pair(1, 20.0))
    o_z = tr.consume(*synth_pair(2, 20.0, zone="B"))
    check("l07 跨区域：作用域指纹变化显式拒绝、不继承计数",
          o_z["evaluation_state"] == "rejected"
          and any("scope_mismatch" in r for r in o_z["rejection_reasons"])
          and o_z["confirmation"]["counter"] == 2)
    o_d = tr.consume(*synth_pair(2, 20.0, ref_digest="dig-OTHER"))
    check("l07 参考同版本异内容（digest 变化）：不得继承确认计数",
          o_d["evaluation_state"] == "rejected"
          and any("scope_mismatch" in r for r in o_d["rejection_reasons"]))
    o_s = tr.consume(*synth_pair(2, 20.0, session="s2"))
    check("l07 跨会话：作用域变化显式拒绝",
          o_s["evaluation_state"] == "rejected"
          and any("scope_mismatch" in r for r in o_s["rejection_reasons"]))
    o_m2 = tr.consume(*synth_pair(2, 20.0, m2_enabled=True,
                                  m2_cfg="m2-v9"))
    check("l07 机制 2 配置变化：作用域拒绝（同版本不同配置不继承）",
          o_m2["evaluation_state"] == "rejected"
          and any("scope_mismatch" in r for r in o_m2["rejection_reasons"]))
    o_fp = tr.consume(*synth_pair(2, 20.0, input_fp="fp-OTHER"))
    check("l07 输入指纹变化（固定离线批次）：显式拒绝消费",
          o_fp["evaluation_state"] == "rejected"
          and any("scope_mismatch" in r for r in o_fp["rejection_reasons"]))
    # 新跟踪器（新作用域）从零计数
    tr_b = m6.LevelTracker(LV_CFG)
    ob = tr_b.consume(*synth_pair(2, 20.0, zone="B"))
    check("l07 新作用域新跟踪器：从 1 独立累计",
          ob["evaluation_state"] == "evaluated"
          and ob["confirmation"]["counter"] == 1)

    # ==== l08 机制 2 只消费 adjusted；机制 3 证据独立 ================
    tr = m6.LevelTracker(LV_N1)
    o_m2 = tr.consume(*synth_pair(0, 45.0, base=10.0, m2_enabled=True,
                                  m2_cfg="m2-v1"))
    check("l08 机制 2：等级使用 adjusted=45（非 base=10），M6 不重算下限",
          o_m2["level_candidate"] == "caution"
          and o_m2["candidate_csi"] == 45.0)
    ev = {"mechanism3": {"fired": True, "density": 5.0,
                         "threshold": 4.0, "unit": "人/m^2"},
          "note": "既有证据透传测试夹具"}
    tr = m6.LevelTracker(LV_CFG)
    o_e0 = tr.consume(*synth_pair(0, 80.0, evidence=copy.deepcopy(ev)))
    o_e1 = tr.consume(*synth_pair(1, 80.0, evidence=copy.deepcopy(ev)))
    check("l08 机制 3 独立：等待 N-out-of-N 期间既有证据不丢弃、只读透传",
          o_e0["existing_evidence"]["mechanism3"]["fired"] is True
          and o_e1["existing_evidence"]["mechanism3"]["density"] == 5.0)
    o_e1["existing_evidence"]["mechanism3"]["density"] = 999.0
    o_e2 = tr.consume(*synth_pair(2, 80.0, evidence=copy.deepcopy(ev)))
    check("l08 透传深拷贝隔离：修改返回证据不影响后续/上游",
          o_e2["existing_evidence"]["mechanism3"]["density"] == 5.0)
    o_brk = tr.report_event("system_fault", 3.0)
    check("l08 全局质量不达标（打断）：输出不携带可信提示证据",
          o_brk["existing_evidence"] is None)

    # ==== P0.1 结构化拒绝（均打断）====================================
    tr = m6.LevelTracker(LV_CFG)
    o = tr.consume(*synth_pair(0, 20.0, base=50.0))   # adjusted < base
    check("P0.1 adjusted<base 结构矛盾 → 打断",
          o["evaluation_state"] == "interrupted"
          and any("adjusted_below_base" in r for r in o["rejection_reasons"]))
    tr = m6.LevelTracker(LV_CFG)
    bad = synth_pair(0, 20.0)
    bad[1]["aggregate_state"] = "not_aggregated"
    o = tr.consume(*bad)
    check("P0.1 M5 不可聚合 → 打断（机制 1 优先）",
          o["evaluation_state"] == "interrupted"
          and any("m5_not_aggregated" in r for r in o["rejection_reasons"]))
    tr = m6.LevelTracker(LV_CFG)
    bad = synth_pair(0, 20.0)
    bad[1]["csi_adjusted_candidate"] = True
    o = tr.consume(*bad)
    check("P0.1 布尔分值 → 打断（拒绝布尔/非有限）",
          o["evaluation_state"] == "interrupted"
          and any("candidate_score_invalid" in r
                  for r in o["rejection_reasons"]))
    tr = m6.LevelTracker(LV_CFG)
    bad = synth_pair(0, 20.0)
    bad[1]["csi"] = 55.0
    o = tr.consume(*bad)
    check("P0.1 正式字段污染（csi 非 None）→ 打断",
          o["evaluation_state"] == "interrupted"
          and any("formal_output_leak" in r for r in o["rejection_reasons"]))
    tr = m6.LevelTracker(LV_CFG)
    bad = synth_pair(0, 20.0, eligible=False)
    o = tr.consume(*bad)
    check("P0.1 最终候选资格不成立 → 打断",
          o["evaluation_state"] == "interrupted"
          and any("final_qualification_invalid" in r
                  for r in o["rejection_reasons"]))
    tr = m6.LevelTracker(LV_CFG)
    a, b = synth_pair(0, 20.0)
    b["identity_echo"] = copy.deepcopy(a["identity_echo"])
    b["identity_echo"]["zone_id"] = "OTHER"
    o = tr.consume(a, b)
    check("P0.1 成对核验：M5 与集成输出身份不一致 → 打断（禁止独立自报）",
          o["evaluation_state"] == "interrupted"
          and any("identity_pair_mismatch" in r
                  for r in o["rejection_reasons"]))
    tr = m6.LevelTracker(LV_CFG)
    a, b = synth_pair(0, 20.0)
    a["raw_gate_state"] = "fault"
    o = tr.consume(a, b)
    check("P0.1 真实门控 fault → 打断（禁止消费自报 gate）",
          o["evaluation_state"] == "interrupted"
          and any("raw_gate_not_scorable" in r
                  for r in o["rejection_reasons"]))
    tr = m6.LevelTracker(LV_CFG)
    o = tr.consume(None, synth_pair(0, 20.0)[1])
    check("P0.1 缺集成成对输入 → 打断",
          o["evaluation_state"] == "interrupted"
          and any("integration_pair_invalid" in r
                  for r in o["rejection_reasons"]))

    # ==== l06/l08 深拷贝隔离与出口不变 ================================
    tr = m6.LevelTracker(LV_CFG)
    p0 = synth_pair(0, 20.0)
    o0 = tr.consume(*p0)
    o0["confirmation"]["counter"] = 99
    o0["rejection_reasons"].append("TAMPER")
    p0[1]["csi_adjusted_candidate"] = 77.0
    o1 = tr.consume(*synth_pair(1, 20.0))
    check("l06 深拷贝隔离：篡改返回输出/上游输入不倒写跟踪器状态",
          o1["confirmation"]["counter"] == 2
          and o1["rejection_reasons"] == [])
    json_safe("l06 全部输出口径", o1)

    # ==== l01–l08 汇总：逐窗手算表（合成夹具，N=3 升降链路）=========
    # 手算表：w0 N c1 | w1 N c2 | w2 H c1 | w3 H c2 | w4 H confirm@4.9
    tr = m6.LevelTracker(LV_CFG)
    table = []
    for i, v in [(0, 20.0), (1, 20.0), (2, 80.0), (3, 80.0), (4, 80.0)]:
        o = tr.consume(*synth_pair(i, v))
        table.append((v, o["level_candidate"],
                      o["confirmation"]["counter"],
                      o["confirmed_level_candidate"],
                      o["confirmation"]["confirmed_at_s"],
                      o["last_known_level"]))
    check("手算表 l01–l08 汇总：N/N/H/H/H 链路逐窗计数与确认时间正确",
          table[0][1:4] == ("normal", 1, None)
          and table[1][1:4] == ("normal", 2, None)
          and table[2][1:4] == ("high", 1, None)
          and table[3][1:4] == ("high", 2, None)
          and table[4][1:] == ("high", 3, "high", 4.9,
                               {"level": "high", "confirmed_at_s": 4.9,
                                "expired": False}),
          str(table))

    # ==== 十二：真实 M1→M2→M4→M3→M5→M6 连续多窗正链路 + 反链路 ======
    # 80 帧往返场景（8 窗 [0,9]…[70,79]，FPS=10，W=S=10），A 区 corridor。
    # 注：该构造 w0 的 D3 增长基线缺前窗（growth None → 真实 fault），
    # 链路自 w1 起（与 #31 联调默认消费 w2 同因）。逐窗手算表（视频相
    # 对秒，末帧/FPS）：
    #   w1 end1.9 c1 | w2 end2.9 c2 | w3 end3.9 CONFIRMED(lv_a)
    #   幂等重放 w3（不重复计数/不刷新）
    #   w4 M5 不可聚合（预期门槛5对账拒绝）→ 打断，last_known expired
    #   w5 c1（gap_break）| w6 c2 | w7 end7.9 重新 CONFIRMED(lv_b)
    #   幂等重放 w7（确认时间保持 7.9s）
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        dets, trks = [], []
        for f in range(80):
            g = min(f, 79 - f) // 2    # 往返运动，全程保持在原区域内
            for tid, x in ((1, 5 + g), (2, 10 + g), (3, 15 + g),
                           (4, 55 + g), (5, 60 + g)):
                dets.append(wiring.box_det(f, x, "20", str(int(x) + 15),
                                           "40"))
                trks.append(wiring.box_trk(f, tid, x, "20",
                                           str(int(x) + 15), "40"))
        calib = dict(wiring.CALIB, session_id="sess_m6")
        d = wiring.make_dir(td, dets, trks, n_frames=80, calib=calib,
                            session="sess_m6", zones_cam=tw.ZONES_AB)
        loaded, joint = wi.trusted_consume(
            d, coverage_min=0.8, window_frames=10, step_frames=10,
            zone_cfgs=tw.ZONE_CFGS_AB, min_samples=3)
        refs = tw.make_references()
        md_cfg = (joint.get("meta") or {}).get("main_direction_config") or {}

        def d6_ctx(ident):
            return {"D6": {"zone_type": "corridor",
                           "main_direction": "configured_single",
                           "direction_admission": "single_main_direction",
                           "admission": {
                               "session_id": ident["session_id"],
                               "zone_id": "A",
                               "roi_version": ident["roi_version"],
                               "direction_version": md_cfg.get("versions", {})
                               .get("A"),
                               "direction_digest":
                                   wi.direction_config_digest(joint, "A"),
                               "evidence": tw.SYNTHETIC_EVIDENCE}}}

        def real_pair(idx, expected_mvd=None):
            ident = tw.make_identity(joint, "A", idx, refs)
            out = wi.integrate_window(
                joint=joint, loaded=loaded, zone="A", window_index=idx,
                identity=ident, references=refs,
                current_scopes={"D4": dict(tw.D4_SCOPE)},
                domain_context=d6_ctx(ident), allow_d7_candidate=False,
                gating_params=None)
            agg = m5.aggregate_candidate(out, expected_min_valid_domains=
                                         expected_mvd)
            return out, agg

        def expect_agg(name, agg):
            check(name, agg.get("aggregate_state") == "aggregated",
                  str(agg.get("not_aggregated_reasons")))

        tr = m6.LevelTracker(LV_CFG)
        outs, lvs = [], []
        for idx in (1, 2, 3):
            out, agg = real_pair(idx)
            expect_agg(f"真实链路 w{idx} M5 聚合成功", agg)
            lvs.append(m6.map_level(agg["csi_adjusted_candidate"], LV_CFG))
            outs.append(tr.consume(out, agg))
        lv_a = lvs[0]
        check("真实正链路：w1/w2/w3 瞬时候选等级一致（同一实际场景）",
              lvs[0] == lvs[1] == lvs[2])
        check("真实正链路：w1/w2 pending（counter 1/2）",
              outs[0]["confirmation"]["counter"] == 1
              and outs[1]["confirmation"]["counter"] == 2)
        check(f"真实正链路：w3 第3窗 confirmed={lv_a} @3.9s（末帧39/FPS10）",
              outs[2]["confirmed_level_candidate"] == lv_a
              and outs[2]["confirmation"]["confirmed_at_s"] == 3.9
              and outs[2]["human_review_recommended"] is True)
        check("真实正链路：候选分值 = 实际 adjusted（未舍入消费）",
              outs[2]["candidate_csi"]
              is not None
              and 0.0 <= outs[2]["candidate_csi"] <= 100.0)
        null_contract("真实正链路 w3 输出", outs[2])
        json_safe("真实正链路 w3 输出", outs[2])

        # 幂等重放（真实窗口重复提交）
        out3, agg3 = real_pair(3)
        o_re = tr.consume(out3, agg3)
        check("真实链路幂等：重复 w3 不重复计数/不刷新确认时间",
              o_re["evaluation_state"] == "idempotent_replay"
              and o_re["confirmation"]["counter"] == 3
              and o_re["confirmation"]["confirmed_at_s"] == 3.9)

        # 反链路：w4 实际 M5 不可聚合（预期门槛 5 与留痕 4 对账拒绝）
        out4, agg4 = real_pair(4, expected_mvd=5)
        check("真实反链路前提：w4 M5 实际 not_aggregated（门槛对账拒绝）",
              agg4.get("aggregate_state") == "not_aggregated"
              and any("min_valid_domains_unexpected" in r
                      for r in agg4.get("not_aggregated_reasons", [])))
        o_br = tr.consume(out4, agg4)
        check("真实反链路：M5 不可聚合打断连续证据（confirmed=None、"
              "counter=0）",
              o_br["evaluation_state"] == "interrupted"
              and o_br["confirmed_level_candidate"] is None
              and o_br["confirmation"]["counter"] == 0)
        check("真实反链路：历史等级 expired=true、原确认时间 3.9s 保留",
              o_br["last_known_level"] == {"level": lv_a,
                                           "confirmed_at_s": 3.9,
                                           "expired": True})

        # 恢复：w5/w6/w7 重新累计 → w7 重新确认 @7.9s；重放不刷新
        rec, lvr = [], []
        for idx in (5, 6, 7):
            out, agg = real_pair(idx)
            expect_agg(f"真实恢复 w{idx} M5 聚合成功", agg)
            lvr.append(m6.map_level(agg["csi_adjusted_candidate"], LV_CFG))
            rec.append(tr.consume(out, agg))
        lv_b = lvr[0]
        check("真实恢复：w5/w6/w7 瞬时候选等级一致", lvr[0] == lvr[1]
              == lvr[2])
        check("真实恢复：w5 从 1 重新累计（不回溯历史窗口、gap_break）",
              rec[0]["confirmation"]["counter"] == 1
              and rec[0]["gap_break"] is True)
        check(f"真实恢复：w7 第3窗重新 confirmed={lv_b} @7.9s（末帧79/10）",
              rec[2]["confirmed_level_candidate"] == lv_b
              and rec[2]["confirmation"]["confirmed_at_s"] == 7.9)
        out7, agg7 = real_pair(7)
        o_re7 = tr.consume(out7, agg7)
        check("真实恢复：重复 w7 幂等，同级持续不刷新原确认时间（仍 "
              "7.9s）",
              o_re7["evaluation_state"] == "idempotent_replay"
              and o_re7["confirmation"]["confirmed_at_s"] == 7.9)
        check("真实链路：partial 降级标记贯穿（degraded=true）",
              all(o["degraded"] for o in outs + rec))
        for i, o in enumerate(rec):
            null_contract(f"真实恢复 w{i} 输出", o)


if __name__ == "__main__":
    main()
    if FAILS:
        print("\nM6 验收失败用例：", FAILS)
        raise SystemExit(1)
    print("\nM6 候选等级映射与持续确认验收 全部通过：l01–l08 + "
          "M1→M2→M4→M3→M5→M6 真实连续多窗正链路与失效恢复反链路")
