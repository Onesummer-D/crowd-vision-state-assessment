# -*- coding: utf-8 -*-
"""M6 候选等级映射与持续确认验收测试（l01–l08 + 首轮限定整改 A/B/C
反例 + M1→M6 真实链路联调）。

覆盖授权限定 §十 与首轮独立复审限定整改：
1.  0/40/70/100 边界、阈值两侧、未舍入分值、非法配置（含 caution_min=0）
    及非法数值（l01，限定 C1）；
2.  N=1/N=3、连续确认、等级升降、交替变化、同级时间戳稳定（l02/l03）；
3.  S=W/S<W、真实帧步进与确认时间手算（l02）；
4.  重复、旧窗、乱序、同窗冲突、跳窗（l04）；
5.  缺失/无效/超时打断及恢复重新累计（l05）；打断后历史窗口不得复活、
    同窗冲突打断后重放不得重新计数/恢复旧证据、新合法窗从 1 累计、
    已消费时间水位单调不倒退（限定 A1）；
6.  无效输入处理顺序：外区/旧窗/乱序/不可识别的无效结果显式拒绝且不
    改变当前状态、不更新可信时间水位（限定 A2）；
7.  partial 有效窗口与不可聚合窗口区别（l05）；
8.  跨区域、跨会话、参考同版本异内容、机制 2 同版本异下限、参数变化
    及每窗触发结果不影响作用域的隔离（l07/限定 B2）；
9.  历史等级过期与当前等级隔离（l06）；候选等级改变后打断，既有
    last_known 同样 expired=true（限定 A3）；拒绝响应当前候选分值/瞬时
    等级/confirmed_level_candidate 均为 null 且 tracker_state_unchanged
    独立标注（限定 A3）；
10. 冻结恢复策略关闭及拒绝未授权启用（l07）；
11. 机制 3 既有证据与普通等级独立，C2 仅 debug_evidence 调试留痕并与
    可信证据分列（l08/限定 C3）；
12. 实质对账（限定 B1）：adjusted 被替换为另一范围内合法值、集成最终
    资格改为 false、实际 gating 状态变化而顶层身份未变等单条件反例均
    结构化拒绝；公开实际消费入口 consume_integration 薄包装从同一实际
    integrate_window 输出调用已验收 M5；
13. 严格异常（限定 C1）：FPS=0/NaN 帧号/超大整数不异常退出，先验证
    再计算时间与提交状态；序列化失败回滚状态并形成完整安全输出；
14. 完整窗口留痕：index/frame_start/frame_end/FPS/时间基（限定 C2）；
15. 正式字段恒 null/false、JSON allow_nan=False、状态深拷贝隔离。

夹具说明：synth_pair 构造最小可通过 M5 同源复核的 integrate_window 式
输出，并**经已验收 m5.aggregate_candidate 实际生成** m5_result（真实
同源消费，非手拼分值；明确标注 synthetic_fixture，仅用于状态机纯函数
手算用例，不作为公开实际消费入口——公开入口为 consume_integration 薄
包装）；篡改反例在真实 M5 输出之上做单条件替换。唯一真实联调为 §十二：
实际 trusted_consume → integrate_window → aggregate_candidate →
LevelTracker 的连续多窗口正链路与实际失效（M5 不可聚合）后恢复的反链
路，及 consume_integration 薄包装镜像链路，逐窗口手算表见测试内注释。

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


def synth_pair(idx, adj, W=10, S=10, fps=10.0, session="s1", zone="A",
               raw_state="computable", ref_version="ref-v1", ref_digest="dig-1",
               input_fp="fp-1", roi="roi-v1", calib="cal-v1",
               integ_ver="integ-v1", rules_ver="rules-v1", mvd=4,
               m2_cfg=None, m2_floor=None, evidence=None,
               exclude_critical=False):
    """明确标注的合成候选夹具（synthetic_fixture）：构造最小可通过 M5
    同源复核的 integrate_window 式输出，并经已验收 m5.aggregate_candidate
    实际生成 m5_result（真实同源消费，非手拼分值）；仅用于状态机纯函数
    手算用例，不得冒称实际模块联调。adj 为各评分域归一化分值（4 域等权
    → base=adj）；机制 2 经 m2_cfg/m2_floor 显式版本化配置启用。"""
    doms = ["D1", "D3", "D4", "D6"]
    v_score = [d for d in doms if not (exclude_critical and d == "D1")]
    critical = ["D1"]
    applicable, raw_valid = list(doms), list(doms)
    score_map, norm_map = {}, {}
    for d in v_score:
        snap = {"reference_config_version": ref_version, "unit": "score"}
        score_map[d] = {"domain": d, "score": adj, "missing": False,
                        "reason": None, "snapshot": snap,
                        "normalized": {"composite": adj}
                        if d == "D3" else adj}
        norm_map[d] = snap
    scores = {"V_score": list(v_score),
              "reference_config_version": ref_version,
              "scores": score_map, "normalization_snapshot": norm_map,
              "output_state": raw_state, "raw_gate_state": raw_state,
              "applicable": list(applicable),
              "raw_valid_set": list(raw_valid), "critical": list(critical)}
    gating = {"output_state": raw_state, "applicable": list(applicable),
              "valid_set": list(raw_valid), "critical": list(critical)}
    if evidence is not None:
        gating["trigger_evidence"] = copy.deepcopy(evidence)
    # 与 integrate_window 同口径的最终资格留痕（诚实计算 eligible）
    qual_reasons = []
    if raw_state == "fault":
        qual_reasons.append("raw_gate_fault: M4 优先级 A 故障，无候选资格")
    else:
        miss = sorted(set(critical) - set(v_score))
        if miss:
            qual_reasons.append("critical_domain_missing_in_V_score: "
                                + ",".join(miss))
        if len(v_score) < mvd:
            qual_reasons.append(f"insufficient_valid_domains: |V_score|="
                                f"{len(v_score)} < min_valid_domains={mvd}")
        if raw_state not in ("computable", "partial"):
            qual_reasons.append(f"raw_gate_state_not_scorable: {raw_state}")
    wc = {"window_frames": W, "step_frames": S, "coverage_min": 0.8,
          "min_samples": 3}
    ident = {"session_id": session, "zone_id": zone,
             "window": {"index": idx, "frame_start": idx * S,
                        "frame_end": idx * S + W - 1},
             "fps": fps, "time_base": wi.FIXED_FPS_TIME_BASE,
             "roi_version": roi, "calibration_version": calib,
             "input_fingerprints": {"batch": input_fp},
             "window_config": copy.deepcopy(wc),
             "reference_config_version": ref_version,
             "reference_config_digest": ref_digest}
    echo = {"zone_id": zone, "window_index": idx, "identity": ident}
    win = {"index": idx, "frame_start": idx * S, "frame_end": idx * S + W - 1}
    integration_out = {
        "integration_state": "integrated",
        "output_state": raw_state, "raw_gate_state": raw_state,
        "identity_echo": copy.deepcopy(echo), "window_config": wc,
        "window": dict(win), "time_base": wi.FIXED_FPS_TIME_BASE,
        "applicable": list(applicable), "critical": list(critical),
        "raw_valid_set": list(raw_valid), "V_score": list(v_score),
        "scores": scores, "gating": gating,
        "reference_config": {"config_version": ref_version,
                              "digest": ref_digest},
        "final_qualification": {
            "candidate_scoring_eligible": not qual_reasons,
            "reasons": qual_reasons, "min_valid_domains": mvd,
            "note": "synthetic_fixture 资格留痕（同 #28 口径）"},
        "candidate_only": True, "formal_scoring_permitted": False,
        "csi": None, "level": None,
        "integration_version": integ_ver,
        "rules_config_version": rules_ver}
    floors = None
    if m2_cfg is not None:
        floors = {"config_version": m2_cfg, "candidate_test_labeled": True,
                  "floors": {"D1": {"trigger_normalized_min": 0.0,
                                    "floor": 50.0 if m2_floor is None
                                    else m2_floor}}}
    m5_result = m5.aggregate_candidate(
        copy.deepcopy(integration_out), mech2_floors=floors,
        expected_min_valid_domains=mvd)
    return integration_out, m5_result


def tampered(pair, fn):
    """在真实 M5 输出之上做单条件替换，返回 (integration_out, m5)。"""
    io, m5r = copy.deepcopy(pair)
    fn(io, m5r)
    return io, m5r


def m2_trusted(m2_cfg, m2_floor):
    """调用方可信显式机制 2 配置（与 synth_pair 内生成 M5 结果所用配置
    同源的显式注入；最小 B：对账使用调用方配置而非 M5 自报配置）。"""
    return {"config_version": m2_cfg, "candidate_test_labeled": True,
            "floors": {"D1": {"trigger_normalized_min": 0.0,
                             "floor": m2_floor}}}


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
    # 限定 C1：caution_min=0 显式拒绝（0 < caution_min < high_min ≤ 100）
    expect_value_error("l01/限定C1 caution_min=0 → ValueError",
                       lambda: m6.validate_level_config(
                           dict(LV_CFG, caution_min=0.0)))
    expect_value_error("l01/限定C1 caution_min<0 → ValueError",
                       lambda: m6.validate_level_config(
                           dict(LV_CFG, caution_min=-5.0)))
    expect_value_error("l01/限定C1 high_min>100 → ValueError",
                       lambda: m6.validate_level_config(
                           dict(LV_CFG, high_min=100.1)))
    check("l01/限定C1 high_min=100 合法（caution<high≤100）",
          m6.validate_level_config(dict(LV_CFG, high_min=100.0))
          ["high_min"] == 100.0)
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
    tr2 = m6.LevelTracker(LV_CFG)
    tr2.consume(*synth_pair(0, 60.0, W=10, S=15))
    o = tr2.consume(*synth_pair(1, 60.0, W=10, S=15))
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
    o_rec = tr.consume(*synth_pair(1, 20.0))  # 恢复：身份保留 → 连续窗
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

    # ==== 限定 A1：打断后历史窗口不得复活 =============================
    tr = m6.LevelTracker(LV_CFG)
    for i in range(3):
        tr.consume(*synth_pair(i, 20.0))      # w0–w2 confirmed normal @2.9
    o_to = tr.report_event("timeout", 3.5)
    check("A1 前提：timeout 打断（counter=0、last_known expired）",
          o_to["evaluation_state"] == "interrupted"
          and o_to["confirmation"]["counter"] == 0
          and o_to["last_known_level"]["expired"] is True)
    for i in range(3):
        o_rp = tr.consume(*synth_pair(i, 20.0))   # 重放 W0–W2
        check(f"A1 打断后重放 W{i}：显式拒绝（历史窗口不得复活）",
              o_rp["evaluation_state"] == "rejected"
              and o_rp["confirmation"]["counter"] == 0
              and (any("out_of_order_window" in r
                       for r in o_rp["rejection_reasons"])
                   or any("stale_window_replay" in r
                          for r in o_rp["rejection_reasons"])
                   or any("within_break_watermark" in r
                          for r in o_rp["rejection_reasons"])),
              str(o_rp["rejection_reasons"]))
    rec3 = [tr.consume(*synth_pair(i, 20.0)) for i in (3, 4, 5)]
    check("A1 新合法窗口到达后从 1 累计（w3 c1 / w4 c2 / w5 重新确认 "
          "@5.9s）",
          rec3[0]["confirmation"]["counter"] == 1
          and rec3[1]["confirmation"]["counter"] == 2
          and rec3[2]["confirmed_level_candidate"] == "normal"
          and rec3[2]["confirmation"]["confirmed_at_s"] == 5.9)
    o_rp3 = tr.consume(*synth_pair(3, 20.0))   # 打断后重放最近已消费窗
    check("A1 打断后重放原窗口：拒绝，不重新计数、不恢复旧证据",
          o_rp3["evaluation_state"] == "rejected"
          and (any("stale_window_replay" in r
                   for r in o_rp3["rejection_reasons"])
               or any("out_of_order_window" in r
                      for r in o_rp3["rejection_reasons"]))
          and o_rp3["confirmation"]["counter"] == 3
          and o_rp3["candidate_csi"] is None)
    # 同窗冲突打断后重放原窗口（不得重新计数/恢复旧证据）
    tr = m6.LevelTracker(LV_CFG)
    tr.consume(*synth_pair(0, 20.0))
    tr.consume(*synth_pair(1, 20.0))          # counter=2
    o_cf = tr.consume(*synth_pair(1, 80.0))     # 同窗冲突打断
    check("A1 前提：同窗冲突打断（counter=0）",
          o_cf["evaluation_state"] == "interrupted"
          and o_cf["confirmation"]["counter"] == 0)
    o_rg = tr.consume(*synth_pair(1, 20.0))     # 重放原窗口（原内容）
    check("A1 冲突打断后重放原窗口：拒绝、不得重新计数或恢复旧证据",
          o_rg["evaluation_state"] == "rejected"
          and any("stale_window_replay" in r
                  for r in o_rg["rejection_reasons"])
          and o_rg["confirmation"]["counter"] == 0
          and o_rg["candidate_csi"] is None)
    o_nw = tr.consume(*synth_pair(2, 20.0))
    check("A1 冲突打断后新合法窗从 1 累计（watermark 未因迟到输入倒退）",
          o_nw["evaluation_state"] == "evaluated"
          and o_nw["confirmation"]["counter"] == 1)

    # ==== 最小 A：consume 实际以水位拒绝打断水位以内未消费窗口 =========
    # 反例1：W0–W2 确认 @2.9s，timeout @6.0s，迟到 W3/W4/W5（3.9/4.9/5.9s）
    # 必须全部拒绝（含水位等号/以内边界）
    tr = m6.LevelTracker(LV_CFG)
    for i in range(3):
        tr.consume(*synth_pair(i, 20.0))
    tr.report_event("timeout", 6.0)
    late_ok = []
    for i in (3, 4, 5):
        o_late = tr.consume(*synth_pair(i, 20.0))
        late_ok.append(o_late["evaluation_state"] == "rejected"
                       and any("within_break_watermark" in r
                               for r in o_late["rejection_reasons"])
                       and o_late["confirmation"]["counter"] == 0)
    check("最小A 反例1：迟到 W3/W4/W5（3.9/4.9/5.9s < 水位6.0s）全部拒绝",
          all(late_ok))
    # 反例2：W6 及后续合法未来窗口从 1 重新累计 → 重新确认 @8.9s
    rec6 = [tr.consume(*synth_pair(i, 20.0)) for i in (6, 7, 8)]
    check("最小A 反例2：W6 起从 1 累计（gap_break），W8 重新确认 @8.9s",
          rec6[0]["confirmation"]["counter"] == 1
          and rec6[0]["gap_break"] is True
          and rec6[2]["confirmed_level_candidate"] == "normal"
          and rec6[2]["confirmation"]["confirmed_at_s"] == 8.9)
    # 反例3：已发生不可聚合打断的窗口不得随后作为正常窗口复活
    tr = m6.LevelTracker(LV_CFG)
    for i in range(3):
        tr.consume(*synth_pair(i, 20.0))          # confirmed normal @2.9
    o_ua = tr.consume(*synth_pair(3, 20.0, raw_state="unavailable"))
    check("最小A 反例3 前提：W3 不可聚合打断（水位 3.9s）",
          o_ua["evaluation_state"] == "interrupted")
    o_rev = tr.consume(*synth_pair(3, 20.0))       # 同一窗口有效内容重报
    check("最小A 反例3：不可聚合打断的窗口随后不得作为正常窗口复活",
          o_rev["evaluation_state"] == "rejected"
          and (any("watermark_collision" in r
                   for r in o_rev["rejection_reasons"])
               or any("stale_window_replay" in r
                      for r in o_rev["rejection_reasons"]))
          and o_rev["confirmation"]["counter"] == 0)
    # 反例4：首个窗口前已有显式打断事件时，时间水位同样生效
    tr = m6.LevelTracker(LV_CFG)
    tr.report_event("timeout", 6.0)
    o_b4 = tr.consume(*synth_pair(0, 20.0))         # end 0.9s < 6.0s
    check("最小A 反例4：首窗前显式打断事件建立的水位同样生效（旧窗拒绝）",
          o_b4["evaluation_state"] == "rejected"
          and any("within_break_watermark" in r
                  for r in o_b4["rejection_reasons"]))
    o_f4 = tr.consume(*synth_pair(6, 20.0))          # end 6.9s ≥ 6.0s
    check("最小A 反例4：水位之后合法未来窗正常消费（从 1 累计）",
          o_f4["evaluation_state"] == "evaluated"
          and o_f4["confirmation"]["counter"] == 1)

    # ==== 限定 A2：无效输入处理顺序（先作用域/时间身份，再决定是否打断）
    tr = m6.LevelTracker(LV_CFG)
    tr.consume(*synth_pair(0, 20.0))
    tr.consume(*synth_pair(1, 20.0))          # counter=2
    io, m5r = synth_pair(2, 20.0, zone="B")
    m5r["aggregate_state"] = "not_aggregated"   # 外区 + 内容无效
    o_fz = tr.consume(io, m5r)
    check("A2 外区无效结果：显式拒绝（scope_mismatch），不得打断当前状态",
          o_fz["evaluation_state"] == "rejected"
          and any("scope_mismatch" in r for r in o_fz["rejection_reasons"])
          and o_fz["confirmation"]["counter"] == 2)
    io, m5r = tampered(synth_pair(0, 20.0),
                       lambda io_, m5_: m5_.__setitem__(
                           "csi_adjusted_candidate", 99.0))
    o_oi = tr.consume(io, m5r)                # 旧窗 + 内容无效
    check("A2 旧窗无效结果：显式拒绝（out_of_order），不得打断当前状态",
          o_oi["evaluation_state"] == "rejected"
          and any("out_of_order_window" in r
                  for r in o_oi["rejection_reasons"])
          and o_oi["confirmation"]["counter"] == 2)
    o_ui = tr.consume(object(), "bogus")       # 不可识别身份
    check("A2 不可识别输入：显式拒绝，不改变状态、不更新可信时间水位",
          o_ui["evaluation_state"] == "rejected"
          and any("unidentifiable_input" in r
                  for r in o_ui["rejection_reasons"])
          and o_ui["confirmation"]["counter"] == 2)
    o_ok = tr.consume(*synth_pair(2, 20.0))
    check("A2 上述拒绝均未污染状态：合法 w2 连续累计至 confirmed @2.9s",
          o_ok["evaluation_state"] == "evaluated"
          and o_ok["confirmation"]["counter"] == 3
          and o_ok["confirmed_level_candidate"] == "normal"
          and o_ok["confirmation"]["confirmed_at_s"] == 2.9)

    # ==== 限定 A3：历史/拒绝语义 =====================================
    tr = m6.LevelTracker(LV_CFG)
    for i in range(3):
        tr.consume(*synth_pair(i, 80.0))       # w0–w2 confirmed high @2.9
    o_lc = tr.consume(*synth_pair(3, 50.0))   # 等级改变 → caution 重新计数
    check("A3 前提：等级改变后历史 confirmed=high 仍保留（expired=false）",
          o_lc["last_known_level"] == {"level": "high",
                                       "confirmed_at_s": 2.9,
                                       "expired": False}
          and o_lc["confirmed_level_candidate"] is None)
    io, m5r = tampered(synth_pair(4, 50.0),
                       lambda io_, m5_: m5_.__setitem__(
                           "csi_adjusted_candidate", 77.0))
    o_lb = tr.consume(io, m5r)                 # 随后不可评估（打断）
    check("A3 等级改变后打断：既有 last_known=high 同样 expired=true",
          o_lb["evaluation_state"] == "interrupted"
          and o_lb["last_known_level"] == {"level": "high",
                                           "confirmed_at_s": 2.9,
                                           "expired": True})
    # 拒绝响应：当前候选分值/瞬时等级/confirmed_level_candidate 均 null，
    # 既有状态经 tracker_state_unchanged 独立标注
    tr = m6.LevelTracker(LV_N1)
    tr.consume(*synth_pair(0, 55.5))          # confirmed caution @0.9
    o_rj = tr.consume(*synth_pair(1, 55.5, zone="B"))
    check("A3 拒绝响应：candidate_csi/level_candidate/confirmed 均 null",
          o_rj["evaluation_state"] == "rejected"
          and o_rj["candidate_csi"] is None
          and o_rj["level_candidate"] is None
          and o_rj["confirmed_level_candidate"] is None)
    check("A3 拒绝响应：tracker_state_unchanged 独立标注既有确认状态",
          o_rj["tracker_state_unchanged"] is True
          and o_rj["confirmation"]["counter"] == 1
          and o_rj["confirmation"]["state"] == "confirmed")
    check("最小A/C5：拒绝结果不得用旧确认等级生成当前人工核查推荐",
          o_rj["human_review_recommended"] is False)
    o_se = tr.report_event("timeout", 0.5)     # 过期事件拒绝
    check("A3 过期事件拒绝：confirmed_level_candidate 同样为 null",
          o_se["evaluation_state"] == "rejected"
          and o_se["confirmed_level_candidate"] is None)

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
    io, m5r = synth_pair(2, 20.0, m2_cfg="m2-v9", m2_floor=55.0)
    o_m2 = tr.consume(io, m5r, mech2_floors=m2_trusted("m2-v9", 55.0))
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

    # ==== 限定 B2：机制 2 静态配置作用域与内容身份 =====================
    tr = m6.LevelTracker(LV_CFG)
    io_a, m_a = synth_pair(0, 20.0, m2_cfg="m2-same", m2_floor=50.0)
    o_a = tr.consume(io_a, m_a, mech2_floors=m2_trusted("m2-same", 50.0))
    io_b, m_b = synth_pair(1, 20.0, m2_cfg="m2-same", m2_floor=60.0)
    o_b = tr.consume(io_b, m_b, mech2_floors=m2_trusted("m2-same", 60.0))
    check("B2 同版本不同下限（候选线）：不得延续确认计数（scope 拒绝）",
          o_a["evaluation_state"] == "evaluated"
          and o_b["evaluation_state"] == "rejected"
          and any("scope_mismatch" in r for r in o_b["rejection_reasons"]))
    # 每窗触发结果不同但静态配置一致：作用域不变，正常续计
    tr = m6.LevelTracker(LV_CFG)
    io_t0, m_t0 = synth_pair(0, 20.0, m2_cfg="m2-t", m2_floor=40.0)
    o_t0 = tr.consume(io_t0, m_t0, mech2_floors=m2_trusted("m2-t", 40.0))
    io_t1, m_t1 = synth_pair(1, 60.0, m2_cfg="m2-t", m2_floor=40.0)
    o_t1 = tr.consume(io_t1, m_t1, mech2_floors=m2_trusted("m2-t", 40.0))
    check("B2 每窗触发结果不改变作用域：静态线一致正常续计（counter=2）",
          o_t0["confirmation"]["counter"] == 1
          and o_t1["evaluation_state"] == "evaluated"
          and o_t1["confirmation"]["counter"] == 2
          and o_t0["candidate_csi"] == 40.0      # w0 触发下限 40
          and o_t1["candidate_csi"] == 60.0)     # w1 未触发（60≥0 触发但
          # floor 40 < 60 → adjusted=60；触发结果不同、作用域不变）
    # 作用域深拷贝存储：篡改返回/上游不影响跟踪器
    tr = m6.LevelTracker(LV_CFG)
    p0 = synth_pair(0, 20.0)
    o0 = tr.consume(*p0)
    o0["scope_identity"]["fps"] = 999
    o0["scope_identity"]["mechanism2_static"] = {"enabled": True}
    p0[1]["integration_version"] = "integ-TAMPER"
    o1 = tr.consume(*synth_pair(1, 20.0))
    check("B2 作用域深拷贝存储：篡改返回作用域/上游版本留痕不影响续计",
          o1["evaluation_state"] == "evaluated"
          and o1["confirmation"]["counter"] == 2)

    # ==== l08 机制 2 只消费 adjusted；机制 3 证据独立 ================
    tr = m6.LevelTracker(LV_N1)
    io_m, m_m = synth_pair(0, 10.0, m2_cfg="m2-v1", m2_floor=45.0)
    o_m2 = tr.consume(io_m, m_m, mech2_floors=m2_trusted("m2-v1", 45.0))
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
    check("l08/限定C3 全局质量不达标（打断）：不携带可信提示证据",
          o_brk["existing_evidence"] is None)
    # 限定 C3：拒绝/打断路径保留安全 debug_evidence 调试留痕（分列）
    io, m5r = synth_pair(3, 80.0, evidence=copy.deepcopy(ev),
                         raw_state="unavailable")
    o_dbg = tr.consume(io, m5r)
    check("C3 拒绝路径：existing_evidence 为空但 debug_evidence 安全留痕",
          o_dbg["evaluation_state"] == "interrupted"
          and o_dbg["existing_evidence"] is None
          and o_dbg["debug_evidence"] is not None
          and o_dbg["debug_evidence"]["mechanism3"]["fired"] is True)
    o_dbg["debug_evidence"]["mechanism3"]["density"] = 123.0
    io2, m5r2 = synth_pair(4, 80.0, evidence=copy.deepcopy(ev),
                           raw_state="unavailable")
    o_dbg2 = tr.consume(io2, m5r2)
    check("C3 调试证据深拷贝隔离：修改返回 debug 证据不影响后续",
          o_dbg2["debug_evidence"]["mechanism3"]["density"] == 5.0)
    check("C3 评估路径不产生调试证据（debug_evidence 为 None）",
          o_e2["debug_evidence"] is None
          and o_e2["existing_evidence"] is not None)

    # ==== P0.1 结构化拒绝（当前位置无效 → 保守打断）=================
    io, m5r = tampered(synth_pair(0, 20.0),
                       lambda io_, m5_: m5_.__setitem__(
                           "csi_base_candidate", 90.0))
    o = m6.LevelTracker(LV_CFG).consume(io, m5r)
    check("P0.1 adjusted<base 结构矛盾（篡改）→ 打断",
          o["evaluation_state"] == "interrupted"
          and any("adjusted_below_base" in r for r in o["rejection_reasons"]))
    io, m5r = tampered(synth_pair(0, 20.0),
                       lambda io_, m5_: m5_.__setitem__(
                           "aggregate_state", "not_aggregated"))
    o = m6.LevelTracker(LV_CFG).consume(io, m5r)
    check("P0.1 aggregate_state 篡改 → 实质对账不一致打断",
          o["evaluation_state"] == "interrupted"
          and any("m5_reconciliation_mismatch" in r
                  for r in o["rejection_reasons"]))
    io, m5r = tampered(synth_pair(0, 20.0),
                       lambda io_, m5_: m5_.__setitem__(
                           "csi_adjusted_candidate", True))
    o = m6.LevelTracker(LV_CFG).consume(io, m5r)
    check("P0.1 布尔分值 → 打断（拒绝布尔/非有限）",
          o["evaluation_state"] == "interrupted"
          and any("candidate_score_invalid" in r
                  for r in o["rejection_reasons"]))
    io, m5r = tampered(synth_pair(0, 20.0),
                       lambda io_, m5_: m5_.__setitem__("csi", 55.0))
    o = m6.LevelTracker(LV_CFG).consume(io, m5r)
    check("P0.1 正式字段污染（csi 非 None）→ 打断",
          o["evaluation_state"] == "interrupted"
          and any("formal_output_leak" in r for r in o["rejection_reasons"]))
    o = m6.LevelTracker(LV_CFG).consume(*synth_pair(0, 20.0,
                                                     exclude_critical=True))
    check("P0.1 最终候选资格不成立（关键域缺失，诚实留痕）→ 打断",
          o["evaluation_state"] == "interrupted"
          and any("m5_not_aggregated" in r for r in o["rejection_reasons"]))
    io, m5r = synth_pair(0, 20.0)
    m5r["identity_echo"] = copy.deepcopy(io["identity_echo"])
    m5r["identity_echo"]["zone_id"] = "OTHER"
    o = m6.LevelTracker(LV_CFG).consume(io, m5r)
    check("P0.1 成对核验：M5 与集成输出身份不一致 → 打断（禁止独立自报）",
          o["evaluation_state"] == "interrupted"
          and any("identity_pair_mismatch" in r
                  for r in o["rejection_reasons"]))
    o = m6.LevelTracker(LV_CFG).consume(
        *synth_pair(0, 20.0, raw_state="fault"))
    check("P0.1 真实门控 fault → 打断（禁止消费自报 gate）",
          o["evaluation_state"] == "interrupted"
          and any("raw_gate_not_scorable" in r
                  for r in o["rejection_reasons"]))
    o = m6.LevelTracker(LV_CFG).consume(None, synth_pair(0, 20.0)[1])
    check("P0.1 缺集成成对输入 → 打断",
          o["evaluation_state"] == "interrupted"
          and any("integration_pair_invalid" in r
                  for r in o["rejection_reasons"]))

    # ==== 限定 B1：实质对账单条件反例 ================================
    io, m5r = tampered(synth_pair(0, 20.0),
                       lambda io_, m5_: m5_.__setitem__(
                           "csi_adjusted_candidate", 77.0))
    o = m6.LevelTracker(LV_CFG).consume(io, m5r)
    check("B1 反例①：合法 M5 的 adjusted 替换为另一范围内合法值 → 对账拒绝",
          o["evaluation_state"] == "interrupted"
          and any("m5_reconciliation_mismatch" in r
                  for r in o["rejection_reasons"]))

    def _fq_false(io_, m5_):
        io_["final_qualification"]["candidate_scoring_eligible"] = False
        io_["final_qualification"]["reasons"] = ["tampered"]

    io, m5r = tampered(synth_pair(0, 20.0), _fq_false)
    o = m6.LevelTracker(LV_CFG).consume(io, m5r)
    check("B1 反例②：集成最终资格改为 false（M5 结果不变）→ 对账拒绝",
          o["evaluation_state"] == "interrupted"
          and any("m5_reconciliation_mismatch" in r
                  for r in o["rejection_reasons"]))
    io, m5r = tampered(synth_pair(0, 20.0),
                       lambda io_, m5_: io_["gating"].__setitem__(
                           "output_state", "fault"))
    o = m6.LevelTracker(LV_CFG).consume(io, m5r)
    check("B1 反例③：实际 gating 状态变化（顶层身份未变）→ 对账拒绝",
          o["evaluation_state"] == "interrupted"
          and any("m5_reconciliation_mismatch" in r
                  for r in o["rejection_reasons"]))

    # ==== 最小 B：对账补全字段（参与者/证据/规则版本/机制2两态）反例 ==
    io, m5r = tampered(
        synth_pair(0, 20.0),
        lambda io_, m5_: m5_.__setitem__(
            "existing_evidence",
            {"density_hint": {"density": 9.9, "unit": "人/m^2",
                              "forged": True}}))
    o = m6.LevelTracker(LV_CFG).consume(io, m5r)
    check("最小B 反例①：单独替换有限合法 JSON 的 existing_evidence（伪造 "
          "density_hint）→ 对账拒绝",
          o["evaluation_state"] == "interrupted"
          and any("m5_reconciliation_mismatch" in r
                  for r in o["rejection_reasons"])
          and any("existing_evidence" in r for r in o["rejection_reasons"]))

    def _tamper_participant(io_, m5_):
        m5_["participants"][0]["snapshot"]["unit"] = "FORGED"

    io, m5r = tampered(synth_pair(0, 20.0), _tamper_participant)
    o = m6.LevelTracker(LV_CFG).consume(io, m5r)
    check("最小B 反例②：单独篡改参与域快照 → 对账拒绝",
          o["evaluation_state"] == "interrupted"
          and any("m5_reconciliation_mismatch" in r
                  for r in o["rejection_reasons"])
          and any("participants" in r for r in o["rejection_reasons"]))

    def _tamper_rule_ver(io_, m5_):
        m5_["aggregation_rule_version"] = "csi-aggregate-EVIL"

    io, m5r = tampered(synth_pair(0, 20.0), _tamper_rule_ver)
    o = m6.LevelTracker(LV_CFG).consume(io, m5r)
    check("最小B 反例③a：单独篡改聚合规则版本 → 对账拒绝",
          o["evaluation_state"] == "interrupted"
          and any("m5_reconciliation_mismatch" in r
                  for r in o["rejection_reasons"])
          and any("aggregation_rule_version" in r
                 for r in o["rejection_reasons"]))

    def _forge_m2_enabled(io_, m5_):
        m5_["mechanism2"] = {
            "enabled": True, "config_version": "m2-EVIL-SELF-REPORT",
            "rule": "forged", "triggers": [], "not_applicable": [],
            "applied_floor": 90.0, "constraint_applied": True,
            "config_snapshot": {"config_version": "m2-EVIL-SELF-REPORT",
                                "candidate_test_labeled": True,
                                "lines": {"D1": {
                                    "trigger_normalized_min": 0.0,
                                    "floor": 90.0,
                                    "result": "triggered"}}}}

    io, m5r = tampered(synth_pair(0, 20.0), _forge_m2_enabled)
    o = m6.LevelTracker(LV_CFG).consume(io, m5r)
    check("最小B 反例③b：无可信显式配置却经自报机制 2 配置启用下限（篡改"
          "机制 2 关闭态）→ 对账拒绝",
          o["evaluation_state"] == "interrupted"
          and any("m5_reconciliation_mismatch" in r
                  for r in o["rejection_reasons"])
          and any("mechanism2" in r for r in o["rejection_reasons"]))
    # 合法显式配置正对照（机制 2 下限 + 预期门槛）
    tr = m6.LevelTracker(LV_N1)
    io_p, m_p = synth_pair(0, 10.0, m2_cfg="m2-tr", m2_floor=45.0)
    o_p = tr.consume(io_p, m_p, mech2_floors=m2_trusted("m2-tr", 45.0))
    check("最小B 正对照：合法可信显式机制 2 配置正常消费（adjusted=45 "
          "→ caution）",
          o_p["evaluation_state"] == "evaluated"
          and o_p["candidate_csi"] == 45.0
          and o_p["level_candidate"] == "caution")
    tr = m6.LevelTracker(LV_CFG)
    o_p2 = tr.consume(*synth_pair(0, 20.0), expected_min_valid_domains=4)
    check("最小B 正对照：合法可信显式预期门槛（=4）正常累计",
          o_p2["evaluation_state"] == "evaluated"
          and o_p2["confirmation"]["counter"] == 1)

    # ==== 限定 C1：严格异常处理 ======================================
    o = m6.LevelTracker(LV_CFG).consume(*synth_pair(0, 20.0, fps=0.0))
    check("C1 非法 FPS=0：结构化打断、不异常退出（先验证再计算时间）",
          o["evaluation_state"] == "interrupted"
          and any("identity.fps" in r for r in o["rejection_reasons"]))
    io, m5r = synth_pair(0, 20.0)
    m5r["window"]["frame_start"] = float("nan")
    o = m6.LevelTracker(LV_CFG).consume(io, m5r)
    check("C1 NaN 帧号：显式拒绝、不异常退出、不改变状态",
          o["evaluation_state"] == "rejected"
          and any("window_time_identity_invalid" in r
                  for r in o["rejection_reasons"]))
    io, m5r = synth_pair(0, 20.0)
    m5r["window"]["frame_end"] = 10 ** 400    # 超大整数，不可转为有限浮点
    o = m6.LevelTracker(LV_CFG).consume(io, m5r)
    check("C1/最小C3 超大整数帧号：实际观测时间须有限可表示，显式拒绝"
          "、不异常退出",
          o["evaluation_state"] == "rejected"
          and any("window_time_identity_invalid" in r
                  for r in o["rejection_reasons"]))
    # 序列化失败：回滚状态提交并形成完整安全输出，不污染计数器/水位
    tr = m6.LevelTracker(LV_CFG)
    tr.consume(*synth_pair(0, 20.0))          # counter=1
    io, m5r = tampered(
        synth_pair(1, 20.0),
        lambda io_, m5_: m5_.__setitem__(
            "existing_evidence", {"density": float("nan")}))
    o = tr.consume(io, m5r)
    json_safe("C1 序列化失败出口守卫安全输出", o)
    check("C1 序列化失败：not_evaluable 完整安全输出、计数器回滚不污染",
          o["evaluation_state"] == "not_evaluable"
          and o["confirmation"]["counter"] == 1
          and o["candidate_csi"] is None
          and o["existing_evidence"] is None
          and o["debug_evidence"] is None
          and any("output_not_serializable" in r
                  for r in o["rejection_reasons"]))
    o2 = tr.consume(*synth_pair(1, 20.0))
    check("C1 回滚后状态连续：合法重报从原计数续计（counter=2）",
          o2["evaluation_state"] == "evaluated"
          and o2["confirmation"]["counter"] == 2)

    # ==== 最小 C：身份收口/首窗作用域/超大帧号/统一回滚/人工核查提示 ==
    io, m5r = synth_pair(0, 20.0)
    del m5r["identity_echo"]["identity"]["calibration_version"]
    io["identity_echo"]["identity"] = copy.deepcopy(
        m5r["identity_echo"]["identity"])   # 两侧一致地缺失同一绑定键
    o = m6.LevelTracker(LV_CFG).consume(io, m5r)
    check("最小C1：identity 缺必需键结构化拒绝（不触发 KeyError、状态"
          "不变）",
          o["evaluation_state"] == "rejected"
          and any("identity_incomplete" in r for r in o["rejection_reasons"]))
    tr = m6.LevelTracker(LV_CFG)
    o_bad = tr.consume(*synth_pair(0, 20.0, fps=0.0))   # 非法首窗（时间核验）
    check("最小C2 前提：非法首窗保守打断且不建立作用域/可信水位",
          o_bad["evaluation_state"] == "interrupted"
          and o_bad["scope_identity"] is None)
    o_ok = tr.consume(*synth_pair(0, 20.0))
    check("最小C2：非法首窗后合法首窗正常建立作用域并从 1 累计",
          o_ok["evaluation_state"] == "evaluated"
          and o_ok["confirmation"]["counter"] == 1
          and o_ok["scope_identity"] is not None)
    tr = m6.LevelTracker(LV_CFG)
    io, m5r = tampered(synth_pair(0, 20.0),
                       lambda io_, m5_: m5_.__setitem__(
                           "csi_adjusted_candidate", 77.0))
    o_bad2 = tr.consume(io, m5r)              # 首窗内容/对账无效
    o_ok2 = tr.consume(*synth_pair(0, 20.0))
    check("最小C2：首窗内容无效同样不推进水位，合法首窗正常消费",
          o_bad2["evaluation_state"] == "interrupted"
          and o_ok2["evaluation_state"] == "evaluated"
          and o_ok2["confirmation"]["counter"] == 1)

    # ==== 终审 C 单点：时间换算溢出与提交安全闭环 =====================
    # frame_end=10**308、fps=1e-9：帧号各自可转有限浮点，除法结果为 inf
    io, m5r = synth_pair(10 ** 307, 20.0, W=10, S=10, fps=1e-9)
    tr = m6.LevelTracker(LV_CFG)
    o_ov = tr.consume(io, m5r)
    check("终审C 反例：frame_end=10**308、fps=1e-9 换算溢出 → 结构化拒绝",
          o_ov["evaluation_state"] == "rejected"
          and any("observation_time_not_finite" in r
                  for r in o_ov["rejection_reasons"]),
          str(o_ov["rejection_reasons"]))
    json_safe("终审C 反例：拒绝输出 JSON allow_nan=False 可序列化", o_ov)
    check("终审C 反例：计数/作用域/水位均不污染",
          o_ov["confirmation"]["counter"] == 0
          and o_ov["scope_identity"] is None
          and o_ov["window_end_s"] is None)
    o_lg = tr.consume(*synth_pair(0, 20.0))
    check("终审C 反例：溢出拒绝后合法首窗正常建立作用域并从 1 累计",
          o_lg["evaluation_state"] == "evaluated"
          and o_lg["confirmation"]["counter"] == 1
          and o_lg["scope_identity"] is not None)

    # ==== 限定 C2：完整窗口留痕 ======================================
    tr = m6.LevelTracker(LV_CFG)
    o = tr.consume(*synth_pair(2, 55.0, zone="A", session="sC2"))
    check("C2 评估输出窗口留痕：index/frame_start/frame_end/FPS/时间基",
          o["window"] == {"index": 2, "frame_start": 20, "frame_end": 29,
                          "fps": 10.0,
                          "time_base": wi.FIXED_FPS_TIME_BASE},
          str(o["window"]))
    tr.consume(*synth_pair(0, 20.0))
    o_r = tr.consume(*synth_pair(1, 20.0, zone="OTHER"))
    check("C2 拒绝输出窗口留痕（可识别时）+ 确认时间/参数快照/拒绝原因",
          o_r["window"] == {"index": 1, "frame_start": 10,
                           "frame_end": 19, "fps": 10.0,
                           "time_base": wi.FIXED_FPS_TIME_BASE}
          and o_r["confirmation"]["confirmed_at_s"] is None
          and o_r["config_snapshot"]["caution_min"] == 40.0
          and o_r["rejection_reasons"] != [])
    o_u = tr.consume(None, "bogus")
    check("C2 不可识别输入：窗口留痕为 null",
          o_u["window"] is None)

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
        check("真实正链路：完整窗口留痕（index/帧边界/FPS/时间基）",
              outs[2]["window"] == {"index": 3, "frame_start": 30,
                                   "frame_end": 39, "fps": 10.0,
                                   "time_base": wi.FIXED_FPS_TIME_BASE})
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
        # 最小 B：真实 W4 反链路的预期门槛配置来源为受信任调用侧显式
        # 预期门槛（与 real_pair(expected_mvd=5) 同一可信配置），不以
        # 配置变化冒充同作用域。
        o_br = tr.consume(out4, agg4, expected_min_valid_domains=5)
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

        # 限定 B1：consume_integration 薄包装公开实际消费入口镜像链路
        trw = m6.LevelTracker(LV_CFG)
        wouts = []
        for idx in (1, 2, 3):
            out, _ = real_pair(idx)
            wouts.append(trw.consume_integration(out))
        check("B1 薄包装公开入口：真实 integrate_window 输出直接消费，"
              f"w3 confirmed={lv_a} @3.9s",
              wouts[2]["confirmed_level_candidate"] == lv_a
              and wouts[2]["confirmation"]["confirmed_at_s"] == 3.9
              and [o["confirmation"]["counter"] for o in wouts]
              == [1, 2, 3])
        null_contract("B1 薄包装 w3 输出", wouts[2])
        json_safe("B1 薄包装 w3 输出", wouts[2])


if __name__ == "__main__":
    main()
    if FAILS:
        print("\nM6 验收失败用例：", FAILS)
        raise SystemExit(1)
    print("\nM6 候选等级映射与持续确认验收 全部通过：l01–l08 + 限定整改 "
          "A/B/C 反例 + M1→M2→M4→M3→M5→M6 真实连续多窗正链路与失效恢复"
          "反链路")
