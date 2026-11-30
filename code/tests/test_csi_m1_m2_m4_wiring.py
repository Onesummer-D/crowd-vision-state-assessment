# -*- coding: utf-8 -*-
"""PR #22 复审 P0.3：M1→M2→M4 真实接线联调（m2-08 实际动态计算）。

链路（实际调用，不得预写 missing 注入 M4）：
    外部区域配置 → csi_applicability（M2）→ rq2_joint_consume/zone_metrics
    （M1 真实动态计算，主方向实际传入 DynamicConfig.main_directions）
    → csi_window_adapter（逐域消费真实 M1 输出）→ csi_quality_gate（M4）。

覆盖八类场景：
1. 合法实测标定接口模拟 + 移动轨迹（全域真实值）；
2. 主方向相反时实际逆向比例变化（m2-08：真实 DynamicConfig 接线证据）；
3. 必要主方向缺失（corridor 未配置主方向 → D6 未就绪，不产生提示证据）；
4. 低覆盖但仍具有密度数值（密度值保留、资格被覆盖门控剥夺）；
5. 标定会话失配（物理指标 missing，关键域不可得 → unavailable）；
6. 无标定 P0 样本（密度 not_measured_calibration，不补 0）；
7. 样本数不足（min_samples 真实门控速度/方向）；
8. 真实有效空场（密度 0.0 为真实值且可评分）。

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
             session="sess_A", status_rows=None, bound=True):
    """构造 v1.3 合法模型目录（相机绑定 + 实测标定）。

    bound=False：summary 声明 unbound，tracks 不带 camera_id（空场等
    无轨迹场景，避免绑定契约误拒）。"""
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
    (d / "zones.json").write_text(json.dumps(ZONES_CAM), encoding="utf-8")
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
               coverage_min=0.8, min_samples=3, w_index=1, bound=True):
    """真实链路：建模 → 联合消费（M2 接线）→ 适配 → M4 门控。

    返回 (joint_res, app, states, gating, window_index)。"""
    d = make_dir(root, dets_rows, trk_rows, n_frames=n_frames, calib=calib,
                 session=session, status_rows=status_rows, bound=bound)
    loaded = rj.load_model_dir(d)
    res = rj.joint_consume(loaded, coverage_min=coverage_min,
                           window_frames=WIN, step_frames=WIN,
                           zone_cfgs={"A": zone_cfg} if zone_cfg else None,
                           min_samples=min_samples)
    app = res["meta"]["csi_applicability"]["A"]
    dyn_win = res["dynamic_digest"]["windows"][w_index]
    wd = res["windows"][w_index]["window_density"]["A"]
    built = wa.build_indicator_states(
        "A", app, dyn_win, wd, res["v1_track_segments"],
        session_id=res["meta"].get("session_id"),
        main_direction_version=res["meta"]["main_direction_config"]
        ["versions"].get("A"),
        gating_params={"coverage_min": coverage_min,
                       "min_samples": min_samples})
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
        check("S1 D7 可靠停留口径（observed/lower_bound）",
              st["D7"]["status"] == "valid" and st["D7"]["samples"] == 3,
              str(st["D7"]))
        check("S1 meta 保留窗口/会话/配置版本",
              built["meta"]["window"]["frame_start"] == WIN
              and built["meta"]["main_direction_version"] == "md-v1"
              and built["meta"]["gating_params"]["min_samples"] == 3,
              str(built["meta"]["window"]))
        check("S1 门控：有效集合实际成员 = 适用全集，output=computable",
              gating["valid_set"] == app["applicable"]
              and gating["output_state"] == "computable",
              f"V={gating['valid_set']} state={gating['output_state']}")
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

        # ---- 场景 6：无标定 P0 样本 ------------------------------------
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

    print(f"\nM1→M2→M4 联调 {'全部通过' if not FAILS else '失败'}："
          "8 场景（实际调用 M1/M2/M4，无 missing 预注入）")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
