# -*- coding: utf-8 -*-
"""CSI 候选窗口集成验收测试（handoff v3.11 授权 P0.4 + v3.12 复审整改 C）。

链路均为**实际模块调用**（trusted_consume → csi_window_adapter →
csi_quality_gate → csi_inmv，D7 另经 csi_dwell_online），禁止手拼最终
输出字典。覆盖：

原 P0.4 十二组场景（1–12，S9c 门槛 3 恢复资格的预期已按整改 B4 删除，
改为门槛 3 显式拒绝）：

1. 两会话、两区域、多窗口正常集成；
2. A/B 区域数据互换及同标签不同载荷（指纹拒绝）；
3. 错误窗口、旧参考、错误 ROI、标定与时间基不匹配；
4. 相同可靠前缀、不同未来延伸，D7 历史结果保持不变；
5. 缺失参考、错误单位、非法参考界；
6. 低覆盖、样本不足及跟踪可靠性不足；
7. 真实零值与 None 区分；
8. D7 合格时成为第四个候选有效域；
9. D7 不合格后重新判定最终有效域数量；
10. 关键域缺失时禁止获得综合评分资格；
11. 默认旧入口仍保持 D7 pending；
12. 所有入口 CSI/level 恒 null、formal=false。

整改 C 针对性反例（13–24，对应复审裁定 §五 1–12）：

13. 合法 W1 身份消费合法 W2 请求 → 拒绝；
14. 非法请求索引（字符串/bool/浮点/负/越界）；
15. 必需指纹缺失、部分指纹、必需文件缺失、无可信印记 joint；
16. loaded 内存载荷被替换（跨会话/会话字段篡改）；
17. 原 meta 下 joint 动态/占用/D1 窗口结果被替换（可信印记摘要拒绝）；
18. 前缀帧状态错配（loaded 篡改）/joint 帧缺失与重复；
19. 同参考版本不同配置内容（参考内容摘要拒绝）；
20. A 区 D4 参考错误用于 B 区（D4 保守 missing，不拒绝整窗）；
21. 主方向已配置但 D6 单向准入证据缺失/错绑 → D6 保守 missing；
    证据绑定齐全 → D6 有效；
22. 字符串及整数候选开关 → 显式 ValueError；
23. 门槛 3 不得恢复候选资格（显式 ValueError，不得降低）；
24. 原始门控 computable 但归一化参考失败后最终资格不足。

限定收尾 A/B/C（第二轮复审裁定，FA–FC）：

FA1 读取/计算期间输入被替换（构造即拒绝）；FA2 同区域同人数仅
track_id 变化（frame≥20 换 ID）→ loaded 实际载荷指纹拒绝；FA3 内存
标定/ROI 变化拒绝；FA4 已登记 calib/count_curve 从 loaded/identity
清单删除 → 双向一致拒绝；FA5 frame_status 缺帧不得默认 VALID；
FB1 实际 live 场景使用 entry 阶段参考 → D4 missing；FB2 用途错配；
FB3 无显式用途准入配置不擅造映射；FB4 调用方 stage 错误不经静默
重写恢复资格；FB5 同方向版本不同向量 → D6 missing；FC1 真实 D7 旧窗
结果误用/无可信窗口标记 → adapter missing；FC2 ok 与样本数矛盾；
FC3 统计配置快照与共享配置不一致；FC4 非字典 identity/None/巨大
fps 明确拒绝不崩溃。

**合成证据隔离声明（整改 B1）**：本文件全部参考（admission 证据
"synthetic_fixture_not_real_cosign"）与会签（wiring.SIGNOFFS 合成夹具）
均为合成测试夹具，仅驱动候选链路验收，**不冒充真实会签或实际采集
结果**；正式参考准入与会签仍待真实证据。

用法（仓库根目录）：
    python code/tests/test_csi_window_integration.py
"""
import copy
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "tests"))
import csi_rules as cr                       # noqa: E402
import csi_inmv as m3                        # noqa: E402
import csi_window_adapter as wa              # noqa: E402
import csi_window_integration as wi            # noqa: E402
import csi_dwell_online as d7mod             # noqa: E402  PR #25 已验收统计
import rq2_joint_consume as rj               # noqa: E402
import test_csi_m1_m2_m4_wiring as wiring    # noqa: E402  复用 v1.3 合法目录构造

FPS = wiring.FPS
N_FRAMES = 30                 # 3 窗：[0,9] / [10,19] / [20,29]
WIN = 10
FAILS = []

CALIB = wiring.CALIB
SIGNOFFS = wiring.SIGNOFFS    # 合成会签夹具（非真实会签，见模块声明）

ZONES_AB = {"camera_id": "cam_01",
            "coordinate_system": "image_px_top_left_y_down",
            "zones": [{"name": "A", "type": "corridor",
                       "x1": 0, "y1": 0, "x2": 49, "y2": 100},
                      {"name": "B", "type": "open",
                       "x1": 50, "y1": 0, "x2": 100, "y2": 100}]}
ZONES_AO = {"camera_id": "cam_01",
            "coordinate_system": "image_px_top_left_y_down",
            "zones": [{"name": "A", "type": "open", "x1": 0, "y1": 0,
                       "x2": 100, "y2": 100}]}
# 合成准入证据隔离标注（不得冒充真实会签/实际采集，整改 B1）
SYNTHETIC_EVIDENCE = "synthetic_fixture_not_real_cosign"
# 收尾 B：D4 用途候选准入配置（显式声明 basis+版本+合成证据留痕；不得
# 擅造 region_purpose → D4 语义映射；缺失 → D4 保守 missing）
D4_PURPOSE_ADM = {"basis": "normal_circulation",
                  "version": "d4p-cand-v1",
                  "evidence": SYNTHETIC_EVIDENCE}
CFG_A = {"zone_type": "corridor", "bottleneck": "false",
         "activity_phase": "live", "mode": "formal",
         "region_purpose": None,
         "main_directions": {"vector": [1, 0], "version": "md-v1"},
         "d4_purpose_admission": dict(D4_PURPOSE_ADM),
         "signoffs": SIGNOFFS}
CFG_B = {"zone_type": "open", "bottleneck": "false",
         "activity_phase": "live", "mode": "formal",
         "region_purpose": None, "main_directions": None,
         "d4_purpose_admission": dict(D4_PURPOSE_ADM),
         "signoffs": SIGNOFFS}
CFG_AO = {"zone_type": "open", "bottleneck": "false",
          "activity_phase": "live", "mode": "formal",
          "region_purpose": None, "main_directions": None,
          "d4_purpose_admission": dict(D4_PURPOSE_ADM),
          "signoffs": SIGNOFFS}
ZONE_CFGS_AB = {"A": CFG_A, "B": CFG_B}

WC = {"window_frames": WIN, "step_frames": WIN,
      "coverage_min": 0.8, "min_samples": 3}
REF_VERSION = "ref-cand-0.1"
# 合成 D4 阶段参考作用域（space=A；供 A 区消费；B1：他区作用域不得误用）
D4_SCOPE = {"caliber": "person_median_mps", "space": "A",
            "phase": "live", "purpose": "normal_circulation"}


def check(name, cond, detail=""):
    if cond:
        print(f"[PASS] {name}")
    else:
        FAILS.append(name)
        print(f"[FAIL] {name} {detail}")


def scene_ab(offset=0):
    """两区域移动轨迹场景：A 区 3 条、B 区 2 条 +x 慢速（全程在区内，
    窗末在场），速度手算 0.5 m/s（0.5px×0.1m/px÷0.1s）。"""
    dets, trks = [], []
    for f in range(N_FRAMES):
        for tid, x in ((1, 5 + f // 2 + offset),
                       (2, 10 + f // 2 + offset),
                       (3, 15 + f // 2 + offset),
                       (4, 55 + f // 2), (5, 60 + f // 2)):
            dets.append(wiring.box_det(f, x, "20", str(int(x) + 15), "40"))
            trks.append(wiring.box_trk(f, tid, x, "20",
                                       str(int(x) + 15), "40"))
    return dets, trks


def scene_one_leaves():
    """单开放区：tid1/2 全程在场；tid3 第 21 帧后无观测（窗末无在场
    证据 → D7 排除）——D7 样本不足（2 < 3）而 D4 仍有三人在窗速度。"""
    dets, trks = [], []
    for f in range(N_FRAMES):
        for tid, x in ((1, 5 + 2 * f), (2, 10 + 2 * f), (3, 15 + 2 * f)):
            if tid == 3 and f > 21:
                continue
            dets.append(wiring.box_det(f, x, "20", str(x + 15), "40"))
            trks.append(wiring.box_trk(f, tid, x, "20", str(x + 15),
                                       "40"))
    return dets, trks


def build(root, dets, trks, session="sess_1", calib=CALIB,
          zones_cam=ZONES_AB, zone_cfgs=None, status_rows=None,
          calib_session_sync=True, bound=True):
    """可信构造（trusted_consume 实际加载 + 联合消费 + 可信印记）。"""
    zone_cfgs = ZONE_CFGS_AB if zone_cfgs is None else zone_cfgs
    if calib is not None and calib_session_sync:
        calib = dict(calib, session_id=session)   # 标定会话与运行会话一致
    d = wiring.make_dir(root, dets, trks, n_frames=N_FRAMES, calib=calib,
                        session=session, status_rows=status_rows,
                        zones_cam=zones_cam, bound=bound)
    return wi.trusted_consume(
        d, coverage_min=WC["coverage_min"], window_frames=WIN,
        step_frames=WIN, zone_cfgs=zone_cfgs, min_samples=WC["min_samples"])


def build_raw(root, dets, trks, session="sess_raw", zones_cam=ZONES_AB,
              zone_cfgs=None):
    """无可信印记的原始构造（仅用于反例：untrusted_joint 拒绝）。"""
    zone_cfgs = ZONE_CFGS_AB if zone_cfgs is None else zone_cfgs
    calib = dict(CALIB, session_id=session)
    d = wiring.make_dir(root, dets, trks, n_frames=N_FRAMES, calib=calib,
                        session=session, zones_cam=zones_cam)
    loaded = rj.load_model_dir(d)
    joint = rj.joint_consume(loaded, coverage_min=WC["coverage_min"],
                             window_frames=WIN, step_frames=WIN,
                             zone_cfgs=zone_cfgs,
                             min_samples=WC["min_samples"])
    return loaded, joint


def make_identity(joint, zone, w_index, references=None,
                  ref_version=REF_VERSION):
    refs = references if references is not None else make_references()
    return wi.build_default_identity(joint, None, zone, w_index,
                                     dict(WC), ref_version, refs)


def make_references(d4_mu=2.5, d7=True, d1_unit=None, d7_bounds=None):
    b = {"D1": {"low": 0.2, "high": 2.0,
                "unit": d1_unit or cr.DOMAIN_UNITS["D1"]},
         "D3": {"N_stag": {"low": 0, "high": 10, "unit": "人"},
                "growth_per_s": {"low": 0, "high": 1, "unit": "人/s"}},
         "D6": {"low": 0.0, "high": 1.0, "unit": cr.DOMAIN_UNITS["D6"]}}
    if d7:
        b["D7"] = d7_bounds or {"low": 0, "high": 29,
                                "unit": cr.DOMAIN_UNITS["D7"]}
    # 合成准入证据（隔离标注，不得冒充真实会签/实际采集结果）
    return {"config_version": REF_VERSION, "bounds": b,
            "D4": {"mu": d4_mu, "unit": cr.DOMAIN_UNITS["D4"],
                   "version": "d4ref-v1",
                   "admission": {"basis": "normal_circulation",
                                 "evidence": SYNTHETIC_EVIDENCE},
                   "scope": dict(D4_SCOPE)}}


def integrate(joint, loaded, zone, w_index=2, identity=None,
              references=None, allow_d7=False, gating_params=None,
              domain_context=None, current_scopes=None):
    refs = references if references is not None else make_references()
    ident = identity if identity is not None else make_identity(
        joint, zone, w_index, refs)
    return wi.integrate_window(
        joint=joint, loaded=loaded, zone=zone, window_index=w_index,
        identity=ident, references=refs,
        current_scopes=current_scopes or {"D4": dict(D4_SCOPE)},
        domain_context=domain_context, allow_d7_candidate=allow_d7,
        gating_params=gating_params)


def null_contract(name, out):
    check(f"{name}: csi/level 恒 null、formal=false、candidate_only",
          out.get("csi") is None and out.get("level") is None
          and out.get("formal_scoring_permitted") is False
          and out.get("candidate_only") is True,
          str({k: out.get(k) for k in ("csi", "level")}))


def expect_value_error(name, fn):
    try:
        fn()
    except ValueError:
        check(name, True)
    else:
        check(name, False, "未抛出 ValueError")


def main():
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)

        # ==== 场景 1：两会话、两区域、多窗口正常集成 =====================
        dets1, trks1 = scene_ab()
        loaded1, joint1 = build(td / "s1a", dets1, trks1, session="sess_1")
        dets2, trks2 = scene_ab(offset=7)
        loaded2, joint2 = build(td / "s1b", dets2, trks2, session="sess_2")

        for (loaded, joint, sess, zone) in (
                (loaded1, joint1, "sess_1", "A"),
                (loaded1, joint1, "sess_1", "B"),
                (loaded2, joint2, "sess_2", "A")):
            for w in (1, 2):   # 窗 0 为首窗（growth 未形成，M4 既有 fault 语义）
                out = integrate(joint, loaded, zone, w)
                check(f"S1 {sess}/{zone}/W{w} 集成成功且身份回声一致",
                      out["integration_state"] == "integrated"
                      and out["identity_echo"]["identity"]["session_id"]
                      == sess
                      and out["window"]["index"] == w)
                check(f"S1 {sess}/{zone}/W{w} V_score ⊆ V ⊆ A 且 "
                      "critical ⊆ A",
                      set(out["V_score"]) <= set(out["raw_valid_set"])
                      <= set(out["applicable"])
                      and set(out["critical"]) <= set(out["applicable"]))
                check(f"S1 {sess}/{zone}/W{w} 原始门控状态与最终资格分列",
                      out["raw_gate_state"] == out["output_state"]
                      and "candidate_scoring_eligible" in
                      out["final_qualification"])
                check(f"S1 {sess}/{zone}/W{w} 参考配置版本与内容摘要留痕",
                      out["reference_config"]["config_version"]
                      == REF_VERSION
                      and isinstance(out["reference_config"]["digest"], str)
                      and len(out["reference_config"]["digest"]) == 64)
                null_contract(f"S1 {sess}/{zone}/W{w}", out)
        # D4 手算：v=0.5、μ=2.5 → (2.5−0.5)/2.5×100 = 80.0（A 区，作用域匹配）
        out_a2 = integrate(joint1, loaded1, "A", 2)
        d4 = out_a2["scores"]["scores"]["D4"]
        check("S1 D4 候选分值手算 80.0（阶段参考偏离率，未舍入）",
              not d4["missing"] and abs(d4["normalized"] - 80.0) < 1e-9
              and d4["raw"] == 0.5, str(d4))
        check("S1 候选综合评分资格判定存在且带依据",
              "candidate_scoring_eligible" in
              out_a2["final_qualification"]
              and isinstance(out_a2["final_qualification"]["reasons"],
                             list))
        # B1：消费 B 区时唯一 D4 参考作用域为 A → D4 保守 missing（他区
        # 作用域不得套用到 B 区，整窗不拒绝）
        out_b2 = integrate(joint1, loaded1, "B", 2)
        d4b = out_b2["scores"]["scores"]["D4"]
        check("S1/B1 B 区消费 A 区 D4 参考 → D4 保守 missing（不拒绝整窗）",
              out_b2["integration_state"] == "integrated"
              and d4b["missing"] and "B" not in out_b2["V_score"],
              str(d4b["reason"]))

        # ==== 场景 2：A/B 区域互换 + 同标签不同载荷 =====================
        # (a) 同标签不同载荷：两目录同 session_id、不同轨迹内容
        dets_x, trks_x = scene_ab(offset=3)
        loaded_x, joint_x = build(td / "s2x", dets_x, trks_x,
                                  session="sess_1")
        ident_stale = make_identity(joint1, "A", 2)   # sess_1 但旧载荷指纹
        out = wi.integrate_window(
            joint=joint_x, loaded=loaded_x, zone="A", window_index=2,
            identity=ident_stale, references=make_references())
        check("S2a 同标签不同载荷（旧快照指纹）→ 保守拒绝",
              out["integration_state"] == "rejected"
              and any("input_fingerprints" in r
                      for r in out["rejection_reasons"]),
              str(out["rejection_reasons"]))
        null_contract("S2a", out)
        # (b) A/B 区域数据互换：声明 B 却请求消费 A 的窗口
        ident_swap = make_identity(joint1, "A", 2)
        ident_swap["zone_id"] = "B"
        out = wi.integrate_window(
            joint=joint1, loaded=loaded1, zone="A", window_index=2,
            identity=ident_swap, references=make_references())
        check("S2b A/B 区域互换（声明 zone B 请求 zone A）→ 拒绝",
              out["integration_state"] == "rejected"
              and any("zone_id" in r for r in out["rejection_reasons"]),
              str(out["rejection_reasons"]))
        # (c) A/B ROI 互换：第二目录 ROI 几何互换（同会话标签）
        zones_ba = {"camera_id": "cam_01",
                    "coordinate_system": "image_px_top_left_y_down",
                    "zones": [dict(ZONES_AB["zones"][1], name="A"),
                              dict(ZONES_AB["zones"][0], name="B")]}
        loaded_ba, joint_ba = build(td / "s2c", dets1, trks1,
                                    session="sess_1",
                                    zones_cam=zones_ba)
        out = wi.integrate_window(
            joint=joint_ba, loaded=loaded_ba, zone="A", window_index=2,
            identity=make_identity(joint1, "A", 2),
            references=make_references())
        check("S2c ROI 版本互换（roi_version 指纹不符）→ 拒绝",
              out["integration_state"] == "rejected"
              and any("roi_version" in r for r in out["rejection_reasons"]),
              str(out["rejection_reasons"]))

        # ==== 场景 3：错误窗口 / 旧参考 / 错误 ROI / 标定 / 时间基 ======
        ident = make_identity(joint1, "A", 2)
        ident["window"] = {"index": 2, "frame_start": 20, "frame_end": 30}
        out = integrate(joint1, loaded1, "A", 2, identity=ident)
        check("S3a 错误窗口边界 → 拒绝",
              out["integration_state"] == "rejected"
              and any("窗口" in r or "window" in r
                      for r in out["rejection_reasons"]),
              str(out["rejection_reasons"]))
        out = integrate(joint1, loaded1, "A", 2,
                        identity=make_identity(joint1, "A", 2,
                                               ref_version="ref-old-0.0"))
        check("S3b 旧参考版本（身份绑定 ref 与注入 references 不符）→ 拒绝",
              out["integration_state"] == "rejected"
              and any("reference_version" in r
                      for r in out["rejection_reasons"]),
              str(out["rejection_reasons"]))
        ident = make_identity(joint1, "A", 2)
        ident["roi_version"] = "0" * 64
        out = integrate(joint1, loaded1, "A", 2, identity=ident)
        check("S3c 错误 ROI 版本 → 拒绝",
              out["integration_state"] == "rejected"
              and any("roi_version" in r for r in out["rejection_reasons"]))
        ident = make_identity(joint1, "A", 2)
        ident["calibration_version"] = "calib-other"
        out = integrate(joint1, loaded1, "A", 2, identity=ident)
        check("S3d 标定版本不匹配 → 拒绝",
              out["integration_state"] == "rejected"
              and any("calibration_version" in r
                      for r in out["rejection_reasons"]))
        ident = make_identity(joint1, "A", 2)
        ident["time_base"] = "video_relative_unix"
        out = integrate(joint1, loaded1, "A", 2, identity=ident)
        check("S3e 时间基冲突（非固定帧率离线契约）→ 拒绝",
              out["integration_state"] == "rejected"
              and any("time_base" in r for r in out["rejection_reasons"]))
        ident = make_identity(joint1, "A", 2)
        ident["window"]["index"] = 9
        out = integrate(joint1, loaded1, "A", 2, identity=ident)
        check("S3f 错误窗口序号（越界）→ 拒绝",
              out["integration_state"] == "rejected"
              and any("window.index" in r for r in out["rejection_reasons"]))

        # ==== 场景 4：相同可靠前缀、不同未来延伸，D7 历史结果不变 ======
        def prefix_scene(future):
            dets, trks = [], []
            for f in range(N_FRAMES):
                if f < 20:
                    xs = (5 + 2 * f, 10 + 2 * f, 15 + 2 * f)   # 共同前缀
                elif future == "stay":
                    xs = (43, 48, 53)
                else:                                            # 未来终止
                    xs = None
                if xs is None:
                    continue
                for tid, x in zip((1, 2, 3), xs):
                    dets.append(wiring.box_det(f, x, "20", str(x + 15),
                                               "40"))
                    trks.append(wiring.box_trk(f, tid, x, "20",
                                               str(x + 15), "40"))
            return dets, trks

        dets_stay, trks_stay = prefix_scene("stay")
        dets_out, trks_out = prefix_scene("out")
        loaded_s, joint_s = build(td / "s4stay", dets_stay, trks_stay,
                                    session="sess_p", zones_cam=ZONES_AO,
                                    zone_cfgs={"A": CFG_AO})
        loaded_t, joint_t = build(td / "s4out", dets_out, trks_out,
                                    session="sess_p", zones_cam=ZONES_AO,
                                    zone_cfgs={"A": CFG_AO})
        o_stay = wi.integrate_window(
            joint=joint_s, loaded=loaded_s, zone="A", window_index=1,
            identity=make_identity(joint_s, "A", 1),
            references=make_references(), current_scopes={"D4": dict(
                D4_SCOPE)}, allow_d7_candidate=True)
        o_out = wi.integrate_window(
            joint=joint_t, loaded=loaded_t, zone="A", window_index=1,
            identity=make_identity(joint_t, "A", 1),
            references=make_references(), current_scopes={"D4": dict(
                D4_SCOPE)}, allow_d7_candidate=True)
        check("S4 相同前缀不同未来：D7 在线统计结果（中位/样本/质量）不变",
              o_stay["d7_online"] == o_out["d7_online"]
              and o_stay["scores"]["scores"]["D7"]
              == o_out["scores"]["scores"]["D7"],
              f"stay={o_stay['scores']['scores']['D7']} "
              f"out={o_out['scores']['scores']['D7']}")
        check("S4 历史窗口 D7 分值有效（含候选归一化快照）",
              not o_stay["scores"]["scores"]["D7"]["missing"])
        check("S4 截至窗末完整前缀对账通过（identity/future 因果性保留）",
              o_stay["integration_state"] == "integrated"
              and o_out["integration_state"] == "integrated")
        null_contract("S4", o_stay)

        # ==== 场景 5：缺失参考 / 错误单位 / 非法参考界 ===================
        out = integrate(joint1, loaded1, "A", 2,
                        references=make_references(d7=False), allow_d7=True)
        d7 = out["scores"]["scores"]["D7"]
        check("S5a D7 缺失参考 → missing 并退出 V_score",
              d7["missing"] and "D7" not in out["V_score"]
              and "reference_invalid" in d7["reason"],
              str(d7["reason"]))
        out = integrate(joint1, loaded1, "A", 2,
                        references=make_references(d1_unit="m/s"))
        d1 = out["scores"]["scores"]["D1"]
        check("S5b D1 参考单位错误 → missing 并退出 V_score",
              d1["missing"] and "D1" not in out["V_score"]
              and "unit" in d1["reason"], str(d1["reason"]))
        for label, bounds in (("L=U", {"low": 5, "high": 5, "unit": "s"}),
                              ("L>U", {"low": 9, "high": 1, "unit": "s"}),
                              ("NaN 界", {"low": float("nan"), "high": 1,
                                          "unit": "s"})):
            out = integrate(joint1, loaded1, "A", 2, allow_d7=True,
                            references=make_references(d7_bounds=bounds))
            d7 = out["scores"]["scores"]["D7"]
            check(f"S5c D7 非法参考界（{label}）→ missing，不生成伪分值",
                  d7["missing"] and "D7" not in out["V_score"]
                  and "reference_invalid" in d7["reason"],
                  str(d7["reason"]))

        # ==== 场景 6：低覆盖 / 样本不足 / 跟踪可靠性不足 ================
        low_status = [[str(f), "valid" if f % 2 == 0 else "invalid"]
                      for f in range(N_FRAMES)]
        dets_l = [r for r in dets1 if int(r[0]) % 2 == 0]
        trks_l = [r for r in trks1 if int(r[0]) % 2 == 0]
        loaded_l, joint_l = build(td / "s6low", dets_l, trks_l,
                                  session="sess_low",
                                  status_rows=low_status)
        out = integrate(joint_l, loaded_l, "A", 2, allow_d7=True)
        check("S6a 低覆盖窗口：原始门控不可用、候选资格剥夺",
              out["output_state"] == "unavailable"
              and out["final_qualification"]["candidate_scoring_eligible"]
              is False, str(out["final_qualification"]["reasons"]))
        check("S6a 低覆盖：D7 在线统计质量状态低覆盖（不产出中位）",
              out["d7_online"]["quality_state"] == "low_coverage",
              str(out["d7_online"]))
        null_contract("S6a", out)
        # 样本不足：tid3 窗中途消失 → 窗末在场仅 2 人 < min_samples=3
        dets_f, trks_f = scene_one_leaves()
        loaded_f, joint_f = build(td / "s6few", dets_f, trks_f,
                                  session="sess_few", zones_cam=ZONES_AO,
                                  zone_cfgs={"A": CFG_AO})
        out = integrate(joint_f, loaded_f, "A", 2, allow_d7=True)
        check("S6b 样本不足：D7 统计 insufficient_samples → 不入原始 V",
              out["d7_online"]["quality_state"] == "insufficient_samples"
              and "D7" not in out["raw_valid_set"]
              and out["scores"]["scores"]["D7"]["missing"],
              str(out["d7_online"]))
        m_g = {m["domain"]: m["reason"] for m in out["gating"]["missing"]}
        check("S6b M4 明细保留 D7 结构化质量原因",
              m_g.get("D7") == "dwell_online_insufficient_samples",
              str(m_g))
        # 跟踪可靠性不足：frame_status 大量 invalid（低覆盖剥夺窗口资格）
        bad_status = [[str(f), "valid" if f % 5 else "invalid"]
                      for f in range(N_FRAMES)]
        dets_b = [r for r in dets1 if int(r[0]) % 5]
        trks_b = [r for r in trks1 if int(r[0]) % 5]
        loaded_b, joint_b = build(td / "s6bad", dets_b, trks_b,
                                  session="sess_bad", status_rows=bad_status)
        out = integrate(joint_b, loaded_b, "A", 2, allow_d7=True)
        check("S6c 跟踪可靠性不足（覆盖不足窗口资格剥夺/D7 降级）",
              out["final_qualification"]["candidate_scoring_eligible"]
              is False, str(out["final_qualification"]["reasons"]))

        # ==== 场景 7：真实零值与 None 区分 =============================
        loaded_e, joint_e = build(td / "s7empty", [], [], session="sess_e",
                                  bound=False)
        out = integrate(joint_e, loaded_e, "A", 2)
        d1 = out["scores"]["scores"]["D1"]
        d4 = out["scores"]["scores"]["D4"]
        check("S7 真实零值：空场 D1=0.0 有效并按公式给分（非 missing）",
              not d1["missing"] and d1["raw"] == 0.0
              and d1["normalized"] == 0.0,
              str(d1))
        check("S7 None：无样本 D4 missing（raw=None，不按 0）",
              d4["missing"] and d4["raw"] is None,
              str(d4))

        # ==== 场景 8：D7 合格 → 第四个候选有效域 ========================
        loaded_o, joint_o = build(td / "s8open", dets1, trks1,
                                  session="sess_o", zones_cam=ZONES_AO,
                                  zone_cfgs={"A": CFG_AO})
        out = integrate(joint_o, loaded_o, "A", 2, allow_d7=True)
        check("S8 D7 合格成为第四候选有效域：V_score=[D1,D3,D4,D7]",
              out["V_score"] == ["D1", "D3", "D4", "D7"],
              str(out["V_score"]))
        check("S8 候选综合评分资格通过（关键 D1 ∈ V_score，|V_score|=4）",
              out["final_qualification"]["candidate_scoring_eligible"]
              is True, str(out["final_qualification"]["reasons"]))
        # D7 手算：5 人自第 0 帧连续在场，窗 [20,29] 末观测 ts=2.9，
        # 下界=2.9s；L=0,U=29 → 100×2.9/29 = 10.0
        d7 = out["scores"]["scores"]["D7"]
        check("S8 D7 候选分值手算 10.0（秒单位正向映射，未舍入）",
              not d7["missing"] and abs(d7["normalized"] - 10.0) < 1e-9
              and abs(d7["raw"] - 2.9) < 1e-9, str(d7))
        null_contract("S8", out)

        # ==== 场景 9：D7 不合格 → 最终有效域数量重判 ===================
        out = integrate(joint_o, loaded_o, "A", 2, allow_d7=True,
                        gating_params={"min_valid_domains": 8})
        check("S9a D7 合格但门槛 8：仍 insufficient_valid_domains",
              out["V_score"] == ["D1", "D3", "D4", "D7"]
              and not out["final_qualification"][
                  "candidate_scoring_eligible"]
              and any("insufficient_valid_domains" in r
                      for r in out["final_qualification"]["reasons"]),
              str(out["final_qualification"]["reasons"]))
        out = integrate(joint_f, loaded_f, "A", 2, allow_d7=True)
        check("S9b D7 不合格后重判：|V_score|=3 < 4 → 无候选资格",
              out["V_score"] == ["D1", "D3", "D4"]
              and not out["final_qualification"][
                  "candidate_scoring_eligible"]
              and any("insufficient_valid_domains" in r
                      for r in out["final_qualification"]["reasons"]),
              str((out["V_score"], out["final_qualification"]["reasons"])))
        # 整改 B4：S9c（门槛 3 恢复资格）已删除——门槛 3 显式拒绝，见 C23

        # ==== 场景 10：关键域缺失禁止综合评分资格 ======================
        calib_bad = dict(CALIB, session_id="sess_other")
        loaded_c, joint_c = build(td / "s10cal", dets1, trks1,
                                  session="sess_1", calib=calib_bad,
                                  calib_session_sync=False)
        out = integrate(joint_c, loaded_c, "A", 2, allow_d7=True)
        fq = out["final_qualification"]
        check("S10 关键 D1 缺失 → 禁止候选综合评分资格（critical_missing）",
              fq["candidate_scoring_eligible"] is False
              and any("critical_domain_missing" in r for r in fq["reasons"]),
              str(fq["reasons"]))
        check("S10 关键缺失窗口 csi/level 仍恒 null",
              out["csi"] is None and out["level"] is None)

        # ==== 场景 11：默认旧入口 D7 保持 pending =====================
        app1 = joint1["meta"]["csi_applicability"]["A"]
        dyn_w2 = joint1["dynamic_digest"]["windows"][2]
        wd2 = joint1["windows"][2]["window_density"]["A"]
        built = wa.build_indicator_states("A", app1, dyn_w2, wd2,
                                          joint1["v1_track_segments"])
        check("S11 adapter 默认入口 D7 保守 pending（不接线上统计）",
              built["indicator_states"]["D7"]["status"] == "missing"
              and built["indicator_states"]["D7"]["reason"]
              == "dwell_online_basis_pending"
              and built["meta"]["d7_online"] is None,
              str(built["indicator_states"]["D7"]))
        import csi_quality_gate as m4
        gating = m4.evaluate_gating(app1, built["indicator_states"],
                                    {"coverage_min": 0.8,
                                     "min_samples": 3})
        sc = m3.evaluate_scores(gating,
                                indicator_states=built["indicator_states"],
                                references=make_references())
        check("S11 M3 默认入口 D7 强制 pending（即使原始 V 含 D7 也不评分）",
              sc["scores"]["D7"]["missing"]
              and "pending" in sc["scores"]["D7"]["reason"]
              and "D7" not in sc["V_score"],
              str(sc["scores"]["D7"]["reason"]))
        # 整改 B3：adapter 对非法 D7 候选结构保守 missing（不产出数值）
        forged = {"quality_state": "ok", "n_persons": -1}
        built_bad = wa.build_indicator_states(
            "A", app1, dyn_w2, wd2, joint1["v1_track_segments"],
            d7_candidate=forged)
        check("S11/B3 adapter 结构非法 D7 候选（负样本数）→ 保守 missing",
              built_bad["indicator_states"]["D7"]["status"] == "missing"
              and built_bad["indicator_states"]["D7"]["reason"].startswith(
                  "d7_candidate_invalid"),
              str(built_bad["indicator_states"]["D7"]))
        out = integrate(joint1, loaded1, "A", 2, allow_d7=False)
        check("S11 集成默认入口 D7 不入 V_score 且无在线统计回声",
              "D7" not in out["V_score"] and out["d7_online"] is None,
              str(out["V_score"]))

        # ==== 场景 12：所有入口 CSI/level 恒 null、formal=false =========
        outs = [integrate(joint1, loaded1, "A", 0),
                integrate(joint1, loaded1, "B", 1),
                integrate(joint_o, loaded_o, "A", 2, allow_d7=True),
                wi.integrate_window(
                    joint=joint1, loaded=loaded1, zone="A",
                    window_index=2,
                    identity=make_identity(joint1, "A", 2),
                    references=make_references())]
        for i, o in enumerate(outs):
            null_contract(f"S12 入口{i}", o)

        # =================================================================
        # 整改 C：针对性反例（实际模块合成链路，复审裁定 §五 1–12）
        # =================================================================

        # ---- C13 反例1：合法 W1 身份消费合法 W2 请求 → 拒绝 ------------
        ident_w1 = make_identity(joint1, "A", 1)
        out = wi.integrate_window(
            joint=joint1, loaded=loaded1, zone="A", window_index=2,
            identity=ident_w1, references=make_references())
        check("C13 合法 W1 身份消费 W2 请求 → 拒绝（身份窗口须等于请求窗口）",
              out["integration_state"] == "rejected"
              and any("identity.window.index" in r
                      for r in out["rejection_reasons"]),
              str(out["rejection_reasons"]))
        null_contract("C13", out)

        # ---- C14 反例2：非法请求索引 ----------------------------------
        for label, bad in (("字符串", "2"), ("bool", True), ("浮点", 2.0)):
            expect_value_error(
                f"C14 请求索引非法类型（{label}）→ ValueError",
                lambda b=bad: wi.integrate_window(
                    joint=joint1, loaded=loaded1, zone="A",
                    window_index=b, identity=make_identity(joint1, "A", 2),
                    references=make_references()))
        for label, bad in (("负索引", -1), ("越界", 99)):
            out = wi.integrate_window(
                joint=joint1, loaded=loaded1, zone="A", window_index=bad,
                identity=make_identity(joint1, "A", 2),
                references=make_references())
            check(f"C14 请求索引{label} → 结构化拒绝",
                  out["integration_state"] == "rejected"
                  and any("window_index" in r
                          for r in out["rejection_reasons"]),
                  str(out["rejection_reasons"]))

        # ---- C15 反例3：缺失/部分指纹、必需文件缺失、无印记 joint -------
        # (a) 必需指纹不完整（缺 tracks.csv 指纹，不能只核验部分指纹）
        ident = make_identity(joint1, "A", 2)
        del ident["input_fingerprints"]["tracks.csv"]
        out = wi.integrate_window(
            joint=joint1, loaded=loaded1, zone="A", window_index=2,
            identity=ident, references=make_references())
        check("C15a 必需输入指纹不完整（部分指纹）→ 拒绝",
              out["integration_state"] == "rejected"
              and any("缺少必需输入指纹" in r
                      for r in out["rejection_reasons"]),
              str(out["rejection_reasons"]))
        # (b) 必需文件缺失（构造后移除 tracks.csv，不得跳过）
        loaded_m, joint_m = build(td / "c15b", dets1, trks1,
                                  session="sess_c15b")
        Path(loaded_m["input_files"]["tracks.csv"]).unlink()
        out = wi.integrate_window(
            joint=joint_m, loaded=loaded_m, zone="A", window_index=2,
            identity=make_identity(joint_m, "A", 2),
            references=make_references())
        check("C15b 必需文件缺失（构造后被移除）→ 拒绝，不跳过",
              out["integration_state"] == "rejected"
              and any("input_file_missing" in r
                      for r in out["rejection_reasons"]),
              str(out["rejection_reasons"]))
        # (c) 无可信印记 joint（调用方自报内容/哈希不得冒充同源）
        loaded_r, joint_r = build_raw(td / "c15c", dets1, trks1)
        out = wi.integrate_window(
            joint=joint_r, loaded=loaded_r, zone="A", window_index=2,
            identity=make_identity(joint_r, "A", 2),
            references=make_references())
        check("C15c 无可信印记 joint（未走 trusted_consume）→ 拒绝",
              out["integration_state"] == "rejected"
              and any("untrusted_joint" in r
                      for r in out["rejection_reasons"]),
              str(out["rejection_reasons"]))

        # ---- C16 反例4：loaded 内存载荷被替换 --------------------------
        # (a) 跨会话 loaded 替换（文件指纹对账拒绝）
        out = wi.integrate_window(
            joint=joint1, loaded=loaded2, zone="A", window_index=2,
            identity=make_identity(joint1, "A", 2),
            references=make_references())
        check("C16a loaded 跨会话替换（joint/loaded 不同源）→ 拒绝",
              out["integration_state"] == "rejected"
              and any("loaded_joint_binding_mismatch" in r
                      for r in out["rejection_reasons"]),
              str(out["rejection_reasons"]))
        # (b) loaded 会话字段内存篡改（结构对账拒绝）
        loaded_tampered = copy.deepcopy(loaded1)
        loaded_tampered["run_meta"] = dict(loaded_tampered["run_meta"],
                                           session_id="sess_fake")
        out = wi.integrate_window(
            joint=joint1, loaded=loaded_tampered, zone="A",
            window_index=2, identity=make_identity(joint1, "A", 2),
            references=make_references())
        check("C16b loaded 内存会话字段篡改 → 拒绝",
              out["integration_state"] == "rejected"
              and any("loaded_joint_binding_mismatch" in r
                      for r in out["rejection_reasons"]),
              str(out["rejection_reasons"]))

        # ---- C17 反例5：原 meta 下替换动态/占用/D1 窗口结果 -----------
        loaded_t5, joint_t5 = build(td / "c17", dets1, trks1,
                                    session="sess_c17")
        joint_tampered = copy.deepcopy(joint_t5)
        wd_t = joint_tampered["windows"][2]["window_density"]["A"]
        wd_t["peak_per_m2"] = wd_t["peak_per_m2"] * 2 + 1.0
        out = wi.integrate_window(
            joint=joint_tampered, loaded=loaded_t5, zone="A",
            window_index=2,
            identity=make_identity(joint_t5, "A", 2),
            references=make_references())
        check("C17 原 meta 下替换占用/D1 窗口密度结果 → 可信印记拒绝",
              out["integration_state"] == "rejected"
              and any("trusted_digest_mismatch" in r
                      for r in out["rejection_reasons"]),
              str(out["rejection_reasons"]))
        joint_tampered2 = copy.deepcopy(joint_t5)
        joint_tampered2["dynamic_digest"]["windows"][2]["zones"]["A"] \
            ["speed"]["person_median_mps"] = 9.9
        out = wi.integrate_window(
            joint=joint_tampered2, loaded=loaded_t5, zone="A",
            window_index=2,
            identity=make_identity(joint_t5, "A", 2),
            references=make_references())
        check("C17b 原 meta 下替换动态速度结果 → 可信印记拒绝",
              out["integration_state"] == "rejected"
              and any("trusted_digest_mismatch" in r
                      for r in out["rejection_reasons"]),
              str(out["rejection_reasons"]))

        # ---- C18 反例6：前缀帧状态缺失/错配、joint 帧缺失与重复 -------
        # (a) loaded 帧状态内存篡改（无效帧不得携带有效前缀）→ D7 完整
        #     前缀对账拒绝
        loaded_t6, joint_t6 = build(td / "c18a", dets1, trks1,
                                    session="sess_c18a")
        loaded_t6["frame_status"][5] = "invalid"
        out = wi.integrate_window(
            joint=joint_t6, loaded=loaded_t6, zone="A", window_index=2,
            identity=make_identity(joint_t6, "A", 2),
            references=make_references(), allow_d7_candidate=True)
        check("C18a loaded 前缀帧状态篡改 → D7 完整前缀/载荷指纹拒绝",
              out["integration_state"] == "rejected"
              and any("same_source_prefix_mismatch" in r
                      or "loaded_payload_mismatch" in r
                      for r in out["rejection_reasons"]),
              str(out["rejection_reasons"]))
        # (b) joint per_frame 帧缺失 → 可信印记/前缀核验拒绝
        joint_missing = copy.deepcopy(joint_t6)
        del joint_missing["per_frame"][7]
        out = wi.integrate_window(
            joint=joint_missing, loaded=loaded_t6, zone="A",
            window_index=2,
            identity=make_identity(joint_t6, "A", 2),
            references=make_references(), allow_d7_candidate=True)
        check("C18b joint per_frame 帧缺失 → 拒绝（帧身份不完整）",
              out["integration_state"] == "rejected"
              and any("trusted_digest_mismatch" in r
                      or "same_source_prefix_mismatch" in r
                      for r in out["rejection_reasons"]),
              str(out["rejection_reasons"]))
        # (c) joint per_frame 重复帧 → 拒绝
        joint_dup = copy.deepcopy(joint_t6)
        joint_dup["per_frame"].append(dict(joint_dup["per_frame"][3]))
        out = wi.integrate_window(
            joint=joint_dup, loaded=loaded_t6, zone="A", window_index=2,
            identity=make_identity(joint_t6, "A", 2),
            references=make_references(), allow_d7_candidate=True)
        check("C18c joint per_frame 重复帧 → 拒绝（帧身份不唯一）",
              out["integration_state"] == "rejected"
              and any("trusted_digest_mismatch" in r
                      or "same_source_prefix_mismatch" in r
                      for r in out["rejection_reasons"]),
              str(out["rejection_reasons"]))

        # ---- C19 反例7：同参考版本不同配置内容 -------------------------
        refs_a = make_references()
        refs_b = make_references(d4_mu=3.0)   # 同 config_version，不同内容
        check("C19 预置：两参考同版本不同内容（摘要不相同）",
              refs_a["config_version"] == refs_b["config_version"]
              and wi.reference_config_digest(refs_a)
              != wi.reference_config_digest(refs_b))
        out = wi.integrate_window(
            joint=joint1, loaded=loaded1, zone="A", window_index=2,
            identity=make_identity(joint1, "A", 2, references=refs_a),
            references=refs_b)
        check("C19 同参考版本不同配置内容 → 参考摘要拒绝",
              out["integration_state"] == "rejected"
              and any("reference_digest_mismatch" in r
                      for r in out["rejection_reasons"]),
              str(out["rejection_reasons"]))

        # ---- C20 反例8：A 区 D4 参考错误用于 B 区（保守 missing）-------
        # B 区 3 人（D4 原始门控可用），参考作用域 space=A 与实际消费
        # 区域 B 不匹配 → D4 在归一化层保守 missing（不拒绝整窗）
        dets_c20, trks_c20 = [], []
        for f in range(N_FRAMES):
            for tid, x in ((1, 5 + f // 2), (2, 10 + f // 2),
                           (3, 15 + f // 2), (4, 55 + f // 2),
                           (5, 60 + f // 2), (6, 65 + f // 2)):
                dets_c20.append(wiring.box_det(f, x, "20",
                                               str(int(x) + 15), "40"))
                trks_c20.append(wiring.box_trk(f, tid, x, "20",
                                                 str(int(x) + 15), "40"))
        loaded_c20, joint_c20 = build(td / "c20", dets_c20, trks_c20,
                                      session="sess_c20")
        out = integrate(joint_c20, loaded_c20, "B", 2,
                        current_scopes={"D4": {"caliber":
                                       "person_median_mps", "space": "B",
                                       "phase": "live",
                                       "purpose": "normal_circulation"}})
        d4w = out["scores"]["scores"]["D4"]
        check("C20 A 区参考错误用于 B 区（B 区 D4 原始可用）→ D4 保守 "
              "missing（作用域不匹配，不拒绝整窗）",
              out["integration_state"] == "integrated"
              and "D4" in out["raw_valid_set"]
              and d4w["missing"] and "D4" not in out["V_score"]
              and "scope" in d4w["reason"], str(d4w["reason"]))

        # ---- C21 反例9：D6 单向准入证据不足/错绑 -----------------------
        d6_base = {"zone_type": "corridor",
                   "main_direction": "configured_single",
                   "direction_admission": "single_main_direction"}
        ident_a = make_identity(joint1, "A", 2)
        roi_v = ident_a["roi_version"]
        good_adm = {"session_id": "sess_1", "zone_id": "A",
                    "roi_version": roi_v, "direction_version": "md-v1",
                    "direction_digest": wi.direction_config_digest(joint1,
                                                                   "A"),
                    "evidence": SYNTHETIC_EVIDENCE}
        # (a) 主方向已配置但无单向准入证据 → D6 保守 missing
        out = integrate(joint1, loaded1, "A", 2,
                        domain_context={"D6": dict(d6_base)})
        check("C21a 主方向生效但单向准入证据缺失 → D6 保守 missing",
              out["integration_state"] == "integrated"
              and out["scores"]["scores"]["D6"]["missing"]
              and "D6" not in out["V_score"]
              and "丢弃" in out["d6_note"],
              str(out["d6_note"]))
        # (b) 错绑会话/错区证据 → 保守 missing
        bad_adm = dict(good_adm, session_id="sess_other")
        out = integrate(joint1, loaded1, "A", 2,
                        domain_context={"D6": dict(d6_base,
                                                    admission=bad_adm)})
        check("C21b 单向准入证据错绑会话 → D6 保守 missing",
              out["integration_state"] == "integrated"
              and out["scores"]["scores"]["D6"]["missing"]
              and "D6" not in out["V_score"]
              and "丢弃" in out["d6_note"], str(out["d6_note"]))
        bad_adm2 = dict(good_adm, zone_id="B")
        out = integrate(joint1, loaded1, "A", 2,
                        domain_context={"D6": dict(d6_base,
                                                    admission=bad_adm2)})
        check("C21c 单向准入证据错区 → D6 保守 missing",
              out["integration_state"] == "integrated"
              and out["scores"]["scores"]["D6"]["missing"]
              and "丢弃" in out["d6_note"], str(out["d6_note"]))
        # (c) 证据绑定齐全 → D6 有效进入 V_score
        out = integrate(joint1, loaded1, "A", 2,
                        domain_context={"D6": dict(d6_base,
                                                    admission=good_adm)})
        check("C21d 单向准入证据绑定齐全（会话/区域/ROI/方向版本）→ D6 有效",
              out["integration_state"] == "integrated"
              and "D6" in out["V_score"]
              and not out["scores"]["scores"]["D6"]["missing"],
              str(out["V_score"]))

        # ---- C22 反例10：字符串及整数候选开关 → 显式拒绝 ---------------
        expect_value_error(
            "C22a 集成候选开关字符串 \"yes\" → ValueError",
            lambda: wi.integrate_window(
                joint=joint1, loaded=loaded1, zone="A", window_index=2,
                identity=make_identity(joint1, "A", 2),
                references=make_references(), allow_d7_candidate="yes"))
        expect_value_error(
            "C22b 集成候选开关整数 1 → ValueError",
            lambda: wi.integrate_window(
                joint=joint1, loaded=loaded1, zone="A", window_index=2,
                identity=make_identity(joint1, "A", 2),
                references=make_references(), allow_d7_candidate=1))
        expect_value_error(
            "C22c M3 候选开关字符串 \"true\" → ValueError",
            lambda: m3.evaluate_scores(
                gating, indicator_states=built["indicator_states"],
                references=make_references(), d7_candidate="true"))
        expect_value_error(
            "C22d M3 候选开关整数 1 → ValueError",
            lambda: m3.evaluate_scores(
                gating, indicator_states=built["indicator_states"],
                references=make_references(), d7_candidate=1))

        # ---- C23 反例11：门槛 3 不得恢复候选资格 -----------------------
        expect_value_error(
            "C23a min_valid_domains=3（低于候选门槛 4）→ ValueError",
            lambda: integrate(joint_o, loaded_o, "A", 2, allow_d7=True,
                              gating_params={"min_valid_domains": 3}))
        expect_value_error(
            "C23b min_valid_domains=1 → ValueError（不得降低门槛）",
            lambda: integrate(joint_o, loaded_o, "A", 2, allow_d7=True,
                              gating_params={"min_valid_domains": 1}))
        out = integrate(joint_o, loaded_o, "A", 2, allow_d7=True)
        check("C23c 默认门槛保持 4（当前候选，未冻结但不降级）",
              out["final_qualification"]["min_valid_domains"] == 4
              and out["final_qualification"]["candidate_scoring_eligible"]
              is True, str(out["final_qualification"]))

        # ---- C24 反例12：原始门控 computable 但参考失败后资格不足 -----
        out = integrate(joint_o, loaded_o, "A", 2, allow_d7=True,
                        references=make_references(d7_bounds={
                            "low": 9, "high": 1, "unit": "s"}))
        fq = out["final_qualification"]
        check("C24 原始门控 computable 但 D7 参考倒置 → V_score=3，"
              "最终资格不足（raw computable ≠ 最终可评估）",
              out["output_state"] == "computable"
              and out["V_score"] == ["D1", "D3", "D4"]
              and fq["candidate_scoring_eligible"] is False
              and any("insufficient_valid_domains" in r for r in
                      fq["reasons"]),
              str((out["output_state"], out["V_score"], fq["reasons"])))
        check("C24 资格理由明确引用归一化后集合（区别于原始门控）",
              any("V_score" in r or "valid_domains" in r
                  for r in fq["reasons"]))
        null_contract("C24", out)

        # =================================================================
        # 限定收尾 A/B/C（第二轮复审裁定，集成 v0.3）
        # =================================================================

        # ---- 收尾 A1：读取/计算期间输入被替换 → 构造即拒绝 --------------
        d_sa = wiring.make_dir(td / "sa1x", dets1, trks1, n_frames=N_FRAMES,
                               calib=dict(CALIB, session_id="sess_sa1x"),
                               session="sess_sa1x", zones_cam=ZONES_AB)
        orig_consume = rj.joint_consume

        def _evil_consume(loaded, **kw):
            p = Path(loaded["input_files"]["tracks.csv"])
            p.write_text(p.read_text(encoding="utf-8") + "# tampered\n",
                         encoding="utf-8")
            return orig_consume(loaded, **kw)

        wi.rj.joint_consume = _evil_consume
        try:
            expect_value_error(
                "FA1 读取/计算期间输入被替换 → trusted_consume 拒绝",
                lambda: wi.trusted_consume(
                    d_sa, coverage_min=WC["coverage_min"],
                    window_frames=WIN, step_frames=WIN,
                    zone_cfgs=ZONE_CFGS_AB,
                    min_samples=WC["min_samples"]))
        finally:
            wi.rj.joint_consume = orig_consume

        # ---- 收尾 A2/A3：loaded 实际载荷内存替换（含同区域同人数仅
        #      track_id 变化）→ 载荷指纹拒绝，不与旧 joint 混合消费 ----
        loaded_fa2, joint_fa2 = build(td / "fa2", dets1, trks1,
                                      session="sess_fa2")
        loaded_tid = copy.deepcopy(loaded_fa2)
        for t in loaded_tid["tracks"]:
            if int(t["frame_id"]) >= 20:    # 自 frame 20 更换轨迹 ID
                t["track_id"] = t["track_id"] + 1000
        # 每帧区域人数不变（仅身份变化）→ 旧 joint 的 per_frame 仍"对账
        # 通过"，必须靠 loaded 实际解析载荷指纹拒绝
        out = wi.integrate_window(
            joint=joint_fa2, loaded=loaded_tid, zone="A", window_index=2,
            identity=make_identity(joint_fa2, "A", 2),
            references=make_references(), allow_d7_candidate=True)
        check("FA2 同区域同人数仅 track_id 变化（frame≥20 换 ID）→ "
              "loaded 载荷指纹拒绝",
              out["integration_state"] == "rejected"
              and any("loaded_payload_mismatch" in r
                      for r in out["rejection_reasons"]),
              str(out["rejection_reasons"]))
        null_contract("FA2", out)
        loaded_nc = copy.deepcopy(loaded_fa2)
        loaded_nc["calib"] = None            # 内存标定被移除
        out = wi.integrate_window(
            joint=joint_fa2, loaded=loaded_nc, zone="A", window_index=2,
            identity=make_identity(joint_fa2, "A", 2),
            references=make_references())
        check("FA3a 内存标定变化 → loaded 载荷指纹拒绝",
              out["integration_state"] == "rejected"
              and any("loaded_payload_mismatch" in r
                      for r in out["rejection_reasons"]),
              str(out["rejection_reasons"]))
        loaded_nz = copy.deepcopy(loaded_fa2)
        loaded_nz["zones"][0].polygon = [[0, 0], [10, 0], [10, 100],
                                          [0, 100]]    # 内存 ROI 变化
        out = wi.integrate_window(
            joint=joint_fa2, loaded=loaded_nz, zone="A", window_index=2,
            identity=make_identity(joint_fa2, "A", 2),
            references=make_references())
        check("FA3b 内存 ROI 几何变化 → loaded 载荷指纹拒绝",
              out["integration_state"] == "rejected"
              and any("loaded_payload_mismatch" in r
                      for r in out["rejection_reasons"]),
              str(out["rejection_reasons"]))

        # ---- 收尾 A4：完整文件清单双向一致（已登记文件不得删除绕过）---
        loaded_fa4, joint_fa4 = build(td / "fa4", dets1, trks1,
                                      session="sess_fa4")
        loaded_dcal = copy.deepcopy(loaded_fa4)
        del loaded_dcal["input_files"]["calib.json"]
        out = wi.integrate_window(
            joint=joint_fa4, loaded=loaded_dcal, zone="A", window_index=2,
            identity=make_identity(joint_fa4, "A", 2),
            references=make_references())
        check("FA4a 已登记 calib.json 从 loaded 清单删除 → 双向一致拒绝",
              out["integration_state"] == "rejected"
              and any("registered_input_removed_from_loaded" in r
                      for r in out["rejection_reasons"]),
              str(out["rejection_reasons"]))
        loaded_dcc = copy.deepcopy(loaded_fa4)
        del loaded_dcc["input_files"]["count_curve.csv"]
        out = wi.integrate_window(
            joint=joint_fa4, loaded=loaded_dcc, zone="A", window_index=2,
            identity=make_identity(joint_fa4, "A", 2),
            references=make_references())
        check("FA4b 已登记 count_curve.csv 从 loaded 清单删除 → 拒绝",
              out["integration_state"] == "rejected"
              and any("registered_input_removed_from_loaded" in r
                      for r in out["rejection_reasons"]),
              str(out["rejection_reasons"]))
        ident_dcal = make_identity(joint_fa4, "A", 2)
        del ident_dcal["input_fingerprints"]["calib.json"]
        out = wi.integrate_window(
            joint=joint_fa4, loaded=loaded_fa4, zone="A", window_index=2,
            identity=ident_dcal, references=make_references())
        check("FA4c calib.json 指纹从 identity 删除 → 完整清单拒绝",
              out["integration_state"] == "rejected"
              and any("未覆盖登记输入" in r
                      for r in out["rejection_reasons"]),
              str(out["rejection_reasons"]))

        # ---- 收尾 A5：缺失帧状态不得默认 VALID -------------------------
        loaded_fs = copy.deepcopy(loaded_fa4)
        del loaded_fs["frame_status"][7]
        out = wi.integrate_window(
            joint=joint_fa4, loaded=loaded_fs, zone="A", window_index=2,
            identity=make_identity(joint_fa4, "A", 2),
            references=make_references(), allow_d7_candidate=True)
        check("FA5 frame_status 缺帧（第 7 帧）→ 拒绝（不得默认 VALID）",
              out["integration_state"] == "rejected"
              and any("loaded_payload_mismatch" in r
                      or "same_source_prefix_mismatch" in r
                      for r in out["rejection_reasons"]),
              str(out["rejection_reasons"]))

        # ---- 收尾 B-D4：阶段必须等于实际 activity_phase -----------------
        refs_entry = make_references()
        refs_entry["D4"]["scope"] = dict(refs_entry["D4"]["scope"],
                                         phase="entry")
        out = wi.integrate_window(
            joint=joint1, loaded=loaded1, zone="A", window_index=2,
            identity=make_identity(joint1, "A", 2, references=refs_entry),
            references=refs_entry)
        d4e = out["scores"]["scores"]["D4"]
        check("FB1 实际 live 场景使用 entry 阶段参考 → D4 保守 missing",
              out["integration_state"] == "integrated"
              and "D4" in out["raw_valid_set"]
              and d4e["missing"] and "D4" not in out["V_score"]
              and "scope" in d4e["reason"], str(d4e["reason"]))
        # 用途错配：区域候选用途准入为排队语义，参考为通行语义
        CFG_A_Q = dict(CFG_A,
                       d4_purpose_admission={"basis": "normal_queuing",
                                             "version": "d4p-cand-v1",
                                             "evidence": SYNTHETIC_EVIDENCE})
        loaded_fb2, joint_fb2 = build(td / "fb2", dets1, trks1,
                                      session="sess_fb2",
                                      zone_cfgs={"A": CFG_A_Q, "B": CFG_B})
        out = integrate(joint_fb2, loaded_fb2, "A", 2)
        d4q = out["scores"]["scores"]["D4"]
        check("FB2 用途错配（排队准入 vs 通行参考）→ D4 保守 missing",
              out["integration_state"] == "integrated"
              and d4q["missing"] and "D4" not in out["V_score"]
              and "scope" in d4q["reason"], str(d4q["reason"]))
        # 无显式用途准入配置 → 不擅造映射，保守 missing
        CFG_A_NOP = {k: v for k, v in CFG_A.items()
                     if k != "d4_purpose_admission"}
        loaded_fb3, joint_fb3 = build(td / "fb3", dets1, trks1,
                                      session="sess_fb3",
                                      zone_cfgs={"A": CFG_A_NOP,
                                                 "B": CFG_B})
        out = integrate(joint_fb3, loaded_fb3, "A", 2)
        d4n = out["scores"]["scores"]["D4"]
        check("FB3 无显式用途准入配置 → D4 保守 missing（不擅造映射）",
              out["integration_state"] == "integrated"
              and d4n["missing"] and "D4" not in out["V_score"],
              str(d4n["reason"]))
        # 调用方 scope 错误不得经静默重写恢复资格：entry 阶段参考下，
        # 调用方谎报 live stage 仍不得使 D4 恢复（口径一律取自可信快照，
        # 参考阶段 entry ≠ 实际 live → missing）
        out = wi.integrate_window(
            joint=joint1, loaded=loaded1, zone="A", window_index=2,
            identity=make_identity(joint1, "A", 2, references=refs_entry),
            references=refs_entry,
            current_scopes={"D4": {"caliber": "person_median_mps",
                                   "space": "A", "phase": "live",
                                   "purpose": "normal_circulation"}})
        d4c = out["scores"]["scores"]["D4"]
        check("FB4 entry 参考下调用方谎报 live stage → 仍 missing（scope "
              "错误不经静默重写恢复资格）",
              out["integration_state"] == "integrated"
              and d4c["missing"] and "D4" not in out["V_score"]
              and "scope" in d4c["reason"],
              str(d4c["reason"]))

        # ---- 收尾 B-D6：同方向版本不同配置不得复用旧证据 ---------------
        joint_fake_dir = copy.deepcopy(joint1)
        joint_fake_dir["meta"]["main_direction_config"]["effective"]["A"] \
            = [-1, 0]
        bad_dir_dig = wi.direction_config_digest(joint_fake_dir, "A")
        adm_bad_dir = dict(good_adm, direction_digest=bad_dir_dig)
        out = integrate(joint1, loaded1, "A", 2,
                      domain_context={"D6": dict(d6_base,
                                                  admission=adm_bad_dir)})
        check("FB5 同方向版本不同向量（配置摘要不符）→ D6 保守 missing",
              out["integration_state"] == "integrated"
              and out["scores"]["scores"]["D6"]["missing"]
              and "D6" not in out["V_score"]
              and "丢弃" in out["d6_note"], str(out["d6_note"]))

        # ---- 收尾 C：D7 adapter 目标窗口/配置/ok 一致性 ---------------
        roi_v1 = make_identity(joint1, "A", 1)["roi_version"]
        valid_frames1 = {f for f, s in loaded1["frame_status"].items()
                         if s == wi.zm.VALID}
        obs_w1, _ = wi._d7_prefix(joint1, loaded1, "A", 10, 19)
        stats_w1 = d7mod.dwell_online_stats(
            obs_w1, "A", 10, 19, joint1["meta"]["fps"],
            frame_valid=valid_frames1, min_samples=WC["min_samples"],
            coverage_min=WC["coverage_min"], session_id="sess_1",
            roi_version=roi_v1)
        # (a) 真实 D7 模块生成的同会话同区域旧窗（W1）结果用于 W2 消费
        built_old = wa.build_indicator_states(
            "A", app1, dyn_w2, wd2, joint1["v1_track_segments"],
            d7_candidate=dict(stats_w1, _trusted_window={
                "frame_start": 10, "frame_end": 19}))
        check("FC1a 真实 D7 旧窗（W1）结果误用于 W2 → adapter 保守 missing",
              built_old["indicator_states"]["D7"]["status"] == "missing"
              and built_old["indicator_states"]["D7"]["reason"].startswith(
                  "d7_candidate_invalid")
              and "旧窗" in built_old["indicator_states"]["D7"]["reason"],
              str(built_old["indicator_states"]["D7"]))
        built_nomark = wa.build_indicator_states(
            "A", app1, dyn_w2, wd2, joint1["v1_track_segments"],
            d7_candidate=stats_w1)
        check("FC1b 无可信窗口标记的 D7 结果 → adapter 保守 missing",
              built_nomark["indicator_states"]["D7"]["status"] == "missing"
              and "可信窗口绑定缺失" in
              built_nomark["indicator_states"]["D7"]["reason"],
              str(built_nomark["indicator_states"]["D7"]))
        # (b) quality_state=ok 与样本数量矛盾的反例
        forged_ok = {"quality_state": "ok", "n_persons": 1,
                     "window": {"frame_start": 20, "frame_end": 29},
                     "median_lower_bound_s": 0.5,
                     "coverage": {"ratio": 1.0, "valid_frames": 10,
                                  "window_frames": 10},
                     "config_snapshot": {"config_version": "d7-cand",
                                         "fps": float(FPS),
                                         "min_samples": 3,
                                         "coverage_min": 0.8},
                     "bindings": {"zone": "A", "session_id": "sess_1",
                                  "roi_version": "f" * 64,
                                  "binding_ok": True},
                     "candidate_only": True,
                     "_trusted_window": {"frame_start": 20, "frame_end": 29}}
        built_okbad = wa.build_indicator_states(
            "A", app1, dyn_w2, wd2, joint1["v1_track_segments"],
            d7_candidate=forged_ok)
        check("FC2 quality_state=ok 与样本数量矛盾（1<3）→ adapter 保守 "
              "missing，不补 0",
              built_okbad["indicator_states"]["D7"]["status"] == "missing"
              and "样本数量矛盾" in built_okbad["indicator_states"]["D7"]
              ["reason"],
              str(built_okbad["indicator_states"]["D7"]))
        # (c) 统计配置快照与共享窗口配置不一致（min_samples 5 vs 3）
        obs_w2, _ = wi._d7_prefix(joint1, loaded1, "A", 20, 29)
        stats_ms5 = d7mod.dwell_online_stats(
            obs_w2, "A", 20, 29, joint1["meta"]["fps"],
            frame_valid=valid_frames1, min_samples=5,
            coverage_min=WC["coverage_min"], session_id="sess_1",
            roi_version=roi_v1)
        built_ms5 = wa.build_indicator_states(
            "A", app1, dyn_w2, wd2, joint1["v1_track_segments"],
            window_config=dict(WC),
            d7_candidate=dict(stats_ms5, _trusted_window={
                "frame_start": 20, "frame_end": 29}))
        check("FC3 统计配置快照与共享窗口配置不一致（min_samples 5 vs 3）"
              "→ adapter 保守 missing",
              built_ms5["indicator_states"]["D7"]["status"] == "missing"
              and "min_samples" in built_ms5["indicator_states"]["D7"]
              ["reason"],
              str(built_ms5["indicator_states"]["D7"]))
        # (d) 非字典 identity / None identity / 不可表示巨大 fps → 明确
        #     结构化拒绝，不逃逸 AttributeError/OverflowError
        for label, bad_ident in (("非字典字符串", "not-a-dict"),
                                 ("None", None), ("列表", ["x"])):
            out = wi.integrate_window(
                joint=joint1, loaded=loaded1, zone="A", window_index=2,
                identity=bad_ident, references=make_references())
            check(f"FC4a identity 非法类型（{label}）→ 结构化拒绝，不崩溃",
                  out["integration_state"] == "rejected"
                  and any("identity_missing" in r
                          for r in out["rejection_reasons"]),
                  str(out.get("rejection_reasons")))
        ident_bigfps = make_identity(joint1, "A", 2)
        ident_bigfps["fps"] = 10 ** 400    # 超出浮点表示的整数
        out = wi.integrate_window(
            joint=joint1, loaded=loaded1, zone="A", window_index=2,
            identity=ident_bigfps, references=make_references())
        check("FC4b 不可表示巨大 fps（10**400）→ 明确拒绝，不溢出",
              out["integration_state"] == "rejected"
              and any("fps" in r for r in out["rejection_reasons"]),
              str(out.get("rejection_reasons")))

        # ---- 终审 A：zone_cfgs 快照与摘要一致性（消费前核对）----------
        joint_ga = copy.deepcopy(joint1)
        joint_ga["_trusted_consume"]["zone_cfgs_snapshot"]["A"][
            "activity_phase"] = "entry"    # 仅改快照阶段，摘要未更新
        out = wi.integrate_window(
            joint=joint_ga, loaded=loaded1, zone="A", window_index=2,
            identity=make_identity(joint_ga, "A", 2),
            references=make_references())
        check("GA1 可信构造后仅改快照阶段、不更新摘要 → 结构化拒绝且 "
              "reason 含 zone_cfgs，不出分值",
              out["integration_state"] == "rejected"
              and any("zone_cfgs" in r for r in out["rejection_reasons"]),
              str(out.get("rejection_reasons")))
        out = wi.integrate_window(
            joint=joint1, loaded=loaded1, zone="A", window_index=2,
            identity=make_identity(joint1, "A", 2),
            references=make_references())
        check("GA2 正常路径（快照与摘要一致）→ integrated，不受影响",
              out["integration_state"] == "integrated",
              str(out.get("integration_state")))

        # ---- 终审 B：D7 实际统计输出窗口/可信标记/目标窗口三方一致 ------
        built_mis = wa.build_indicator_states(
            "A", app1, dyn_w2, wd2, joint1["v1_track_segments"],
            d7_candidate=dict(stats_w1, _trusted_window={
                "frame_start": 20, "frame_end": 29}))
        check("GB1 真实 D7 模块生成 W1 统计、却误附 W2 窗口标记 → 三方"
              "不符，adapter 保守 missing",
              built_mis["indicator_states"]["D7"]["status"] == "missing"
              and "统计输出窗口" in built_mis["indicator_states"]["D7"]
              ["reason"],
              str(built_mis["indicator_states"]["D7"]))
        stats_w2_ok = d7mod.dwell_online_stats(
            obs_w2, "A", 20, 29, joint1["meta"]["fps"],
            frame_valid=valid_frames1, min_samples=WC["min_samples"],
            coverage_min=WC["coverage_min"], session_id="sess_1",
            roi_version=roi_v1)
        built_w2 = wa.build_indicator_states(
            "A", app1, dyn_w2, wd2, joint1["v1_track_segments"],
            window_config=dict(WC),
            d7_candidate=dict(stats_w2_ok, _trusted_window={
                "frame_start": 20, "frame_end": 29}))
        check("GB2 合法 W2 统计（输出窗口=可信标记=目标窗口）→ 正常进入"
              "候选状态，不误拒",
              not (built_w2["indicator_states"]["D7"]["reason"] or "")
              .startswith("d7_candidate_invalid"),
              str(built_w2["indicator_states"]["D7"]))

    print(f"\n候选窗口集成验收 {'全部通过' if not FAILS else '失败'}："
          "原 12 组场景 + 整改 C 十二反例 + 限定收尾 FA–FC"
          "（实际模块合成链路）+ 终审 GA/GB（快照摘要一致性、D7 三方"
          "窗口绑定）")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
