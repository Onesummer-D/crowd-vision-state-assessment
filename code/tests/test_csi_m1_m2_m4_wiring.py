# -*- coding: utf-8 -*-
"""PR #22 复审 P0.3：M1→M2→M4 真实接线联调（m2-08 实际动态计算）。

链路（实际调用，不得预写 missing 注入 M4）：
    外部区域配置 → csi_applicability（M2）→ rq2_joint_consume/zone_metrics
    （M1 真实动态计算，主方向实际传入 DynamicConfig.main_directions）
    → csi_window_adapter（逐域消费真实 M1 输出）→ csi_quality_gate（M4）。

覆盖八类场景：
1. 合法实测标定接口模拟 + 移动轨迹（六域真实值；D7 保守缺失）；
2. 主方向相反时实际逆向比例变化（m2-08：真实 DynamicConfig 接线证据）；
3. 必要主方向缺失（corridor 未配置主方向 → D6 未就绪，不产生提示证据）；
4. 低覆盖但仍具有密度数值（密度值保留、窗口级资格全部剥夺）；
5. 标定会话失配（物理指标 missing，关键域不可得 → unavailable）；
6. 无标定合成样本（非 P0 真实 CSV 复算；密度 not_measured_calibration，
   不补 0）；
7. 样本数不足（min_samples 真实门控速度/方向）；
8. 真实有效空场（密度 0.0 为真实值且可评分）。

本轮裁定追加专项：
- §一 D7 时空因果：离线诊断区域过滤手算；相同前缀不同未来（滞留 vs
  跨区）历史窗口输出完全一致；
- §三 配置一致性：默认 min_samples 与显式一致；zone_type 对账冲突/
  缺区域配置/空白版本/未知区域显式拒绝。

用法（仓库根目录）：
    python code/tests/test_csi_m1_m2_m4_wiring.py
"""
import csv
import json
import math
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import csi_applicability as m2               # noqa: E402
import csi_quality_gate as m4                # noqa: E402
import csi_rules as cr                       # noqa: E402
import csi_window_adapter as wa              # noqa: E402
import rq2_joint_consume as rj               # noqa: E402

FPS = 10.0
N_FRAMES = 20
WIN = 10                     # 两窗：[0,9] / [10,19]
AREA_M2 = 100.0              # 100px × 100px → 10m × 10m（CALIB 0.1 比例）
FAILS = []

ZONE = {"name": "A", "type": "corridor", "x1": 0, "y1": 0,
        "x2": 100, "y2": 100}
ZONES_CAM = {"camera_id": "cam_01",
             "coordinate_system": "image_px_top_left_y_down",
             "zones": [ZONE]}

CALIB = {   # 合法实测接口模拟：100x100 → 10m x 10m，域覆盖全区
    "version": "calib-v1", "source": "measured", "camera_id": "cam_01",
    "image_size": {"width": 100, "height": 100},
    "coordinate_system": "image_px_top_left_y_down",
    "gcp": [{"image": [0, 0], "ground": [0.0, 0.0]},
            {"image": [100, 0], "ground": [10.0, 0.0]},
            {"image": [100, 100], "ground": [10.0, 10.0]},
            {"image": [0, 100], "ground": [0.0, 10.0]}],
    "homography": [[0.1, 0, 0], [0, 0.1, 0], [0, 0, 1]],
    "homography_direction": "image_to_ground",
    "verification": [{"image": [50, 50], "ground": [5.0, 5.0],
                      "error_m": 0.0}],
    "valid": True, "session_id": "sess_A"}

# M2 外部区域配置（corridor 单向主场景，m2-08 同型）
ZONE_CFG = {"zone_type": "corridor", "bottleneck": "false",
            "activity_phase": "live", "mode": "formal",
            "region_purpose": None,
            "main_directions": {"vector": [1, 0], "version": "md-v1"}}
SIGNOFFS = {"D2_exit_relabel": True, "D4_phase_speed_lower": True,
            "D5_phase_read": True}
# 外部区域配置携带方向会签状态（M2 v3：未会签指标记 config 未就绪）
ZONE_CFG_SIGNED = dict(ZONE_CFG, signoffs=SIGNOFFS)


def check(name, cond, detail=""):
    if cond:
        print(f"[PASS] {name}")
    else:
        FAILS.append(name)
        print(f"[FAIL] {name} {detail}")


def _write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def box_det(f, x1, y1="20", x2="40", y2="40"):
    return [str(f), str(x1), y1, str(x2), y2, "0.9", str(f / FPS)]


def box_trk(f, tid, x1, y1="20", x2="40", y2="40", cam="cam_01"):
    row = [str(f), str(f / FPS), str(tid), str(x1), y1, str(x2), y2,
           "0.9", "100", "100", "image_px_top_left_y_down"]
    if cam:
        row.append(cam)
    return row


def make_dir(root, dets_rows, trk_rows, n_frames=N_FRAMES, calib=CALIB,
             session="sess_A", status_rows=None, bound=True,
             zones_cam=None):
    """构造 v1.3 合法模型目录（相机绑定 + 实测标定）。

    bound=False：summary 声明 unbound，tracks 不带 camera_id（空场等
    无轨迹场景，避免绑定契约误拒）；zones_cam 可替换 ROI（多区域
    反事实场景，默认单区全幅）。"""
    d = Path(root)
    d.mkdir(parents=True, exist_ok=True)
    _write_csv(d / "dets.csv",
               ["frame_id", "x1", "y1", "x2", "y2", "conf", "timestamp_s"],
               dets_rows)
    _write_csv(d / "tracks.csv",
               ["frame_id", "timestamp_s", "track_id", "x1", "y1", "x2",
                "y2", "conf", "image_width", "image_height",
                "coordinate_system"] + (               ["camera_id"] if bound else []),
               trk_rows)
    if status_rows is None:
        status_rows = [[str(f), "valid"] for f in range(n_frames)]
    _write_csv(d / "frame_status.csv", ["frame_id", "status"],
               status_rows)
    nd, nt = {}, {}
    for r in dets_rows:
        nd[int(r[0])] = nd.get(int(r[0]), 0) + 1
    for r in trk_rows:
        nt[int(r[0])] = nt.get(int(r[0]), 0) + 1
    curve = []
    for f in range(n_frames):
        st = (dict(status_rows).get(str(f), "valid")
              if status_rows else "valid")
        if st != "valid":
            curve.append([str(f), "", "", "", "", ""])
        else:
            a, b = nd.get(f, 0), nt.get(f, 0)
            curve.append([str(f), str(f / FPS), str(a), str(b),
                          str(a - b), "" if a == 0 else str(round(b / a, 4))])
    _write_csv(d / "count_curve.csv",
               ["frame_id", "timestamp_s", "n_dets", "n_tracked",
                "n_unassigned", "track_det_count_ratio"], curve)
    summary = {"fps": FPS, "n_frames": n_frames,
               "video": {"path": "synthetic://m1-m2-m4-wiring"},
               "camera_binding": "bound" if bound else "unbound",
               "timestamp_basis": "frame_index_over_fps",
               "image_width": 100, "image_height": 100,
               "coordinate_system": "image_px_top_left_y_down",
               "calibration": {"calibrated": calib is not None},
               "detected_persons": len(dets_rows),
               "tracked_persons": len(trk_rows)}
    if bound:
        summary["camera_id"] = "cam_01"
    if session is not None:
        summary["session_id"] = session
    (d / "run_summary.json").write_text(json.dumps(summary), encoding="utf-8")
    (d / "zones.json").write_text(
        json.dumps(zones_cam if zones_cam is not None else ZONES_CAM),
        encoding="utf-8")
    if calib is not None:
        (d / "calib.json").write_text(json.dumps(calib), encoding="utf-8")
    return d


def moving_scene():
    """三轨迹移动场景：tid1/2 向 +x（3 px每帧），tid3 向 -x（2 px每帧）。

    用于正向全域与主方向翻转对照（逆向比例互补证据）。tid1/2 全程
    框右缘 ≤ 87px、tid3 起点 78px（框 78–98px），避免贴边/出界排除
    导致下界属性。"""
    dets, trks = [], []
    for f in range(N_FRAMES):
        for tid, x in ((1, 10 + 3 * f), (2, 5 + 3 * f), (3, 78 - 2 * f)):
            y1 = "55" if tid == 3 else "20"
            y2 = "75" if tid == 3 else "40"
            dets.append(box_det(f, x, y1, str(x + 20), y2))
            trks.append(box_trk(f, tid, x, y1, str(x + 20), y2))
    return dets, trks


def run_wiring(root, dets_rows, trk_rows, zone_cfg=ZONE_CFG_SIGNED,
               n_frames=N_FRAMES,
               calib=CALIB, session="sess_A", status_rows=None,
               coverage_min=0.8, min_samples=3, w_index=1, bound=True,
               zone="A", zones_cam=None, zone_cfgs=None):
    """真实链路：建模 → 联合消费（M2 接线）→ 适配 → M4 门控。

    zone/zones_cam/zone_cfgs：多区域与对账反例场景（默认单区 A）。
    返回 (joint_res, app, states, gating, window_index)。"""
    d = make_dir(root, dets_rows, trk_rows, n_frames=n_frames, calib=calib,
                 session=session, status_rows=status_rows, bound=bound,
                 zones_cam=zones_cam)
    loaded = rj.load_model_dir(d)
    if zone_cfgs is None:
        zone_cfgs = {"A": zone_cfg} if zone_cfg else None
    res = rj.joint_consume(loaded, coverage_min=coverage_min,
                           window_frames=WIN, step_frames=WIN,
                           zone_cfgs=zone_cfgs,
                           min_samples=min_samples)
    app = res["meta"]["csi_applicability"][zone]
    dyn_win = res["dynamic_digest"]["windows"][w_index]
    wd = res["windows"][w_index]["window_density"][zone]
    wc = cr.normalize_window_config({
        "coverage_min": coverage_min, "min_samples": min_samples,
        "window_frames": WIN, "step_frames": WIN})
    built = wa.build_indicator_states(
        zone, app, dyn_win, wd, res["v1_track_segments"],
        session_id=res["meta"].get("session_id"),
        main_direction_version=res["meta"]["main_direction_config"]
        ["versions"].get(zone),
        gating_params={"coverage_min": coverage_min,
                       "min_samples": min_samples},
        window_config=wc)
    gating = m4.evaluate_gating(app, built["indicator_states"],
                                {"coverage_min": coverage_min,
                                 "min_samples": min_samples})
    return res, app, built, gating, w_index


def main():
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)

        # ---- 场景 1 + 2：合法实测标定 + 移动轨迹；主方向翻转 -------------
        dets, trks = moving_scene()
        res, app, built, gating, wi = run_wiring(
            td / "pos", dets, trks)

        check("S1 主方向实际传入 DynamicConfig（effective+版本登记）",
              res["meta"]["main_direction_config"]["effective"]
              == {"A": [1.0, 0.0]}
              and res["meta"]["main_direction_config"]["versions"]["A"]
              == "md-v1"
              and res["dynamic_digest"]["config"]["main_directions"]
              .get("A") == [1.0, 0.0],
              str(res["meta"]["main_direction_config"]))
        check("S1 M2 适用/关键集合经联合 meta 留存",
              app["applicable"] == ["D1", "D2", "D3", "D4", "D5", "D6", "D7"]
              and app["critical"] == ["D1", "D6"],
              f"{app['applicable']} / {app['critical']}")
        st = built["indicator_states"]
        check("S1 D1 消费统一窗口密度（0.03，可评分，不重算）",
              st["D1"]["status"] == "valid"
              and st["D1"]["value"] == round(3 / AREA_M2, 6)
              and st["D1"]["scoring_eligible"] is True
              and st["D1"]["unit"] == cr.DOMAIN_UNITS["D1"],
              str(st["D1"]))
        check("S1 D4 消费真实 person_median_mps（3.0 m/s 手算）",
              st["D4"]["status"] == "valid"
              and abs(st["D4"]["value"] - 3.0) < 1e-6
              and st["D4"]["samples"] == 3,
              str(st["D4"]))
        check("S1 D5 resultant_R 真实且独立于主方向",
              st["D5"]["status"] == "valid"
              and st["D5"]["value"] is not None
              and 0.0 < st["D5"]["value"] <= 1.0,
              str(st["D5"]))
        check("S1 D6 逆向比例真实值（3 轨迹中 1 条逆向 = 10/30）",
              st["D6"]["status"] == "valid"
              and abs(st["D6"]["value"] - round(10 / 30, 6)) < 1e-9
              and st["D6"]["samples"] == 30,
              str(st["D6"]))
        check("S1 D3 成分分列（N_stag 与 growth_per_s 不合成）",
              st["D3"]["status"] == "valid"
              and st["D3"].get("components", {}).get("N_stag") is not None
              and st["D3"]["components"]["growth_per_s"] is not None
              and st["D3"]["value"] is None,
              str(st["D3"]))
        check("S1 D2 消费 confirmed 流量", st["D2"]["status"] == "valid",
              str(st["D2"]))
        check("S1 D7 保守缺失（dwell_online_basis_pending，不继承未来观测）",
              st["D7"]["status"] == "missing"
              and st["D7"]["reason"] == "dwell_online_basis_pending"
              and st["D7"]["scoring_eligible"] is False,
              str(st["D7"]))
        check("S1 meta 保留窗口/会话/配置版本/共享窗口配置",
              built["meta"]["window"]["frame_start"] == WIN
              and built["meta"]["main_direction_version"] == "md-v1"
              and built["meta"]["gating_params"]["min_samples"] == 3
              and built["meta"]["window_config"] == cr.normalize_window_config(
                  {"coverage_min": 0.8, "min_samples": 3,
                   "window_frames": WIN, "step_frames": WIN}),
              str(built["meta"]["window"]))
        # 本轮裁定 §一修正旧期望：D7 保守缺失 → 有效集合为适用集合减
        # D7（六域有效）；关键 D1/D6 全有效但非关键 D7 缺失 → partial
        check("S1 门控：有效集合 = 适用集合 − {D7}，output=partial",
              gating["valid_set"] == ["D1", "D2", "D3", "D4", "D5", "D6"]
              and gating["output_state"] == "partial",
              f"V={gating['valid_set']} state={gating['output_state']}")
        check("S1 门控：D7 以 missing 明细留痕（dwell_online_basis_pending）",
              ("D7", "dwell_online_basis_pending")
              in {(m["domain"], m["reason"]) for m in gating["missing"]},
              str(gating["missing"]))
        check("S1 无异常 → 机制2/3 均不触发",
              gating["trigger_evidence"]["mechanism2"] is None
              and (gating["trigger_evidence"]["mechanism3"] is None
                   or not gating["trigger_evidence"]["mechanism3"]["fired"]),
              str(gating["trigger_evidence"]))
        check("S1 CSI/普通等级保持 null",
              gating.get("csi") is None and gating.get("level") is None,
              str({k: gating.get(k) for k in ("csi", "level")}))

        # 场景 2：同一轨迹数据，主方向取反 → 实际逆向比例互补
        cfg_rev = dict(ZONE_CFG_SIGNED,
                       main_directions={"vector": [-1, 0],
                                        "version": "md-v1"})
        _, _, built_rev, gating_rev, _ = run_wiring(
            td / "rev", dets, trks, zone_cfg=cfg_rev)
        r_fwd = built["indicator_states"]["D6"]["value"]
        r_rev = built_rev["indicator_states"]["D6"]["value"]
        check("S2/m2-08 主方向翻转 → 实际逆向比例变化且互补",
              r_fwd is not None and r_rev is not None
              and r_fwd != r_rev
              and abs(r_fwd + r_rev - 1.0) < 1e-6,
              f"fwd={r_fwd} rev={r_rev}")
        check("S2 翻转后机制2/3 仍不触发（真实值不构成异常证据）",
              gating_rev["trigger_evidence"]["mechanism2"] is None
              and (gating_rev["trigger_evidence"]["mechanism3"] is None
                   or not gating_rev["trigger_evidence"]["mechanism3"]
                   .get("fired")))

        # ---- 场景 3：必要主方向缺失 ------------------------------------
        cfg_nomd = dict(ZONE_CFG_SIGNED, main_directions=None)
        res3, app3, built3, gating3, _ = run_wiring(
            td / "nomd", dets, trks, zone_cfg=cfg_nomd)
        check("S3 M2：D6 保留适用但 config_not_ready（主方向未配置）",
              {"domain": "D6", "reason": "main_direction_unconfigured"}
              in app3["config_not_ready"] and "D6" in app3["applicable"],
              str(app3["config_not_ready"]))
        check("S3 主方向未实际传入 DynamicConfig（effective 为空）",
              res3["meta"]["main_direction_config"]["effective"] == {}
              and "A" not in
              res3["dynamic_digest"]["config"]["main_directions"],
              str(res3["dynamic_digest"]["config"]["main_directions"]))
        check("S3 D6 missing 且原因继承 M2 未就绪（不虚构比例）",
              built3["indicator_states"]["D6"]["status"] == "missing"
              and built3["indicator_states"]["D6"]["reason"]
              == "main_direction_unconfigured",
              str(built3["indicator_states"]["D6"]))
        check("S3 门控：D6 ∉ V，机制2/3 不因缺方向产生提示证据",
              "D6" not in gating3["valid_set"]
              and gating3["trigger_evidence"]["mechanism2"] is None
              and (gating3["trigger_evidence"]["mechanism3"] is None
                   or not gating3["trigger_evidence"]["mechanism3"]["fired"]),
              str(gating3["trigger_evidence"]))

        # ---- 场景 4：低覆盖但仍具有密度数值 ----------------------------
        # 契约：无效帧不得残留 det/trk 行 → 只在偶数帧布设观测
        dets4, trks4 = [], []
        for f in range(N_FRAMES):
            if f % 2 != 0:
                continue
            for tid, x in ((1, 10 + 3 * f), (2, 5 + 3 * f),
                           (3, 78 - 2 * f)):
                y1 = "55" if tid == 3 else "20"
                y2 = "75" if tid == 3 else "40"
                dets4.append(box_det(f, x, y1, str(x + 20), y2))
                trks4.append(box_trk(f, tid, x, y1, str(x + 20), y2))
        low_status = [[str(f), "valid" if f % 2 == 0 else "invalid"]
                      for f in range(N_FRAMES)]
        res4, app4, built4, gating4, _ = run_wiring(
            td / "lowcov", dets4, trks4, status_rows=low_status)
        w4 = res4["windows"][1]
        st4 = built4["indicator_states"]
        check("S4 窗口覆盖 0.5 且降级标记", w4["valid_frame_coverage"] == 0.5
              and w4["degraded_low_coverage"] is True, str(w4.get(
                  "valid_frame_coverage")))
        check("S4 D1 密度数值保留（低覆盖不抹除实测值，可带下界属性）",
              st4["D1"]["value"] is not None
              and st4["D1"]["scoring_eligible"] is False,
              str(st4["D1"]))
        check("S4 低覆盖：D1 被剥夺资格 → ∉ V，门控 unavailable",
              "D1" not in gating4["valid_set"]
              and gating4["output_state"] == "unavailable",
              f"V={gating4['valid_set']} {gating4['output_state']}")
        check("S4 低覆盖窗口：全部域 scoring_eligible=False（窗口级资格剥夺）",
              all(s["scoring_eligible"] is False for s in st4.values())
              and built4["meta"]["window_ok"] is False,
              str({k: s["scoring_eligible"] for k, s in st4.items()}))
        check("S4 机制2/3 不触发（低覆盖/降级无提示证据）",
              gating4["trigger_evidence"]["mechanism2"] is None
              and (gating4["trigger_evidence"]["mechanism3"] is None
                   or not gating4["trigger_evidence"]["mechanism3"]["fired"]))

        # ---- 场景 5：标定会话失配 --------------------------------------
        res5, app5, built5, gating5, _ = run_wiring(
            td / "sessbad", dets, trks,
            calib=dict(CALIB, session_id="sess_B"))
        st5 = built5["indicator_states"]
        check("S5 标定失配 → meta 登记阻断",
              res5["meta"]["calibration"]["applicable"] is False
              and res5["meta"]["calibration"]["blockers"] != [],
              str(res5["meta"]["calibration"]["blockers"]))
        check("S5 D1 missing（不补 0，原因=密度统一路径原因）",
              st5["D1"]["status"] == "missing"
              and st5["D1"]["value"] is None
              and st5["D1"]["reason"] is not None,
              str(st5["D1"]))
        check("S5 D4/D5 missing 原因 calibration_invalid（真实物理门控）",
              st5["D4"]["reason"] == "calibration_invalid"
              and st5["D5"]["reason"] == "calibration_invalid",
              f"{st5['D4']['reason']} / {st5['D5']['reason']}")
        check("S5 关键密度 ∉ V，门控 unavailable，机制2/3 不触发",
              "D1" not in gating5["valid_set"]
              and gating5["output_state"] == "unavailable"
              and gating5["trigger_evidence"]["mechanism2"] is None
              and (gating5["trigger_evidence"]["mechanism3"] is None
                   or not gating5["trigger_evidence"]["mechanism3"]["fired"]),
              f"{gating5['output_state']} V={gating5['valid_set']}")

        # ---- 场景 6：无标定合成样本（非 P0 真实 CSV 复算）----------------
        # 裁定要求如实命名：本场景为合成轨迹去标定测试，不宣称消费过
        # P0 火把节真实样本。
        res6, app6, built6, gating6, _ = run_wiring(
            td / "nocalib", dets, trks, calib=None)
        st6 = built6["indicator_states"]
        check("S6 无标定 → 密度原因与统一路径一致（不补 0）",
              st6["D1"]["status"] == "missing"
              and st6["D1"]["value"] is None
              and st6["D1"]["reason"] ==
              res6["det_occupancy"]["zones"]["A"]["density"]["reason"],
              str(st6["D1"]))
        check("S6 物理指标 calibration_invalid，门控 unavailable",
              st6["D4"]["reason"] == "calibration_invalid"
              and gating6["output_state"] == "unavailable",
              f"{st6['D4']['reason']} {gating6['output_state']}")

        # ---- 场景 7：样本数不足 ----------------------------------------
        dets7, trks7 = [], []
        for f in range(3):     # 单轨迹 3 帧（1 人 < min_samples=3）
            dets7.append(box_det(f, 10 + 3 * f))
            trks7.append(box_trk(f, 1, 10 + 3 * f))
        res7, app7, built7, gating7, _ = run_wiring(
            td / "few", dets7, trks7)
        st7 = built7["indicator_states"]
        check("S7 D4/D5 missing 原因 insufficient_samples（真实计数保留）",
              st7["D4"]["status"] == "missing"
              and st7["D4"]["reason"] == "insufficient_samples"
              and st7["D4"].get("samples") in (None, 1)
              and st7["D5"]["reason"] == "insufficient_samples",
              f"{st7['D4']} / {st7['D5']}")
        check("S7 D6 同因 missing（不虚构逆向比例）",
              st7["D6"]["status"] == "missing",
              str(st7["D6"]))
        check("S7 D1 ∈ V 且关键 D6 ∉ V → unavailable",
              "D1" in gating7["valid_set"]
              and "D6" not in gating7["valid_set"]
              and gating7["output_state"] == "unavailable"
              and gating7["reason"] == "critical_domain_not_valid",
              f"V={gating7['valid_set']} {gating7['output_state']}")

        # ---- 场景 8：真实有效空场 --------------------------------------
        res8, app8, built8, gating8, _ = run_wiring(
            td / "empty", [], [], bound=False)
        st8 = built8["indicator_states"]
        check("S8 真实空场：D1 = 0.0 且可评分（真实零值非 missing）",
              st8["D1"]["status"] == "valid"
              and st8["D1"]["value"] == 0.0
              and st8["D1"]["scoring_eligible"] is True,
              str(st8["D1"]))
        check("S8 D1 ∈ V；D3 第二窗 growth=0.0 有效",
              "D1" in gating8["valid_set"]
              and st8["D3"]["status"] == "valid"
              and st8["D3"]["components"]["growth_per_s"] == 0.0,
              f"V={gating8['valid_set']} D3={st8['D3']}")
        check("S8 无样本域 missing 不补 0，D6 ∉ V → unavailable",
              st8["D4"]["status"] == "missing"
              and st8["D7"]["status"] == "missing"
              and "D6" not in gating8["valid_set"]
              and gating8["output_state"] == "unavailable",
              f"{st8['D4']['status']} {gating8['output_state']}")
        check("S8 空场密度 0 不构成机制3高密度提示",
              gating8["trigger_evidence"]["mechanism3"] is None
              or not gating8["trigger_evidence"]["mechanism3"]["fired"],
              str(gating8["trigger_evidence"]))

        # ---- 本轮裁定 §一：D7 时空因果反例 ------------------------------
        # (a) 离线诊断必须按区域过滤（原实现缺陷），estimated 段不计入
        #     可靠口径，窗口外段不计入
        rows7 = [
            (1, "A", 10, 2.0, True, True, 0, 9,
             "confirmed", "confirmed", "observed"),
            (2, "A", 10, 4.0, True, True, 0, 9,
             "confirmed", "confirmed", "observed"),
            (3, "B", 10, 100.0, True, True, 0, 9,
             "confirmed", "confirmed", "observed"),
            (4, "A", 10, 9.0, True, True, 10, 19,
             "confirmed", "confirmed", "observed"),
            (5, "A", 10, 1.0, True, True, 0, 9,
             "confirmed", "confirmed", "estimated"),
        ]
        check("D7 离线诊断按区域过滤（A 中位 3.0/B 100.0，窗口外与 "
              "estimated 不计）",
              wa.offline_dwell_diagnostic(rows7, "A", 0, 9) == (3.0, 2)
              and wa.offline_dwell_diagnostic(rows7, "B", 0, 9)
              == (100.0, 1),
              f"A={wa.offline_dwell_diagnostic(rows7, 'A', 0, 9)} "
              f"B={wa.offline_dwell_diagnostic(rows7, 'B', 0, 9)}")
        # (b) 相同前缀不同未来：窗口 0（历史）输出不得随未来输入变化。
        #     两区 ROI：A 左半 [0,49]、B 右半 [50,100]；两数据集帧 0-9
        #     完全相同，帧 10-19 未来不同（滞留 A vs 跨入 B）。
        zones_ab = {"camera_id": "cam_01",
                    "coordinate_system": "image_px_top_left_y_down",
                    "zones": [{"name": "A", "type": "open",
                               "x1": 0, "y1": 0, "x2": 49, "y2": 100},
                              {"name": "B", "type": "open",
                               "x1": 50, "y1": 0, "x2": 100, "y2": 100}]}
        cfg_open = {"zone_type": "open", "bottleneck": "false",
                    "activity_phase": "live", "mode": "formal",
                    "region_purpose": None, "main_directions": None}

        def _prefix_scene(future):
            dets_p, trks_p = [], []
            for f in range(N_FRAMES):
                if f < 10:
                    xs = (10 + 3 * f, 5 + 3 * f)      # 共同前缀（均在 A）
                elif future == "stay":
                    xs = (37, 32)                      # 滞留 A
                else:                                   # cross：跨入 B
                    xs = (42 + 3 * (f - 10), 37 + 3 * (f - 10))
                for tid, x in ((1, xs[0]), (2, xs[1])):
                    dets_p.append(box_det(f, x, "20", str(x + 20), "40"))
                    trks_p.append(box_trk(f, tid, x, "20", str(x + 20),
                                          "40"))
            return dets_p, trks_p

        dets_stay, trks_stay = _prefix_scene("stay")
        dets_x, trks_x = _prefix_scene("cross")
        _, _, b_stay, g_stay, _ = run_wiring(
            td / "pfx_stay", dets_stay, trks_stay, w_index=0,
            zones_cam=zones_ab, zone_cfgs={"A": cfg_open, "B": cfg_open})
        _, _, b_x, g_x, _ = run_wiring(
            td / "pfx_cross", dets_x, trks_x, w_index=0,
            zones_cam=zones_ab, zone_cfgs={"A": cfg_open, "B": cfg_open})
        check("D7 反事实：相同前缀不同未来（滞留 vs 跨区），历史窗口 "
              "indicator_states 完全一致",
              b_stay["indicator_states"] == b_x["indicator_states"])
        check("D7 反事实：历史窗口门控结果（含 missing/证据/透传）完全一致",
              g_stay == g_x)
        # 直接对 joint 消费的 v1 驻留段做区域过滤手算核验
        res_stay, _, _, _, _ = run_wiring(
            td / "pfx_stay2", dets_stay, trks_stay, w_index=0,
            zones_cam=zones_ab, zone_cfgs={"A": cfg_open, "B": cfg_open})
        segA = wa.offline_dwell_diagnostic(
            res_stay["v1_track_segments"], "A", 0, 9)
        segB = wa.offline_dwell_diagnostic(
            res_stay["v1_track_segments"], "B", 0, 9)
        check("D7 反事实：滞留场景离线诊断仅 A 有可靠段（B 为空）",
              segA[1] > 0 and segB == (None, 0),
              f"A={segA} B={segB}")
        res_x2, _, _, _, _ = run_wiring(
            td / "pfx_cross2", dets_x, trks_x, w_index=0,
            zones_cam=zones_ab, zone_cfgs={"A": cfg_open, "B": cfg_open})
        segAx = wa.offline_dwell_diagnostic(
            res_x2["v1_track_segments"], "A", 0, 9)
        segBx = wa.offline_dwell_diagnostic(
            res_x2["v1_track_segments"], "B", 0, 9)
        check("D7 反事实：跨区场景历史窗口 B 本无观测（诊断为空），未来"
              "窗口 B 有可靠段",
              segBx == (None, 0)
              and wa.offline_dwell_diagnostic(
                  res_x2["v1_track_segments"], "B", 10, 19)[1] > 0
              and wa.offline_dwell_diagnostic(
                  res_x2["v1_track_segments"], "A", 0, 9)[1] > 0,
              f"A={segAx} B={segBx}")
        # (c) 低覆盖 + 样本不足窗口：历史窗口资格全部剥夺（不随未来恢复）
        # 契约：无效帧不得残留 det/trk 行 → 只在偶数帧布设观测
        dets_low = [r for r in dets_stay if int(r[0]) % 2 == 0]
        trks_low = [r for r in trks_stay if int(r[0]) % 2 == 0]
        _, _, built_low, _, _ = run_wiring(
            td / "pfx_low", dets_low, trks_low,
            w_index=0, zones_cam=zones_ab,
            zone_cfgs={"A": cfg_open, "B": cfg_open},
            status_rows=[[str(f), "valid" if f % 2 == 0 else "invalid"]
                         for f in range(N_FRAMES)])
        check("D7 反事实：低覆盖历史窗口全部域 scoring_eligible=False",
              all(s["scoring_eligible"] is False
                  for s in built_low["indicator_states"].values()),
              str({k: s["scoring_eligible"]
                   for k, s in built_low["indicator_states"].items()}))

        # ---- 本轮裁定 §三：联合配置一致性 + zone_cfgs 对账 -------------
        # (a) 默认 min_samples 与显式一致（共享规范化配置入口驱动全链路）
        d_cfg = make_dir(td / "cfgcons", dets, trks)
        loaded_cfg = rj.load_model_dir(d_cfg)
        res_def = rj.joint_consume(loaded_cfg, coverage_min=0.8,
                                   window_frames=WIN, step_frames=WIN,
                                   zone_cfgs={"A": ZONE_CFG_SIGNED})
        res_exp = rj.joint_consume(loaded_cfg, coverage_min=0.8,
                                   window_frames=WIN, step_frames=WIN,
                                   zone_cfgs={"A": ZONE_CFG_SIGNED},
                                   min_samples=cr.DEFAULT_PARAMS[
                                       "min_samples"])
        check("S9 默认 min_samples = csi_rules 默认（5），显式传 5 全链路"
              " 配置一致",
              res_def["meta"]["window_config"]["min_samples_candidate"] == 5
              == cr.DEFAULT_PARAMS["min_samples"]
              and res_def["meta"]["window_config"]
              == res_exp["meta"]["window_config"],
              str(res_def["meta"]["window_config"]))
        # (b) 区域类型冲突：配置 open vs ROI corridor → config_invalid → fault
        _, app_ct, _, gating_ct, _ = run_wiring(
            td / "typeconflict", dets, trks,
            zone_cfg=dict(ZONE_CFG_SIGNED, zone_type="open"))
        check("S10 zone_type 对账冲突（配置 open vs ROI corridor）→ "
              "config_invalid，门控 fault",
              any("zone_type" in b for b in app_ct["config_invalid"])
              and gating_ct["output_state"] == "fault",
              f"{app_ct['config_invalid']} {gating_ct['output_state']}")
        # (c) 缺区域配置：两区 ROI 只配置 A → B region_config_missing
        d_mc = make_dir(td / "misszone", dets, trks, zones_cam=zones_ab)
        res_mc = rj.joint_consume(rj.load_model_dir(d_mc), coverage_min=0.8,
                                  window_frames=WIN, step_frames=WIN,
                                  zone_cfgs={"A": cfg_open})
        app_mc = res_mc["meta"]["csi_applicability"]
        gating_mc = m4.evaluate_gating(
            app_mc["B"], {}, {"min_valid_domains": 1})
        check("S11 缺区域配置（B 无配置）→ region_config_missing，门控 "
              "unavailable（empty_applicable_set）",
              app_mc["B"].get("region_config_missing") is True
              and app_mc["B"]["config_not_ready"] ==
              [{"domain": "ALL", "reason": "region_config_missing"}]
              and gating_mc["output_state"] == "unavailable"
              and gating_mc.get("reason") == "empty_applicable_set",
              f"{app_mc['B'].get('config_not_ready')} "
              f"{gating_mc.get('reason')}")
        # (d) 空白主方向版本 → config_invalid → fault
        _, app_bv, _, gating_bv, _ = run_wiring(
            td / "badver", dets, trks,
            zone_cfg=dict(ZONE_CFG_SIGNED,
                          main_directions={"vector": [1, 0], "version": ""}))
        check("S12 空白主方向版本 → config_invalid，门控 fault",
              any("main_directions.version" in b
                  for b in app_bv["config_invalid"])
              and gating_bv["output_state"] == "fault",
              f"{app_bv['config_invalid']} {gating_bv['output_state']}")
        # (e) 非法会签状态（非布尔）→ 显式拒绝（ValueError）
        try:
            rj.joint_consume(loaded_cfg, coverage_min=0.8,
                             window_frames=WIN, step_frames=WIN,
                             zone_cfgs={"A": dict(ZONE_CFG_SIGNED,
                                                  signoffs={
                                                      "D2_exit_relabel":
                                                      "yes"})})
            check("S13 非法会签状态（非布尔）→ 显式拒绝", False, "未拒绝")
        except ValueError:
            check("S13 非法会签状态（非布尔）→ 显式拒绝", True)
        # (f) 未知区域 → 显式拒绝（ValueError）
        try:
            rj.joint_consume(loaded_cfg, coverage_min=0.8,
                             window_frames=WIN, step_frames=WIN,
                             zone_cfgs={"ZZ": ZONE_CFG_SIGNED})
            check("S14 zone_cfgs 含未知区域 ZZ → 显式拒绝", False, "未拒绝")
        except ValueError:
            check("S14 zone_cfgs 含未知区域 ZZ → 显式拒绝", True)
        # (g) corridor 不得借错误 open 配置解除 D6 关键性（与 S10 同源，
        #     显式断言关键集合随对账拒绝清空而非被操纵）
        check("S15 对账冲突时适用/关键集合清空（不得借 open 配置操纵 "
              "D6 关键性）",
              app_ct["applicable"] == [] and app_ct["critical"] == [],
              f"{app_ct['applicable']} {app_ct['critical']}")

    print(f"\nM1→M2→M4 联调 {'全部通过' if not FAILS else '失败'}："
          "8 场景 + D7 因果/配置一致性专项（实际调用 M1/M2/M4，"
          "无 missing 预注入）")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
