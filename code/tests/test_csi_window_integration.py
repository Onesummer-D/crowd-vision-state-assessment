# -*- coding: utf-8 -*-
"""CSI 候选窗口集成验收测试（handoff v3.11 授权，P0.4）。

链路均为**实际模块调用**（rq2_joint_consume → csi_window_adapter →
csi_quality_gate → csi_inmv，D7 另经 csi_dwell_online），禁止手拼最终
输出字典。覆盖任务书 P0.4 十二项：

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

用法（仓库根目录）：
    python code/tests/test_csi_window_integration.py
"""
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "tests"))
import csi_rules as cr                       # noqa: E402
import csi_inmv as m3                        # noqa: E402
import csi_window_adapter as wa              # noqa: E402
import csi_window_integration as wi          # noqa: E402
import rq2_joint_consume as rj               # noqa: E402
import test_csi_m1_m2_m4_wiring as wiring    # noqa: E402  复用 v1.3 合法目录构造

FPS = wiring.FPS
N_FRAMES = 30                 # 3 窗：[0,9] / [10,19] / [20,29]
WIN = 10
FAILS = []

CALIB = wiring.CALIB
SIGNOFFS = wiring.SIGNOFFS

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
CFG_A = {"zone_type": "corridor", "bottleneck": "false",
         "activity_phase": "live", "mode": "formal",
         "region_purpose": None,
         "main_directions": {"vector": [1, 0], "version": "md-v1"},
         "signoffs": SIGNOFFS}
CFG_B = {"zone_type": "open", "bottleneck": "false",
         "activity_phase": "live", "mode": "formal",
         "region_purpose": None, "main_directions": None,
         "signoffs": SIGNOFFS}
CFG_AO = {"zone_type": "open", "bottleneck": "false",
          "activity_phase": "live", "mode": "formal",
          "region_purpose": None, "main_directions": None,
          "signoffs": SIGNOFFS}
ZONE_CFGS_AB = {"A": CFG_A, "B": CFG_B}

WC = {"window_frames": WIN, "step_frames": WIN,
      "coverage_min": 0.8, "min_samples": 3}
REF_VERSION = "ref-cand-0.1"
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
    zone_cfgs = ZONE_CFGS_AB if zone_cfgs is None else zone_cfgs
    if calib is not None and calib_session_sync:
        calib = dict(calib, session_id=session)   # 标定会话与运行会话一致
    d = wiring.make_dir(root, dets, trks, n_frames=N_FRAMES, calib=calib,
                        session=session, status_rows=status_rows,
                        zones_cam=zones_cam, bound=bound)
    loaded = rj.load_model_dir(d)
    joint = rj.joint_consume(loaded, coverage_min=WC["coverage_min"],
                             window_frames=WIN, step_frames=WIN,
                             zone_cfgs=zone_cfgs,
                             min_samples=WC["min_samples"])
    return loaded, joint


def make_identity(joint, zone, w_index, ref_version=REF_VERSION):
    return wi.build_default_identity(joint, None, zone, w_index,
                                     dict(WC), ref_version)


def make_references(d4_mu=2.5, d7=True, d1_unit=None, d7_bounds=None):
    b = {"D1": {"low": 0.2, "high": 2.0,
                "unit": d1_unit or cr.DOMAIN_UNITS["D1"]},
         "D3": {"N_stag": {"low": 0, "high": 10, "unit": "人"},
                "growth_per_s": {"low": 0, "high": 1, "unit": "人/s"}},
         "D6": {"low": 0.0, "high": 1.0, "unit": cr.DOMAIN_UNITS["D6"]}}
    if d7:
        b["D7"] = d7_bounds or {"low": 0, "high": 29,
                                "unit": cr.DOMAIN_UNITS["D7"]}
    return {"config_version": REF_VERSION, "bounds": b,
            "D4": {"mu": d4_mu, "unit": cr.DOMAIN_UNITS["D4"],
                   "version": "d4ref-v1",
                   "admission": {"basis": "normal_circulation",
                                 "evidence": "synthetic_candidate"},
                   "scope": dict(D4_SCOPE)}}


def integrate(joint, loaded, zone, w_index=2, identity=None,
              references=None, allow_d7=False, gating_params=None,
              domain_context=None, current_scopes=None):
    return wi.integrate_window(
        joint=joint, loaded=loaded, zone=zone, window_index=w_index,
        identity=identity or make_identity(joint, zone, w_index),
        references=references or make_references(),
        current_scopes=current_scopes or {"D4": dict(D4_SCOPE)},
        domain_context=domain_context, allow_d7_candidate=allow_d7,
        gating_params=gating_params)


def null_contract(name, out):
    check(f"{name}: csi/level 恒 null、formal=false、candidate_only",
          out.get("csi") is None and out.get("level") is None
          and out.get("formal_scoring_permitted") is False
          and out.get("candidate_only") is True,
          str({k: out.get(k) for k in ("csi", "level")}))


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
                null_contract(f"S1 {sess}/{zone}/W{w}", out)
        # D4 手算：v=0.5、μ=2.5 → (2.5−0.5)/2.5×100 = 80.0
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
        out = integrate(joint_f, loaded_f, "A", 2, allow_d7=True,
                        gating_params={"min_valid_domains": 3})
        check("S9c 同一不合格输入门槛 3（候选）→ 恢复资格（门槛未冻结）",
              out["final_qualification"]["candidate_scoring_eligible"]
              is True, str(out["final_qualification"]["reasons"]))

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

    print(f"\n候选窗口集成验收 {'全部通过' if not FAILS else '失败'}："
          "12 组场景（实际模块合成链路）")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
