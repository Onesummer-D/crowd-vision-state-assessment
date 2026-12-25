# -*- coding: utf-8 -*-
"""M7-P1 可解释候选结果输出专项验收（handoff v3.36 授权，rq2/csi-explain-v1）。

目的：经**实际生产入口**（csi_explain.ExplainContext.consume：trusted_consume
→ integrate_window → aggregate_candidate → LevelTracker.consume → M7 只读
组装）完成原始拆分规定的 e01–e04 与授权书 §八 12 项重点覆盖：

- e01 全维基准输出与手算一致（B 场景四域手算：D1=50、D3=60.0、D4=60、
  D6≈33.33 → base=50.833325 未舍入，显式容差口径）；
- e02 缺失域及三层原因链完整（A1 region_purpose_unconfigured /
  A2 insufficient_samples / D3 成分级 missing）；
- e03 实际 JSON Schema 验证通过（标准 jsonschema 验证器，非法载荷拒绝：
  缺必填、非法枚举、类型错误、未知字段、正式字段非 null、
  formal_scoring_permitted=true）；
- e04 机制 2/3 触发证据定位正确（多触发最大适用下限 65、非关键域明确
  不适用、M4 严格 > 与 M5 ≥ 语义分离如实留痕、机制 3 fired/hint/
  human_review 三层分列）。

重点覆盖（授权书 §八）：B 场景 D3=60/base=50.833325；A1/A2 同源关键
缺失与独立提示；B 仅 fired、无 density_hint 的即时提示；B 无触发对照
与 B2 保守策略；C1–C10 原有反例；D3 缺成分及多触发最大下限；D7 默认
与显式候选接线；本窗口末帧缺失、空观测、真实零值；错配身份、篡改快照、
非法配置及非有限值；连续三窗确认、幂等、间断失效及恢复；同版本不同
静态配置不得跨用跟踪器；正式字段、未知字段、非法 Schema 与候选扩展
边界。

全部链路为实际模块调用（合成夹具经 trusted_consume 真实构造），禁止手拼
成功结果替代真实生产调用链；手拼仅用于**负例**（篡改/拼接证据核验）。

**合成证据隔离声明**：全部区域配置、参考界、候选阈值线（密度候选线 /
机制 2 下限 / M6 等级配置）均为合成测试夹具（candidate_test_labeled
显式标注），仅驱动候选链路验收，**不冒充真实会签或实际采集结果**；
40/70、N=3、最少有效域 4 及测试密度候选线（0.05）均未冻结。

用法（仓库根目录）：
    python code/tests/test_csi_explain.py
"""
import copy
import json
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "tests"))

import jsonschema                            # noqa: E402  测试专用依赖（CI 固定版本安装）
import csi_inmv as m3                        # noqa: E402
import csi_explain as m7                     # noqa: E402
import csi_window_integration as wi          # noqa: E402
import csi_aggregate as m5                   # noqa: E402
import csi_level as m6                       # noqa: E402
import test_csi_explain_checkpoint as ck       # noqa: E402  复用 P0/P0.5 夹具
import test_csi_window_integration as tw     # noqa: E402  #28 夹具
import test_csi_m1_m2_m4_wiring as wiring    # noqa: E402  目录构造

FAILS = []
SCHEMA = json.loads((REPO / "schemas" / "csi_result.schema.json")
                    .read_text(encoding="utf-8"))
GEN = 1766000000          # 合成固定 Unix 生成时间（非真实时钟语义）
GP_M3 = {"high_density_threshold": ck.HDT, "candidate_test_labeled": True}
DIMS = ("D1", "D2", "D3", "D4", "D5", "D6", "D7")


def check(name, cond, detail=""):
    if cond:
        print(f"[PASS] {name}")
    else:
        FAILS.append(name)
        print(f"[FAIL] {name} {detail}")


def _num(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    return x


def validate(name, payload):
    """e03：标准 JSON Schema 验证器（实际 jsonschema，非自行检查字段）。"""
    try:
        jsonschema.validate(payload, SCHEMA)
        check(f"e03 {name}: JSON Schema 校验通过", True)
        return True
    except jsonschema.ValidationError as e:
        check(f"e03 {name}: JSON Schema 校验通过", False,
              f"{e.message} @ {list(e.absolute_path)}")
        return False


def invalidate(name, payload, frag=""):
    """e03 负例：非法载荷必须被 Schema 拒绝。"""
    try:
        jsonschema.validate(payload, SCHEMA)
        check(f"e03 负例 {name}: 非法载荷被 Schema 拒绝", False,
              "意外通过")
    except jsonschema.ValidationError:
        check(f"e03 负例 {name}: 非法载荷被 Schema 拒绝", True)


def scene_slow_moving(n_frames=50):
    """慢速移动场景（全部轨迹全程在区内，多窗内容一致，供连续确认用）：

    tid1/2 向 +x（0.5 px/帧），tid3 向 -x（逆向，主方向 [1,0]）。"""
    dets, trks = [], []
    for f in range(n_frames):
        for x in (5, 12, 19, 26, 33, 40):
            dets.append(wiring.box_det(f, x, "20", str(x + 5), "40"))
        for tid, x in ((1, 5 + f // 2), (2, 15 + f // 2),
                       (3, 40 - f // 3)):
            trks.append(wiring.box_trk(f, tid, x, "20", str(x + 15),
                                       "40"))
    return dets, trks


def make_ctx(floors=None, gp=GP_M3, d7=False):
    return m7.ExplainContext(ck.LV_CFG, mech2_floors=floors,
                             gating_params=gp,
                             allow_d7_candidate=d7)


def consume(ctx, md, joint, idx, refs, zone_cfg, zone="A", revision=1,
            gen=GEN, domain_context=None):
    ident = tw.make_identity(joint, zone, idx, refs)
    if domain_context == "d6":
        domain_context = ck.d6_ctx(joint, ident)
    return ctx.consume(model_dir=md, zone=zone, window_index=idx,
                       identity=ident, references=refs,
                       domain_context=domain_context,
                       coverage_min=ck.WC["coverage_min"],
                       window_frames=ck.WC["window_frames"],
                       step_frames=ck.WC["step_frames"],
                       zone_cfgs={zone: zone_cfg},
                       min_samples=ck.WC["min_samples"],
                       revision=revision, generated_at=gen)


def metric(payload, d):
    for mtr in payload["metrics"]:
        if mtr["dim"] == d:
            return mtr
    return None


def run_chain(md, zone, idx, refs, zone_cfg, gp=GP_M3, floors=None,
              d6=True, d7=False):
    """真实链路产物（供 assemble_explanation 负例/独立组装入口使用）。"""
    loaded, joint = wi.trusted_consume(
        md, coverage_min=ck.WC["coverage_min"],
        window_frames=ck.WC["window_frames"],
        step_frames=ck.WC["step_frames"],
        zone_cfgs={zone: zone_cfg}, min_samples=ck.WC["min_samples"])
    ident = tw.make_identity(joint, zone, idx, refs)
    out = wi.integrate_window(
        joint=joint, loaded=loaded, zone=zone, window_index=idx,
        identity=ident, references=refs,
        current_scopes={"D4": dict(tw.D4_SCOPE)},
        domain_context=ck.d6_ctx(joint, ident) if d6 else None,
        allow_d7_candidate=d7, gating_params=gp)
    agg = m5.aggregate_candidate(copy.deepcopy(out),
                                 mech2_floors=copy.deepcopy(floors))
    tr = m6.LevelTracker(ck.LV_CFG)
    lv = tr.consume(copy.deepcopy(out), agg,
                    mech2_floors=copy.deepcopy(floors))
    return {"loaded": loaded, "joint": joint, "out": out, "agg": agg,
            "lv": lv}


def expect_error(name, fn, frag=""):
    try:
        fn()
        check(name, False, "未抛出 ExplainError")
    except m7.ExplainError as e:
        check(name, frag in str(e), f"实际原因：{e}")


def expect_error_any(name, fn, frags):
    """负例允许命中多个结构化原因之一（任一即证据成立）。"""
    try:
        fn()
        check(name, False, "未抛出 ExplainError")
    except m7.ExplainError as e:
        check(name, any(f in str(e) for f in frags),
              f"实际原因：{e}（期望之一：{frags}）")


def seal_of(*, joint=None, loaded=None, out=None, m5=None, m6=None):
    """对五元组（按当前内容）生成封存快照；调用侧显式决定用原始 seal
    （命中 seal_mismatch）还是对污染后载荷重算（命中结构化核验）。"""
    return m7.seal_payload(joint=joint, loaded=loaded, out=out,
                           m5_result=m5, m6_result=m6)


def main():
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)

        # 参考界使 D1 INMV 手算可核（界 [0, 12/49]）
        refs_b = tw.make_references()
        refs_b["bounds"]["D1"] = {"low": 0.0,
                                  "high": round(2.0 * ck.PEAK_6, 6),
                                  "unit": "人/m²"}

        # ============================================================
        # e01/B. 全维基准（corridor 高密度移动场景，实际生产入口端到端）
        # ============================================================
        dets_b, trks_b = ck.scene_dense_moving()
        ck.build_scene(td / "b", dets_b, trks_b, "sess_b", tw.CFG_A,
                       corridor=True)
        ctx_b = make_ctx()
        loaded_b, joint_b = wi.trusted_consume(
            td / "b", coverage_min=ck.WC["coverage_min"],
            window_frames=ck.WC["window_frames"],
            step_frames=ck.WC["step_frames"],
            zone_cfgs={"A": tw.CFG_A}, min_samples=ck.WC["min_samples"])
        r_b = consume(ctx_b, td / "b", joint_b, 1, refs_b, tw.CFG_A,
                      domain_context="d6")
        validate("B 正向载荷", r_b)
        check("e01 B: 数据身份固定块（synthetic/replay/candidate/formal"
              "=false/candidate_only=true）",
              r_b["data_origin"] == "synthetic"
              and r_b["run_mode"] == "replay"
              and r_b["purpose"] == "candidate"
              and r_b["formal_scoring_permitted"] is False
              and r_b["candidate_only"] is True
              and r_b["csi"] is None and r_b["level"] is None)
        check("e01 B: 状态五态分列（ok/candidate_met/aggregated/evaluated/"
              "partial——M4 非关键域 issue 分支，如实留痕非 computable）",
              r_b["status"] == "ok"
              and r_b["final_qualification"] == "candidate_met"
              and r_b["aggregate_state"] == "aggregated"
              and r_b["evaluation_state"] == "evaluated"
              and r_b["raw_gate_state"] == "partial")
        check("e01 B: 身份与时间（session/zone/窗口边界/视频相对时间/"
              "last_valid_frame 19 不复制 end_ts）",
              r_b["session_id"] == "sess_b" and r_b["zone_id"] == "A"
              and r_b["window_id"]["index"] == 1
              and r_b["window_id"]["frame_start"] == 10
              and r_b["window_id"]["frame_end"] == 19
              and abs(r_b["window_id"]["start_ts"] - 1.0) < 1e-9
              and abs(r_b["window_id"]["end_ts"] - 1.9) < 1e-9
              and r_b["window_id"]["last_valid_frame"] == 19
              and abs(r_b["window_id"]["last_valid_ts"] - 1.9) < 1e-9
              and r_b["time_basis"] == "video_relative"
              and r_b["generated_at"] == GEN
              and r_b["window_id"]["revision"] == 1)
        m1 = metric(r_b, "D1")
        m3d = metric(r_b, "D3")
        m4 = metric(r_b, "D4")
        m6d = metric(r_b, "D6")
        check("e01 B 手算：D1 INMV=50（(6/49)/(12/49)×100），peak_per_m2 "
              "为主标量（6/49 手算）、mean 辅助展示",
              _num(m1["inmv"]) is not None
              and abs(m1["inmv"] - 50.0) < 1e-9
              and abs(m1["raw"]["peak_per_m2"]
                      - round(ck.PEAK_6, 6)) < 1e-9
              and m1["raw"]["mean_per_m2"] is not None
              and m1["state"] == "valid"
              and m1["local_eligible"] is True
              and m1["raw_gate_eligible"] is True
              and m1["final_scoring_eligible"] is True
              and m1["is_critical"] is True
              and m1["reasons"] == {"applicability": None,
                                    "quality": None,
                                    "normalization": None},
              str({"D1": m1["inmv"], "raw": m1["raw"]}))
        check("e01 B 手算：D3=60.0（N_stag=2→0.2、growth=2.0 饱和→1.0，"
              "等权 0.5/0.5），两成分原始值/单位/0–1 值/域内权重/参考界"
              "完整保留，只占一个聚合分母席位",
              _num(m3d["inmv"]) is not None
              and abs(m3d["inmv"] - 60.0) < 1e-9
              and m3d["raw"]["components"]["N_stag"]["raw"] == 2
              and m3d["raw"]["components"]["N_stag"]["unit"] == "人"
              and abs(m3d["raw"]["components"]["N_stag"]["normalized_0_1"]
                      - 0.2) < 1e-9
              and m3d["raw"]["components"]["N_stag"]["weight"] == 0.5
              and m3d["raw"]["components"]["N_stag"]["reference_bounds"]
              == {"low": 0, "high": 10}
              and m3d["raw"]["components"]["growth_per_s"]["raw"] == 2.0
              and m3d["raw"]["components"]["growth_per_s"]["unit"] == "人/s"
              and abs(m3d["raw"]["components"]["growth_per_s"]
                      ["normalized_0_1"] - 1.0) < 1e-9
              and m3d["raw"]["components"]["growth_per_s"]["weight"] == 0.5
              and m3d["raw"]["components"]["growth_per_s"]
              ["reference_bounds"] == {"low": 0, "high": 1}
              and m3d["raw"]["single_denominator_seat"] is True)
        check("e01 B 手算：D4=60（(2.5−1.0)/2.5×100），速度/阶段参考速度/"
              "偏离率/域级分值分列",
              _num(m4["inmv"]) is not None
              and abs(m4["inmv"] - 60.0) < 1e-9
              and abs(m4["raw"]["person_median_mps"] - 1.0) < 1e-9
              and abs(m4["raw"]["phase_reference_mps"] - 2.5) < 1e-9
              and abs(m4["raw"]["deviation_ratio_0_1"] - 0.6) < 1e-9)
        check("e01 B 手算：D6 逆向比例无量纲（raw=1/3、inmv≈33.33；M3 "
              "分值四位小数透传不二次舍入，容差 1e-4）",
              _num(m6d["inmv"]) is not None
              and abs(m6d["raw"]["reverse_ratio"] - 1.0 / 3.0) < 1e-6
              and m6d["raw"]["dimensionless"] is True
              and abs(m6d["inmv"] - 100.0 / 3.0) < 1e-4)
        base_b = r_b["aggregation"]["csi_base_candidate"]
        check("e01 B 手算：base=四域等权均值 50.833325（未舍入实际值，容差"
              "1e-6）、adjusted==base、denominator=4、等权权重快照",
              base_b is not None
              and abs(base_b - 50.833325) < 1e-6
              and r_b["aggregation"]["base_unrounded"] == base_b
              and r_b["aggregation"]["csi_adjusted_candidate"] == base_b
              and r_b["aggregation"]["denominator"] == 4
              and len(r_b["aggregation"]["participants"]) == 4
              and sorted(p["domain"]
                         for p in r_b["aggregation"]["participants"])
              == ["D1", "D3", "D4", "D6"]
              and r_b["aggregation"]["weights"]
              == {"D1": 1, "D3": 1, "D4": 1, "D6": 1}
              and all(abs(w - 0.25) < 1e-12 for w in
                      r_b["aggregation"]["normalized_weights"].values()),
              str(base_b))
        sets = r_b["domain_sets"]
        check("e01 B: 配套留痕（v3.43 §五）——M5 not_aggregated_reasons 空"
              "列表如实透传、M6 debug_evidence 未生产为 null、M4 原始机制"
              " 2 证据未配置候选线为 null、publishable=true",
              r_b["aggregation"]["not_aggregated_reasons"] == []
              and r_b["level_block"]["debug_evidence"] is None
              and r_b["mechanism2_raw_evidence"] is None
              and r_b["publishable"] is True)
        check("e01 B: 四集合分列且满足 V_score ⊆ V ⊆ A、Critical ⊆ A，"
              "仅 D1–D7（D8 独立诊断不入集合）",
              set(sets["V_score"]) <= set(sets["V"])
              and set(sets["V"]) <= set(sets["A"])
              and set(sets["critical"]) <= set(sets["A"])
              and all(d in DIMS for s in sets.values() for d in s))
        check("e01 B: D7 默认 pending 与显式接线严格区分（wiring="
              "default_pending、在线统计 null、不入 V_score）",
              metric(r_b, "D7")["raw"]["wiring"] == "default_pending"
              and metric(r_b, "D7")["raw"]["online_stats"] is None
              and metric(r_b, "D7")["final_scoring_eligible"] is False
              and "dwell_online_basis_pending"
              in (metric(r_b, "D7")["reasons"]["quality"] or ""))
        check("e01 B: D2/D5 保持 pending（显式 pending 态，inmv/归一化快照 "
              "为 null，不产出分值）",
              metric(r_b, "D2")["inmv"] is None
              and metric(r_b, "D5")["inmv"] is None
              and metric(r_b, "D2")["normalization"] is None
              and metric(r_b, "D5")["normalization"] is None
              and metric(r_b, "D2")["state"] == "pending"
              and metric(r_b, "D5")["state"] == "pending"
              and metric(r_b, "D2")["local_eligible"] is False
              and metric(r_b, "D5")["final_scoring_eligible"] is False)
        check("e01 B: D8 diagnostic_only 独立诊断（不入集合/分母）",
              len(r_b["diagnostics"]) == 1
              and r_b["diagnostics"][0]["dim"] == "D8"
              and r_b["diagnostics"][0]["status"] == "diagnostic_only")
        check("e01 B: 普通等级确认首窗 pending（counter=1、confirmed=null、"
              "level_candidate 由 adjusted 映射 caution；raw partial 窗按 M6 "
              "语义保留 degraded 标记仍参与确认）",
              r_b["level_block"]["level_candidate"] == "caution"
              and r_b["level_block"]["confirmed_level_candidate"] is None
              and r_b["level_block"]["confirmation"]["counter"] == 1
              and r_b["level_block"]["confirmation"]["state"] == "pending"
              and r_b["level_block"]["last_known_level"] is None
              and r_b["level_block"]["degraded"] is True)
        check("e01 B: 机制 3 三层分列——fired 证据直读（density 6/49>线"
              "0.05）、computable 分支无 density_hint（保持 null）、"
              "human_review 经核验即时提示（仅 fired 不吞证据）",
              (r_b["mechanism3"]["fired"] or {}).get("fired") is True
              and abs((r_b["mechanism3"]["fired"] or {}).get("density")
                      - round(ck.PEAK_6, 6)) < 1e-9
              and r_b["mechanism3"]["density_hint"] is None
              and r_b["human_review"]["evidence_checked"] is True
              and r_b["human_review"]["recommended"] is True
              and all(v is True for v in
                      r_b["human_review"]["verification"].values()))
        check("e01 B: human_review 普通等级确认建议单独表达（未确认 → "
              "false，与机制 3 即时提示分列）",
              r_b["human_review"]["level_confirmation_recommended"]
              is False)
        check("e01 B: 机制 2 关闭态完整透传（enabled=false、triggers 空、"
              "constraint_applied=false、不声称已施加约束）",
              r_b["level_block"]["mechanism2"]["enabled"] is False
              and r_b["level_block"]["mechanism2"]["triggers"] == []
              and r_b["level_block"]["mechanism2"]["constraint_applied"]
              is False)
        ci = r_b["config_identity"]
        check("e01 B: 静态配置身份完整（ROI/标定/参考版本与内容摘要/门控"
              "参数/机制 2/M6 等级/D6 方向/D7 开关/窗口配置与规则版本，"
              "scope 仍归 Web 服务端）",
              bool(ci["roi_version"])
              and ci["calibration"]["version"]
              and ci["reference_config"]["config_version"]
              and ci["reference_config"]["digest"]
              and ci["gating_params"]["effective"]["high_density_threshold"]
              == ck.HDT
              and ci["level_config"] == {"config_version": "lv-cand-0.1",
                                         "caution_min": 40.0,
                                         "high_min": 70.0,
                                         "confirm_windows": 3}
              and ci["d6_direction"]["direction_config_digest"]
              and ci["d7_candidate"]["allow_d7_candidate"] is False
              and ci["window_config"] == r_b["window_config"]
              and ci["rules_config_version"] == r_b["rules_config_version"]
              and "scope" in ci["scope_note"])
        check("e01 B: 统一静态配置身份（限定 B）——static_identity 十项齐"
              "全（会话/区域/ROI/标定版本+摘要/参考版本+摘要/窗口配置/门"
              "控/机制 2/最少有效域/等级配置/D6 方向摘要/D7 开关/规则与"
              "模块版本），digest = static_identity 规范 SHA-256，"
              "module_versions 四项完整",
              ci["static_identity"]["session_id"] == "sess_b"
              and ci["static_identity"]["zone"] == "A"
              and ci["static_identity"]["roi_version"] == ci["roi_version"]
              and ci["static_identity"]["calibration"]
              == {k: ci["calibration"][k] for k in ("version", "sha256")}
              and ci["calibration"]["raw_version"] is not None
              and ci["static_identity"]["reference_config"]
              == ci["reference_config"]
              and ci["static_identity"]["gating_params"]
              == ci["gating_params"]
              and ci["static_identity"]["gating_params"]["declared"]
              == GP_M3
              and ci["static_identity"]["gating_params"]["effective"]
              ["high_density_threshold"] == ck.HDT
              and ci["static_identity"]["gating_params"]
              ["candidate_test_labeled"] is True
              and ci["static_identity"]["zone_cfgs"]["digest"]
              and ci["static_identity"]["zone_cfgs"]["snapshot"]
              and ci["static_identity"]["d6_admission"]["present"] is True
              and ci["static_identity"]["d6_admission"]["evidence"]
              and ci["static_identity"]["d6_admission"]["direction_digest"]
              == ci["static_identity"]["d6_direction_digest"]
              and ci["static_identity"]["level_config"]
              == {"config_version": "lv-cand-0.1", "caution_min": 40.0,
                  "high_min": 70.0, "confirm_windows": 3}
              and ci["static_identity"]["d6_direction_digest"]
              == ci["d6_direction"]["direction_config_digest"]
              and ci["static_identity"]["allow_d7_candidate"] is False
              and ci["static_identity"]["rules_config_version"] \
              == ci["rules_config_version"]
              and sorted(ci["static_identity"]["module_versions"]) \
              == ["aggregation", "explain", "integration", "level"]
              and ci["static_identity_digest"]
              == m7.static_identity_digest(ci["static_identity"])
              and len(ci["static_identity_digest"]) == 64)
        check("e01 B: scoring_eligible 恒严格布尔 + known 语义（限定 "
              "C2：raw 真值与布尔化分列，known 标注 raw 是否严格布尔）",
              m1["scoring_eligible"] is True
              and isinstance(m1["scoring_eligible"], bool)
              and m1["scoring_eligible_known"] is True
              and all(isinstance(metric(r_b, d)["scoring_eligible"], bool)
                      and isinstance(
                          metric(r_b, d)["scoring_eligible_known"], bool)
                      for d in DIMS),
              str({d: (metric(r_b, d)["scoring_eligible"],
                     metric(r_b, d)["scoring_eligible_known"])
                   for d in DIMS}))
        check("e01 B: 质量面板（usable=true、覆盖 1.0、标定有效、det_"
              "coverage N/A 语义、比值语义）",
              r_b["quality"]["usable"] is True
              and abs(r_b["quality"]["valid_frame_coverage"] - 1.0) < 1e-9
              and (r_b["quality"]["calibration"] or {}).get("valid") is True
              and r_b["quality"]["det_coverage"] == "N/A"
              and r_b["quality"]["track_obs_to_det_ratio_semantics"]
              == "observation_ratio_not_recall")
        check("e01 B: 输出与输入隔离（深拷贝，修改结果不污染上游产物）",
              (lambda before: (
                  r_b["metrics"][0].update({"dim": "FORGED"}) or
                  r_b["domain_sets"]["A"].append("FORGED") or
                  wi._joint_digest(joint_b) == before))(
                  wi._joint_digest(joint_b)))
        json_ok = True
        try:
            json.dumps(r_b, sort_keys=True, ensure_ascii=False,
                       allow_nan=False)
        except (TypeError, ValueError):
            json_ok = False
        check("e01 B: 严格 JSON allow_nan=False 序列化通过", json_ok)

        # ============================================================
        # e02/A1. 瓶颈区 D3 正常关键缺失（M2 配置层）+ 独立即时提示
        # ============================================================
        cfg_bn_entry = dict(ck.CFG_BN, activity_phase="entry",
                            region_purpose=None)
        dets_a1, trks_a1 = ck.scene_dense_stationary()
        ck.build_scene(td / "a1", dets_a1, trks_a1, "sess_a1",
                       cfg_bn_entry)
        ctx_a1 = make_ctx()
        loaded_a1, joint_a1 = wi.trusted_consume(
            td / "a1", coverage_min=ck.WC["coverage_min"],
            window_frames=ck.WC["window_frames"],
            step_frames=ck.WC["step_frames"],
            zone_cfgs={"A": cfg_bn_entry}, min_samples=ck.WC["min_samples"])
        r_a1 = consume(ctx_a1, td / "a1", joint_a1, 1, tw.make_references(),
                       cfg_bn_entry)
        validate("A1 缺失域载荷", r_a1)
        check("e02 A1: 状态（not_evaluable / candidate_not_met / "
              "not_aggregated / interrupted）",
              r_a1["status"] == "not_evaluable"
              and r_a1["final_qualification"] == "candidate_not_met"
              and r_a1["aggregate_state"] == "not_aggregated"
              and r_a1["evaluation_state"] == "interrupted")
        d3_a1 = metric(r_a1, "D3")
        check("e02 A1: D3 三层原因链完整（适用性层 region_purpose_"
              "unconfigured、质量层 adapter 留痕、归一化层 missing）",
              "region_purpose_unconfigured" in
              (d3_a1["reasons"]["applicability"] or "")
              and d3_a1["state"] == "config_not_ready"
              and d3_a1["final_scoring_eligible"] is False
              and d3_a1["inmv"] is None
              and d3_a1["local_eligible"] is False,
              str(d3_a1["reasons"]))
        check("e02 A1: D3 归一化缺失时最终评分资格不误报（final_scoring_"
              "eligible 严格 False；adapter 原始层 known=True；publishable="
              "false；M5 not_aggregated_reasons 非空如实；M6 debug_evidence"
              " 与可信证据分列保留）",
              d3_a1["final_scoring_eligible"] is False
              and d3_a1["scoring_eligible_known"] is True
              and r_a1["publishable"] is False
              and len(r_a1["aggregation"]["not_aggregated_reasons"]) > 0
              and r_a1["level_block"]["debug_evidence"] is not None,
              str((d3_a1["final_scoring_eligible"],
                   r_a1["aggregation"]["not_aggregated_reasons"],
                   r_a1["level_block"]["debug_evidence"])))
        check("e02 A1: D1 单域候选分值在 unavailable 下保留（可解释证据"
              "不随门控丢失，峰值 6/49 手算一致）",
              _num(metric(r_a1, "D1")["inmv"]) is not None
              and abs(metric(r_a1, "D1")["raw"]["peak_per_m2"]
                      - round(ck.PEAK_6, 6)) < 1e-9
              and metric(r_a1, "D1")["final_scoring_eligible"] is True)
        check("A1: 当前候选评分/等级不得发布（M6 interrupted → 当前分值 "
              "null、历史单列 null）",
              r_a1["aggregation"]["csi_base_candidate"] is None
              and r_a1["aggregation"]["csi_adjusted_candidate"] is None
              and r_a1["level_block"]["level_candidate"] is None
              and r_a1["level_block"]["confirmed_level_candidate"] is None
              and r_a1["level_block"]["last_known_level"] is None)
        check("A1: 可靠 D1 异常证据独立即时提示（fired ∧ hint ∧ 全局质量"
              "合格 ∧ M6 interrupted 仍不吞证据；evidence_checked=true、"
              "recommended=true）",
              (r_a1["mechanism3"]["fired"] or {}).get("fired") is True
              and r_a1["mechanism3"]["density_hint"] is not None
              and r_a1["mechanism3"]["density_hint"]["density"]
              == r_a1["mechanism3"]["fired"]["density"]
              and r_a1["human_review"]["recommended"] is True
              and "A1/A2" in r_a1["human_review"]["note"])
        check("A1: last_valid_frame 取自本窗口闭区间实际末次有效帧 19",
              r_a1["window_id"]["last_valid_frame"] == 19
              and r_a1["window_id"]["frame_end"] == 19)

        # ---- A1b. growth None → M4 fault → status fault -------------
        status_b = [[str(f), "valid"] for f in range(30)]
        for f in (0, 1, 2):
            status_b[f][1] = "missing"
        dets_a1b = [r for r in dets_a1 if int(r[0]) not in (0, 1, 2)]
        trks_a1b = [r for r in trks_a1 if int(r[0]) not in (0, 1, 2)]
        ck.build_scene(td / "a1b", dets_a1b, trks_a1b, "sess_a1b", ck.CFG_BN,
                       status_rows=status_b)
        ctx_a1b = make_ctx()
        loaded_a1b, joint_a1b = wi.trusted_consume(
            td / "a1b", coverage_min=ck.WC["coverage_min"],
            window_frames=ck.WC["window_frames"],
            step_frames=ck.WC["step_frames"],
            zone_cfgs={"A": ck.CFG_BN}, min_samples=ck.WC["min_samples"])
        r_a1b = consume(ctx_a1b, td / "a1b", joint_a1b, 1,
                        tw.make_references(), ck.CFG_BN)
        check("A1b: 前窗不可用致 growth None → M4 fault（非冒充正常缺失）"
              "→ status=fault、无触发证据、无提示",
              r_a1b["status"] == "fault"
              and r_a1b["raw_gate_state"] == "fault"
              and r_a1b["mechanism3"]["fired"] is None
              and r_a1b["human_review"]["recommended"] is False)

        # ============================================================
        # e02/A2. corridor D6 缺可靠方向证据 + 独立即时提示
        # ============================================================
        ck.build_scene(td / "a2", dets_a1, trks_a1, "sess_a2", tw.CFG_A,
                       corridor=True)
        ctx_a2 = make_ctx()
        loaded_a2, joint_a2 = wi.trusted_consume(
            td / "a2", coverage_min=ck.WC["coverage_min"],
            window_frames=ck.WC["window_frames"],
            step_frames=ck.WC["step_frames"],
            zone_cfgs={"A": tw.CFG_A}, min_samples=ck.WC["min_samples"])
        r_a2 = consume(ctx_a2, td / "a2", joint_a2, 1, tw.make_references(),
                       tw.CFG_A, domain_context="d6")
        validate("A2 缺失域载荷", r_a2)
        d6_a2 = metric(r_a2, "D6")
        check("e02 A2: D6 关键缺失三层原因（insufficient_samples，真实"
              "方向证据不足）",
              "insufficient_samples" in (d6_a2["reasons"]["quality"]
                                         or "")
              and d6_a2["final_scoring_eligible"] is False)
        check("A2: 全局质量合格下可靠 D1 证据独立即时提示（recommended="
              "true，M6 interrupted 不吞证据）",
              r_a2["status"] == "not_evaluable"
              and r_a2["evaluation_state"] == "interrupted"
              and r_a2["human_review"]["recommended"] is True
              and r_a2["aggregation"]["csi_base_candidate"] is None)

        # ============================================================
        # B2. 原始有效域不足（|V|=3）仅 fired：保守暂不发布
        # ============================================================
        dets_nb, _ = ck.scene_dense_stationary()
        ck.build_scene(td / "b2", dets_nb, [], "sess_b2", ck.CFG_OB,
                       bound=False)
        ctx_b2 = make_ctx()
        loaded_b2, joint_b2 = wi.trusted_consume(
            td / "b2", coverage_min=ck.WC["coverage_min"],
            window_frames=ck.WC["window_frames"],
            step_frames=ck.WC["step_frames"],
            zone_cfgs={"A": ck.CFG_OB}, min_samples=ck.WC["min_samples"])
        r_b2 = consume(ctx_b2, td / "b2", joint_b2, 1, tw.make_references(),
                       ck.CFG_OB)
        check("B2: M4 原始 |V|=3<4 分支仅 fired、无 density_hint；保守策略"
              "暂不发布（recommended=false、待会签标注）",
              len(r_b2["domain_sets"]["V"]) == 3
              and (r_b2["mechanism3"]["fired"] or {}).get("fired") is True
              and r_b2["mechanism3"]["density_hint"] is None
              and r_b2["human_review"]["evidence_checked"] is True
              and r_b2["human_review"]["recommended"] is False
              and "B2" in r_b2["human_review"]["note"],
              str(r_b2["human_review"]["note"]))

        # ============================================================
        # C. 负向证据（均不得生成可信人工核查提示）
        # ============================================================
        peak_raw = round(ck.PEAK_6, 6)
        wd_b = (joint_b["windows"][1].get("window_density") or {}).get("A")
        check("C 前提：D1 原始峰值密度可读（手算 6/49）",
              _num((wd_b or {}).get("peak_per_m2")) is not None
              and abs(wd_b["peak_per_m2"] - peak_raw) < 1e-9)
        # C1 等于候选线（M4 严格 > 不触发）——B 无触发对照
        ctx_eq = make_ctx(gp={"high_density_threshold": peak_raw,
                              "candidate_test_labeled": True})
        r_eq = consume(ctx_eq, td / "b", joint_b, 1, refs_b, tw.CFG_A,
                       domain_context="d6")
        check("C1/B 无触发对照：等于候选线不触发（fired=null、hint=null、"
              "提示关闭），普通聚合与等级确认行为与 B 一致（base/adjusted/"
              "level 相同）",
              r_eq["mechanism3"]["fired"] is None
              and r_eq["mechanism3"]["density_hint"] is None
              and r_eq["human_review"]["evidence_checked"] is False
              and r_eq["human_review"]["recommended"] is False
              and r_eq["status"] == "ok"
              and r_eq["aggregation"]["csi_base_candidate"]
              == r_b["aggregation"]["csi_base_candidate"]
              and r_eq["level_block"]["level_candidate"]
              == r_b["level_block"]["level_candidate"])
        # C2 低于候选线
        ctx_lo = make_ctx(gp={"high_density_threshold": peak_raw + 0.01,
                              "candidate_test_labeled": True})
        r_lo = consume(ctx_lo, td / "b", joint_b, 1, refs_b, tw.CFG_A,
                       domain_context="d6")
        check("C2: 低于候选线不触发、无提示",
              r_lo["mechanism3"]["fired"] is None
              and r_lo["human_review"]["recommended"] is False)
        # C3 机制 3 未启用（gating_params None）
        ctx_off = make_ctx(gp=None)
        r_off = consume(ctx_off, td / "b", joint_b, 1, refs_b, tw.CFG_A,
                        domain_context="d6")
        check("C3: 机制 3 未启用（阈值 None）无触发证据、无提示",
              r_off["mechanism3"]["fired"] is None
              and r_off["mechanism3"]["density_hint"] is None
              and r_off["human_review"]["recommended"] is False)
        # C4 全局低覆盖 usable=false
        status_lo = [[str(f), "valid"] for f in range(40)]
        for f in (10, 11, 12):
            status_lo[f][1] = "missing"
        dets_c4 = [r for r in dets_b if int(r[0]) not in (10, 11, 12)]
        trks_c4 = [r for r in trks_b if int(r[0]) not in (10, 11, 12)]
        ck.build_scene(td / "c4", dets_c4, trks_c4, "sess_c4", tw.CFG_A,
                       status_rows=status_lo, corridor=True)
        ctx_c4 = make_ctx()
        loaded_c4, joint_c4 = wi.trusted_consume(
            td / "c4", coverage_min=ck.WC["coverage_min"],
            window_frames=ck.WC["window_frames"],
            step_frames=ck.WC["step_frames"],
            zone_cfgs={"A": tw.CFG_A}, min_samples=ck.WC["min_samples"])
        r_c4 = consume(ctx_c4, td / "c4", joint_c4, 1, refs_b, tw.CFG_A,
                       domain_context="d6")
        check("C4: 低覆盖 usable=false → D1 被剥夺资格、不触发、无提示、"
              "质量面板如实 usable=false",
              r_c4["quality"]["usable"] is False
              and "D1" not in r_c4["domain_sets"]["V"]
              and r_c4["mechanism3"]["fired"] is None
              and r_c4["human_review"]["recommended"] is False)
        # C5 标定无效
        calib_bad = dict(wiring.CALIB, valid=False,
                         invalid_reason="synthetic_invalid")
        ck.build_scene(td / "c5", dets_b, trks_b, "sess_c5", tw.CFG_A,
                       calib=calib_bad, corridor=True)
        ctx_c5 = make_ctx()
        loaded_c5, joint_c5 = wi.trusted_consume(
            td / "c5", coverage_min=ck.WC["coverage_min"],
            window_frames=ck.WC["window_frames"],
            step_frames=ck.WC["step_frames"],
            zone_cfgs={"A": tw.CFG_A}, min_samples=ck.WC["min_samples"])
        r_c5 = consume(ctx_c5, td / "c5", joint_c5, 1, refs_b, tw.CFG_A,
                       domain_context="d6")
        check("C5: 标定无效 → D1 无物理密度（raw null）、不触发、无提示、"
              "final_qualification=not_evaluable",
              metric(r_c5, "D1")["raw"]["peak_per_m2"] is None
              and r_c5["mechanism3"]["fired"] is None
              and r_c5["human_review"]["recommended"] is False
              and r_c5["final_qualification"] == "not_evaluable"
              and (r_c5["quality"]["calibration"] or {}).get("valid")
              is False)
        # C6 D1 degraded
        dets_deg, trks_deg = [], []
        for f in range(40):
            for x in (0, 12, 19, 26, 33, 40):
                dets_deg.append(wiring.box_det(f, x, "20", str(x + 5),
                                               "40"))
            for tid, x in ((1, 5 + f // 2), (2, 15 + f // 2),
                           (3, 78 - 2 * f)):
                trks_deg.append(wiring.box_trk(f, tid, x, "20",
                                               str(x + 15), "40"))
        ck.build_scene(td / "c6", dets_deg, trks_deg, "sess_c6", tw.CFG_A,
                       corridor=True)
        ctx_c6 = make_ctx()
        loaded_c6, joint_c6 = wi.trusted_consume(
            td / "c6", coverage_min=ck.WC["coverage_min"],
            window_frames=ck.WC["window_frames"],
            step_frames=ck.WC["step_frames"],
            zone_cfgs={"A": tw.CFG_A}, min_samples=ck.WC["min_samples"])
        r_c6 = consume(ctx_c6, td / "c6", joint_c6, 1, refs_b, tw.CFG_A,
                       domain_context="d6")
        d1_c6 = metric(r_c6, "D1")
        check("C6: D1 degraded（可靠下界）不入 V、不触发、无提示；degraded "
              "下界可展示（local_eligible=true）但不因此进入 V/V_score",
              d1_c6["state"] == "degraded"
              and d1_c6["local_eligible"] is True
              and "D1" not in r_c6["domain_sets"]["V"]
              and r_c6["mechanism3"]["fired"] is None
              and r_c6["human_review"]["recommended"] is False)
        # C7 M2 config_invalid → fault
        cfg_bad = dict(ck.CFG_OB, main_directions={"vector": [1, 0],
                                                   "version": "md-v1"})
        ck.build_scene(td / "c7", dets_b, trks_b, "sess_c7", cfg_bad)
        ctx_c7 = make_ctx()
        loaded_c7, joint_c7 = wi.trusted_consume(
            td / "c7", coverage_min=ck.WC["coverage_min"],
            window_frames=ck.WC["window_frames"],
            step_frames=ck.WC["step_frames"],
            zone_cfgs={"A": cfg_bad}, min_samples=ck.WC["min_samples"])
        r_c7 = consume(ctx_c7, td / "c7", joint_c7, 1, refs_b, cfg_bad)
        validate("C7 fault 载荷", r_c7)
        check("C7: M2 config_invalid → status=fault，不产生任何提示证据，"
              "不伪造指标快照（adapter 未执行）；publishable=false 不可发"
              "布给后续结果 writer",
              r_c7["status"] == "fault"
              and r_c7["raw_gate_state"] == "fault"
              and r_c7["mechanism3"]["fired"] is None
              and r_c7["human_review"]["recommended"] is False
              and r_c7["publishable"] is False
              and all(m["state"] == "not_applicable"
                      for m in r_c7["metrics"]))
        # C8 身份错配 → ExplainError，不生成伪造窗口载荷
        ident_bad = tw.make_identity(joint_b, "A", 1, refs_b)
        ident_bad["session_id"] = "sess_other"

        def _c8():
            ctx_b.consume(model_dir=td / "b", zone="A", window_index=1,
                          identity=ident_bad, references=refs_b,
                          domain_context=ck.d6_ctx(joint_b, ident_bad),
                          coverage_min=ck.WC["coverage_min"],
                          window_frames=ck.WC["window_frames"],
                          step_frames=ck.WC["step_frames"],
                          zone_cfgs={"A": tw.CFG_A},
                          min_samples=ck.WC["min_samples"],
                          revision=1, generated_at=GEN)
        expect_error("C8: 会话身份错配 → integration_rejected，不生成"
                     "伪造窗口载荷", _c8, "integration_rejected")
        # C9/C9b/C10 同构拼接反例：经 assemble 一致性核验显式拒绝
        chain = run_chain(td / "b", "A", 1, refs_b, tw.CFG_A)
        tampered = copy.deepcopy(chain["out"])
        tampered["V_score"] = [d for d in tampered["V_score"]
                                 if d != "D1"]

        def _c9b():
            m7._assemble_explanation(
                joint=chain["joint"], loaded=chain["loaded"],
                integration_out=tampered, m5_result=chain["agg"],
                m6_result=chain["lv"], revision=1, generated_at=GEN,
                gating_params=GP_M3, window_index=1,
                seal=seal_of(joint=chain["joint"], loaded=chain["loaded"],
                             out=tampered, m5=chain["agg"],
                             m6=chain["lv"]),
                level_config=ck.LV_CFG)
        expect_error("C9b: 顶层 V_score 剥离 D1（结构矛盾拼接）→ 一致性"
                     "核验拒绝", _c9b, "critical_missing_in_vscore")
        tampered2 = copy.deepcopy(chain["out"])
        tampered2["gating"] = None   # 剥离 gating、保留两键快照（拼接结构）

        def _c10():
            m7._assemble_explanation(
                joint=chain["joint"], loaded=chain["loaded"],
                integration_out=tampered2, m5_result=chain["agg"],
                m6_result=chain["lv"], revision=1, generated_at=GEN,
                gating_params=GP_M3, window_index=1,
                seal=seal_of(joint=chain["joint"], loaded=chain["loaded"],
                             out=tampered2, m5=chain["agg"],
                             m6=chain["lv"]),
                level_config=ck.LV_CFG)
        expect_error("C10: gating/快照被剥离（拼接结构）→ 快照绑定核验"
                     "拒绝", _c10, "snapshot_without_gating")
        tampered2b = copy.deepcopy(chain["out"])
        tampered2b["gating"] = copy.deepcopy(
            (run_chain(td / "a1", "A", 1, tw.make_references(),
                       cfg_bn_entry, d6=False)["out"]).get("gating"))
        # 真实 gating 替换（A1 链路 unavailable 出口 gating 拼入 B 正常
        # 输出）：封存对替换后载荷重算仍须被顶层一致性核验拒绝
        def _c10b():
            m7._assemble_explanation(
                joint=chain["joint"], loaded=chain["loaded"],
                integration_out=tampered2b, m5_result=chain["agg"],
                m6_result=chain["lv"], revision=1, generated_at=GEN,
                gating_params=GP_M3, window_index=1,
                seal=seal_of(joint=chain["joint"], loaded=chain["loaded"],
                             out=tampered2b, m5=chain["agg"],
                             m6=chain["lv"]),
                level_config=ck.LV_CFG)
        expect_error("C10b/限定 A4-8: 真实 gating 跨出口替换（A1 unavailable"
                     " gating 拼入 B 输出，seal 同步重算）→ gating 顶层"
                     "一致性核验拒绝", _c10b, "gating_state_mismatch")
        tampered3 = copy.deepcopy(chain["agg"])
        tampered3["existing_evidence"]["mechanism3"]["density"] = 9.9

        def _c9():
            m7._assemble_explanation(
                joint=chain["joint"], loaded=chain["loaded"],
                integration_out=chain["out"], m5_result=tampered3,
                m6_result=chain["lv"], revision=1, generated_at=GEN,
                gating_params=GP_M3, window_index=1,
                seal=seal_of(joint=chain["joint"], loaded=chain["loaded"],
                             out=chain["out"], m5=tampered3,
                             m6=chain["lv"]),
                level_config=ck.LV_CFG)
        expect_error("C9: M5 既有机制 3 证据被篡改（拼接污染）→ 跨层"
                     "证据核验拒绝", _c9, "m5_evidence_pollution")
        tampered4 = copy.deepcopy(chain["out"])
        tampered4["scores"]["scores"]["D1"]["score"] = float("nan")

        def _nan():
            m7._assemble_explanation(
                joint=chain["joint"], loaded=chain["loaded"],
                integration_out=tampered4, m5_result=chain["agg"],
                m6_result=chain["lv"], revision=1, generated_at=GEN,
                gating_params=GP_M3, window_index=1,
                # 原始可信 seal（污染前生成）：NaN 载荷与封存不符且
                # 非规范可序列化，须结构化拒绝而非透出原生异常
                seal=seal_of(joint=chain["joint"], loaded=chain["loaded"],
                             out=chain["out"], m5=chain["agg"],
                             m6=chain["lv"]),
                level_config=ck.LV_CFG)
        expect_error("非有限值：NaN 分值注入 → 封存比对/出口守卫拒绝"
                     "（不转发污染内容）", _nan, "seal_mismatch")
        tampered5 = copy.deepcopy(chain["agg"])
        tampered5["identity_echo"] = {"zone_id": "FORGED",
                                      "window_index": 1}

        def _ident():
            m7._assemble_explanation(
                joint=chain["joint"], loaded=chain["loaded"],
                integration_out=chain["out"], m5_result=tampered5,
                m6_result=chain["lv"], revision=1, generated_at=GEN,
                gating_params=GP_M3, window_index=1,
                seal=seal_of(joint=chain["joint"], loaded=chain["loaded"],
                             out=chain["out"], m5=tampered5,
                             m6=chain["lv"]),
                level_config=ck.LV_CFG)
        expect_error("错配身份：M5 身份回声被替换 → 成对核验拒绝",
                     _ident, "m5_identity_mismatch")

        # ============================================================
        # 限定 A4. 最小实际反例集（独立组装入口：seal 来源绑定 + 结构化核验）
        # ============================================================
        # 正控：同一链路五元组按当前内容重算 seal 合法组装（证明后续反例
        # 的拒绝来自被污染载荷，而非链路或入口本身不可用）
        r_ctrl = m7._assemble_explanation(
            joint=chain["joint"], loaded=chain["loaded"],
            integration_out=chain["out"], m5_result=chain["agg"],
            m6_result=chain["lv"], revision=1, generated_at=GEN,
            gating_params=GP_M3, window_index=1,
            seal=seal_of(joint=chain["joint"], loaded=chain["loaded"],
                         out=chain["out"], m5=chain["agg"], m6=chain["lv"]),
            level_config=ck.LV_CFG)
        check("A4-正控: 同一链路按当前内容重算 seal 合法组装（status=ok、"
              "机制 3 经核验即时提示保持 recommended=true）",
              r_ctrl["status"] == "ok"
              and r_ctrl["human_review"]["recommended"] is True)
        # A4-1 改 M5 base/adjusted：原始可信 seal（污染前生成）未同步 →
        # 封存指纹绑定拒绝（任一中间结果被替换不得组装）
        agg_t1 = copy.deepcopy(chain["agg"])
        agg_t1["csi_base_candidate"] = 99.9
        agg_t1["csi_adjusted_candidate"] = 99.9

        def _a41():
            m7._assemble_explanation(
                joint=chain["joint"], loaded=chain["loaded"],
                integration_out=chain["out"], m5_result=agg_t1,
                m6_result=chain["lv"], revision=1, generated_at=GEN,
                gating_params=GP_M3, window_index=1,
                seal=seal_of(joint=chain["joint"], loaded=chain["loaded"],
                             out=chain["out"], m5=chain["agg"],
                             m6=chain["lv"]),
                level_config=ck.LV_CFG)
        expect_error("A4-1: M5 聚合结果被替换（base/adjusted 篡改，原始"
                     " seal 未同步）→ seal_mismatch 拒绝", _a41,
                     "seal_mismatch")
        # A4-2 改 M6 等级/确认：原始可信 seal → 封存拒绝
        lv_t2 = copy.deepcopy(chain["lv"])
        lv_t2["level_candidate"] = "high"
        lv_t2["confirmation"]["counter"] = 3
        lv_t2["confirmation"]["state"] = "confirmed"

        def _a42():
            m7._assemble_explanation(
                joint=chain["joint"], loaded=chain["loaded"],
                integration_out=chain["out"], m5_result=chain["agg"],
                m6_result=lv_t2, revision=1, generated_at=GEN,
                gating_params=GP_M3, window_index=1,
                seal=seal_of(joint=chain["joint"], loaded=chain["loaded"],
                             out=chain["out"], m5=chain["agg"],
                             m6=chain["lv"]),
                level_config=ck.LV_CFG)
        expect_error("A4-2: M6 等级/确认结果被替换（伪造 high + 已确认，"
                     "原始 seal 未同步）→ seal_mismatch 拒绝", _a42,
                     "seal_mismatch")
        # A4-3 伪造机制 3 触发证据：替换候选线阈值且 M5 既有证据同步伪造、
        # 对污染后载荷重算 seal（跨层一致性通过）→ 组装不拒绝但提示关闭，
        # 阈值与可信候选线对账核验如实未通过（限定 A2）
        out_t3 = copy.deepcopy(chain["out"])
        m3o = out_t3["gating"]["trigger_evidence"]["mechanism3"]
        m3o["threshold"] = round(ck.PEAK_6, 6)   # 伪造为峰值，≠ 可信线 HDT
        agg_t3 = copy.deepcopy(chain["agg"])
        agg_t3["existing_evidence"]["mechanism3"] = copy.deepcopy(m3o)
        r_a43 = m7._assemble_explanation(
            joint=chain["joint"], loaded=chain["loaded"],
            integration_out=out_t3, m5_result=agg_t3,
            m6_result=chain["lv"], revision=1, generated_at=GEN,
            gating_params=GP_M3, window_index=1,
            seal=seal_of(joint=chain["joint"], loaded=chain["loaded"],
                         out=out_t3, m5=agg_t3, m6=chain["lv"]),
            level_config=ck.LV_CFG)
        check("A4-3: 伪造机制 3 候选线（M4 触发证据与 M5 既有证据同步伪造、"
              "seal 重算）→ 载荷可组装但 human_review 保守关闭，"
              "threshold_matches_trusted_line 核验如实未通过",
              r_a43["human_review"]["evidence_checked"] is True
              and r_a43["human_review"]["recommended"] is False
              and "threshold_matches_trusted_line"
              in r_a43["human_review"]["note"],
              str(r_a43["human_review"]["note"]))
        # A4-4 改 adapter D1 快照（原始可信 seal）→ 封存拒绝
        out_t4 = copy.deepcopy(chain["out"])
        out_t4["indicator_states_snapshot"]["D1"]["value"] = 9.9

        def _a44():
            m7._assemble_explanation(
                joint=chain["joint"], loaded=chain["loaded"],
                integration_out=out_t4, m5_result=chain["agg"],
                m6_result=chain["lv"], revision=1, generated_at=GEN,
                gating_params=GP_M3, window_index=1,
                seal=seal_of(joint=chain["joint"], loaded=chain["loaded"],
                             out=chain["out"], m5=chain["agg"],
                             m6=chain["lv"]),
                level_config=ck.LV_CFG)
        expect_error("A4-4: adapter D1 指标快照被替换（原始 seal 未同步）→ "
                     "seal_mismatch 拒绝", _a44, "seal_mismatch")
        # A4-5 M1 实测峰值被抹除（joint 窗口密度 peak 置 None）：即使对
        # 污染后载荷重算 seal 绕过 M7 封存，wi 可信印记（构造后结果被
        # 替换即拒绝）仍结构化拦截——比 human_review 关闭更强的拒绝
        joint_t5 = copy.deepcopy(chain["joint"])
        joint_t5["windows"][1]["window_density"]["A"]["peak_per_m2"] = None

        def _a45():
            m7._assemble_explanation(
                joint=joint_t5, loaded=chain["loaded"],
                integration_out=chain["out"], m5_result=chain["agg"],
                m6_result=chain["lv"], revision=1, generated_at=GEN,
                gating_params=GP_M3, window_index=1,
                seal=seal_of(joint=joint_t5, loaded=chain["loaded"],
                             out=chain["out"], m5=chain["agg"],
                             m6=chain["lv"]),
                level_config=ck.LV_CFG)
        expect_error("A4-5: M1 实测峰值被抹除（joint 内容篡改、seal 重算"
                     "绕过 M7 封存）→ wi 可信印记结构化拒绝（构造后结果"
                     "被替换不得消费，缺实测峰值证据链不可能成为可信提示）",
                     _a45, "trusted_digest_mismatch")
        # A4-7 M2 fault 提前出口（C7 链路）拼接 B 正常聚合/确认结果
        chain_c7 = run_chain(td / "c7", "A", 1, refs_b, cfg_bad, d6=False)
        check("A4-7 前提: C7 链路 raw_gate_state=fault、M2 提前出口无 "
              "gating/快照（adapter 未执行）",
              chain_c7["out"].get("raw_gate_state") == "fault"
              and chain_c7["out"].get("gating") is None)

        def _a47():
            m7._assemble_explanation(
                joint=chain_c7["joint"], loaded=chain_c7["loaded"],
                integration_out=chain_c7["out"], m5_result=chain["agg"],
                m6_result=chain["lv"], revision=1, generated_at=GEN,
                gating_params=GP_M3, window_index=1,
                seal=seal_of(joint=chain_c7["joint"],
                             loaded=chain_c7["loaded"],
                             out=chain_c7["out"], m5=chain["agg"],
                             m6=chain["lv"]),
                level_config=ck.LV_CFG)
        expect_error_any("A4-7: fault 提前出口拼接 B 正常聚合/确认结果（"
                         "seal 重算）→ 提前出口污染结构化拒绝",
                         _a47, ("early_exit_aggregated_pollution",
                                "early_exit_current_pollution",
                                "m5_identity_mismatch"))

        # ============================================================
        # 定点 A（v3.43）. 唯一可信生产入口与成对发布核验
        # ============================================================
        check("定点A-1: 发布正控载荷 publishable=true（status=ok，可交后续"
              "结果 writer）",
              r_ctrl["publishable"] is True)
        check("定点A-2: 生产发布接口唯一——assemble 已内部化（诊断入口不"
              "复名），生产入口仅 ExplainContext.consume；外部任意中间"
              "字典不得经自封存成为可发布结果",
              not hasattr(m7, "assemble_explanation")
              and callable(m7.ExplainContext.consume))

        # 定点A-3: 统一严格 revision——诊断组装路径同样拒绝 float 1.0
        def _revfloat():
            m7._assemble_explanation(
                joint=chain["joint"], loaded=chain["loaded"],
                integration_out=chain["out"], m5_result=chain["agg"],
                m6_result=chain["lv"], revision=1.0, generated_at=GEN,
                gating_params=GP_M3, window_index=1,
                seal=seal_of(joint=chain["joint"], loaded=chain["loaded"],
                             out=chain["out"], m5=chain["agg"],
                             m6=chain["lv"]),
                level_config=ck.LV_CFG)
        expect_error("定点A-3: 公共组装路径 revision=1.0（float）→ 严格"
                     "拒绝（不静默截断）", _revfloat, "revision")

        def _pair_asm(m5=None, m6=None):
            a = chain["agg"] if m5 is None else m5
            v = chain["lv"] if m6 is None else m6
            m7._assemble_explanation(
                joint=chain["joint"], loaded=chain["loaded"],
                integration_out=chain["out"], m5_result=a,
                m6_result=v, revision=1, generated_at=GEN,
                gating_params=GP_M3, window_index=1,
                seal=seal_of(joint=chain["joint"], loaded=chain["loaded"],
                             out=chain["out"], m5=a, m6=v),
                level_config=ck.LV_CFG)
        # 定点A-4: 成对发布核验——M6 candidate_csi 与 M5 adjusted 不符
        lv_pc = copy.deepcopy(chain["lv"])
        lv_pc["candidate_csi"] = 99.9

        def _pair1():
            _pair_asm(m6=lv_pc)
        expect_error("定点A-4a: M6 candidate_csi 与实际 M5 adjusted 不符"
                     "（seal 重算）→ 成对发布核验拒绝", _pair1,
                     "m6_candidate_mismatch")
        # base > adjusted 非法
        agg_ps = copy.deepcopy(chain["agg"])
        agg_ps["csi_base_candidate"] = 99.9

        def _pair2():
            _pair_asm(m5=agg_ps)
        expect_error("定点A-4b: base > adjusted（重算分值拼接，seal 重算）"
                     "→ m5_score_invalid 拒绝", _pair2, "m5_score_invalid")
        # 伪造等级（不来源于实际跟踪器映射）
        lv_pl = copy.deepcopy(chain["lv"])
        lv_pl["level_candidate"] = "high"

        def _pair3():
            _pair_asm(m6=lv_pl)
        expect_error("定点A-4c: level_candidate 伪造（与实际 adjusted 映射"
                     "不符，seal 重算）→ m6_level_mismatch 拒绝", _pair3,
                     "m6_level_mismatch")
        # 非当前有效状态携带当前分值
        lv_pl2 = copy.deepcopy(chain["lv"])
        lv_pl2["evaluation_state"] = "interrupted"
        lv_pl2["candidate_csi"] = chain["agg"]["csi_adjusted_candidate"]

        def _pair4():
            _pair_asm(m6=lv_pl2)
        expect_error("定点A-4d: 非当前有效状态（interrupted）携带 "
                     "candidate_csi（seal 重算）→ m6_current_leak 拒绝",
                     _pair4, "m6_current_leak")
        # 定点A-5: 实际试消费后组装失败——Context 身份/计数/水位不被
        # 推进，随后合法窗口正常消费（合成组装失败注入，负例诊断路径）
        ctx_trial = make_ctx()
        real_asm = m7._assemble_explanation

        def _boom(**_kw):
            raise m7.ExplainError("synthetic_assembly_failure: 定点A试消费"
                                  "后组装失败注入（负例诊断）")

        m7._assemble_explanation = _boom
        try:
            def _trial():
                consume(ctx_trial, td / "b", joint_b, 1, refs_b, tw.CFG_A,
                        domain_context="d6")
            expect_error("定点A-5: 实际试消费后组装失败 → ExplainError，"
                         "不生成伪造窗口载荷", _trial,
                         "synthetic_assembly_failure")
        finally:
            m7._assemble_explanation = real_asm
        check("定点A-5 后续: 组装失败不固化 Context 身份、确认计数与"
              "窗口水位不被推进（digest 仍 None、正式跟踪器 counter=0）",
              ctx_trial.static_identity_digest is None
              and ctx_trial.tracker._counter == 0)
        r_trial2 = consume(ctx_trial, td / "b", joint_b, 1, refs_b,
                           tw.CFG_A, domain_context="d6")
        check("定点A-5 后续: 随后合法窗口正常消费（evaluated、counter=1、"
              "身份固化且载荷摘要与 Context 一致）",
              r_trial2["evaluation_state"] == "evaluated"
              and r_trial2["level_block"]["confirmation"]["counter"] == 1
              and ctx_trial.static_identity_digest is not None
              and r_trial2["config_identity"]["static_identity_digest"]
              == ctx_trial.static_identity_digest)
        # 定点A-6: tracker 属性为诊断快照（深拷贝只读），改动快照不影响
        # 正式跟踪器；推进状态须经 consume / 受控 report_event
        snap_tr = ctx_trial.tracker
        snap_tr._counter = 99
        check("定点A-6: tracker 属性返回深拷贝诊断快照（改动快照 counter=99"
              " 后正式跟踪器 counter 仍 1）",
              ctx_trial.tracker._counter == 1)
        # 定点A-7: M4 原始机制 2 触发证据与 M5 候选下限机制分列（配置
        # M4 原始候选线 high=40，D1 INMV=50 越线 → raw 证据存在；M5
        # floors 未配置 → mechanism2.enabled=false，两者分列）
        gp_m2 = {"high_density_threshold": ck.HDT,
                 "candidate_test_labeled": True,
                 "mech2_candidate_lines": {"D1": {"low": None,
                                                  "high": 0.1,
                                                  "unit": "人/m²"}}}
        ctx_m2 = make_ctx(gp=gp_m2)
        r_m2 = consume(ctx_m2, td / "b", joint_b, 1, refs_b, tw.CFG_A,
                       domain_context="d6")
        raw2 = r_m2["mechanism2_raw_evidence"]
        check("定点A-7: M4 原始机制 2 证据（domain/value/line/direction/"
              "unit）如实透传（原始密度 0.122449 > 候选线 0.1），与 M5 "
              "候选下限机制分列（M5 mechanism2 enabled=false 未声称约束）",
              (raw2 or {}).get("domain") == "D1"
              and abs((raw2 or {}).get("value") - round(ck.PEAK_6, 6))
              < 1e-9
              and (raw2 or {}).get("line") == 0.1
              and (raw2 or {}).get("direction") == "high"
              and (raw2 or {}).get("unit") == "人/m²"
              and r_m2["level_block"]["mechanism2"]["enabled"] is False
              and r_m2["level_block"]["mechanism2"]["constraint_applied"]
              is False,
              str(raw2))

        # ============================================================
        # D. 多触发最大下限 + D3 缺成分 + 不可聚合不声称约束
        # ============================================================
        inmv_d1, inmv_d4 = 50.0, 60.0
        rr_raw = 1.0 / 3.0
        inmv_d6 = round(100.0 * rr_raw, 4)   # M3 域分值四位小数实际口径
        floors = {"config_version": "m2floor-cand-0.1",
                  "candidate_test_labeled": True,
                  "floors": {"D1": {"trigger_normalized_min": inmv_d1,
                                    "floor": 55.0},
                             "D6": {"trigger_normalized_min": inmv_d6,
                                    "floor": 65.0},
                             "D4": {"trigger_normalized_min": inmv_d4,
                                    "floor": 90.0}}}
        ctx_f = make_ctx(floors=floors)
        r_f = consume(ctx_f, td / "b", joint_b, 1, refs_b, tw.CFG_A,
                      domain_context="d6")
        m2f = r_f["level_block"]["mechanism2"]
        check("e04 D1: D1/D6 多关键触发全部记录（≥ 等号边界）且取最大适用"
              "下限 65，adjusted=max(base,65)=65",
              m2f["enabled"] is True
              and sorted(t["domain"] for t in m2f["triggers"])
              == ["D1", "D6"]
              and m2f["applied_floor"] == 65.0
              and m2f["constraint_applied"] is True
              and abs(m2f["triggers"][0]["normalized_score"]
                      - m2f["triggers"][0]["trigger_normalized_min"])
              < 1e-9
              and r_f["aggregation"]["csi_adjusted_candidate"] == 65.0
              and abs(r_f["aggregation"]["csi_base_candidate"]
                      - 50.833325) < 1e-6
              and r_f["level_block"]["level_candidate"] == "caution")
        check("e04 D1: 非关键域 D4 候选线明确标注不适用（not_applicable），"
              "不得触发",
              any(e["domain"] == "D4" for e in m2f["not_applicable"])
              and all(t["domain"] != "D4" for t in m2f["triggers"]))
        check("e04 D2: M4 原始候选线严格 > 与 M5 归一化 ≥ 语义分离（M7 "
              "如实透传两层语义，不混同）",
              m2f["rule"].find("≥") >= 0
              and "V_score ∩ Critical" in m2f["rule"])
        ctx_fa1 = make_ctx(floors=floors)
        r_fa1 = consume(ctx_fa1, td / "a1", joint_a1, 1,
                        tw.make_references(), cfg_bn_entry)
        m2a1 = r_fa1["level_block"]["mechanism2"]
        lines = (m2a1.get("config_snapshot") or {}).get("lines") or {}
        check("e04 D4: 不可聚合 + 下限开启 → 不评估触发、不声称已施加约"
              "束（triggers 空、adjusted null、行结果 "
              "not_evaluated_not_aggregated、constraint_applied=false）",
              r_fa1["aggregate_state"] == "not_aggregated"
              and m2a1["triggers"] == []
              and m2a1["constraint_applied"] is False
              and r_fa1["aggregation"]["csi_adjusted_candidate"] is None
              and all(v.get("result") == "not_evaluated_not_aggregated"
                      for v in lines.values()))
        # D3 缺一成分（M3 成分级合同纯函数，证据范围如实标注）
        d3_neg = m3.score_d3(
            {"N_stag": 2, "growth_per_s": None},
            {"N_stag": {"low": 0, "high": 10, "unit": "人"},
             "growth_per_s": {"low": 0, "high": 1, "unit": "人/s"}})
        check("e02 D3: 缺一必要成分 → D3 整体 missing、score=null、不按 0 "
              "计、原因含 component_missing",
              d3_neg.get("missing") is True
              and d3_neg.get("score") is None
              and "component_missing" in (d3_neg.get("reason") or ""))

        # ============================================================
        # D7 显式候选接线 vs 默认 pending + 真实零值
        # ============================================================
        ctx_d7 = make_ctx(d7=True)
        r_d7 = consume(ctx_d7, td / "b", joint_b, 1, refs_b, tw.CFG_A,
                       domain_context="d6")
        d7m = metric(r_d7, "D7")
        check("D7 显式候选接线：integrated 实际统计留痕（median 有限、"
              "n_excluded=0 真实零值非 null、wiring=explicit_candidate、"
              "state=valid）与默认 pending 严格区分",
              d7m["raw"]["wiring"] == "explicit_candidate"
              and _num(d7m["raw"]["median_lower_bound_s"]) is not None
              and (d7m["raw"]["online_stats"] or {}).get("n_excluded") == 0
              and d7m["state"] == "valid"
              and metric(r_b, "D7")["state"] == "missing")

        # ============================================================
        # E. last_valid_frame 闭区间纪律
        # ============================================================
        status_e1 = [[str(f), "valid"] for f in range(40)]
        status_e1[19][1] = "missing"
        dets_e1 = [r for r in dets_b if int(r[0]) != 19]
        trks_e1 = [r for r in trks_b if int(r[0]) != 19]
        ck.build_scene(td / "e1", dets_e1, trks_e1, "sess_e1", tw.CFG_A,
                       status_rows=status_e1, corridor=True)
        ctx_e1 = make_ctx()
        loaded_e1, joint_e1 = wi.trusted_consume(
            td / "e1", coverage_min=ck.WC["coverage_min"],
            window_frames=ck.WC["window_frames"],
            step_frames=ck.WC["step_frames"],
            zone_cfgs={"A": tw.CFG_A}, min_samples=ck.WC["min_samples"])
        r_e1 = consume(ctx_e1, td / "e1", joint_e1, 1, refs_b, tw.CFG_A,
                       domain_context="d6")
        check("E1: 末帧（19）缺失但窗口可用 → last_valid_frame=18（窗内"
              "闭区间实际末次有效帧，禁止复制 end_ts）",
              r_e1["quality"]["usable"] is True
              and r_e1["window_id"]["frame_end"] == 19
              and r_e1["window_id"]["last_valid_frame"] == 18
              and abs(r_e1["window_id"]["last_valid_ts"] - 1.8) < 1e-9)
        status_e2 = [[str(f), "valid"] for f in range(40)]
        for f in range(10, 20):
            status_e2[f][1] = "missing"
        dets_e2 = [r for r in dets_b if not (10 <= int(r[0]) <= 19)]
        trks_e2 = [r for r in trks_b if not (10 <= int(r[0]) <= 19)]
        ck.build_scene(td / "e2", dets_e2, trks_e2, "sess_e2", tw.CFG_A,
                       status_rows=status_e2, corridor=True)
        ctx_e2 = make_ctx()
        loaded_e2, joint_e2 = wi.trusted_consume(
            td / "e2", coverage_min=ck.WC["coverage_min"],
            window_frames=ck.WC["window_frames"],
            step_frames=ck.WC["step_frames"],
            zone_cfgs={"A": tw.CFG_A}, min_samples=ck.WC["min_samples"])
        r_e2 = consume(ctx_e2, td / "e2", joint_e2, 1, refs_b, tw.CFG_A,
                       domain_context="d6")
        check("E2: 本窗口有效观测为空 → last_valid_frame=null（不回取前窗"
              "有效帧 9）、窗口不可用",
              r_e2["window_id"]["last_valid_frame"] is None
              and r_e2["window_id"]["last_valid_ts"] is None
              and r_e2["quality"]["usable"] is False)

        # ============================================================
        # 修订/生成时间先验校验 + 同窗修订不重复计数
        # ============================================================
        for tag, kw in (("revision=0", {"revision": 0}),
                        ("revision 字符串", {"revision": "1"}),
                        ("generated_at 负值", {"generated_at": -5}),
                        ("generated_at NaN", {"gen": float("nan")})):
            pass

        def _rev0():
            consume(ctx_b, td / "b", joint_b, 1, refs_b, tw.CFG_A,
                    revision=0, domain_context="d6")
        expect_error("revision=0 → 显式拒绝（先验校验，不进入有状态消费）",
                     _rev0)
        ident_b1 = tw.make_identity(joint_b, "A", 1, refs_b)

        def _gennan():
            ctx_b.consume(model_dir=td / "b", zone="A", window_index=1,
                        identity=ident_b1, references=refs_b,
                        domain_context=ck.d6_ctx(joint_b, ident_b1),
                        coverage_min=ck.WC["coverage_min"],
                        window_frames=ck.WC["window_frames"],
                        step_frames=ck.WC["step_frames"],
                        zone_cfgs={"A": tw.CFG_A},
                        min_samples=ck.WC["min_samples"],
                        revision=1, generated_at=float("nan"))
        expect_error("generated_at=NaN → 显式拒绝（先验校验）", _gennan)

        # ============================================================
        # 连续三窗确认 / 幂等 / 打断恢复 / 旧窗拒绝（同上下文同作用域）
        # ============================================================
        # 首窗（索引 0）无前窗基线，D3 增长恒 None → M4 fault（A1b 已
        # 实测），故连续确认链从窗口 1 起（窗口 1–4，60 帧场景窗口 0–5）
        dets_w, trks_w = scene_slow_moving(60)
        ck.build_scene(td / "w", dets_w, trks_w, "sess_w", tw.CFG_A,
                       corridor=True)
        ctx_w = make_ctx()
        loaded_w, joint_w = wi.trusted_consume(
            td / "w", coverage_min=ck.WC["coverage_min"],
            window_frames=ck.WC["window_frames"],
            step_frames=ck.WC["step_frames"],
            zone_cfgs={"A": tw.CFG_A}, min_samples=ck.WC["min_samples"])
        rw = [consume(ctx_w, td / "w", joint_w, i, refs_b, tw.CFG_A,
                      domain_context="d6") for i in range(1, 5)]
        lvl = rw[0]["level_block"]["level_candidate"]
        check("连续确认前提：四窗同作用域逐级消费均 evaluated 且瞬时候选"
              "等级一致（" + str(lvl) + "）",
              all(r["evaluation_state"] == "evaluated" for r in rw)
              and all(r["level_block"]["level_candidate"] == lvl
                      for r in rw))
        check("连续三窗确认：第 3 窗 confirmed=" + str(lvl) + "、counter=3、"
              "确认时间=实际末帧/FPS（39/10=3.9 视频相对秒）、last_known "
              "未过期",
              rw[2]["level_block"]["confirmation"]["state"] == "confirmed"
              and rw[2]["level_block"]["confirmation"]["counter"] == 3
              and rw[2]["level_block"]["confirmed_level_candidate"] == lvl
              and abs(rw[2]["level_block"]["confirmation"]["confirmed_at_s"]
                      - 3.9) < 1e-9
              and rw[2]["level_block"]["last_known_level"]["expired"]
              is False
              and rw[2]["human_review"]["level_confirmation_recommended"]
              is True)
        check("第 4 窗：同级持续有效不反复刷新原确认时间（confirmed_at_s "
              "仍为 3.9）",
              rw[3]["level_block"]["confirmation"]["counter"] == 4
              and abs(rw[3]["level_block"]["confirmation"]["confirmed_at_s"]
                      - 3.9) < 1e-9)
        # 同窗修订（revision 递增、内容一致）→ 幂等重放，不重复计数
        r_replay = consume(ctx_w, td / "w", joint_w, 4, refs_b, tw.CFG_A,
                           revision=2, domain_context="d6")
        check("同窗修订：revision=2 同内容 → idempotent_replay，不重复计"
              "数（counter 仍 4）、载荷 revision 如实为 2、当前分值仍发"
              "布",
              r_replay["evaluation_state"] == "idempotent_replay"
              and r_replay["level_block"]["confirmation"]["counter"] == 4
              and r_replay["window_id"]["revision"] == 2
              and r_replay["aggregation"]["csi_adjusted_candidate"]
              is not None)
        # 显式打断事件 → 计数清零、历史过期保留、水位不清
        ctx_w.report_event("missing", 4.9, note="synthetic_gap")
        r_w4 = consume(ctx_w, td / "w", joint_w, 5, refs_b, tw.CFG_A,
                       domain_context="d6")
        check("间断失效与恢复：打断事件后新窗从 1 重新累计（gap_break、"
              "counter=1、confirmed=null、last_known 过期保留 caution）",
              r_w4["evaluation_state"] == "evaluated"
              and r_w4["level_block"]["confirmation"]["counter"] == 1
              and r_w4["level_block"]["confirmed_level_candidate"] is None
              and r_w4["level_block"]["last_known_level"]["level"]
              == "caution"
              and r_w4["level_block"]["last_known_level"]["expired"] is True)
        # 旧窗重放不得覆盖当前状态
        r_old = consume(ctx_w, td / "w", joint_w, 2, refs_b, tw.CFG_A,
                        domain_context="d6")
        check("旧窗重放：落在水位内的旧窗口被拒绝（rejected），不得复活"
              "历史窗口或补计数；跟踪器状态不变标注",
              r_old["evaluation_state"] == "rejected"
              and r_old["level_block"]["tracker_state_unchanged"] is True
              and r_old["aggregation"]["csi_base_candidate"] is None
              and r_old["level_block"]["level_candidate"] is None)
        # 限定 B-4: 同一静态配置跨窗身份摘要恒定（多窗消费后不变）
        digest_w = ctx_w.static_identity_digest
        check("B-4: 同一静态配置多窗 static_identity_digest 恒等（四窗与"
              "打断后新窗载荷摘要全部一致，排除每窗动态结果/计数/序号）",
              digest_w is not None
              and all(r["config_identity"]["static_identity_digest"]
                      == digest_w for r in rw)
              and r_w4["config_identity"]["static_identity_digest"]
              == digest_w)
        # 限定 A4-6: 高密度旧窗 M6 rejected 结构化判定——重放窗 fired 证据
        # 经核验仍不得发布提示（m6_not_rejected_structured 如实未过）、
        # 确认计数不被推进
        check("A4-6: 旧窗重放 M6 rejected 结构化状态判定——机制 3 fired 证据"
              "存在但 rejected 窗不发布提示（note 如实标注 "
              "m6_not_rejected_structured）、确认计数不被推进；publishable="
              "false 明确不可发布给后续结果 writer（不得覆盖已有结果文件）",
              r_old["human_review"]["evidence_checked"] is True
              and r_old["human_review"]["recommended"] is False
              and "m6_not_rejected_structured" in r_old["human_review"]["note"]
              and r_old["level_block"]["confirmation"]["counter"] == 1
              and r_old["publishable"] is False,
              str(r_old["human_review"]["note"]))
        # 限定 B-5: report_event 中断恢复后身份摘要不变（事件不改变静态
        # 配置身份；跟踪器事件入口不绕过身份纪律）
        ctx_w.report_event("missing", 6.5, note="synthetic_gap2")
        check("B-5: report_event 中断注入后 static_identity_digest 不变"
              "（动态事件不进入静态身份）",
              ctx_w.static_identity_digest == digest_w)

        # ============================================================
        # 同版本不同静态配置：独立上下文隔离，禁止跨配置继承确认计数
        # ============================================================
        ctx_x = make_ctx(gp={"high_density_threshold": peak_raw + 0.02,
                             "candidate_test_labeled": True})
        ctx_y = make_ctx(gp={"high_density_threshold": peak_raw + 0.03,
                             "candidate_test_labeled": True})
        rx1 = consume(ctx_x, td / "b", joint_b, 1, refs_b, tw.CFG_A,
                      domain_context="d6")
        ry1 = consume(ctx_y, td / "b", joint_b, 1, refs_b, tw.CFG_A,
                      domain_context="d6")
        check("同版本不同静态配置（不同密度候选线）：各自独立上下文均从 "
              "counter=1 开始，确认计数不互相继承；static_identity_digest "
              "不同（限定 B-6：不同静态配置 → 不同统一身份摘要）",
              rx1["level_block"]["confirmation"]["counter"] == 1
              and ry1["level_block"]["confirmation"]["counter"] == 1
              and rx1["config_identity"]["gating_params"]["declared"]
              ["high_density_threshold"] == peak_raw + 0.02
              and ry1["config_identity"]["gating_params"]["declared"]
              ["high_density_threshold"] == peak_raw + 0.03
              and ctx_x.static_identity_digest is not None
              and ctx_y.static_identity_digest is not None
              and ctx_x.static_identity_digest != ctx_y.static_identity_digest
              and rx1["config_identity"]["static_identity_digest"]
              == ctx_x.static_identity_digest)
        lvl_cfg2 = dict(ck.LV_CFG, config_version="lv-cand-0.2")
        ctx_z = m7.ExplainContext(lvl_cfg2, gating_params=GP_M3)
        rz1 = consume(ctx_z, td / "b", joint_b, 1, refs_b, tw.CFG_A,
                      domain_context="d6")
        check("同版本不同 M6 等级配置：独立上下文确认计数独立（counter="
              "1，config_identity.level_config 如实区分）",
              rz1["level_block"]["confirmation"]["counter"] == 1
              and rz1["config_identity"]["level_config"]["config_version"]
              == "lv-cand-0.2")

        # ============================================================
        # 限定 B-1/2/3. 统一静态配置身份：同 Context 静态配置变更先验拒绝
        # ============================================================
        digest_b = ctx_b.static_identity_digest
        # B-1 同 Context 消费不同主方向配置 joint（同会话、同版本、主方向
        # 向量 [1,0]→[0,1]）→ static_config_changed 消费前拒绝
        cfg_alt_dir = dict(tw.CFG_A, main_directions={"vector": [0, 1],
                                                      "version": "md-v1"})
        loaded_alt, joint_alt = ck.build_scene(
            td / "b_alt", dets_b, trks_b, "sess_b", cfg_alt_dir,
            corridor=True)

        def _b1():
            consume(ctx_b, td / "b_alt", joint_alt, 1, refs_b, cfg_alt_dir,
                    domain_context="d6")
        expect_error("B-1: 同 Context 消费不同主方向配置 joint（同会话/同"
                     "版本、主方向向量替换）→ static_config_changed 消费"
                     "前拒绝", _b1, "static_config_changed")
        # B-2 同 Context 换 references（同 config_version 不同内容）→ 拒绝
        refs_alt = tw.make_references()
        refs_alt["bounds"]["D1"]["high"] = round(1.5 * ck.PEAK_6, 6)

        def _b2():
            consume(ctx_b, td / "b", joint_b, 1, refs_alt, tw.CFG_A,
                    domain_context="d6")
        expect_error("B-2: 同 Context 换 references（同版本不同内容）→ "
                     "static_config_changed 消费前拒绝", _b2,
                     "static_config_changed")
        check("B-1/B-2 后续: 两次拒绝后 Context 身份摘要与确认计数未被污染"
              "（静态身份固化先于任何有状态消费）",
              ctx_b.static_identity_digest == digest_b)
        # B-3 配置拒绝后原 Context 状态不变，合法修订窗正常消费
        r_b3 = consume(ctx_b, td / "b", joint_b, 1, refs_b, tw.CFG_A,
                      revision=2, domain_context="d6")
        check("B-3: 配置拒绝后原 Context 状态不变（身份摘要恒定），合法"
              "修订窗正常消费（idempotent_replay、counter=1 不重复计数）",
              r_b3["evaluation_state"] == "idempotent_replay"
              and r_b3["level_block"]["confirmation"]["counter"] == 1
              and r_b3["config_identity"]["static_identity_digest"]
              == digest_b)

        # ============================================================
        # 定点 B（v3.43）. 实际静态准入身份：D6 准入 + zone_cfgs 印记
        # ============================================================
        ctx_d6 = make_ctx()
        r_d6 = consume(ctx_d6, td / "b", joint_b, 1, refs_b, tw.CFG_A,
                       domain_context="d6")
        digest_d6 = ctx_d6.static_identity_digest
        check("定点B 前提: 带实际 D6 单向准入的载荷静态身份含准入规范化内"
              "容（present/evidence/direction_digest 绑定）",
              r_d6["config_identity"]["static_identity"]["d6_admission"]
              ["present"] is True
              and r_d6["config_identity"]["static_identity"]["d6_admission"]
              ["evidence"]
              and digest_d6 is not None)
        ident_d6 = tw.make_identity(joint_b, "A", 1, refs_b)
        # 1) 主方向/会话/ROI/references 全同，仅 D6 准入证据内容变化
        dc_bad = ck.d6_ctx(joint_b, ident_d6)
        dc_bad["D6"]["admission"]["evidence"] = \
            "forged_direction_admission_v2"

        def _t_b1():
            ctx_d6.consume(model_dir=td / "b", zone="A", window_index=1,
                           identity=ident_d6, references=refs_b,
                           domain_context=dc_bad,
                           coverage_min=ck.WC["coverage_min"],
                           window_frames=ck.WC["window_frames"],
                           step_frames=ck.WC["step_frames"],
                           zone_cfgs={"A": tw.CFG_A},
                           min_samples=ck.WC["min_samples"],
                           revision=1, generated_at=GEN)
        expect_error("定点B-1: 主方向/会话/ROI/references 全同、仅 D6 准"
                     "入证据内容变化 → static_config_changed 消费前拒绝",
                     _t_b1, "static_config_changed")
        # 2) 有 D6 准入变为无准入（准入缺失与存在分列）
        def _t_b2():
            consume(ctx_d6, td / "b", joint_b, 1, refs_b, tw.CFG_A,
                    domain_context=None)
        expect_error("定点B-2: 有 D6 准入变为无准入 → static_config_"
                     "changed 消费前拒绝（准入存在/缺失为身份差异）",
                     _t_b2, "static_config_changed")
        # 3) 同版本不同静态区域配置（zone_cfgs 内容变、版本同）
        cfg_zc = dict(tw.CFG_A, activity_phase="queue")

        def _t_b3():
            consume(ctx_d6, td / "b", joint_b, 1, refs_b, cfg_zc,
                    domain_context="d6")
        expect_error("定点B-3: 同版本不同静态区域配置（zone_cfgs 快照摘要"
                     "变化）→ static_config_changed 消费前拒绝", _t_b3,
                     "static_config_changed")
        # 4) 上述配置变化全部在 M6 消费前拒绝：Context 摘要与计数保持
        check("定点B-4: 三次准入/配置变更拒绝后 Context 身份摘要与确认计"
              "数保持不变（M7 静态身份先验隔离，不以 M6 拒绝替代）",
              ctx_d6.static_identity_digest == digest_d6
              and ctx_d6.tracker._counter == 1)
        # 5) 相同静态准入的合法修订窗正常消费（幂等，计数不重复）
        r_d6b = consume(ctx_d6, td / "b", joint_b, 1, refs_b, tw.CFG_A,
                        revision=2, domain_context="d6")
        check("定点B-5: 相同静态准入合法修订窗正常消费（idempotent_"
              "replay、counter=1、身份摘要不变）",
              r_d6b["evaluation_state"] == "idempotent_replay"
              and r_d6b["level_block"]["confirmation"]["counter"] == 1
              and ctx_d6.static_identity_digest == digest_d6)

        # ============================================================
        # e03. Schema 负例（非法载荷拒绝）与候选扩展边界
        # ============================================================
        payload = json.loads(json.dumps(r_b, ensure_ascii=False))
        for tag, mut in (
                ("缺必填 schema_version", lambda p: p.pop(
                    "schema_version")),
                ("status 非法枚举", lambda p: p.update(
                    {"status": "great"})),
                ("formal_scoring_permitted=true",
                 lambda p: p.update({"formal_scoring_permitted": True})),
                ("csi 非 null（正式字段泄漏）",
                 lambda p: p.update({"csi": 88.8})),
                ("未知顶层字段（候选扩展边界：须升版本）",
                 lambda p: p.update({"unknown_field": 1})),
                ("window_id.index 非整数",
                 lambda p: p["window_id"].update({"index": "1"})),
                ("revision 非正整数",
                 lambda p: p["window_id"].update({"revision": 0})),
                ("final_qualification 非法枚举",
                 lambda p: p.update({"final_qualification": "met"})),
                ("human_review.recommended 非严格布尔",
                 lambda p: p["human_review"].update({"recommended": "yes"})),
                ("metrics 元素 dim=D8（D8 独立诊断）",
                 lambda p: p["metrics"][0].update({"dim": "D8"})),
                ("last_valid_frame 为字符串",
                 lambda p: p["window_id"].update(
                     {"last_valid_frame": "19"})),
                ("data_origin 非法枚举",
                 lambda p: p.update({"data_origin": "real"})),
                ("限定 C4 status=no_data 已移出枚举",
                 lambda p: p.update({"status": "no_data"})),
                ("限定 C4 window_config 缺键",
                 lambda p: p["window_config"].pop("coverage_min")),
                ("限定 C4 domain_sets 集合重复元素",
                 lambda p: p["domain_sets"]["V"].append(
                     p["domain_sets"]["V"][0])),
                ("限定 C4 confirmation.state 非法枚举",
                 lambda p: p["level_block"]["confirmation"].update(
                     {"state": "rejected"})),
                ("限定 C4 scoring_eligible=null 冒充合法布尔",
                 lambda p: p["metrics"][0].update(
                     {"scoring_eligible": None})),
                ("限定 C4 mechanism3.fired 缺键",
                 lambda p: p["mechanism3"]["fired"].pop("density")),
                ("限定 C4 weights 键 D8 越界",
                 lambda p: p["aggregation"]["weights"].update(
                     {"D8": 1})),
                ("限定 C4 session_id 空串非法身份",
                 lambda p: p.update({"session_id": ""})),
                ("限定 C4 normalized_weights 大于 1",
                 lambda p: p["aggregation"]["normalized_weights"].update(
                     {"D1": 1.5}))):
            bad = copy.deepcopy(payload)
            mut(bad)
            invalidate(tag, bad)
        check("e03: 语义校验分工声明——V_score ⊆ V ⊆ A 等跨字段关系由程序"
              "语义校验负责（Schema 通过后 assemble 仍做同源/配置/集合/"
              "有限性核验）",
              "schema" in SCHEMA["description"]
              and "程序语义校验" in SCHEMA["description"])


if __name__ == "__main__":
    main()
    if FAILS:
        print("\nM7-P1 可解释输出验收失败用例：", FAILS)
        raise SystemExit(1)
    print("\nM7-P1 可解释候选结果输出验收全部通过：e01 全维手算一致、e02 缺"
          "失域三层原因链、e03 实际 JSON Schema 正反校验、e04 机制 2/3 "
          "触发证据定位；B/A1/A2/B2 机制 3 三层提示策略、C1–C10 负向、D3 "
          "成分级留痕与多触发最大下限、D7 默认/显式接线、E1/E2 末次有效"
          "帧纪律、修订/生成时间先验校验、连续三窗确认/幂等/打断恢复/旧"
          "窗拒绝、同版本不同静态配置跟踪器隔离。")
