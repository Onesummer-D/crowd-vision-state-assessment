# -*- coding: utf-8 -*-
"""M5 候选综合评分模块验收测试（G01–G12 + M1→M2→M4→M3→M5 合成联调）。

链路均为**实际模块调用**（test_csi_window_integration 已验收夹具经
trusted_consume → integrate_window（M1→M2→M4→M3）→ csi_aggregate.
aggregate_candidate（M5）），反例在手拼/篡改**已验收真实输出**的基础上
构造，不依赖手拼最终聚合结果。覆盖授权裁定 §六 G01–G12：

G01 四域等权手算；G02 五域聚合及非关键域缺失权重重归一化；G03 关键域
缺失拒绝聚合；G04 有效域不足 4；G05 raw gate 可计算但 M3 参考无效致
最终资格不足；G06 D7 候选开关及 D2/D5/D8 非法参与反例；G07 真实 0/100
分、空集合、重复域；G08 布尔/NaN/Inf/超大整数/非法分值；G09 旧窗口、
错配集合、参考快照、伪造资格反例；G10 候选下限关闭与开启；G11 多触发、
阈值等号（≥）与最大下限选择；G12 机制 1 优先（异常证据不能绕过不可
聚合状态）。

出口断言：所有入口 csi=null、level=null、formal_scoring_permitted=
false、candidate_only=true；候选分值仅在 csi_base_candidate /
csi_adjusted_candidate 独立字段。
"""
import copy
import math
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "tests"))

import csi_rules as cr                       # noqa: E402
import csi_quality_gate as m4                # noqa: E402
import csi_aggregate as m5                   # noqa: E402
import test_csi_window_integration as tw     # noqa: E402  复用 #28 夹具

FAILS = []
REF_VERSION = tw.REF_VERSION


def check(name, cond, detail=""):
    if cond:
        print(f"[PASS] {name}")
    else:
        FAILS.append(name)
        print(f"[FAIL] {name} {detail}")


def expect_value_error(name, fn):
    try:
        fn()
    except ValueError:
        check(name, True)
    else:
        check(name, False, "未抛出 ValueError")


def tamper(out):
    return copy.deepcopy(out)


def expected_domain_score(domain, entry, refs):
    """独立手算各域归一化候选分值（仅消费 M3 输出 raw/快照成分与注入
    参考，用于与聚合结果对账；D4 采用已签认阶段参考偏离率口径）。"""
    if domain == "D3":
        comp = entry["snapshot"]["components"]
        w = entry["snapshot"]["weights"]
        return 100.0 * (w["N_stag"] * comp["N_stag"]["normalized"]
                        + w["growth_per_s"]
                        * comp["growth_per_s"]["normalized"])
    raw = entry["raw"]
    if domain == "D4":
        mu = refs["D4"]["mu"]
        return max(0.0, min(1.0, (mu - raw) / mu)) * 100.0
    b = refs["bounds"][domain]
    return max(0.0, min(1.0, (raw - b["low"]) / (b["high"] - b["low"]))) \
        * 100.0


def null_contract(name, out):
    check(f"{name}: csi/level 恒 null、formal=false、candidate_only",
          out.get("csi") is None and out.get("level") is None
          and out.get("formal_scoring_permitted") is False
          and out.get("candidate_only") is True)


def make_d6_context(joint, zone, identity):
    """D6 单向 corridor 准入上下文（与 #28 测试 C21 同构的合成证据，
    隔离标注，不得冒充真实会签/实际采集）。"""
    md_cfg = (joint.get("meta") or {}).get("main_direction_config") or {}
    return {"D6": {"zone_type": "corridor",
                   "main_direction": "configured_single",
                   "direction_admission": "single_main_direction",
                   "admission": {
                       "session_id": identity["session_id"],
                       "zone_id": zone,
                       "roi_version": identity["roi_version"],
                       "direction_version": md_cfg.get("versions", {})
                       .get(zone),
                       "direction_digest": tw.wi.direction_config_digest(
                           joint, zone),
                       "evidence": tw.SYNTHETIC_EVIDENCE}}}


def main():
    dets, trks = tw.scene_ab()
    with tempfile.TemporaryDirectory() as root:
        loaded1, joint1 = tw.build(root, dets, trks)
        refs = tw.make_references()

        def integ(references, allow_d7=False, gating_params=None):
            ident = tw.make_identity(joint1, "A", 2, references)
            return tw.integrate(joint1, loaded1, "A", 2, identity=ident,
                                references=references, allow_d7=allow_d7,
                                gating_params=gating_params,
                                domain_context=make_d6_context(
                                    joint1, "A", ident))

        out_a2 = integ(refs)
        check("夹具：A 区 W3 corridor 集成成功且候选资格就绪",
              out_a2["integration_state"] == "integrated"
              and out_a2["final_qualification"]["candidate_scoring_eligible"]
              and len(out_a2["V_score"]) == 4,
              str(out_a2["V_score"]))

        # ---- G01 四域等权手算 ------------------------------------------
        agg = m5.aggregate_candidate(out_a2)
        vs = out_a2["V_score"]
        expected = {d: expected_domain_score(
            d, out_a2["scores"]["scores"][d], refs) for d in vs}
        hand = sum(expected.values()) / len(vs)
        check("G01 四域等权手算：CSI_base = Σzᵢ/|V_score|，与独立手算一致",
              agg["aggregate_state"] == "aggregated"
              and abs(agg["csi_base_candidate"] - hand) < 1e-9
              and abs(agg["csi_adjusted_candidate"] - hand) < 1e-9
              and agg["denominator"] == len(vs)
              and [p["domain"] for p in agg["participants"]] == vs,
              f"agg={agg['csi_base_candidate']} hand={hand} V={vs}")
        check("G01 权重快照：等权 w=1，归一化 1/|V|，缺失域不参与分母",
              all(p["weight"] == 1 for p in agg["participants"])
              and all(abs(p["normalized_weight"] - 1.0 / len(vs)) < 1e-12
                      for p in agg["participants"])
              and len(agg["participants"]) == len(vs),
              str(agg["weights_snapshot"]))
        check("G01 保留：未舍入基础分值、同源窗口与参考配置快照、规则版本",
              agg["base_unrounded"] == agg["csi_base_candidate"]
              and agg["window"] == out_a2["window"]
              and agg["reference_config"] == out_a2["reference_config"]
              and agg["aggregation_rule_version"] == "csi-aggregate-v1")
        check("G01 机制2默认关闭：enabled=false、无触发、adjusted=base",
              agg["mechanism2"]["enabled"] is False
              and agg["mechanism2"]["triggers"] == []
              and agg["mechanism2"]["applied_floor"] is None)
        null_contract("G01", agg)

        # ---- G02 五域聚合 + 非关键域缺失权重重归一化 ---------------------
        out_a2_d7 = integ(refs, allow_d7=True)
        check("夹具：D7 候选入口开启后 V_score=5（含 D7）",
              out_a2_d7["integration_state"] == "integrated"
              and len(out_a2_d7["V_score"]) == 5
              and "D7" in out_a2_d7["V_score"],
              str(out_a2_d7["V_score"]))
        agg5 = m5.aggregate_candidate(out_a2_d7)
        vs5 = out_a2_d7["V_score"]
        hand5 = sum(expected_domain_score(
            d, out_a2_d7["scores"]["scores"][d], refs)
            for d in vs5) / len(vs5)
        check("G02 五域等权聚合与手算一致",
              agg5["aggregate_state"] == "aggregated"
              and abs(agg5["csi_base_candidate"] - hand5) < 1e-9
              and agg5["denominator"] == 5,
              f"{agg5['csi_base_candidate']} vs {hand5}")
        refs_nod7 = tw.make_references(d7=False)
        out_no_d7 = integ(refs_nod7, allow_d7=True)
        agg_nd = m5.aggregate_candidate(out_no_d7)
        vs_nd = out_no_d7["V_score"]
        check("G02 非关键域 D7 缺失后权重重归一化（1/4），仍 ≥4 聚合",
              out_no_d7["final_qualification"]["candidate_scoring_eligible"]
              and agg_nd["aggregate_state"] == "aggregated"
              and len(vs_nd) == 4
              and all(abs(p["normalized_weight"] - 0.25) < 1e-12
                      for p in agg_nd["participants"])
              and "D7" not in vs_nd,
              str(vs_nd))

        # ---- G03 关键域缺失，其他域充足也拒绝聚合 -----------------------
        refs_bad_d1 = copy.deepcopy(refs)
        refs_bad_d1["bounds"]["D1"] = {"low": 2.0, "high": 2.0,
                                       "unit": cr.DOMAIN_UNITS["D1"]}
        out_badd1 = integ(refs_bad_d1)
        check("G03 反例前提：raw gate 仍非故障（computable/partial，M4 "
              "原始有效集合不变）",
              out_badd1["raw_gate_state"] in ("computable", "partial"),
              str(out_badd1["raw_gate_state"]))
        agg_bd = m5.aggregate_candidate(out_badd1)
        check("G03 关键域 D1 缺失（参考倒置）→ 拒绝聚合，机制 1 优先",
              agg_bd["aggregate_state"] == "not_aggregated"
              and agg_bd["csi_base_candidate"] is None
              and agg_bd["csi_adjusted_candidate"] is None
              and any("critical_domain_missing" in r
                      for r in agg_bd["not_aggregated_reasons"]),
              str(agg_bd["not_aggregated_reasons"]))
        null_contract("G03", agg_bd)
        # G03 补充（限定 B3）：D7 五域下关键 D1 归一化失效，剩余四域
        # 充足仍必须拒绝（真正隔离关键缺失，不依赖数量不足）
        out_5d_bad1 = integ(refs_bad_d1, allow_d7=True)
        check("G03 反例前提：D7 开启后 D1 失效仍有四域有效",
              len(out_5d_bad1["V_score"]) == 4
              and "D1" not in out_5d_bad1["V_score"],
              str(out_5d_bad1["V_score"]))
        agg_5b = m5.aggregate_candidate(out_5d_bad1)
        check("G03b 五域下关键 D1 缺失、剩余四域仍 ≥4 → 仍拒绝聚合",
              agg_5b["aggregate_state"] == "not_aggregated"
              and any("critical_domain_missing" in r
                      for r in agg_5b["not_aggregated_reasons"])
              and agg_5b["csi_base_candidate"] is None,
              str(agg_5b["not_aggregated_reasons"]))

        # ---- G04 有效域不足 4 -------------------------------------------
        refs_bad2 = copy.deepcopy(refs_bad_d1)
        refs_bad2["bounds"]["D6"] = {"low": 1.0, "high": 1.0,
                                     "unit": cr.DOMAIN_UNITS["D6"]}
        out_bad2 = integ(refs_bad2)
        agg_b2 = m5.aggregate_candidate(out_bad2)
        check("G04 有效域不足 4（D1/D6 参考非法，|V_score|=2）→ 拒绝聚合",
              agg_b2["aggregate_state"] == "not_aggregated"
              and any("insufficient_valid_domains" in r
                      for r in agg_b2["not_aggregated_reasons"]),
              str(agg_b2["not_aggregated_reasons"]))

        # ---- G05 raw computable 但 M3 参考无效 → 最终资格不足 -----------
        refs_bad_d4 = copy.deepcopy(refs)
        refs_bad_d4["D4"] = dict(refs_bad_d4["D4"], mu=0.0)
        out_badd4 = integ(refs_bad_d4)
        agg_b4 = m5.aggregate_candidate(out_badd4)
        check("G05 raw computable + D4 参考无效 → |V_score|=3 <4，拒绝聚合"
              "（不得仅凭 raw_gate_state 聚合）",
              out_badd4["raw_gate_state"] in ("computable", "partial")
              and out_badd4["final_qualification"][
                  "candidate_scoring_eligible"] is False
              and agg_b4["aggregate_state"] == "not_aggregated"
              and agg_b4["csi_base_candidate"] is None,
              str(agg_b4["not_aggregated_reasons"]))

        # ---- G06 D7 开关 + D2/D5/D8 非法参与反例 ------------------------
        check("G06 默认入口 D7 不参与（仅显式候选入口获得资格）",
              "D7" not in out_a2["V_score"])
        t = tamper(out_a2)
        t["V_score"] = t["V_score"] + ["D2"]
        t["scores"]["V_score"] = list(t["V_score"])
        r = m5.aggregate_candidate(t)
        check("G06 篡改注入 pending 域 D2 → 结构化拒绝",
              r["aggregate_state"] == "not_aggregated")
        t = tamper(out_a2)
        t["V_score"] = t["V_score"] + ["D8"]
        t["scores"]["V_score"] = list(t["V_score"])
        r = m5.aggregate_candidate(t)
        check("G06 篡改注入诊断域 D8 → 结构化拒绝",
              r["aggregate_state"] == "not_aggregated")
        t = tamper(out_a2)
        t["V_score"] = ["D5"] + t["V_score"]
        t["scores"]["V_score"] = list(t["V_score"])
        r = m5.aggregate_candidate(t)
        check("G06 篡改注入 pending 域 D5 → 结构化拒绝",
              r["aggregate_state"] == "not_aggregated")

        # ---- G07 真实 0/100 分、空集合、重复域 --------------------------
        check("G07 真实 0 分参与聚合（D6 逆向比例 0 → 0.0，不按缺失剔除）",
              "D6" in vs
              and out_a2["scores"]["scores"]["D6"]["score"] == 0.0
              and any(p["domain"] == "D6" and p["score"] == 0.0
                      for p in agg["participants"]))
        refs_sat = copy.deepcopy(refs)
        refs_sat["bounds"]["D1"] = {"low": 0.0, "high": 0.05,
                                    "unit": cr.DOMAIN_UNITS["D1"]}
        out_sat = integ(refs_sat)
        agg_sat = m5.aggregate_candidate(out_sat)
        check("G07 真实 100 分参与聚合（D1 越上界饱和 → 100.0）",
              out_sat["scores"]["scores"]["D1"]["score"] == 100.0
              and agg_sat["aggregate_state"] == "aggregated"
              and any(p["domain"] == "D1" and p["score"] == 100.0
                      for p in agg_sat["participants"]),
              str(out_sat["scores"]["scores"]["D1"]["score"]))
        t = tamper(out_a2)
        t["V_score"] = []
        t["scores"]["V_score"] = []
        r = m5.aggregate_candidate(t)
        check("G07 空 V_score 集合 → 拒绝聚合（有效域不足）",
              r["aggregate_state"] == "not_aggregated"
              and any("insufficient_valid_domains" in x
                      for x in r["not_aggregated_reasons"]))
        t = tamper(out_a2)
        t["V_score"] = t["V_score"] + [t["V_score"][0]]
        t["scores"]["V_score"] = list(t["V_score"])
        r = m5.aggregate_candidate(t)
        check("G07 重复域（V_score 内）→ 结构化拒绝",
              r["aggregate_state"] == "not_aggregated")

        # ---- G08 布尔/NaN/Inf/超大整数/越界分值 --------------------------
        for label, bad in (("布尔", True), ("NaN", float("nan")),
                           ("Inf", float("inf")), ("超大整数", 10 ** 400),
                           ("越界 100.1", 100.1), ("负值 -0.1", -0.1)):
            t = tamper(out_a2)
            t["scores"]["scores"]["D1"]["score"] = bad
            r = m5.aggregate_candidate(t)
            check(f"G08 篡改分值 {label} → 严格拒绝，不聚合",
                  r["aggregate_state"] == "not_aggregated"
                  and any("score[D1]_invalid" in x
                          for x in r["not_aggregated_reasons"]),
                  str(r["not_aggregated_reasons"]))

        # ---- G09 旧窗口/错配集合/参考快照/伪造资格 -----------------------
        t = tamper(out_a2)
        t["window"]["index"] = 1
        r = m5.aggregate_candidate(t)
        check("G09 旧窗口（window.index 与身份回声不符）→ 拒绝",
              r["aggregate_state"] == "not_aggregated"
              and any("window_echo_mismatch" in x
                      for x in r["not_aggregated_reasons"]),
              str(r["not_aggregated_reasons"]))
        t = tamper(out_a2)
        t["scores"]["V_score"] = [d for d in t["scores"]["V_score"]
                                  if d != "D6"]
        r = m5.aggregate_candidate(t)
        check("G09 错配集合（scores.V_score 与顶层 V_score 不一致）→ 拒绝",
              r["aggregate_state"] == "not_aggregated"
              and any("scores_v_score_mismatch" in x
                      for x in r["not_aggregated_reasons"]))
        t = tamper(out_a2)
        t["scores"]["scores"]["D1"]["snapshot"]["reference_config_version"] = \
            "forged-ref-v9"
        r = m5.aggregate_candidate(t)
        check("G09 错配参考快照（归一化快照版本被替换）→ 拒绝",
              r["aggregate_state"] == "not_aggregated"
              and any("snapshot_version_mismatch" in x
                      for x in r["not_aggregated_reasons"]))
        t = tamper(out_bad2)     # 本不满足资格的输出
        t["final_qualification"]["candidate_scoring_eligible"] = True
        r = m5.aggregate_candidate(t)
        check("G09 伪造资格（自报 eligible=True 与同源重算矛盾）→ 拒绝",
              r["aggregate_state"] == "not_aggregated"
              and any("final_qualification_forged" in x
                      for x in r["not_aggregated_reasons"]),
              str(r["not_aggregated_reasons"]))
        t = tamper(out_a2)
        t["final_qualification"]["min_valid_domains"] = 5
        r = m5.aggregate_candidate(t)
        check("G09 抬高 min_valid_domains 至 5 → |V_score|=4 不足，拒绝"
              "（沿用共享配置，不接受调用方临时抬价）",
              r["aggregate_state"] == "not_aggregated")

        # ---- 限定 B3：同源交叉对账独立反例（每项仅改一个条件，正对照
        # 为 out_a2 / agg 已聚合成功）------------------------------------
        t = tamper(out_a2)
        t["critical"] = t["critical"] + ["D4"]
        r = m5.aggregate_candidate(t)
        check("B3a 顶层 critical 被篡改（实际 gating.critical 未变）→ "
              "gating 对账拒绝",
              r["aggregate_state"] == "not_aggregated"
              and any("gating_critical_mismatch" in x
                      for x in r["not_aggregated_reasons"]),
              str(r["not_aggregated_reasons"]))
        t = tamper(out_a2)
        t["gating"]["output_state"] = "fault"
        r = m5.aggregate_candidate(t)
        check("B3b 实际 gating 状态被替换为 fault → 对账拒绝",
              r["aggregate_state"] == "not_aggregated"
              and any("gating_state_mismatch" in x
                      for x in r["not_aggregated_reasons"]))
        t = tamper(out_a2)
        t["identity_echo"]["identity"]["window"]["frame_end"] = 28
        r = m5.aggregate_candidate(t)
        check("B3c 嵌套身份完整窗口帧边界错配（frame_end 被改）→ 拒绝",
              r["aggregate_state"] == "not_aggregated"
              and any("identity_window_mismatch" in x
                      for x in r["not_aggregated_reasons"]),
              str(r["not_aggregated_reasons"]))
        t = tamper(out_a2)
        t["identity_echo"]["identity"]["reference_config_digest"] = "f" * 64
        r = m5.aggregate_candidate(t)
        check("B3d 嵌套身份参考内容摘要错配（同版本不同摘要）→ 拒绝",
              r["aggregate_state"] == "not_aggregated"
              and any("identity_ref_digest_mismatch" in x
                      for x in r["not_aggregated_reasons"]))
        t = tamper(out_a2)
        # 模拟跨进程 JSON 往返后的单点篡改：先解除上游同进程对象共享
        t["scores"]["normalization_snapshot"]["D1"] = copy.deepcopy(
            t["scores"]["normalization_snapshot"]["D1"])
        t["scores"]["normalization_snapshot"]["D1"]["reference_bounds"][
            "low"] = 0.0    # 同版本但快照内容被改
        r = m5.aggregate_candidate(t)
        check("B3e 同版本但 normalization_snapshot 内容不同 → 快照冲突拒绝",
              r["aggregate_state"] == "not_aggregated"
              and any("snapshot_conflict" in x
                      for x in r["not_aggregated_reasons"]),
              str(r["not_aggregated_reasons"]))
        t = tamper(out_a2)
        t["scores"]["scores"]["D1"]["score"] = 1.0    # 0–100 内但与
        # normalized=0.0 不一致
        r = m5.aggregate_candidate(t)
        check("B3f 分值仍在 0–100 但与 normalized 不一致 → 拒绝",
              r["aggregate_state"] == "not_aggregated"
              and any("normalized_conflict" in x
                      for x in r["not_aggregated_reasons"]),
              str(r["not_aggregated_reasons"]))
        t = tamper(out_a2_d7)
        t["d7_online"] = None
        r = m5.aggregate_candidate(t)
        check("B3g D7 参与但实际候选在线证据被移除 → 拒绝（正对照 G02 "
              "五域聚合成功）",
              r["aggregate_state"] == "not_aggregated"
              and any("d7_evidence_invalid" in x
                      for x in r["not_aggregated_reasons"]),
              str(r["not_aggregated_reasons"]))
        t = tamper(out_a2)
        t["final_qualification"]["min_valid_domains"] = 3
        r = m5.aggregate_candidate(t)
        check("B3h 共享门槛被压低为 3（低于候选硬性下限）→ 拒绝",
              r["aggregate_state"] == "not_aggregated"
              and any("min_valid_domains_invalid" in x
                      for x in r["not_aggregated_reasons"]))
        r = m5.aggregate_candidate(out_a2, expected_min_valid_domains=5)
        check("B3h 受信任调用侧预期门槛 5 与实际留痕 4 不符 → 拒绝；"
              "默认门槛 4 正对照通过",
              r["aggregate_state"] == "not_aggregated"
              and any("min_valid_domains_unexpected" in x
                      for x in r["not_aggregated_reasons"])
              and agg["aggregate_state"] == "aggregated",
              str(r["not_aggregated_reasons"]))
        expect_value_error("B3h 预期门槛低于候选硬性下限 4 → 拒绝",
                           lambda: m5.aggregate_candidate(
                               out_a2, expected_min_valid_domains=3))

        # ---- 限定 B 最小收尾 ---------------------------------------------
        t = tamper(out_a2)
        t["scores"]["output_state"] = "computable"    # 顶层实为 partial
        r = m5.aggregate_candidate(t)
        check("B1a M3 output_state 与顶层错配（单条件，正对照 G01 通过）"
              " → 拒绝",
              r["aggregate_state"] == "not_aggregated"
              and any("m3_output_state_mismatch" in x
                      for x in r["not_aggregated_reasons"]),
              str(r["not_aggregated_reasons"]))
        t = tamper(out_a2)
        t["scores"]["applicable"] = [d for d in t["scores"]["applicable"]
                                     if d != "D4"]
        r = m5.aggregate_candidate(t)
        check("B1b M3 applicable 与顶层错配（单条件）→ 拒绝",
              r["aggregate_state"] == "not_aggregated"
              and any("m3_applicable_mismatch" in x
                      for x in r["not_aggregated_reasons"]))
        t = tamper(out_a2)
        t["scores"]["scores"]["D1"]["domain"] = "D9"
        r = m5.aggregate_candidate(t)
        check("B1c 逐域评分记录 domain 与实际域编号不一致 → 拒绝",
              r["aggregate_state"] == "not_aggregated"
              and any("score[D1]_domain_mismatch" in x
                      for x in r["not_aggregated_reasons"]))
        t = tamper(out_a2)
        t["final_qualification"]["reasons"] = ["forged_reason"]
        r = m5.aggregate_candidate(t)
        check("B2a eligible=True 但 reasons 非空（布尔与原因矛盾）→ 拒绝",
              r["aggregate_state"] == "not_aggregated"
              and any("final_qualification_contradiction" in x
                      for x in r["not_aggregated_reasons"]))
        t = tamper(out_badd1)
        t["final_qualification"]["reasons"] = []
        r = m5.aggregate_candidate(t)
        check("B2b eligible=False 但无明确不可评估原因 → 拒绝",
              r["aggregate_state"] == "not_aggregated"
              and any("final_qualification_contradiction" in x
                      for x in r["not_aggregated_reasons"]))
        t = tamper(out_a2_d7)
        t["d7_online"]["quality_state"] = "insufficient_samples"
        r = m5.aggregate_candidate(t)
        check("B3a D7 证据 quality_state 非 ok（正对照 G02 五域通过）→ 拒绝",
              r["aggregate_state"] == "not_aggregated"
              and any("d7_evidence_invalid" in x
                      for x in r["not_aggregated_reasons"]))
        t = tamper(out_a2_d7)
        t["d7_online"]["candidate_only"] = False
        r = m5.aggregate_candidate(t)
        check("B3b D7 证据 candidate_only=False → 拒绝",
              r["aggregate_state"] == "not_aggregated"
              and any("d7_evidence_invalid" in x
                      for x in r["not_aggregated_reasons"]))
        out5 = integ(refs, allow_d7=True,
                     gating_params={"min_valid_domains": 5})
        agg5e = m5.aggregate_candidate(out5, expected_min_valid_domains=5)
        check("B3c 共享门槛 5 合法五域正例（既有夹具显式 gating_params "
              "提高至 5，不改上游合同）",
              out5["final_qualification"]["candidate_scoring_eligible"] is True
              and out5["final_qualification"]["min_valid_domains"] == 5
              and len(out5["V_score"]) == 5
              and agg5e["aggregate_state"] == "aggregated",
              str(out5["final_qualification"]))
        r = m5.aggregate_candidate(out5)    # 默认预期 4 与留痕 5 不符
        check("B3c 预期门槛默认 4 与合法留痕 5 不符 → 对账拒绝（须显式预"
              "期 5，可复现）",
              r["aggregate_state"] == "not_aggregated"
              and any("min_valid_domains_unexpected" in x
                      for x in r["not_aggregated_reasons"]))

        # ---- G10 候选下限关闭与开启（限定 A：仅实际关键域 D1/D6 可触
        # 发；非关键域 D4 候选线标注不适用、不得触发）--------------------
        check("夹具前提：corridor bottleneck=false 实际关键域为 D1/D6，"
              "D4 非关键",
              set(out_a2["critical"]) == {"D1", "D6"},
              str(out_a2["critical"]))
        FLOORS_V = {"candidate_test_labeled": True,
                    "config_version": "m5-floor-test-v1",
                    "floors": {"D6": {"trigger_normalized_min": 0.0,
                                      "floor": 55.0},
                               "D4": {"trigger_normalized_min": 80.0,
                                      "floor": 90.0}}}
        agg_off = m5.aggregate_candidate(out_a2, mech2_floors=None)
        check("G10 下限关闭（默认）：adjusted = base，enabled=false",
              agg_off["mechanism2"]["enabled"] is False
              and agg_off["csi_adjusted_candidate"]
              == agg_off["csi_base_candidate"])
        agg_on = m5.aggregate_candidate(out_a2, mech2_floors=FLOORS_V)
        check("G10 下限开启：关键域 D6=0 ≥ 触发线 0（等号语义 ≥）触发，"
              "下限 55 生效；非关键域 D4=80 达线但不允许触发（标注不适"
              "用），原始/归一化证据独立记录",
              agg_on["mechanism2"]["enabled"] is True
              and agg_on["mechanism2"]["config_version"]
              == "m5-floor-test-v1"
              and [t["domain"] for t in agg_on["mechanism2"]["triggers"]]
              == ["D6"]
              and agg_on["mechanism2"]["triggers"][0]["equality"] == ">="
              and agg_on["mechanism2"]["triggers"][0]["raw_value"]
              == out_a2["scores"]["scores"]["D6"]["raw"]
              and agg_on["mechanism2"]["applied_floor"] == 55.0
              and agg_on["mechanism2"]["constraint_applied"] is True
              and agg_on["csi_adjusted_candidate"] == max(
                  agg_on["csi_base_candidate"], 55.0)
              and [x["domain"] for x in agg_on["mechanism2"]
                   ["not_applicable"]] == ["D4"]
              and agg_on["mechanism2"]["config_snapshot"]["lines"]["D4"]
              ["result"] == "not_applicable_non_critical"
              and agg_on["mechanism2"]["config_snapshot"]["lines"]["D6"]
              ["result"] == "triggered",
              str(agg_on["mechanism2"]))
        expect_value_error("G10 未标注合成候选测试（labeled 缺失）→ 拒绝",
                           lambda: m5.aggregate_candidate(
                               out_a2,
                               mech2_floors={"config_version": "x",
                                             "floors": {"D6": {
                                                 "trigger_normalized_min": 0,
                                                 "floor": 55}}}))
        expect_value_error("G10 含 D8 诊断域下限 → 拒绝",
                           lambda: m5.aggregate_candidate(
                               out_a2,
                               mech2_floors={"candidate_test_labeled": True,
                                             "config_version": "x",
                                             "floors": {"D8": {
                                                 "trigger_normalized_min": 1,
                                                 "floor": 1}}}))
        expect_value_error("G10 含 D2/D5 pending 域下限 → 拒绝",
                           lambda: m5.aggregate_candidate(
                               out_a2,
                               mech2_floors={"candidate_test_labeled": True,
                                             "config_version": "x",
                                             "floors": {"D5": {
                                                 "trigger_normalized_min": 1,
                                                 "floor": 1}}}))
        expect_value_error("G10 下限配置缺版本留痕 → 拒绝",
                           lambda: m5.aggregate_candidate(
                               out_a2,
                               mech2_floors={"candidate_test_labeled": True,
                                             "floors": {"D6": {
                                                 "trigger_normalized_min": 0,
                                                 "floor": 55}}}))

        # ---- G11 多触发、阈值等号、最大下限选择（实际关键域 D1/D6）------
        FLOORS_2 = {"candidate_test_labeled": True,
                    "config_version": "m5-floor-test-v2",
                    "floors": {"D1": {"trigger_normalized_min": 0.0,
                                      "floor": 40.0},
                               "D6": {"trigger_normalized_min": 0.0,
                                      "floor": 55.0},
                               "D3": {"trigger_normalized_min": 99.9,
                                      "floor": 99.0}}}
        agg_m = m5.aggregate_candidate(out_a2, mech2_floors=FLOORS_2)
        doms = {t_["domain"] for t_ in agg_m["mechanism2"]["triggers"]}
        check("G11 多触发全部记录（关键域 D1≥0、D6≥0 触发，等号 ≥ 生效，"
              "取最大适用下限 55）；D3 未达线记录 not_triggered",
              agg_m["aggregate_state"] == "aggregated"
              and doms == {"D1", "D6"}
              and len(agg_m["mechanism2"]["triggers"]) == 2
              and agg_m["mechanism2"]["applied_floor"] == 55.0
              and agg_m["mechanism2"]["config_snapshot"]["lines"]["D3"]
              ["result"] == "not_applicable_non_critical"
              and agg_m["csi_adjusted_candidate"] == max(
                  agg_m["csi_base_candidate"], 55.0),
              str(agg_m["mechanism2"]["triggers"]))
        agg_nt = m5.aggregate_candidate(out_a2, mech2_floors={
            "candidate_test_labeled": True,
            "config_version": "m5-floor-test-v3",
            "floors": {"D1": {"trigger_normalized_min": 99.9,
                              "floor": 1.0}}})
        check("G11 关键域未达线记录 not_triggered，不应用约束，adjusted="
              "base",
              agg_nt["mechanism2"]["config_snapshot"]["lines"]["D1"]
              ["result"] == "not_triggered"
              and agg_nt["mechanism2"]["triggers"] == []
              and agg_nt["mechanism2"]["constraint_applied"] is False
              and agg_nt["csi_adjusted_candidate"]
              == agg_nt["csi_base_candidate"])
        check("G11 基础与约束后分值分别保留",
              agg_m["csi_base_candidate"] is not None
              and agg_m["csi_adjusted_candidate"]
              >= agg_m["csi_base_candidate"])
        null_contract("G11", agg_m)

        # ---- G12 机制 1 优先：异常证据不能绕过不可聚合状态 --------------
        agg_f = m5.aggregate_candidate(out_badd1, mech2_floors=FLOORS_V)
        check("G12 关键域缺失 + 候选下限已配置 → 仍不聚合（机制 1 优先，"
              "异常证据不得绕过不可评估状态）",
              agg_f["aggregate_state"] == "not_aggregated"
              and agg_f["csi_base_candidate"] is None
              and agg_f["csi_adjusted_candidate"] is None
              and any("critical_domain_missing" in x
                      for x in agg_f["not_aggregated_reasons"]),
              str(agg_f["not_aggregated_reasons"]))

        # ---- 结构健壮性/出口边界 ------------------------------------------
        r = m5.aggregate_candidate(None)
        check("非字典输入 → 结构化 not_aggregated，不崩溃",
              r["aggregate_state"] == "not_aggregated")
        t = tamper(out_a2)
        t["csi"] = 55.0
        r = m5.aggregate_candidate(t)
        check("正式字段被污染（csi 非 None）→ 拒绝消费",
              r["aggregate_state"] == "not_aggregated")
        check("既有 M4 证据透传：机制 3 不产生新提示，仅保留既有证据",
              isinstance(agg["existing_evidence"], dict)
              and "note" in agg["existing_evidence"]
              and agg["m6_m7_pending"])
        check("等权方案未变：聚合规则版本与申报书 Σ(wᵢzᵢ)/Σwᵢ 一致",
              agg["aggregation_rule_version"] == "csi-aggregate-v1")

        # ---- 限定 C：解释性快照留痕 --------------------------------------
        import json
        ser_ok = True
        try:
            json.dumps(agg, allow_nan=False)
            json.dumps(agg_m, allow_nan=False)
        except ValueError:
            ser_ok = False
        check("C1 成功输出可 JSON allow_nan=False 序列化",
              ser_ok and agg["aggregate_state"] == "aggregated")
        d3p = next((p for p in agg["participants"] if p["domain"] == "D3"),
                   None)
        check("C2 参与域保留实际归一化快照；D3 两成分原始值/单位/归一化"
              "结果/域内权重独立留痕",
              all(isinstance(p.get("snapshot"), dict)
                  for p in agg["participants"])
              and d3p is not None
              and set(d3p["components"]) == {"N_stag", "growth_per_s"}
              and all(k in d3p["components"]["N_stag"]
                      for k in ("raw", "unit", "normalized", "weight")),
              str(d3p and d3p.get("components")))
        check("C3 完整候选下限配置快照（版本/合成测试标记/未触发线状态）"
              "与关键域、最终资格、规则版本、同源窗口与参考身份留痕",
              agg_m["mechanism2"]["config_snapshot"]["config_version"]
              == "m5-floor-test-v2"
              and agg_m["mechanism2"]["config_snapshot"]
              ["candidate_test_labeled"] is True
              and set(agg_m["mechanism2"]["config_snapshot"]["lines"])
              == {"D1", "D6", "D3"}
              and agg_m["critical"] == out_a2["critical"]
              and agg_m["final_qualification"]
              == out_a2["final_qualification"]
              and agg_m["integration_version"]
              == out_a2["integration_version"]
              and agg_m["rules_config_version"]
              == out_a2["rules_config_version"]
              and agg_m["window"] == out_a2["window"]
              and agg_m["reference_config"] == out_a2["reference_config"])
        snap_before = copy.deepcopy(out_a2["scores"]["scores"]["D1"]
                                    ["snapshot"])
        _ = agg["participants"][0]["snapshot"].update({"tamper": 1})
        check("C4 深拷贝隔离：修改聚合结果快照不反向影响上游输入",
              out_a2["scores"]["scores"]["D1"]["snapshot"] == snap_before
              and "tamper" not in out_a2["scores"]["scores"]["D1"]
              ["snapshot"])
        agg_f2 = m5.aggregate_candidate(out_badd1, mech2_floors=FLOORS_V)
        check("C5 不可聚合时保留下限启用状态与完整配置快照，但不评估触"
              "发、不声称已应用约束、不产生候选分值",
              agg_f2["aggregate_state"] == "not_aggregated"
              and agg_f2["csi_base_candidate"] is None
              and agg_f2["csi_adjusted_candidate"] is None
              and agg_f2["mechanism2"]["enabled"] is True
              and agg_f2["mechanism2"]["constraint_applied"] is False
              and agg_f2["mechanism2"]["triggers"] == []
              and set(agg_f2["mechanism2"]["config_snapshot"]["lines"])
              == {"D6", "D4"}
              and all(v["result"] == "not_evaluated_not_aggregated"
                      for v in agg_f2["mechanism2"]["config_snapshot"]
                      ["lines"].values()),
              str(agg_f2["mechanism2"]["config_snapshot"]))
        polluted = m5._finalize_json_safe({"x": float("nan")})
        check("C6 出口守卫：含 NaN 的输出被替换为安全 not_aggregated，"
              "不转发污染内容",
              polluted["aggregate_state"] == "not_aggregated"
              and any("output_not_serializable" in x
                      for x in polluted["not_aggregated_reasons"]))
        # ---- 限定 C 最小收尾：C1 raw 深拷贝双向独立 ----------------------
        d3p2 = next(p for p in agg["participants"] if p["domain"] == "D3")
        upstream_n = out_a2["scores"]["scores"]["D3"]["raw"]["N_stag"]
        d3p2["raw"]["N_stag"] = 9999
        check("C1a 修改聚合结果 D3.raw 不影响上游输入",
              out_a2["scores"]["scores"]["D3"]["raw"]["N_stag"]
              == upstream_n and upstream_n != 9999)
        agg2 = m5.aggregate_candidate(out_a2)
        d3q = next(p for p in agg2["participants"] if p["domain"] == "D3")
        out_a2["scores"]["scores"]["D3"]["raw"]["N_stag"] = 7777
        check("C1b 聚合后修改上游 D3.raw 不影响既有聚合结果（双向独立）",
              d3q["raw"]["N_stag"] == upstream_n
              and upstream_n != 7777)
        out_a2["scores"]["scores"]["D3"]["raw"]["N_stag"] = upstream_n
        # ---- 限定 C2：density_hint 只读深拷贝透传 ------------------------
        # 提示必须由**实际 M4 入口**产出。共享集成场景内 D6 恒 valid
        # （min_samples/coverage_min 由统一窗口配置冻结，gating_params
        # 不得覆盖），真实集成输出内无法并发"有效高密度 ∧ 关键缺失"；
        # 故按 docs 级 M4 用例 m4-12 同构夹具调用实际 evaluate_gating
        # 产出提示（不修改 M4、不手拼提示字典），再拼接进真实集成输出
        # 的深拷贝，构造 gate/顶层结构矛盾场景验证不可聚合时透传。
        app_hint = {"applicable": ["D1", "D2", "D3", "D4", "D5", "D7"],
                    "critical": ["D1", "D3"], "config_not_ready": []}
        states_hint = {
            "D1": {"status": "valid", "reason": None, "value": 5.0,
                   "scoring_eligible": True},
            "D2": {"status": "valid", "reason": None, "value": 1.0,
                   "scoring_eligible": True},
            "D3": {"status": "missing", "reason": "tracks_insufficient",
                   "value": None, "scoring_eligible": False},
            "D4": {"status": "valid", "reason": None, "value": 1.0,
                   "scoring_eligible": True},
            "D5": {"status": "valid", "reason": None, "value": 1.0,
                   "scoring_eligible": True},
            "D6": {"status": "valid", "reason": None, "value": 1.0,
                   "scoring_eligible": True},
            "D7": {"status": "valid", "reason": None, "value": 1.0,
                   "scoring_eligible": True}}
        gp_hint = {"coverage_min": 0.8, "min_valid_domains": 4,
                   "min_samples": 5, "mech2_candidate_lines": {},
                   "high_density_threshold": 4.0,
                   "candidate_test_labeled": True}
        gating_hint = m4.evaluate_gating(app_hint, states_hint, gp_hint)
        check("C2 前提：实际 M4 入口在关键缺失 ∧ 有效高密度并发下直接"
              "产出 density_hint（m4-12 同构，不修改 M4）",
              gating_hint.get("output_state") == "unavailable"
              and gating_hint.get("reason") == "critical_domain_not_valid"
              and (gating_hint.get("trigger_evidence") or {})
              .get("mechanism3", {}).get("fired") is True
              and bool(gating_hint.get("density_hint")),
              str((gating_hint.get("output_state"),
                   gating_hint.get("reason"),
                   gating_hint.get("density_hint"))))
        out_hint = integ(copy.deepcopy(refs))
        out_hint["gating"] = gating_hint
        agg_h = m5.aggregate_candidate(out_hint)
        check("C2 不可聚合（gate 与顶层/积分结构矛盾 → 结构化拒绝）时仍"
              "保留既有 density_hint 只读透传，CSI/level 与候选分值保持"
              " null",
              agg_h["aggregate_state"] == "not_aggregated"
              and agg_h["existing_evidence"]["density_hint"]
              == gating_hint["density_hint"]
              and agg_h["csi"] is None and agg_h["level"] is None
              and agg_h["csi_base_candidate"] is None
              and agg_h["csi_adjusted_candidate"] is None,
              str((agg_h.get("aggregate_state"),
                   agg_h.get("not_aggregated_reasons"),
                   agg_h.get("existing_evidence"))))
        agg_h["existing_evidence"]["density_hint"]["tamper"] = 1
        check("C2 density_hint 深拷贝隔离（修改透传结果不影响上游）",
              "tamper" not in gating_hint["density_hint"])
        # ---- 限定 C3：公开入口污染守卫 -----------------------------------
        t = tamper(out_a2)
        t["gating"]["trigger_evidence"]["mechanism3"] = {
            "metric": float("nan")}
        r = m5.aggregate_candidate(t)
        check("C3 经公开 aggregate_candidate 入口注入污染证据（NaN 机制 3"
              "证据）→ 出口守卫拒绝转发，安全 not_aggregated",
              r["aggregate_state"] == "not_aggregated"
              and any("output_not_serializable" in x
                      for x in r["not_aggregated_reasons"]),
              str(r["not_aggregated_reasons"]))

    print(f"\nM5 候选综合评分验收 {'全部通过' if not FAILS else '失败'}："
          "G01–G12 + 合成联调（实际 M1→M2→M4→M3→M5 链路）")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
