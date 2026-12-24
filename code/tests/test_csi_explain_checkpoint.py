# -*- coding: utf-8 -*-
"""M7-P0 同源证据检查点专项测试（handoff v3.32 授权，rq2/csi-explain-v1）。

目的：在 M7（可解释输出）实施**之前**，用真实已验收模块
（trusted_consume → integrate_window → aggregate_candidate →
LevelTracker）逐项验证 M7 拟消费的可信证据真实存在、语义正确、可被
独立证明，并登记负向边界。全部链路为实际模块调用，禁止手拼最终输出。

覆盖授权书 §四：

A. 可靠高密度 ∧ 关键缺失并发（A1 瓶颈 D3 正常关键缺失 / A1b 增长基线
   缺失为 fault 的边界实证 / A2 corridor D6 缺可靠方向证据）——M4
   unavailable + mechanism3.fired + density_hint；M5 不聚合（base/adjusted
   均 null）；M6 打断且当前候选分值/瞬时等级/确认等级均 null；M7 拟采用
   的可靠证据来源不经普通等级确认即可独立证明（直接从 integrate_window
   实际输出与可信 joint 窗口产物读取）。刻意避免以首窗增长基线缺失
   （first_window）冒充正常关键缺失：A1 使用 M2 配置层正常缺失，A1b 将
   前窗不可用导致 growth None 的 fault 路径如实登记为故障（无 hint）。
B. 即时提示与持续确认独立——高密度可靠触发即时可得，不等待第三个
   同级窗口；普通等级确认不受机制 3 影响；不从候选综合分值或 high
   等级反向推导机制 3。如实记录 M4 分支差异：机制 3 触发证据在
   insufficient_valid_domains 分支仅有 mechanism3.fired、无
   density_hint（保守输出映射，不伪造未产生字段）。
C. 负向证据——D1 等于/低于候选密度线、机制 3 未启用、全局低覆盖
   （usable=false）、标定无效、D1 degraded、fault（M2 config_invalid
   真实链路）、身份不一致、#31 C2 矛盾拼接证据：均不得生成可信人工
   核查提示。
D. 多触发与 D3 解释完整性——D1/D6 多关键触发全部记录、最大适用下限、
   非关键域明确不适用、候选下限关闭态、不可聚合不声称已施加数值约束；
   M4 原始候选线严格不等号（>）与 M5 归一化候选线 ≥ 语义分离；D3 两
   成分完整留痕（原始值/单位/归一化界/0–1 成分值/域内权重/域级 INMV/
   缺失及配置原因）且只占一个聚合分母席位。

全局质量要求（授权书 §四.C）：可信提示要求 usable 严格 true、coverage
达到共享 coverage_min、可靠标定与密度资格；实测负向用例验证低覆盖与
标定无效路径不产生提示。

PR #33 独立复审裁定 ADJUST WITH PARTIAL ACCEPTANCE（限定整改轮，
2026-12-22，仅改本文件与设计文档，不新增文件、不改 CI/旧测试）：
- 限定 A2：纠正 A1 描述——全局质量**实际合格**，M6 因关键缺失打断将
  机制 3 证据置入 debug_evidence，与"全局质量不达标"是不同场景。
- 限定 A3：A2/B 补严格全局质量/有效标定/同源 D1 证据断言；B 补无触发
  对照；C8 补区域/窗口/参考摘要/窗口配置错配；C9 补 #31 C2 同构的
  M4 gating 与顶层结构矛盾反例。
- 限定 C：last_valid_frame 限定本窗口闭区间（新增末帧缺失但窗口可用、
  空有效观测两反例）；B2 明确为 M4 原始 |V| 门槛并断言 |V|=3；合法零值
  改用严格数值判定（修正 or 哨兵误判）；B 场景明示 D3=20/D4=60/
  base≈40.8333（保留未舍入值与明确容差口径）；D3 两成分参考界完整对照
  + 复用已验收 M3 score_d3 的缺一成分负例。

**合成证据隔离声明**：本文件全部区域配置、参考界、候选阈值线
（high_density_threshold / mech2_candidate_lines / M5 floors / M6
等级配置）均为合成测试夹具（candidate_test_labeled 显式标注，证据
留痕 synthetic_fixture_not_real_cosign），仅驱动候选链路证据检查，
**不冒充真实会签或实际采集结果**；40/70、N=3、最少有效域 4 与测试
密度候选线均未冻结。

**M6 状态消费纪律**：M6（LevelTracker）为有状态模块，每个窗口结果
仅消费一次；本文件每个 tracker 实例按场景独立，拒绝结果不重复消费。

M7-P0.5 上游最小留痕补丁专项（handoff v3.34 授权，2026-12-24，同轮同步
关闭 P0 剩余小项，不单独开启整改轮次）：
- 生产补丁（csi_window_integration.py）：integrate_window 仅新增两键
  `indicator_states_snapshot` / `adapter_meta`（同一次实际 adapter 执行的
  独立深拷贝）；adapter 未执行的提前出口（_reject/M2 提前返回）两键均为
  null，禁止伪造空指标快照。
- F 专项（§四.A/B/C）：实际出口覆盖（B/A1/A2/A1b 实际快照；C7/C8/区域
  配置缺失 null；D7 默认 pending 与显式接线；D1 degraded/低覆盖/空观测/
  真实零值/D3 成分状态）；深拷贝隔离（观察真实 adapter 调用仅执行一次、
  双向修改隔离、下一窗口消费不受影响）；原计算行为不变（同输入重跑剔除
  两键深相等、M5/M6 一致、严格 JSON allow_nan=False）。
- §五.1：B 无触发对照补齐实际身份/references/D6 准入上下文（此前遗漏
  D6 domain_context），仅改变高密度候选线，各自独立 LevelTracker。
- §五.2：C10 原 #31 C2 同构反例——负例以 A1 实际 gating 替换 B gating。
- 跨版本基线对照（独立旧版 worktree 06c078b 实际执行）：剔除两键后
  B/A1/A1b/C7/C8/D7 输出、M5 聚合、M6 确认全部深度相等（证据见 PR #33
  交付评论）。

用法（仓库根目录）：
    python code/tests/test_csi_explain_checkpoint.py
"""
import copy
import json
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "tests"))

import csi_rules as cr                            # noqa: E402
import csi_window_integration as wi               # noqa: E402
import csi_window_adapter as wa                   # noqa: E402
import csi_aggregate as m5                        # noqa: E402
import csi_inmv as m3                             # noqa: E402
import csi_level as m6                            # noqa: E402
import test_csi_window_integration as tw          # noqa: E402  #28 夹具
import test_csi_m1_m2_m4_wiring as wiring         # noqa: E402 合法目录构造

FAILS = []

# 候选等级配置（合成候选测试基线，未冻结：40/70、N=3）
LV_CFG = {"config_version": "lv-cand-0.1", "candidate_test_labeled": True,
          "caution_min": 40.0, "high_min": 70.0, "confirm_windows": 3}
# 测试密度候选线（合成，未冻结）
HDT = 0.05
# 窗口配置（与 #28 夹具同口径：10 帧窗、80% 覆盖、3 样本）
WC = dict(tw.WC)

# ---- 区域配置 ----------------------------------------------------------
# 瓶颈区（open + bottleneck=true → D3 关键）；corridor 区（#28 CFG_A，
# D6 关键，主方向 [1,0]）；普通 open 区（仅 D1 关键）
CFG_BN = {"zone_type": "open", "bottleneck": "true",
          "activity_phase": "live", "mode": "formal",
          "region_purpose": None, "main_directions": None,
          "d4_purpose_admission": dict(tw.D4_PURPOSE_ADM),
          "signoffs": tw.SIGNOFFS}
CFG_OB = {"zone_type": "open", "bottleneck": "false",
          "activity_phase": "live", "mode": "formal",
          "region_purpose": None, "main_directions": None,
          "d4_purpose_admission": dict(tw.D4_PURPOSE_ADM),
          "signoffs": tw.SIGNOFFS}
ZONES_A = {"camera_id": "cam_01",
           "coordinate_system": "image_px_top_left_y_down",
           "zones": [{"name": "A", "type": "open", "x1": 0, "y1": 0,
                      "x2": 49, "y2": 100}]}
ZONES_A_CORRIDOR = {"camera_id": "cam_01",
                    "coordinate_system": "image_px_top_left_y_down",
                    "zones": [{"name": "A", "type": "corridor", "x1": 0,
                               "y1": 0, "x2": 49, "y2": 100}]}
# 手算用区域面积：A 区 49px × 100px × (0.1 m/px)² = 49 m²（x2=49）
AREA_A = 49.0
PEAK_6 = 6.0 / AREA_A    # 6 检测框/帧 → 峰值密度 6/49 人/m²


def check(name, cond, detail=""):
    if cond:
        print(f"[PASS] {name}")
    else:
        FAILS.append(name)
        print(f"[FAIL] {name} {detail}")


def _num(x):
    """严格数值判定：None/缺失/布尔/非数 → None。

    修正 `x or -1`、`.get(k, -1)` 哨兵表达式对合法零值（0.0/0）与
    None 的误判（限定 C3）。"""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    return x


def null_contract(name, out):
    check(f"{name}: csi/level 恒 null、formal=false、candidate_only",
          isinstance(out, dict) and out.get("csi") is None
          and out.get("level") is None
          and out.get("formal_scoring_permitted") is False
          and out.get("candidate_only") is True,
          str({k: out.get(k) for k in ("csi", "level")})
          if isinstance(out, dict) else "非字典输出")


# ---- 合成场景 ----------------------------------------------------------
def scene_dense_stationary(n_frames=30):
    """A 区（50 m²）高密度检测 + 3 条静止轨迹：

    - 每帧 6 个检测框（x=5..44）→ 峰值密度 6/49 人/m²（手算）；
    - 3 条全程静止轨迹（n_moving_pairs=0 < min_samples）→ D4/D5/D6
      样本不足 missing；D3 N_stag=0（停留 < θ，真实零值）、w1 增长
      basis=ok（w0 可用时）。"""
    dets, trks = [], []
    for f in range(n_frames):
        for x in (5, 12, 19, 26, 33, 40):
            dets.append(wiring.box_det(f, x, "20", str(x + 5), "40"))
        for tid, x in ((1, 5), (2, 15), (3, 25)):
            trks.append(wiring.box_trk(f, tid, x, "20", str(x + 15), "40"))
    return dets, trks


def scene_dense_moving(n_frames=40, reverse=True):
    """A 区高密度 + 3 条移动轨迹（D1/D3/D4/D6 全有效链路）：

    - 每帧 6 个检测框 → 峰值密度 6/49 人/m²（手算）；
    - tid1/2 向 +x 移动（1 px/帧 → 1.0 m/s，手算 1×0.1/0.1；中位速度
      1.0 → D4 偏离率 (2.5−1.0)/2.5×100=60）；
    - tid3 向 -x 移动（2 px/帧 → 2.0 m/s，逆向，主方向 [1,0]；
      w1 全程在区内 x=44−2f：24→6）→ 逆向比例手算 1/3（9 逆向对 /
      27 移动对）。"""
    dets, trks = [], []
    for f in range(n_frames):
        for x in (5, 12, 19, 26, 33, 40):
            dets.append(wiring.box_det(f, x, "20", str(x + 5), "40"))
        movers = [(1, 5 + f), (2, 15 + f)]
        if reverse:
            movers.append((3, 44 - 2 * f))
        else:
            movers.append((3, 25 + f // 2))
        for tid, x in movers:
            trks.append(wiring.box_trk(f, tid, x, "20", str(x + 15), "40"))
    return dets, trks


def build_scene(root, dets, trks, session, zone_cfg, status_rows=None,
                calib=None, corridor=False, bound=True):
    """可信构造（复用 #28 trusted_consume 实际入口）。"""
    calib = wiring.CALIB if calib is None else calib
    calib = dict(calib, session_id=session)
    d = wiring.make_dir(root, dets, trks, n_frames=max(
        [int(r[0]) for r in dets] + [int(r[0]) for r in trks]) + 1,
        calib=calib, session=session, status_rows=status_rows,
        zones_cam=ZONES_A_CORRIDOR if corridor else ZONES_A,
        bound=bound)
    return wi.trusted_consume(
        d, coverage_min=WC["coverage_min"], window_frames=WC["window_frames"],
        step_frames=WC["step_frames"], zone_cfgs={"A": zone_cfg},
        min_samples=WC["min_samples"])


def integrate(joint, loaded, w_index, references=None, gating_params=None,
              identity=None, domain_context=None):
    refs = references if references is not None else tw.make_references()
    ident = identity if identity is not None else tw.make_identity(
        joint, "A", w_index, refs)
    return wi.integrate_window(
        joint=joint, loaded=loaded, zone="A", window_index=w_index,
        identity=ident, references=refs,
        current_scopes={"D4": dict(tw.D4_SCOPE)},
        domain_context=domain_context, allow_d7_candidate=False,
        gating_params=gating_params)


def d6_ctx(joint, ident):
    """corridor D6 单向准入证据（合成，隔离标注，同 #28/#31 口径）。"""
    md_cfg = (joint.get("meta") or {}).get("main_direction_config") or {}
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


def window_product(joint, idx):
    """可信窗口产物只读视图（M1 实际输出，非重算）。"""
    return (joint.get("dynamic_digest") or {}).get("windows") or []


def main():
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)

        # ============================================================
        # A1. 瓶颈区：D1 密度可靠 ∧ D3 正常关键缺失（M2 配置层）
        # ============================================================
        # entry 阶段且 region_purpose 未配置 → M2 将 D3 标
        # config_not_ready（region_purpose_unconfigured）且保持关键——
        # 这是可用窗口内 D3 正常关键缺失的唯一非故障路径（详见 A1b：
        # 增长基线缺失在 M4 为 fault，不得冒充正常缺失）。w1 全有效且
        # 高密度。
        cfg_bn_entry = dict(CFG_BN, activity_phase="entry",
                            region_purpose=None)
        dets, trks = scene_dense_stationary()
        loaded_a1, joint_a1 = build_scene(
            td / "a1", dets, trks, "sess_a1", cfg_bn_entry)
        gp_m3 = {"high_density_threshold": HDT,
                 "candidate_test_labeled": True}
        out_a1 = integrate(joint_a1, loaded_a1, 1, gating_params=gp_m3)
        g_a1 = out_a1.get("gating") or {}
        win1 = window_product(joint_a1, 1)[1]

        check("A1: 窗口全局质量满足（usable 严格 true、覆盖 ≥ coverage_min）",
              win1.get("usable") is True
              and win1.get("coverage") >= WC["coverage_min"],
              str({k: win1.get(k) for k in ("usable", "coverage")}))
        cal_a1 = win1.get("calibration") or {}
        check("A1: 实际标定有效（valid=true、版本留痕）",
              cal_a1.get("valid") is True
              and bool(cal_a1.get("version")),
              str(cal_a1))
        check("A1: D1 为可靠有效观测且 ∈ 原始 V",
              "D1" in (out_a1.get("raw_valid_set") or [])
              and (g_a1.get("trigger_evidence") or {})
              .get("mechanism3", {}).get("density_valid") is True,
              str(out_a1.get("raw_valid_set")))
        m3_a1 = (g_a1.get("trigger_evidence") or {}).get("mechanism3") or {}
        d_a1 = _num(m3_a1.get("density"))
        check("A1: M4 实际产生 mechanism3.fired（密度 6/49 > 线 0.05，手算）",
              m3_a1.get("fired") is True
              and d_a1 is not None
              and abs(d_a1 - round(PEAK_6, 6)) < 1e-9
              and m3_a1.get("threshold") == HDT
              and m3_a1.get("unit") == cr.DOMAIN_UNITS["D1"],
              str(m3_a1))
        check("A1: M4 因 D3 关键缺失输出 unavailable（critical_domain_not_"
              "valid）且 density_hint 另列",
              out_a1.get("output_state") == "unavailable"
              and g_a1.get("reason") == "critical_domain_not_valid"
              and bool(g_a1.get("density_hint"))
              and g_a1["density_hint"]["density"] == m3_a1.get("density"),
              str((out_a1.get("output_state"), g_a1.get("reason"),
                   g_a1.get("density_hint"))))
        d3_reason = None
        for m in (g_a1.get("missing") or []):
            if m.get("domain") == "D3":
                d3_reason = m.get("reason")
        check("A1: D3 缺失原因为 region_purpose_unconfigured（M2 配置层原因，"
              "非首窗增长基线 fault 冒充）",
              d3_reason == "region_purpose_unconfigured", str(d3_reason))
        # D1 单域候选诊断在 unavailable 下保留（M3 符合资格单域分值）
        s_d1 = ((out_a1.get("scores") or {}).get("scores") or {}).get("D1")
        check("A1: D1 单域候选分值在 unavailable 下保留（可解释输出证据）",
              isinstance(s_d1, dict) and s_d1.get("missing") is False
              and s_d1.get("score") is not None
              and "D1" in (out_a1.get("V_score") or []),
              str(s_d1))

        # ---- M7 检查点：可靠证据独立于普通等级确认即可证明 -----------
        # 仅消费 integrate_window 实际输出 + 可信 joint 窗口产物，
        # 不实例化 LevelTracker、不再次调用 M6（M6 有状态，单窗一次）。
        # last_valid_frame 限定本窗口闭区间 [frame_start, frame_end]
        # （限定 C1）：禁止回取前窗有效帧，禁止复制 end_ts。
        w_a1 = out_a1.get("window") or {}
        fs_a1, fe_a1 = w_a1.get("frame_start"), w_a1.get("frame_end")
        last_valid = max((f for f, st in
                          (loaded_a1.get("frame_status") or {}).items()
                          if st == "valid" and fs_a1 <= f <= fe_a1),
                         default=None)
        check("A1: last_valid_frame 取自本窗口闭区间且为实际末次有效帧 19"
              "（≠ end_ts 复制）",
              last_valid == 19
              and (fs_a1, fe_a1) == (10, 19)
              and (loaded_a1.get("frame_status") or {}).get(fe_a1) == "valid",
              str({"window": w_a1, "last_valid_frame": last_valid}))
        evidence_ok = (
            m3_a1.get("fired") is True
            and bool(g_a1.get("density_hint"))
            and "D1" in (out_a1.get("raw_valid_set") or [])
            and win1.get("usable") is True
            and win1.get("coverage") >= WC["coverage_min"]
            and cal_a1.get("valid") is True
            and last_valid == 19)
        check("A1 检查点：机制 3 可靠证据（触发 + hint + D1∈V + 全局质量"
              " + 标定 + 末次有效帧 19）不经 M6 确认即可独立证明",
              evidence_ok,
              str({"fired": m3_a1.get("fired"),
                   "hint": bool(g_a1.get("density_hint")),
                   "D1_in_V": "D1" in (out_a1.get("raw_valid_set") or []),
                   "usable": win1.get("usable"),
                   "coverage": win1.get("coverage"),
                   "calib_valid": cal_a1.get("valid"),
                   "last_valid_frame": last_valid}))

        # ---- M5：实际不聚合，base/adjusted 均 null --------------------
        agg_a1 = m5.aggregate_candidate(copy.deepcopy(out_a1))
        check("A1: M5 实际不聚合（机制 1 优先），base/adjusted 均 null",
              agg_a1.get("aggregate_state") == "not_aggregated"
              and agg_a1.get("csi_base_candidate") is None
              and agg_a1.get("csi_adjusted_candidate") is None,
              str((agg_a1.get("aggregate_state"),
                   agg_a1.get("not_aggregated_reasons"))))
        check("A1: M5 透传既有 density_hint（只读深拷贝，不重新计算机制 3）",
              (agg_a1.get("existing_evidence") or {}).get("density_hint")
              == g_a1.get("density_hint"),
              str(agg_a1.get("existing_evidence")))

        # ---- M6：打断，当前候选分值/瞬时等级/确认等级均 null ----------
        tr_a1 = m6.LevelTracker(LV_CFG)
        lv_a1 = tr_a1.consume(copy.deepcopy(out_a1), agg_a1)
        check("A1: M6 打断（M5 不可聚合），evaluation_state=interrupted",
              lv_a1.get("evaluation_state") == "interrupted",
              str(lv_a1.get("evaluation_state")))
        check("A1: M6 当前候选评分、瞬时等级、已确认等级均为 null",
              lv_a1.get("candidate_csi") is None
              and lv_a1.get("level_candidate") is None
              and lv_a1.get("confirmed_level_candidate") is None
              and lv_a1.get("confirmation", {}).get("counter") == 0,
              str({k: lv_a1.get(k) for k in
                   ("candidate_csi", "level_candidate",
                    "confirmed_level_candidate")}))
        check("A1: 全局质量实际合格（usable=true/覆盖达标/标定有效）下，M6 "
              "因关键缺失打断将机制 3 证据置入 debug_evidence（与全局质量"
              "不达标是不同场景），均不得升级为可信提示：existing_evidence"
              "=null、human_review_recommended=false（限定 A2 纠正）",
              win1.get("usable") is True
              and win1.get("coverage") >= WC["coverage_min"]
              and cal_a1.get("valid") is True
              and lv_a1.get("existing_evidence") is None
              and (lv_a1.get("debug_evidence") or {})
              .get("mechanism3", {}).get("fired") is True
              and lv_a1.get("human_review_recommended") is False,
              str({"usable": win1.get("usable"),
                   "existing": lv_a1.get("existing_evidence"),
                   "debug": lv_a1.get("debug_evidence"),
                   "hrr": lv_a1.get("human_review_recommended")}))
        null_contract("A1 M6 输出", lv_a1)

        # ---- A1b. 边界实证：前窗不可用 → growth None → M4 fault（优先级
        #      A），不得冒充正常关键缺失、无 density_hint -----------------
        status_b = [[str(f), "valid"] for f in range(30)]
        for f in (0, 1, 2):
            status_b[f][1] = "missing"
        dets_b0 = [r for r in dets if int(r[0]) not in (0, 1, 2)]
        trks_b0 = [r for r in trks if int(r[0]) not in (0, 1, 2)]
        loaded_a1b, joint_a1b = build_scene(
            td / "a1b", dets_b0, trks_b0, "sess_a1b", CFG_BN,
            status_rows=status_b)
        out_a1b = integrate(joint_a1b, loaded_a1b, 1, gating_params=gp_m3)
        g_a1b = out_a1b.get("gating") or {}
        check("A1b: 前窗不可用致 growth None → M4 fault（invalid_input），"
              "非 unavailable 正常缺失、无 hint、无触发证据",
              out_a1b.get("output_state") == "fault"
              and any("growth_per_s" in r for r in
                      g_a1b.get("fault_reasons") or [])
              and g_a1b.get("density_hint") is None
              and (g_a1b.get("trigger_evidence") or {})
              .get("mechanism3") is None,
              str({"state": out_a1b.get("output_state"),
                   "reasons": g_a1b.get("fault_reasons")}))

        # ============================================================
        # A2. corridor：D1 密度可靠 ∧ D6 缺可靠方向证据
        # ============================================================
        # 静止轨迹 → n_moving_pairs=0 < min_samples → D5/D6 样本不足
        # missing（真实"关键 D6 缺少可靠方向证据"，非配置未就绪冒充）。
        loaded_a2, joint_a2 = build_scene(
            td / "a2", dets, trks, "sess_a2", tw.CFG_A, corridor=True)
        ident_a2 = tw.make_identity(joint_a2, "A", 1)
        out_a2 = integrate(joint_a2, loaded_a2, 1, gating_params=gp_m3,
                           identity=ident_a2,
                           domain_context=d6_ctx(joint_a2, ident_a2))
        g_a2 = out_a2.get("gating") or {}
        win_a2 = window_product(joint_a2, 1)[1]
        cal_a2 = win_a2.get("calibration") or {}
        check("A2: 严格全局质量 + 有效标定 + 同源 D1 可靠证据（限定 A3）",
              win_a2.get("usable") is True
              and win_a2.get("coverage") >= WC["coverage_min"]
              and cal_a2.get("valid") is True
              and "D1" in (out_a2.get("raw_valid_set") or [])
              and (g_a2.get("trigger_evidence") or {})
              .get("mechanism3", {}).get("density_valid") is True,
              str({"usable": win_a2.get("usable"),
                   "coverage": win_a2.get("coverage"),
                   "V": out_a2.get("raw_valid_set")}))
        d6_reason = None
        for m in (g_a2.get("missing") or []):
            if m.get("domain") == "D6":
                d6_reason = m.get("reason")
        m3_a2 = (g_a2.get("trigger_evidence") or {}).get("mechanism3") or {}
        check("A2: D6 关键缺失原因为 insufficient_samples（真实方向证据"
              "不足）", d6_reason == "insufficient_samples",
              str(d6_reason))
        check("A2: M4 unavailable（critical_domain_not_valid）+ mechanism3"
              ".fired + density_hint",
              out_a2.get("output_state") == "unavailable"
              and g_a2.get("reason") == "critical_domain_not_valid"
              and m3_a2.get("fired") is True
              and bool(g_a2.get("density_hint")),
              str((out_a2.get("output_state"), g_a2.get("reason"))))
        agg_a2 = m5.aggregate_candidate(copy.deepcopy(out_a2))
        tr_a2 = m6.LevelTracker(LV_CFG)
        lv_a2 = tr_a2.consume(copy.deepcopy(out_a2), agg_a2)
        check("A2: M5 不聚合、M6 打断且当前分值/等级 null、无可信提示",
              agg_a2.get("csi_base_candidate") is None
              and lv_a2.get("evaluation_state") == "interrupted"
              and lv_a2.get("candidate_csi") is None
              and lv_a2.get("confirmed_level_candidate") is None
              and lv_a2.get("existing_evidence") is None
              and lv_a2.get("human_review_recommended") is False,
              str((agg_a2.get("aggregate_state"),
                   lv_a2.get("evaluation_state"))))
        null_contract("A2 M6 输出", lv_a2)

        # ============================================================
        # B. 即时提示与持续确认独立（真实高密度触发，N-out-of-N pending）
        # ============================================================
        dets_b, trks_b = scene_dense_moving()
        loaded_b, joint_b = build_scene(td / "b", dets_b, trks_b, "sess_b",
                                        tw.CFG_A, corridor=True)
        # 参考界使 D1 INMV 手算可核：D1 原始 6/49，界 [0, 12/49] → 50.0
        refs_b = tw.make_references()
        refs_b["bounds"]["D1"] = {"low": 0.0,
                                  "high": round(2.0 * PEAK_6, 6),
                                  "unit": cr.DOMAIN_UNITS["D1"]}
        ident_b = tw.make_identity(joint_b, "A", 1, refs_b)
        out_b = integrate(joint_b, loaded_b, 1, references=refs_b,
                          gating_params=gp_m3, identity=ident_b,
                          domain_context=d6_ctx(joint_b, ident_b))
        g_b = out_b.get("gating") or {}
        m3_b = (g_b.get("trigger_evidence") or {}).get("mechanism3") or {}
        agg_b = m5.aggregate_candidate(copy.deepcopy(out_b))
        scores_b = (out_b.get("scores") or {}).get("scores") or {}
        s_d1_b = scores_b.get("D1") or {}
        s_d6_b = scores_b.get("D6") or {}
        s_d4_b = scores_b.get("D4") or {}
        s_d3_b = scores_b.get("D3") or {}
        # 手算对照（公式独立重算，原始值取自实际 M3 快照）：
        # D1=(raw−L)/(U−L)×100，界 [0, 12/49] → 50；
        # D4=偏离率 (μ−v)/μ×100，μ=2.5、v=中位速度 1.0 → 60（旧注释误写
        #   0.5/80，按实测修正，限定 C4）；
        # D6=逆向比例×100（界 [0,1]）→ 手算 1/3×100；
        # D3=双成分等权：(N_stag/10 + saturate(growth,0,1))/2×100；
        #   实测 N_stag=2→0.2、growth=2.0→饱和 1.0 → (0.2+1.0)/2×100=60。
        d1_hand = 100.0 * round(PEAK_6, 6) / round(2.0 * PEAK_6, 6)
        d4_hand = 100.0 * (2.5 - 1.0) / 2.5
        rr = _num(s_d6_b.get("raw"))
        d6_hand = None if rr is None else 100.0 * rr / 1.0
        d3_snap = (s_d3_b.get("snapshot") or {})
        d3_comps = (d3_snap.get("components") or {})
        n_raw = (d3_comps.get("N_stag") or {}).get("raw")
        g_raw = (d3_comps.get("growth_per_s") or {}).get("raw")
        n_norm = (min(max(n_raw / 10.0, 0.0), 1.0)
                  if n_raw is not None else None)
        g_norm = (min(max(g_raw / 1.0, 0.0), 1.0)
                  if g_raw is not None else None)
        d3_hand = ((n_norm + g_norm) / 2.0 * 100.0
                   if n_norm is not None and g_norm is not None else None)
        base_hand = (d1_hand + d3_hand + d4_hand
                     + (d6_hand or 0.0)) / 4.0
        sc_d1 = _num(s_d1_b.get("score"))
        sc_d4 = _num(s_d4_b.get("score"))
        check("B 手算：D1 INMV=50（(6/49)/(12/49)×100），D4 偏离率=60"
              "（(2.5−1.0)/2.5×100）",
              sc_d1 is not None and sc_d4 is not None
              and abs(sc_d1 - d1_hand) < 1e-9
              and abs(sc_d4 - d4_hand) < 1e-9,
              str({"D1": s_d1_b.get("score"), "D4": s_d4_b.get("score"),
                   "hand_D1": d1_hand}))
        sc_d3 = _num(s_d3_b.get("score"))
        check("B: D6 逆向比例有效（raw=1/3 手算口径）且 D3 双成分合成"
              "（手算 (N_stag/10 + saturate(growth))/2×100）",
              s_d6_b.get("missing") is False and rr is not None
              and abs(rr - 1.0 / 3.0) < 1e-6
              and s_d3_b.get("missing") is False
              and sc_d3 is not None and d3_hand is not None
              and abs(sc_d3 - d3_hand) < 1e-9,
              str({"D6_raw": rr, "D3": s_d3_b.get("score"),
                   "hand_D3": d3_hand}))
        base_actual = _num(agg_b.get("csi_base_candidate"))
        check("B: M5 实际聚合，base=四域等权均值（手算 50.8333，容差 1e-6，"
              "模块未舍入实际值直读）且机制 2 关闭态 adjusted==base、"
              "constraint_applied=false（限定 C4 明示口径）",
              agg_b.get("aggregate_state") == "aggregated"
              and base_actual is not None
              and abs(base_actual - base_hand) < 1e-6
              and agg_b.get("base_unrounded") == base_actual
              and agg_b.get("csi_adjusted_candidate") == base_actual
              and agg_b.get("mechanism2", {}).get("constraint_applied")
              is False,
              str({"base": agg_b.get("csi_base_candidate"),
                   "hand": base_hand}))
        check("B 手算明示：D3=60.0、D4=60.0、base≈50.8333（D3/D4 容差 1e-9、"
              "base 容差 1e-6；未舍入实际值 50.833325；修正旧文档 20.0/"
              "40.8333 误记，限定 C4）",
              d3_hand is not None and abs(d3_hand - 60.0) < 1e-9
              and abs(d4_hand - 60.0) < 1e-9
              and base_actual is not None
              and abs(base_actual - 50.833325) < 1e-6
              and abs(base_actual
                      - (d1_hand + 60.0 + d4_hand + (d6_hand or 0.0)) / 4.0)
              < 1e-6,
              str({"D3": d3_hand, "D4": d4_hand, "base": base_actual}))

        tr_b = m6.LevelTracker(LV_CFG)
        lv_b = tr_b.consume(copy.deepcopy(out_b), agg_b)
        check("B: 机制 3 可靠触发证据即时可得（首窗即 existing_evidence，"
              "不等第三个窗口）",
              m3_b.get("fired") is True
              and (lv_b.get("existing_evidence") or {})
              .get("mechanism3", {}).get("fired") is True,
              str(lv_b.get("existing_evidence")))
        check("B: 普通等级确认不受机制 3 影响（首窗 counter=1 pending、"
              "confirmed=null、human_review=false）",
              lv_b.get("evaluation_state") == "evaluated"
              and lv_b.get("confirmation", {}).get("counter") == 1
              and lv_b.get("confirmation", {}).get("state") == "pending"
              and lv_b.get("confirmed_level_candidate") is None
              and lv_b.get("human_review_recommended") is False,
              str(lv_b.get("confirmation")))
        check("B: 不从候选综合分值或 high 等级反向推导机制 3（证据来自 "
              "M4 独立判定，level_candidate 仅由 adjusted 映射）",
              lv_b.get("level_candidate")
              == m6.map_level(agg_b["csi_adjusted_candidate"], LV_CFG)
              and lv_b.get("candidate_csi")
              == agg_b["csi_adjusted_candidate"],
              str({"level_candidate": lv_b.get("level_candidate"),
                   "candidate_csi": lv_b.get("candidate_csi")}))
        # 限定 A1/A3：普通等级仍 pending，但经核验的可靠即时提示证据成立
        # （fired + 全局质量 + 标定 + D1∈V + 同源身份），允许即时表达人工
        # 核查提示，不等待普通等级确认（M7 侧 human_review 表达须经同样
        # 回溯核验，不得直接复制 M6 human_review_recommended）。
        win_b = window_product(joint_b, 1)[1]
        cal_b = win_b.get("calibration") or {}
        check("B: 普通等级 pending 但拟可信即时提示证据成立（fired + usable"
              " 严格 true + 覆盖达标 + 标定有效 + D1∈V + 同源身份核验，"
              "限定 A1）",
              lv_b.get("evaluation_state") == "evaluated"
              and lv_b.get("confirmation", {}).get("state") == "pending"
              and m3_b.get("fired") is True
              and win_b.get("usable") is True
              and win_b.get("coverage") >= WC["coverage_min"]
              and cal_b.get("valid") is True
              and "D1" in (out_b.get("raw_valid_set") or []),
              str({"usable": win_b.get("usable"),
                   "coverage": win_b.get("coverage"),
                   "calib": cal_b.get("valid")}))
        # B 无触发对照（限定 A3 + P0.5 §五.1 同步收口）：与 B 正向保持
        # 相同实际身份、references、D6 准入上下文、共享门槛及 M5 配置，
        # 仅抬高高密度候选线；各自独立 LevelTracker。
        wd_b = (joint_b["windows"][1].get("window_density") or {}).get("A") \
            or {}
        peak_b = _num(wd_b.get("peak_per_m2"))
        gp_boff = {"high_density_threshold":
                   (peak_b + 0.01) if peak_b is not None else HDT + 1.0,
                   "candidate_test_labeled": True}
        out_boff = integrate(joint_b, loaded_b, 1, references=refs_b,
                             gating_params=gp_boff, identity=ident_b,
                             domain_context=d6_ctx(joint_b, ident_b))
        agg_boff = m5.aggregate_candidate(copy.deepcopy(out_boff))
        tr_boff = m6.LevelTracker(LV_CFG)
        lv_boff = tr_boff.consume(copy.deepcopy(out_boff), agg_boff)
        g_boff = out_boff.get("gating") or {}
        ev_boff = lv_boff.get("existing_evidence")
        check("B 无触发对照：同身份/references/D6 上下文/共享门槛（仅抬高候选"
              "线、独立 LevelTracker）→ 两组均 aggregated/evaluated 且 base、"
              "adjusted、counter、level 一致，唯有机制 3 触发证据变化（P0.5 "
              "§五.1）",
              agg_boff.get("aggregate_state") == "aggregated"
              and lv_boff.get("evaluation_state") == "evaluated"
              and agg_boff.get("csi_base_candidate")
              == agg_b.get("csi_base_candidate")
              and agg_boff.get("csi_adjusted_candidate")
              == agg_b.get("csi_adjusted_candidate")
              and lv_boff.get("candidate_csi") == lv_b.get("candidate_csi")
              and lv_boff.get("level_candidate") == lv_b.get("level_candidate")
              and lv_boff.get("confirmation", {}).get("counter")
              == lv_b.get("confirmation", {}).get("counter")
              and (g_boff.get("trigger_evidence") or {}).get("mechanism3")
              is None
              and m3_b.get("fired") is True,
              str({"base_off": agg_boff.get("csi_base_candidate"),
                   "base_on": agg_b.get("csi_base_candidate"),
                   "counter_off": lv_boff.get("confirmation", {})
                   .get("counter"),
                   "m3_off": (g_boff.get("trigger_evidence") or {})
                   .get("mechanism3")}))
        check("B 无触发对照：候选线高于实际密度 → 机制 3 无触发证据、"
              "density_hint 明确断言为 None、human_review_recommended=false",
              g_boff.get("density_hint") is None
              and lv_boff.get("human_review_recommended") is False,
              str({"m3": (g_boff.get("trigger_evidence") or {}),
                   "hint": g_boff.get("density_hint")}))
        # P0.5 §五.1：正常无触发时 existing_evidence 仍可能是含空机制项及
        # note 的字典——检查具体机制项为空，不强制整个字典为 null。
        ev_boff_m3 = (ev_boff or {}).get("mechanism3") \
            if isinstance(ev_boff, dict) else None
        check("B 无触发对照：existing_evidence 检查具体机制项为空（允许含空"
              "机制项及 note 的字典，不强制整个字典为 null，P0.5 §五.1）",
              ev_boff is None
              or (isinstance(ev_boff, dict)
                  and (ev_boff_m3 is None or ev_boff_m3 == {}
                       or ev_boff_m3.get("fired") is not True)
                  and ev_boff.get("density_hint") is None),
              str(ev_boff))
        null_contract("B M6 输出", lv_b)

        # ---- B2. M4 分支覆盖如实记录：insufficient_valid_domains 分支
        #      仅 mechanism3.fired、无 density_hint（保守输出映射）------
        dets_nb, _ = scene_dense_stationary()
        loaded_nb, joint_nb = build_scene(td / "b2", dets_nb, [],
                                          "sess_b2", CFG_OB, bound=False)
        out_nb = integrate(joint_nb, loaded_nb, 1, gating_params=gp_m3)
        g_nb = out_nb.get("gating") or {}
        m3_nb = (g_nb.get("trigger_evidence") or {}).get("mechanism3") or {}
        v_nb = out_nb.get("raw_valid_set") or []
        check("B2: M4 原始 |V| 门槛分支（|V|=3<4，实测 raw_valid_set=" +
              str(v_nb) + "）仅产生 mechanism3.fired、density_hint 为 null"
              "（如实记录分支差异，不伪造字段；限定 C2 修正：该分支判据"
              "为 M4 原始有效集合 V，非 V_score）",
              out_nb.get("output_state") == "unavailable"
              and g_nb.get("reason") == "insufficient_valid_domains"
              and len(v_nb) == 3
              and m3_nb.get("fired") is True
              and g_nb.get("density_hint") is None,
              str((out_nb.get("output_state"), g_nb.get("reason"),
                   g_nb.get("density_hint"), v_nb)))
        # 对照：同场景 density_hint 产生于 critical_domain_not_valid（A1）

        # ============================================================
        # C. 负向证据（均不得生成可信人工核查提示）
        # ============================================================
        # C1/C2: D1 等于/低于候选密度线（M4 严格 >，等于不触发）
        d1_raw = s_d1_b.get("raw")
        peak_raw = None
        wd_b = (joint_b["windows"][1].get("window_density") or {}).get("A")
        if wd_b:
            peak_raw = wd_b.get("peak_per_m2")
        check("C 前提：D1 原始峰值密度可读（手算 6/49）",
              peak_raw is not None
              and abs(peak_raw - round(PEAK_6, 6)) < 1e-9,
              str(peak_raw))
        out_eq = integrate(joint_b, loaded_b, 1, references=refs_b,
                           gating_params={"high_density_threshold":
                                          peak_raw,
                                          "candidate_test_labeled": True})
        m3_eq = ((out_eq.get("gating") or {}).get("trigger_evidence") or {})
        check("C1: D1 等于候选密度线（严格 >）不触发机制 3、无 hint",
              m3_eq.get("mechanism3") is None
              and (out_eq.get("gating") or {}).get("density_hint") is None,
              str(m3_eq))
        out_lo = integrate(joint_b, loaded_b, 1, references=refs_b,
                           gating_params={"high_density_threshold":
                                          peak_raw + 0.01,
                                          "candidate_test_labeled": True})
        m3_lo = ((out_lo.get("gating") or {}).get("trigger_evidence") or {})
        check("C2: D1 低于候选密度线不触发机制 3、无 hint",
              m3_lo.get("mechanism3") is None
              and (out_lo.get("gating") or {}).get("density_hint") is None,
              str(m3_lo))
        out_fire = integrate(joint_b, loaded_b, 1, references=refs_b,
                             gating_params={"high_density_threshold":
                                            peak_raw - 0.01,
                                            "candidate_test_labeled": True})
        m3_fire = ((out_fire.get("gating") or {})
                   .get("trigger_evidence") or {}).get("mechanism3") or {}
        check("C 正控：D1 越过候选线即触发（同链路对照）",
              m3_fire.get("fired") is True, str(m3_fire))

        # C3: 机制 3 候选配置未启用（阈值 None）
        out_off = integrate(joint_b, loaded_b, 1, references=refs_b,
                            gating_params=None)
        g_off = out_off.get("gating") or {}
        check("C3: 机制 3 未启用（阈值 None）无触发证据、无 hint",
              (g_off.get("trigger_evidence") or {})
              .get("mechanism3") is None
              and g_off.get("density_hint") is None,
              str(g_off.get("trigger_evidence")))

        # C4: 全局低覆盖（usable=false）→ 窗口级资格剥夺
        status_lo = [[str(f), "valid"] for f in range(40)]
        for f in (10, 11, 12):
            status_lo[f][1] = "missing"
        dets_lo = [r for r in dets_b if int(r[0]) not in (10, 11, 12)]
        trks_lo = [r for r in trks_b if int(r[0]) not in (10, 11, 12)]
        loaded_lo, joint_lo = build_scene(td / "c4", dets_lo, trks_lo,
                                          "sess_c4", tw.CFG_A,
                                          status_rows=status_lo,
                                          corridor=True)
        out_lo4 = integrate(joint_lo, loaded_lo, 1, references=refs_b,
                            gating_params=gp_m3)
        g_lo4 = out_lo4.get("gating") or {}
        win_lo4 = window_product(joint_lo, 1)[1]
        check("C4: 低覆盖窗口 usable=false、D1 被剥夺资格、机制 3 不触发、"
              "无 hint（全局质量不达标不出提示）",
              win_lo4.get("usable") is False
              and "D1" not in (out_lo4.get("raw_valid_set") or [])
              and (g_lo4.get("trigger_evidence") or {})
              .get("mechanism3") is None
              and g_lo4.get("density_hint") is None,
              str({"usable": win_lo4.get("usable"),
                   "V": out_lo4.get("raw_valid_set"),
                   "state": out_lo4.get("output_state")}))

        # C5: 标定无效 → 无物理密度 → D1 missing
        calib_bad = dict(wiring.CALIB, valid=False,
                         invalid_reason="synthetic_invalid")
        loaded_c5, joint_c5 = build_scene(td / "c5", dets_b, trks_b,
                                          "sess_c5", tw.CFG_A,
                                          calib=calib_bad, corridor=True)
        out_c5 = integrate(joint_c5, loaded_c5, 1, references=refs_b,
                           gating_params=gp_m3)
        g_c5 = out_c5.get("gating") or {}
        d1_c5 = (((out_c5.get("scores") or {}).get("scores") or {})
                 .get("D1") or {})
        check("C5: 标定无效 → D1 无物理密度（raw null）且机制 3 不触发",
              d1_c5.get("raw") is None
              and (g_c5.get("trigger_evidence") or {})
              .get("mechanism3") is None
              and g_c5.get("density_hint") is None,
              str({"D1_raw": d1_c5.get("raw"),
                   "reason": d1_c5.get("reason")}))

        # C6: D1 degraded（贴边截断框部分排除）→ 降级密度不触发机制 3
        dets_deg, trks_deg = [], []
        for f in range(40):
            for x in (0, 12, 19, 26, 33, 40):   # x=0 贴边截断
                dets_deg.append(wiring.box_det(f, x, "20", str(x + 5), "40"))
            for tid, x in ((1, 5 + f // 2), (2, 15 + f // 2),
                           (3, 78 - 2 * f)):
                trks_deg.append(wiring.box_trk(f, tid, x, "20",
                                               str(x + 15), "40"))
        loaded_c6, joint_c6 = build_scene(td / "c6", dets_deg, trks_deg,
                                          "sess_c6", tw.CFG_A,
                                          corridor=True)
        out_c6 = integrate(joint_c6, loaded_c6, 1, references=refs_b,
                           gating_params=gp_m3)
        g_c6 = out_c6.get("gating") or {}
        d1_g6 = None
        for m in (g_c6.get("degraded") or []):
            if m.get("domain") == "D1":
                d1_g6 = m
        check("C6: D1 降级（贴边截断部分排除，下界口径）→ degraded 不入 V、"
              "机制 3 不触发、无 hint",
              d1_g6 is not None and "D1" not in (
                  out_c6.get("raw_valid_set") or [])
              and (g_c6.get("trigger_evidence") or {})
              .get("mechanism3") is None
              and g_c6.get("density_hint") is None,
              str({"degraded": g_c6.get("degraded"),
                   "V": out_c6.get("raw_valid_set")}))

        # C7: fault（open 区配置主方向 → M2 config_invalid 真实链路故障）
        cfg_bad = dict(CFG_OB, main_directions={"vector": [1, 0],
                                                "version": "md-v1"})
        loaded_c7, joint_c7 = build_scene(td / "c7", dets_b, trks_b,
                                          "sess_c7", cfg_bad)
        out_c7 = integrate(joint_c7, loaded_c7, 1, references=refs_b,
                           gating_params=gp_m3)
        check("C7: M2 config_invalid → 输出 fault，不产生任何提示证据",
              out_c7.get("output_state") == "fault"
              and out_c7.get("gating") is None,
              str(out_c7.get("reason")))

        # C8: 身份不一致（会话错配）→ 保守拒绝，无结果无证据
        ident_bad = tw.make_identity(joint_b, "A", 1, refs_b)
        ident_bad["session_id"] = "sess_other"
        out_c8 = integrate(joint_b, loaded_b, 1, references=refs_b,
                           gating_params=gp_m3, identity=ident_bad)
        check("C8: 会话身份不一致 → integration_state=rejected，无评分无"
              "提示证据",
              out_c8.get("integration_state") == "rejected"
              and out_c8.get("scores") is None
              and out_c8.get("gating") is None,
              str(out_c8.get("rejection_reasons")))
        # 限定 A3：C8 补区域/窗口/参考摘要/窗口配置错配（同为保守拒绝，
        # 无评分无提示证据）。
        ident_zone = tw.make_identity(joint_b, "A", 1, refs_b)
        ident_zone["zone_id"] = "B"
        out_c8z = integrate(joint_b, loaded_b, 1, references=refs_b,
                            gating_params=gp_m3, identity=ident_zone)
        check("C8: 区域身份错配 → rejected，无评分无提示证据",
              out_c8z.get("integration_state") == "rejected"
              and out_c8z.get("scores") is None
              and out_c8z.get("gating") is None,
              str(out_c8z.get("rejection_reasons")))
        ident_win = tw.make_identity(joint_b, "A", 1, refs_b)
        ident_win["window"]["index"] = 2
        out_c8w = integrate(joint_b, loaded_b, 1, references=refs_b,
                            gating_params=gp_m3, identity=ident_win)
        check("C8: 窗口身份错配 → rejected，无评分无提示证据",
              out_c8w.get("integration_state") == "rejected"
              and out_c8w.get("scores") is None
              and out_c8w.get("gating") is None,
              str(out_c8w.get("rejection_reasons")))
        ident_ref = tw.make_identity(joint_b, "A", 1, refs_b)
        ident_ref["reference_config_digest"] = "forged-digest-v0"
        out_c8r = integrate(joint_b, loaded_b, 1, references=refs_b,
                            gating_params=gp_m3, identity=ident_ref)
        check("C8: 参考配置内容摘要错配（同版本不同内容）→ rejected，无评分"
              "无提示证据",
              out_c8r.get("integration_state") == "rejected"
              and out_c8r.get("scores") is None
              and out_c8r.get("gating") is None,
              str(out_c8r.get("rejection_reasons")))
        ident_wc = tw.make_identity(joint_b, "A", 1, refs_b)
        ident_wc["window_config"] = dict(ident_wc["window_config"],
                                         window_frames=99)
        out_c8c = integrate(joint_b, loaded_b, 1, references=refs_b,
                            gating_params=gp_m3, identity=ident_wc)
        check("C8: 窗口配置快照错配 → rejected，无评分无提示证据",
              out_c8c.get("integration_state") == "rejected"
              and out_c8c.get("scores") is None
              and out_c8c.get("gating") is None,
              str(out_c8c.get("rejection_reasons")))

        # C9: #31 C2 矛盾拼接证据 → M5 对账拒绝 → M6 仅 debug 留痕
        # （篡改只作用于 M5 结果：同一干净 integrate_window 输出重算即
        # 不符——与 #31 C2 同构的单条件替换反例）
        out_s, agg_s = copy.deepcopy(out_b), copy.deepcopy(agg_b)
        agg_s["existing_evidence"]["mechanism3"]["density"] = 9.9
        agg_s["existing_evidence"]["density_hint"] = {
            "density": 9.9, "unit": cr.DOMAIN_UNITS["D1"], "note": "spliced"}
        agg_sp = m5.aggregate_candidate(copy.deepcopy(out_s))
        tr_c9 = m6.LevelTracker(LV_CFG)
        lv_c9 = tr_c9.consume(copy.deepcopy(out_s), copy.deepcopy(agg_s))
        check("C9: 同一干净 integrate_window 输出重算 M5 → 实际聚合（对账"
              "基准，拼接证据与重算不符）",
              agg_sp.get("aggregate_state") == "aggregated"
              and (agg_sp.get("existing_evidence") or {})
              .get("mechanism3", {}).get("density") != 9.9,
              str((agg_sp.get("aggregate_state"),
                   (agg_sp.get("existing_evidence") or {})
                   .get("mechanism3"))))
        check("C9: 拼接证据不得成为可信提示（M6 实质对账拒绝：interrupted、"
              "existing_evidence=null、human_review=false、当前分值/等级 "
              "null，篡改证据仅 debug_evidence 留痕）",
              lv_c9.get("evaluation_state") == "interrupted"
              and any("reconciliation" in r or "mismatch" in r
                      for r in lv_c9.get("rejection_reasons", []))
              and lv_c9.get("existing_evidence") is None
              and lv_c9.get("candidate_csi") is None
              and lv_c9.get("confirmed_level_candidate") is None
              and lv_c9.get("human_review_recommended") is False
              and (lv_c9.get("debug_evidence") or {})
              .get("mechanism3", {}).get("density") == 9.9,
              str({"state": lv_c9.get("evaluation_state"),
                   "reasons": lv_c9.get("rejection_reasons"),
                   "debug": lv_c9.get("debug_evidence")}))
        null_contract("C9 M6 输出", lv_c9)
        # C9b（限定 A3）：#31 C2 同构反例——M4 实际 gating/scores 与顶层
        # 集成结构矛盾（顶层 V_score 被剥离 D1，实际 gating 完好）→ M5
        # 交叉对账拒绝，拼接结构不得成为可信提示。
        out_c9b = copy.deepcopy(out_b)
        out_c9b["V_score"] = [d for d in (out_c9b.get("V_score") or [])
                              if d != "D1"]
        agg_c9b = m5.aggregate_candidate(copy.deepcopy(out_c9b))
        reasons_c9b = agg_c9b.get("not_aggregated_reasons") or []
        check("C9b: M4 gating 与顶层结构矛盾（#31 C2 同构：顶层 V_score 剥离"
              " D1）→ M5 交叉对账拒绝、不聚合",
              agg_c9b.get("aggregate_state") == "not_aggregated"
              and any("mismatch" in r or "insufficient_valid_domains" in r
                      for r in reasons_c9b),
              str(reasons_c9b))
        tr_c9b = m6.LevelTracker(LV_CFG)
        lv_c9b = tr_c9b.consume(copy.deepcopy(out_c9b), agg_c9b)
        check("C9b: 结构矛盾拼接不得成为可信提示（interrupted、"
              "existing_evidence=null、human_review_recommended=false、当前"
              "分值/等级 null）",
              lv_c9b.get("evaluation_state") == "interrupted"
              and lv_c9b.get("existing_evidence") is None
              and lv_c9b.get("human_review_recommended") is False
              and lv_c9b.get("candidate_csi") is None
              and lv_c9b.get("confirmed_level_candidate") is None,
              str({"state": lv_c9b.get("evaluation_state"),
                   "reasons": lv_c9b.get("rejection_reasons")}))
        null_contract("C9b M6 输出", lv_c9b)

        # C10（P0.5 §五.2）：原 #31 C2 同构反例——仅在负例中以 A1 实际
        # 产生的 gating 替换 B 的 gating，形成 gate 与顶层集成结构矛盾
        # （A1：瓶颈区 entry、unavailable/critical_domain_not_valid；B：
        # corridor、computable）→ M5 对账拒绝、M6 不产生可信当前证据。
        out_c10 = copy.deepcopy(out_b)
        out_c10["gating"] = copy.deepcopy(out_a1["gating"])
        agg_c10 = m5.aggregate_candidate(copy.deepcopy(out_c10))
        reasons_c10 = agg_c10.get("not_aggregated_reasons") or []
        check("C10: A1 实际 gating 负例拼接替换 B gating（gate 与顶层结构"
              "矛盾）→ M5 对账拒绝、不聚合",
              agg_c10.get("aggregate_state") == "not_aggregated"
              and len(reasons_c10) > 0
              and any("mismatch" in r or "insufficient" in r
                      for r in reasons_c10),
              str(reasons_c10))
        tr_c10 = m6.LevelTracker(LV_CFG)
        lv_c10 = tr_c10.consume(copy.deepcopy(out_c10), agg_c10)
        check("C10: 矛盾 gating 拼接不得成为可信提示（M6 interrupted、"
              "existing_evidence=null、human_review_recommended=false、当前"
              "分值/等级 null）",
              lv_c10.get("evaluation_state") == "interrupted"
              and lv_c10.get("existing_evidence") is None
              and lv_c10.get("human_review_recommended") is False
              and lv_c10.get("candidate_csi") is None
              and lv_c10.get("confirmed_level_candidate") is None,
              str({"state": lv_c10.get("evaluation_state"),
                   "reasons": lv_c10.get("rejection_reasons")}))
        null_contract("C10 M6 输出", lv_c10)

        # ============================================================
        # D. 多触发与 D3 解释完整性
        # ============================================================
        # D1: D1/D6 双关键触发 + 非关键域线不适用 + 最大下限
        inmv_d1 = s_d1_b.get("score")
        inmv_d6 = s_d6_b.get("score")
        inmv_d4 = s_d4_b.get("score")
        floors = {"config_version": "m2floor-cand-0.1",
                  "candidate_test_labeled": True,
                  "floors": {
                      "D1": {"trigger_normalized_min": inmv_d1, "floor": 55.0},
                      "D6": {"trigger_normalized_min": inmv_d6, "floor": 65.0},
                      "D4": {"trigger_normalized_min": inmv_d4, "floor": 90.0}}}
        agg_d1 = m5.aggregate_candidate(copy.deepcopy(out_b),
                                        mech2_floors=copy.deepcopy(floors))
        m2_d1 = agg_d1.get("mechanism2") or {}
        trig_domains = sorted(t.get("domain") for t in m2_d1.get("triggers"))
        check("D1: D1/D6 多关键触发全部记录（≥ 等号边界即触发）且取最大适"
              "用下限 65",
              agg_d1.get("aggregate_state") == "aggregated"
              and trig_domains == ["D1", "D6"]
              and m2_d1.get("applied_floor") == 65.0
              and m2_d1.get("constraint_applied") is True
              and agg_d1.get("csi_adjusted_candidate")
              == max(agg_d1.get("csi_base_candidate"), 65.0),
              str({"triggers": trig_domains,
                   "floor": m2_d1.get("applied_floor"),
                   "adjusted": agg_d1.get("csi_adjusted_candidate")}))
        na = {e.get("domain"): e.get("reason")
              for e in m2_d1.get("not_applicable") or []}
        check("D1: 非关键域（D4）候选线明确标注不适用、不得触发",
              "D4" in na and "非关键" in (na.get("D4") or ""),
              str(na))

        # D2: M4 原始候选线严格 > 与 M5 归一化 ≥ 语义分离（边界两侧）
        line_eq = {"D1": {"low": None, "high": peak_raw,
                          "unit": cr.DOMAIN_UNITS["D1"]}}
        gp_eq = {"mech2_candidate_lines": line_eq,
                 "candidate_test_labeled": True}
        out_m4eq = integrate(joint_b, loaded_b, 1, references=refs_b,
                             gating_params=gp_eq)
        me_eq = ((out_m4eq.get("gating") or {}).get("trigger_evidence")
                 or {}).get("mechanism2")
        gp_hi = {"mech2_candidate_lines": {"D1": {"low": None,
                                                  "high": peak_raw - 0.01,
                                                  "unit":
                                                  cr.DOMAIN_UNITS["D1"]}},
                 "candidate_test_labeled": True}
        out_m4hi = integrate(joint_b, loaded_b, 1, references=refs_b,
                             gating_params=gp_hi)
        me_hi = ((out_m4hi.get("gating") or {}).get("trigger_evidence")
                 or {}).get("mechanism2")
        check("D2: M4 原始候选线严格不等号——等于线不触发、低于线触发"
              "（方向 high）",
              me_eq is None
              and me_hi is not None and me_hi.get("direction") == "high"
              and me_hi.get("value") == peak_raw
              and me_hi.get("line") == peak_raw - 0.01,
              str({"eq": me_eq, "hi": me_hi}))
        floors_above = copy.deepcopy(floors)
        floors_above["config_version"] = "m2floor-cand-0.2"
        floors_above["floors"]["D1"]["trigger_normalized_min"] = inmv_d1 \
            + 0.01
        agg_above = m5.aggregate_candidate(copy.deepcopy(out_b),
                                           mech2_floors=floors_above)
        m2_above = agg_above.get("mechanism2") or {}
        check("D2: M5 归一化候选线 ≥ 语义——线上 0.01 即不触发（与 M4 严格"
              " > 分离，各自语义如实留痕）",
              sorted(t.get("domain") for t in m2_above.get("triggers")) == [
                  "D6"],
              str({"triggers": m2_above.get("triggers"),
                   "lines": m2_above.get("config_snapshot", {})
                   .get("lines")}))

        # D3: D3 两成分解释完整性（真实 M5 产物逐项读取）
        d3_part = None
        for p in agg_b.get("participants") or []:
            if p.get("domain") == "D3":
                d3_part = p
        snap = (d3_part or {}).get("snapshot") or {}
        comps = (d3_part or {}).get("components") or {}
        wts = snap.get("weights") or {}
        n_stag = comps.get("N_stag") or {}
        growth = comps.get("growth_per_s") or {}
        snap_comps = snap.get("components") or {}
        bounds = (snap_comps.get("N_stag") or {}).get("reference_bounds") \
            or {}
        g_bounds = (snap_comps.get("growth_per_s") or {}) \
            .get("reference_bounds") or {}
        n_norm_actual = _num(n_stag.get("normalized"))
        g_norm_actual = _num(growth.get("normalized"))
        d3_score_actual = _num(d3_part.get("score"))
        check("D3: D3 两成分完整留痕（N_stag 原始值/单位/0–1 值、growth "
              "原始值/单位/0–1 值、域内等权、域级 INMV 0–100、两成分归一化"
              "参考界完整对照 [0,10]/[0,1]）",
              d3_part is not None
              and n_stag.get("raw") == n_raw and n_stag.get("unit") == "人"
              and n_norm_actual is not None and n_norm is not None
              and abs(n_norm_actual - n_norm) < 1e-9
              and growth.get("raw") == g_raw
              and growth.get("unit") == "人/s"
              and g_norm_actual is not None and g_norm is not None
              and abs(g_norm_actual - g_norm) < 1e-9
              and wts.get("N_stag") == 0.5 and wts.get("growth_per_s") == 0.5
              and d3_score_actual is not None and d3_hand is not None
              and abs(d3_score_actual - d3_hand) < 1e-9
              and d3_part.get("raw") == {"N_stag": n_raw,
                                         "growth_per_s": g_raw}
              and bounds.get("low") == 0 and bounds.get("high") == 10
              and g_bounds.get("low") == 0 and g_bounds.get("high") == 1,
              str({"components": comps, "weights": wts,
                   "score": (d3_part or {}).get("score"),
                   "bounds": bounds, "g_bounds": g_bounds}))
        check("D3: D3 只占一个聚合分母席位（denominator=4，参与域 4 个）",
              agg_b.get("denominator") == 4
              and len(agg_b.get("participants") or []) == 4
              and sorted(p["domain"] for p in agg_b["participants"])
              == ["D1", "D3", "D4", "D6"],
              str({"denominator": agg_b.get("denominator"),
                   "participants": [p.get("domain")
                                    for p in agg_b.get("participants")]}))
        d3_missing = None
        for m in (out_b.get("scores") or {}).get("missing") or []:
            if m.get("domain") == "D3":
                d3_missing = m.get("reason")
        check("D3: D3 缺失/配置原因链可溯（本窗 valid 时无缺失记录，missing"
              " 原因为 None）",
              d3_missing is None, str(d3_missing))
        # 限定 C5：缺一必要成分负例——复用已验收 M3 纯函数 score_d3
        # （证据范围：M3 成分级归一化合同；非端到端窗口链路）。
        d3_neg = m3.score_d3(
            {"N_stag": 2, "growth_per_s": None},
            {"N_stag": {"low": 0, "high": 10, "unit": "人"},
             "growth_per_s": {"low": 0, "high": 1, "unit": "人/s"}})
        check("D3: 缺一必要成分负例（复用已验收 M3 score_d3 纯函数）→ D3 "
              "整体 missing、score=null、不按 0 计、原因含 component_missing",
              d3_neg.get("missing") is True
              and d3_neg.get("score") is None
              and d3_neg.get("reason") is not None
              and "component_missing" in d3_neg["reason"],
              str(d3_neg.get("reason")))

        # D4: 不可聚合时不得声称已施加数值约束（机制 2 配置开启但 M5
        #     不聚合：保留下限配置快照、行结果 not_evaluated_not_aggregated）
        agg_a1_f = m5.aggregate_candidate(copy.deepcopy(out_a1),
                                          mech2_floors=copy.deepcopy(floors))
        m2_a1f = agg_a1_f.get("mechanism2") or {}
        lines = (m2_a1f.get("config_snapshot") or {}).get("lines") or {}
        check("D4: 不可聚合 + 下限配置开启 → 不评估触发、不声称约束，"
              "triggers 空、adjusted null",
              agg_a1_f.get("aggregate_state") == "not_aggregated"
              and m2_a1f.get("enabled") is True
              and m2_a1f.get("triggers") == []
              and m2_a1f.get("constraint_applied") is False
              and agg_a1_f.get("csi_adjusted_candidate") is None
              and all(v.get("result") == "not_evaluated_not_aggregated"
                      for v in lines.values()),
              str({"triggers": m2_a1f.get("triggers"),
                   "lines": lines,
                   "adjusted": agg_a1_f.get("csi_adjusted_candidate")}))

        # ============================================================
        # E. last_valid_frame 本窗口闭区间纪律（限定 C1）
        # ============================================================
        # E1：窗口末帧缺失但窗口仍可用 → last_valid_frame 为窗内实际末次
        #     有效帧（18），不得复制 end_ts（19）、不得回取前窗帧。
        status_e1 = [[str(f), "valid"] for f in range(40)]
        status_e1[19][1] = "missing"
        dets_e1 = [r for r in dets_b if int(r[0]) != 19]
        trks_e1 = [r for r in trks_b if int(r[0]) != 19]
        loaded_e1, joint_e1 = build_scene(td / "e1", dets_e1, trks_e1,
                                          "sess_e1", tw.CFG_A,
                                          status_rows=status_e1,
                                          corridor=True)
        out_e1 = integrate(joint_e1, loaded_e1, 1, references=refs_b,
                           gating_params=gp_m3)
        win_e1 = window_product(joint_e1, 1)[1]
        w_e1 = out_e1.get("window") or {}
        lv_e1 = max((f for f, st in
                     (loaded_e1.get("frame_status") or {}).items()
                     if st == "valid"
                     and w_e1.get("frame_start") <= f <= w_e1.get("frame_end")),
                    default=None)
        check("E1: 末帧（19）缺失但窗口仍可用（usable=true、覆盖 0.9 ≥ "
              "coverage_min）→ last_valid_frame=18（窗内闭区间实际末次有效"
              "帧，禁止复制 end_ts、禁止回取前窗）",
              win_e1.get("usable") is True
              and (win_e1.get("coverage") or 0) >= WC["coverage_min"]
              and w_e1.get("frame_end") == 19
              and lv_e1 == 18,
              str({"usable": win_e1.get("usable"),
                   "coverage": win_e1.get("coverage"),
                   "window": w_e1, "last_valid_frame": lv_e1}))
        # E2：本窗口有效观测为空 → last_valid_frame=null（不回取前窗帧 9）。
        status_e2 = [[str(f), "valid"] for f in range(40)]
        for f in range(10, 20):
            status_e2[f][1] = "missing"
        dets_e2 = [r for r in dets_b if not (10 <= int(r[0]) <= 19)]
        trks_e2 = [r for r in trks_b if not (10 <= int(r[0]) <= 19)]
        loaded_e2, joint_e2 = build_scene(td / "e2", dets_e2, trks_e2,
                                          "sess_e2", tw.CFG_A,
                                          status_rows=status_e2,
                                          corridor=True)
        out_e2 = integrate(joint_e2, loaded_e2, 1, references=refs_b,
                           gating_params=gp_m3)
        win_e2 = window_product(joint_e2, 1)[1]
        w_e2 = out_e2.get("window") or {}
        lv_e2 = max((f for f, st in
                     (loaded_e2.get("frame_status") or {}).items()
                     if st == "valid"
                     and w_e2.get("frame_start") <= f <= w_e2.get("frame_end")),
                    default=None)
        check("E2: 本窗口有效观测为空（10–19 全 missing，usable=false）→ "
              "last_valid_frame=null（无有效观测为 null，不回取前窗有效帧）",
              win_e2.get("usable") is False and lv_e2 is None,
              str({"usable": win_e2.get("usable"),
                   "coverage": win_e2.get("coverage"),
                   "last_valid_frame": lv_e2}))

        # ============================================================
        # F. M7-P0.5 上游最小留痕补丁专项（两键只读快照，授权书 §三/§四）
        # ============================================================
        # ---- F1. 实际出口覆盖 ------------------------------------------
        snap_b = out_b.get("indicator_states_snapshot")
        meta_b = out_b.get("adapter_meta")
        check("F1 B 正常可聚合窗口：adapter 正常完成 → 两键为同次实际快照"
              "（D1–D7 全键；D1 原始峰值密度=手算 6/49；adapter_meta 窗口"
              " usable=true/覆盖 1.0 留痕）",
              isinstance(snap_b, dict)
              and sorted(snap_b.keys()) == ["D1", "D2", "D3", "D4", "D5",
                                            "D6", "D7"]
              and isinstance(meta_b, dict)
              and _num((snap_b.get("D1") or {}).get("value")) is not None
              and abs(snap_b["D1"]["value"] - round(PEAK_6, 6)) < 1e-9
              and (meta_b.get("window") or {}).get("usable") is True
              and abs((meta_b.get("window") or {}).get(
                  "valid_frame_coverage") - 1.0) < 1e-9,
              str({"D1": (snap_b or {}).get("D1"),
                   "window": (meta_b or {}).get("window")}))
        check("F1 A1/A2：adapter 已执行、M4 unavailable（关键域缺失）→ 两键"
              "仍为实际快照（证据留痕不随出口丢失）",
              isinstance(out_a1.get("indicator_states_snapshot"), dict)
              and isinstance(out_a1.get("adapter_meta"), dict)
              and isinstance(out_a2.get("indicator_states_snapshot"), dict)
              and isinstance(out_a2.get("adapter_meta"), dict))
        check("F1 A1b：adapter 已执行、M4 fault（前窗增长基线缺失）→ 两键仍为"
              "实际快照（fault 出口不吞掉已执行证据）",
              isinstance(out_a1b.get("indicator_states_snapshot"), dict)
              and isinstance(out_a1b.get("adapter_meta"), dict))
        check("F1 C7：M2 config_invalid 提前 fault（adapter 未执行）→ 两键"
              "均为 null（不构造空指标快照）",
              out_c7.get("indicator_states_snapshot") is None
              and out_c7.get("adapter_meta") is None)
        check("F1 C8：身份核验提前拒绝（adapter 未执行）→ 两键均为 null",
              out_c8.get("integration_state") == "rejected"
              and out_c8.get("indicator_states_snapshot") is None
              and out_c8.get("adapter_meta") is None)
        # 实际区域配置缺失：两区 ROI 仅配置 A → B 域 M2 region_config_missing
        zones_ab_local = {"camera_id": "cam_01",
                          "coordinate_system": "image_px_top_left_y_down",
                          "zones": [{"name": "A", "type": "corridor",
                                     "x1": 0, "y1": 0, "x2": 49, "y2": 100},
                                    {"name": "B", "type": "open",
                                     "x1": 50, "y1": 0, "x2": 100,
                                     "y2": 100}]}
        calib_rm = dict(wiring.CALIB, session_id="sess_f_rm")
        d_rm = wiring.make_dir(td / "f_rm", dets_b, trks_b, n_frames=40,
                               calib=calib_rm, session="sess_f_rm",
                               zones_cam=zones_ab_local)
        loaded_rm, joint_rm = wi.trusted_consume(
            d_rm, coverage_min=WC["coverage_min"],
            window_frames=WC["window_frames"],
            step_frames=WC["step_frames"],
            zone_cfgs={"A": tw.CFG_A}, min_samples=WC["min_samples"])
        out_rm = wi.integrate_window(
            joint=joint_rm, loaded=loaded_rm, zone="B", window_index=1,
            identity=tw.make_identity(joint_rm, "B", 1, refs_b),
            references=refs_b,
            current_scopes={"D4": dict(tw.D4_SCOPE)},
            domain_context=None, allow_d7_candidate=False,
            gating_params=gp_m3)
        check("F1 区域配置缺失：M2 region_config_missing 提前退出（adapter 未"
              "执行）→ 两键均为 null",
              (joint_rm.get("meta", {}).get("csi_applicability", {})
               .get("B", {}).get("region_config_missing") is True
               and out_rm.get("output_state") == "unavailable"
               and out_rm.get("indicator_states_snapshot") is None
               and out_rm.get("adapter_meta") is None),
              str({"state": out_rm.get("output_state"),
                   "reason": out_rm.get("reason")}))
        # D7 默认 pending 与显式候选接线（真实模块接线，非伪造统计）
        check("F1 D7 默认入口：adapter_meta.d7_online 保守 pending（null）、"
              "d7_note 标注未开启",
              (meta_b.get("d7_online") is None
               and "未开启" in (out_b.get("d7_note") or "")),
              str({"d7_online": (meta_b or {}).get("d7_online"),
                   "note": out_b.get("d7_note")}))
        out_d7 = wi.integrate_window(
            joint=joint_b, loaded=loaded_b, zone="A", window_index=1,
            identity=ident_b, references=refs_b,
            current_scopes={"D4": dict(tw.D4_SCOPE)},
            domain_context=d6_ctx(joint_b, ident_b),
            allow_d7_candidate=True, gating_params=gp_m3)
        check("F1 D7 显式候选接线：integrated/computable、两键为实际快照且 "
              "adapter_meta.d7_online 为实际统计留痕（与顶层 d7_online 一致，"
              "D7 指标状态含真实值与样本数）",
              out_d7.get("integration_state") == "integrated"
              and out_d7.get("output_state") == "computable"
              and isinstance(out_d7.get("indicator_states_snapshot"), dict)
              and isinstance((out_d7.get("adapter_meta") or {})
                             .get("d7_online"), dict)
              and (out_d7.get("adapter_meta") or {}).get("d7_online")
              == out_d7.get("d7_online")
              and _num((out_d7["indicator_states_snapshot"].get("D7") or {})
                       .get("value")) is not None,
              str({"state": out_d7.get("integration_state"),
                   "d7": (out_d7.get("adapter_meta") or {})
                   .get("d7_online")}))
        # D7 提前拒绝（前缀对账/d7_binding/d7_fps）：三处均经 _reject 出口，
        # 且 D7 统计由同次受信任调用内部生成、绑定恒一致——真实构造无法在
        # 不伪造内部状态的情况下触发该出口。按授权书 §四.A 明确说明原因并
        # 以源码覆盖登记（不伪造成功结果）：adapter 执行前的全部返回出口
        # 均为 _reject（两键 null，C8 实测）或两键显式 null 的 M2 提前返回
        # （C7 与本 F1 区域配置缺失实测）。
        src_wi = Path(wi.__file__).read_text(encoding="utf-8")
        seg_pre = src_wi.split("def integrate_window", 1)[1]
        seg_pre = seg_pre.split("built = wa.build_indicator_states", 1)[0]
        check("F1 D7 提前拒绝：源码覆盖——adapter 执行前 6 处返回出口中 D7 "
              "三处拒绝均经 _reject（两键 null），M2 两处提前返回显式 null",
              seg_pre.count("return _reject(") == 4
              and seg_pre.count('return {"integration_state": "integrated"')
              == 2
              and seg_pre.count('"indicator_states_snapshot": None') == 2
              and seg_pre.count('"adapter_meta": None') == 2,
              str({"reject": seg_pre.count("return _reject("),
                   "early": seg_pre.count(
                       'return {"integration_state": "integrated"')}))
        # D1 degraded / 低覆盖 / 真实零值 / D3 成分状态
        check("F1 C6 D1 degraded：快照如实留痕（status=degraded、"
              "scoring_eligible=false），与 M4 剥夺资格一致",
              (out_c6.get("indicator_states_snapshot") or {}).get(
                  "D1", {}).get("status") == "degraded"
              and (out_c6.get("indicator_states_snapshot") or {}).get(
                  "D1", {}).get("scoring_eligible") is False
              and "D1" not in (out_c6.get("raw_valid_set") or []),
              str((out_c6.get("indicator_states_snapshot") or {}).get("D1")))
        check("F1 C4 低覆盖：adapter_meta.window.usable=false、覆盖 0.7 如实"
              "留痕（全局质量不达标）",
              (out_lo4.get("adapter_meta") or {}).get("window", {})
              .get("usable") is False
              and abs((out_lo4.get("adapter_meta") or {}).get("window", {})
                      .get("valid_frame_coverage") - 0.7) < 1e-9,
              str((out_lo4.get("adapter_meta") or {}).get("window")))
        check("F1 E2 空有效观测：adapter_meta.window 覆盖 0.0、usable=false "
              "如实留痕",
              (out_e2.get("adapter_meta") or {}).get("window", {})
              .get("usable") is False
              and (out_e2.get("adapter_meta") or {}).get("window", {})
              .get("valid_frame_coverage") == 0.0,
              str((out_e2.get("adapter_meta") or {}).get("window")))
        check("F1 真实零值与 D3 成分状态：D7 显式接线 n_excluded=0 以真实 0 "
              "留痕（非 null）；B 快照 D3 两成分原始值（N_stag=2、growth=2.0）"
              "与 M3 快照一致",
              (out_d7.get("adapter_meta") or {}).get("d7_online", {})
              .get("n_excluded") == 0
              and (snap_b.get("D3") or {}).get("components")
              == {"N_stag": n_raw, "growth_per_s": g_raw},
              str({"n_excluded": (out_d7.get("adapter_meta") or {})
                   .get("d7_online", {}).get("n_excluded"),
                   "D3": (snap_b or {}).get("D3")}))

        # ---- F2. 深拷贝隔离（观察真实调用，不 mock 成功结果）----------
        calls = {"n": 0}
        real_build = wa.build_indicator_states
        captured = {}

        def spy_build(*args, **kwargs):
            calls["n"] += 1
            built = real_build(*args, **kwargs)
            captured["built"] = built
            return built

        wi.wa.build_indicator_states = spy_build
        try:
            out_spy = integrate(joint_b, loaded_b, 1, references=refs_b,
                                gating_params=gp_m3, identity=ident_b,
                                domain_context=d6_ctx(joint_b, ident_b))
        finally:
            wi.wa.build_indicator_states = real_build
        snap_spy = out_spy["indicator_states_snapshot"]
        meta_spy = out_spy["adapter_meta"]
        check("F2: adapter 同次实际执行仅一次（对真实调用观察计数=1，不 mock、"
              "不重跑、不另起调用）",
              calls["n"] == 1,
              str(calls))
        check("F2: 两快照与同次实际 adapter 产物值相等但为独立深拷贝（嵌套对象"
              "亦不同一，非浅拷贝冒充）",
              snap_spy == captured["built"]["indicator_states"]
              and meta_spy == captured["built"]["meta"]
              and snap_spy is not captured["built"]["indicator_states"]
              and meta_spy is not captured["built"]["meta"]
              and snap_spy["D1"] is not captured["built"]
              ["indicator_states"]["D1"]
              and meta_spy["window"] is not captured["built"]["meta"]
              ["window"])
        # 修改快照嵌套字段 → 不污染 joint/loaded/gating/scores/d7_online
        joint_digest_before = wi._joint_digest(joint_b)
        loaded_digest_before = wi.loaded_payload_digest(loaded_b)
        gating_before = copy.deepcopy(out_spy["gating"])
        scores_before = copy.deepcopy(out_spy["scores"])
        d7_before = copy.deepcopy(out_spy["d7_online"])
        snap_spy["D1"]["value"] = 999.9
        snap_spy["D3"]["components"]["N_stag"] = 999
        meta_spy["window"]["usable"] = "forged"
        check("F2: 修改快照嵌套字段不污染 joint/loaded（可信印记与载荷摘要"
              "不变）、不污染 gating/scores/d7_online、不回写实际 adapter "
              "产物",
              wi._joint_digest(joint_b) == joint_digest_before
              and wi.loaded_payload_digest(loaded_b) == loaded_digest_before
              and out_spy["gating"] == gating_before
              and out_spy["scores"] == scores_before
              and out_spy["d7_online"] == d7_before
              and captured["built"]["indicator_states"]["D1"]["value"]
              != 999.9,
              str({"joint_digest": wi._joint_digest(joint_b)
                   == joint_digest_before}))
        # 不影响下一次真实窗口消费（同 joint 窗 2 真实消费）
        ident_b_w2 = tw.make_identity(joint_b, "A", 2, refs_b)
        out_spy_w2 = integrate(joint_b, loaded_b, 2, references=refs_b,
                               gating_params=gp_m3, identity=ident_b_w2,
                               domain_context=d6_ctx(joint_b, ident_b_w2))
        check("F2: 污染快照后同 joint 下一窗口真实消费不受影响（integrated、"
              "新快照为真实值而非污染值）",
              out_spy_w2.get("integration_state") == "integrated"
              and _num((out_spy_w2["indicator_states_snapshot"].get("D1") or {})
                       .get("value")) is not None
              and abs(out_spy_w2["indicator_states_snapshot"]["D1"]["value"]
                      - round(PEAK_6, 6)) < 1e-9,
              str({"state": out_spy_w2.get("integration_state"),
                   "D1": (out_spy_w2.get("indicator_states_snapshot") or {})
                   .get("D1")}))
        # 反向：修改既有返回/实际来源 → 不污染已返回快照
        out_spy["gating"]["reason"] = "forged"
        out_spy["scores"]["V_score"] = []
        captured["built"]["indicator_states"]["D4"]["value"] = -1.0
        check("F2: 反向修改既有返回（gating/scores）与实际 adapter 产物来源均"
              "不污染已返回快照",
              snap_spy["D1"]["value"] == 999.9
              and snap_spy["D3"]["components"]["N_stag"] == 999
              and meta_spy["window"]["usable"] == "forged"
              and snap_spy["D4"]["value"] != -1.0,
              str({"D1": snap_spy["D1"], "D4": snap_spy["D4"]}))

        # ---- F3. 原计算行为不变（同输入重跑 + 严格序列化；跨版本基线
        #      深相等对照证据见 PR 交付评论：独立旧版 worktree 06c078b）--
        out_b2 = integrate(joint_b, loaded_b, 1, references=refs_b,
                           gating_params=gp_m3, identity=ident_b,
                           domain_context=d6_ctx(joint_b, ident_b))

        def _strip_new(d):
            return {k: v for k, v in d.items()
                    if k not in ("indicator_states_snapshot", "adapter_meta")}

        check("F3: 同一实际合成输入/配置/窗口重跑，剔除新增两键后 integrate_"
              "window 输出深度相等（原计算行为不变）",
              _strip_new(out_b2) == _strip_new(out_b))
        agg_b3 = m5.aggregate_candidate(copy.deepcopy(out_b2))
        agg_b4 = m5.aggregate_candidate(copy.deepcopy(out_b2))
        check("F3: M5 聚合重跑深度一致（base/adjusted/denominator 不变）",
              agg_b3 == agg_b4
              and agg_b3.get("csi_base_candidate")
              == agg_b.get("csi_base_candidate")
              and agg_b3.get("csi_adjusted_candidate")
              == agg_b.get("csi_adjusted_candidate"))
        tr_b3 = m6.LevelTracker(LV_CFG)
        lv_b3 = tr_b3.consume(copy.deepcopy(out_b2),
                              m5.aggregate_candidate(copy.deepcopy(out_b2)))
        check("F3: M6 等级映射与持续确认一致（首窗 evaluated/pending、"
              "level 由 adjusted 映射）",
              lv_b3.get("evaluation_state") == "evaluated"
              and lv_b3.get("level_candidate")
              == m6.map_level(agg_b.get("csi_adjusted_candidate"), LV_CFG)
              and lv_b3.get("confirmation", {}).get("counter") == 1)
        json_ok = True
        json_err = ""
        try:
            json.dumps(out_b2, sort_keys=True, ensure_ascii=False,
                       allow_nan=False)
            json.dumps(out_b2["indicator_states_snapshot"], sort_keys=True,
                       ensure_ascii=False, allow_nan=False)
            json.dumps(out_b2["adapter_meta"], sort_keys=True,
                       ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError) as e:
            json_ok, json_err = False, str(e)
        check("F3: 合法输出及两新增快照通过严格 JSON allow_nan=False 序列化"
              "（无非有限数值/不可序列化对象）",
              json_ok, json_err)


if __name__ == "__main__":
    main()
    if FAILS:
        print("\nM7-P0 同源证据检查点失败用例：", FAILS)
        raise SystemExit(1)
    print("\nM7-P0/P0.5 同源证据检查点全部通过：A1/A2 并发正例、B 即时提示独立 "
          "+ M4 分支覆盖 + 无触发对照（同身份/D6 上下文）、C 负向证据（含 "
          "C9/C9b 结构矛盾及 C10 gating 拼接反例）、D 多触发与 D3 解释完整性、"
          "E last_valid_frame 闭区间纪律、F M7-P0.5 两键留痕专项（出口覆盖/深"
          "拷贝隔离/行为不变）")
