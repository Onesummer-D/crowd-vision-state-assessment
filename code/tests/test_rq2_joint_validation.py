# -*- coding: utf-8 -*-
"""第三批 P0.4 + 本轮复审：正式严格校验、联合双源消费与统一窗口密度测试。

覆盖：
- P0.4 清单：同窗 6 检测/4 轨迹对照、无效帧残留、缺失及重复状态行、
  越界帧号、非法置信度、错误时间戳、标定有效域（复用 occupancy 用例）、
  截断及全部排除（复用 case_occ_09）、低覆盖窗口降级、真实空场、
  跨文件对账失败；
- 本轮 P0.1：窗口密度统一走 occupancy 可靠物理分子——部分截断（下界
  属性）、全部截断、单窗口全排除但其他窗口有效、真实空场为 0、
  窗口均值/峰值手算及有效域一致性；
- 本轮 P0.2：复用 v1.3 契约检查（count_curve 逐帧对账、summary 完整
  绑定、同帧 track_id 唯一性）、错误 summary、逐帧错账但全局总数相同、
  标定失配不拒绝人数消费（仅物理指标 None+原因）、缺少会话、
  合法实测接口模拟（含分辨率缩放系数语义）；
- P1：meta 证据链（输入指纹、标定来源、模式、窗口配置）。

用法(在仓库根目录):
    python code/tests/test_rq2_joint_validation.py
"""
import csv
import json
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import zone_metrics_v1 as zm               # noqa: E402
import rq2_input_validation as rv          # noqa: E402
import rq2_joint_consume as rj             # noqa: E402

FPS = 10.0
ZONES = [{"name": "A", "x1": 0, "y1": 0, "x2": 100, "y2": 100}]
FAILS = []
CURVE_HEADER = ["frame_id", "timestamp_s", "n_dets", "n_tracked",
                "n_unassigned", "track_det_count_ratio"]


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


def _det_rows_by_frame(dets_rows):
    c = {}
    for r in dets_rows:
        c[int(r[0])] = c.get(int(r[0]), 0) + 1
    return c


def _trk_rows_by_frame(tracks_rows):
    c = {}
    for r in tracks_rows:
        c[int(r[0])] = c.get(int(r[0]), 0) + 1
    return c


def make_model_dir(root, n_frames=4, dets_rows=(), tracks_rows=(),
                   status_rows=None, detected=None, tracked=None,
                   session=None, zones=None, calib=None,
                   curve_override=None, camera=None,
                   summary_extra=None):
    """构造 v1.3 合法模型目录（自动按 dets/tracks/status 生成 count_curve）。

    calib：dict → 写 calib.json；curve_override：逐帧 curve 行覆写（错账用）；
    camera：非空时 summary 声明 camera_binding=bound 且 tracks 带 camera_id 列。"""
    d = Path(root)
    d.mkdir(parents=True, exist_ok=True)
    det_h = ["frame_id", "x1", "y1", "x2", "y2", "conf", "timestamp_s"]
    trk_h = ["frame_id", "timestamp_s", "track_id", "x1", "y1", "x2", "y2",
             "conf", "image_width", "image_height", "coordinate_system"]
    if camera:
        trk_h.append("camera_id")
    _write_csv(d / "dets.csv", det_h, dets_rows)
    if camera:
        tracks_rows = [list(r) + [camera] for r in tracks_rows]
    _write_csv(d / "tracks.csv", trk_h, tracks_rows)
    status_map = {}
    if status_rows is not None:
        _write_csv(d / "frame_status.csv", ["frame_id", "status"], status_rows)
        status_map = {int(f): s for f, s in status_rows}
    nd = _det_rows_by_frame(dets_rows)
    nt = _trk_rows_by_frame(tracks_rows)
    curve = []
    for f in range(n_frames):
        st = status_map.get(f, "valid")
        if curve_override and f in curve_override:
            curve.append(curve_override[f])
        elif st != "valid":
            curve.append([str(f), "", "", "", "", ""])
        else:
            a, b = nd.get(f, 0), nt.get(f, 0)
            ratio = "" if a == 0 else str(round(b / a, 4))
            curve.append([str(f), str(f / FPS), str(a), str(b),
                          str(a - b), ratio])
    _write_csv(d / "count_curve.csv", CURVE_HEADER, curve)
    summary = {"fps": FPS, "n_frames": n_frames,
               "video": {"path": "synthetic://joint-test"},
               "camera_binding": "bound" if camera else "unbound",
               "timestamp_basis": "frame_index_over_fps",
               "image_width": 100, "image_height": 100,
               "coordinate_system": "image_px_top_left_y_down",
               "calibration": {"calibrated": calib is not None}}
    if camera:
        summary["camera_id"] = camera
    if detected is not None:
        summary["detected_persons"] = detected
    if tracked is not None:
        summary["tracked_persons"] = tracked
    if session is not None:
        summary["session_id"] = session
    if summary_extra:
        summary.update(summary_extra)
    (d / "run_summary.json").write_text(json.dumps(summary), encoding="utf-8")
    (d / "zones.json").write_text(json.dumps(zones or ZONES), encoding="utf-8")
    if calib is not None:
        (d / "calib.json").write_text(json.dumps(calib), encoding="utf-8")
    return d


def box_det(f, ts=None, conf="0.9", x1="10", y1="10", x2="30", y2="30"):
    return [str(f), x1, y1, x2, y2, conf,
            str(f / FPS if ts is None else ts)]


def box_det_b(f, x1="10", y1="10", x2="30", y2="30"):
    """贴边/普通检测行（v1.3 dets 表头固定 7 列，无绑定列）。"""
    return box_det(f, x1=x1, y1=y1, x2=x2, y2=y2)


def box_trk(f, tid=1, ts=None):
    return [str(f), str(f / FPS if ts is None else ts), str(tid),
            "10", "10", "30", "30", "0.9", "100", "100",
            "image_px_top_left_y_down"]


# 带相机/坐标系声明的区域文件（正式标定绑定验证用）
ZONES_CAM = {"camera_id": "cam_01",
             "coordinate_system": "image_px_top_left_y_down",
             "zones": ZONES}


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


def expect_reject(name, build, needle=None):
    with tempfile.TemporaryDirectory() as td:
        try:
            loaded = build(Path(td))
            check(name, False, "未拒绝")
        except ValueError as e:
            check(name, needle is None or needle in str(e))
            return str(e)
    return None


def main():
    ok_status = [[str(f), "valid"] for f in range(4)]

    # ---- 严格校验负向（数据契约硬失败）----
    def b_residue(td):
        d = make_model_dir(td / "m", dets_rows=[box_det(0), box_det(1)],
                           tracks_rows=[box_trk(0)],
                           status_rows=[["0", "invalid"]] +
                                       [[str(f), "valid"] for f in range(1, 4)],
                           detected=1, tracked=3)
        return rj.load_model_dir(d)
    e = expect_reject("无效帧残留拒绝", b_residue)
    check("残留原因可诊断", e is None or "残留" in e or "状态 invalid" in e)

    def b_missing_status(td):
        d = make_model_dir(td / "m", dets_rows=[box_det(0)],
                           tracks_rows=[box_trk(0)],
                           status_rows=[["0", "valid"], ["1", "valid"]],
                           detected=1, tracked=1)
        return rj.load_model_dir(d)
    expect_reject("frame_status 覆盖不完整拒绝", b_missing_status)

    def b_dup_status(td):
        d = make_model_dir(td / "m", dets_rows=[box_det(0)],
                           tracks_rows=[box_trk(0)],
                           status_rows=[["0", "valid"], ["0", "valid"],
                                        ["1", "valid"], ["2", "valid"],
                                        ["3", "valid"]],
                           detected=1, tracked=1)
        return rj.load_model_dir(d)
    expect_reject("frame_status 重复状态行拒绝", b_dup_status)

    def b_conf(td):
        d = make_model_dir(td / "m", dets_rows=[box_det(0, conf="1.5")] +
                           [box_det(f) for f in range(1, 4)],
                           tracks_rows=[box_trk(f) for f in range(4)],
                           status_rows=ok_status, detected=4, tracked=4)
        return rj.load_model_dir(d)
    expect_reject("非法置信度拒绝", b_conf)

    def b_ts(td):
        d = make_model_dir(td / "m", dets_rows=[box_det(0, ts=-1.0)] +
                           [box_det(f) for f in range(1, 4)],
                           tracks_rows=[box_trk(f) for f in range(4)],
                           status_rows=ok_status, detected=4, tracked=4)
        return rj.load_model_dir(d)
    expect_reject("错误时间戳拒绝", b_ts)

    def b_reconcile(td):
        d = make_model_dir(td / "m", dets_rows=[box_det(f) for f in range(4)],
                           tracks_rows=[box_trk(f) for f in range(4)],
                           status_rows=ok_status, detected=99, tracked=4)
        return rj.load_model_dir(d)
    expect_reject("跨文件对账失败拒绝", b_reconcile)

    def b_no_status_formal(td):
        d = make_model_dir(td / "m", dets_rows=[box_det(f) for f in range(4)],
                           tracks_rows=[box_trk(f) for f in range(4)],
                           status_rows=None, detected=4, tracked=4)
        return rj.load_model_dir(d)    # 正式默认拒绝
    expect_reject("正式入口缺 frame_status 拒绝", b_no_status_formal)

    def b_bad_summary(td):
        d = make_model_dir(td / "m", dets_rows=[box_det(0)],
                           tracks_rows=[box_trk(0)],
                           status_rows=ok_status, detected=1, tracked=1,
                           summary_extra={"video": None,
                                          "camera_binding": None})
        (d / "run_summary.json").write_text(json.dumps(
            {"fps": FPS, "n_frames": 4, "detected_persons": 1,
             "tracked_persons": 1}), encoding="utf-8")
        return rj.load_model_dir(d)
    expect_reject("错误 summary（缺 video/camera_binding）拒绝", b_bad_summary,
                  "video")

    def b_dup_track_id(td):
        d = make_model_dir(td / "m",
                           dets_rows=[box_det(0), box_det(0)],
                           tracks_rows=[box_trk(0, tid=1), box_trk(0, tid=1)],
                           status_rows=ok_status, detected=2, tracked=2)
        return rj.load_model_dir(d)
    expect_reject("同帧重复 track_id 拒绝", b_dup_track_id, "重复")

    def b_frame_mismatch_same_total(td):
        # count_curve f1 写成 2 检出（实际 1），全局总数不变 → 逐帧对账须拒绝
        d = make_model_dir(td / "m", dets_rows=[box_det(f) for f in range(4)],
                           tracks_rows=[box_trk(f) for f in range(4)],
                           status_rows=ok_status, detected=4, tracked=4,
                           curve_override={1: ["1", "0.1", "2", "1", "1",
                                               "0.5"]})
        return rj.load_model_dir(d)
    expect_reject("逐帧错账（全局总数相同）拒绝", b_frame_mismatch_same_total,
                  "count_curve")

    # ---- 联合消费正向（未标定）----
    with tempfile.TemporaryDirectory() as td:
        # 同窗 6 检测 / 4 轨迹（f0..f2 每帧 2 det；f0/f1 每帧 2 trk；f3 真实空场）
        dets_rows, tracks_rows = [], []
        for f in range(3):
            dets_rows += [box_det(f),
                          [str(f), "40", "10", "60", "30", "0.8",
                           str(f / FPS)]]
        for f in range(2):
            tracks_rows += [box_trk(f, tid=1), box_trk(f, tid=2)]
        d = make_model_dir(Path(td) / "ok", dets_rows=dets_rows,
                           tracks_rows=tracks_rows,
                           status_rows=ok_status, detected=6, tracked=4)
        loaded = rj.load_model_dir(d)
        res = rj.joint_consume(loaded)
        w0 = res["windows"][0]
        check("同窗 6 检测/4 轨迹（det 均值 1.5 / trk 均值 1.0）",
              w0["det"]["A"]["mean_per_frame_valid"] == 1.5
              and w0["track_ref"]["A"]["mean_per_frame_valid"] == 1.0,
              str(w0))
        check("比值=4/6≈0.666667",
              abs(res["ratio"]["track_obs_to_det_ratio"] - 0.666667) < 1e-9)
        check("未标定窗口密度 None（统一路径，原因登记）",
              w0["window_density"]["A"]["mean_per_m2"] is None
              and w0["window_density"]["A"]["scoring_eligible"] is False
              and w0["window_density"]["A"]["reason"]
              == res["det_occupancy"]["zones"]["A"]["density"]["reason"],
              str(w0["window_density"]))
        check("真实空场帧为 0 非 None",
              res["per_frame"][3]["det"]["A"] == 0
              and res["per_frame"][3]["track_ref"]["A"] == 0)
        check("per_frame 覆盖完整", len(res["per_frame"]) == 4)
        check("低覆盖标记（全 valid 不降级）",
              all(not w["degraded_low_coverage"] for w in res["windows"]))
        check("meta 证据链（指纹/模式/窗口配置）",
              res["meta"]["mode"] == "formal_strict"
              and res["meta"]["input_files"]["dets.csv"]
              and res["meta"]["window_config"]["window_frames"] == 300
              and res["meta"]["manifest"] is None
              and res["meta"]["calibration"]["source"] is None)
        check("轨迹层独立对账",
              res["track_reconciliation"]["global"] == 4
              and res["track_reconciliation"]["reconciles"] is True
              and res["det_reconciliation"]["reconciles"] is True)

        # 低覆盖窗口降级：后半 invalid → 窗 2 覆盖 0.5 < 0.8 → degraded
        d2 = make_model_dir(Path(td) / "lowcov",
                            dets_rows=[box_det(0), box_det(1), box_det(2)],
                            tracks_rows=[box_trk(0), box_trk(1), box_trk(2)],
                            status_rows=[["0", "valid"], ["1", "valid"],
                                         ["2", "valid"], ["3", "invalid"]],
                            detected=3, tracked=3)
        loaded2 = rj.load_model_dir(d2)
        res2 = rj.joint_consume(loaded2, coverage_min=0.8,
                                window_frames=2, step_frames=2)
        w1 = res2["windows"][1]
        check("低覆盖窗口降级标记",
              w1["valid_frame_coverage"] == 0.5 and w1["degraded_low_coverage"],
              str(w1))
        check("无效帧 per_frame 为 None",
              res2["per_frame"][3]["det"]["A"] is None
              and res2["per_frame"][3]["status"] == "invalid")

        # 比值分母 0 → None：全空场（无 det 无 trk；det=0 但有 trk 的帧
        # 违反 count_curve 算术关系 nt≤nd，契约本身不合法，不作为夹具）
        d3 = make_model_dir(Path(td) / "nodet",
                            dets_rows=[], tracks_rows=[],
                            status_rows=ok_status, detected=0, tracked=0)
        loaded3 = rj.load_model_dir(d3)
        res3 = rj.joint_consume(loaded3)
        check("比值分母 0 为 None",
              res3["ratio"]["track_obs_to_det_ratio"] is None)

        # allow_defaults 显式启用：无 frame_status 可消费（历史兼容模式标注）
        d4 = make_model_dir(Path(td) / "compat",
                            dets_rows=[box_det(f) for f in range(4)],
                            tracks_rows=[box_trk(f) for f in range(4)],
                            status_rows=None, detected=4, tracked=4)
        loaded4 = rj.load_model_dir(d4, allow_defaults=True)
        res4 = rj.joint_consume(loaded4)
        check("allow_defaults 显式启用生效",
              len(res4["per_frame"]) == 4
              and all(pf["status"] == "valid" for pf in res4["per_frame"]))
        check("历史兼容模式登记", res4["meta"]["mode"]
              == "historical_compat(--allow-defaults)")

        # 标定失配不拒绝人数消费：session 不匹配 → 物理指标 None+原因，
        # 可靠图像人数保留（复审 P0.2）
        d5 = make_model_dir(Path(td) / "calmismatch",
                            dets_rows=[box_det(f) for f in range(4)],
                            tracks_rows=[box_trk(f) for f in range(4)],
                            status_rows=ok_status, detected=4, tracked=4,
                            session="sess_A", calib=dict(CALIB, session_id="sess_B"))
        loaded5 = rj.load_model_dir(d5)
        res5 = rj.joint_consume(loaded5)
        cal5 = res5["meta"]["calibration"]
        check("标定失配不拒绝人数消费",
              cal5["applicable"] is False
              and any("会话" in b for b in cal5["blockers"])
              and res5["windows"][0]["det"]["A"]["mean_per_frame_valid"] == 1.0,
              str(cal5))
        check("标定失配时窗口密度 None+原因",
              res5["windows"][0]["window_density"]["A"]["mean_per_m2"] is None
              and res5["windows"][0]["window_density"]["A"]["scoring_eligible"]
              is False)
        check("标定来源登记 model_dir:calib.json",
              cal5["source"] == "model_dir:calib.json" and cal5["sha256"])

        # 缺少会话：实测标定无 session → 不适用（人数消费不受影响）
        d6 = make_model_dir(Path(td) / "nosess",
                            dets_rows=[box_det(f) for f in range(4)],
                            tracks_rows=[box_trk(f) for f in range(4)],
                            status_rows=ok_status, detected=4, tracked=4,
                            session="sess_A",
                            calib=dict(CALIB, session_id=None))
        loaded6 = rj.load_model_dir(d6)
        res6 = rj.joint_consume(loaded6)
        check("实测标定缺少会话 → 不适用不拒绝",
              res6["meta"]["calibration"]["applicable"] is False
              and any("session" in b for b in res6["meta"]["calibration"]["blockers"])
              and res6["windows"][0]["det"]["A"]["mean_per_frame_valid"] == 1.0)

    # ---- P0.1 窗口密度统一路径（合法实测标定，面积 100㎡）----
    with tempfile.TemporaryDirectory() as td:
        def make_calib_dir(name, dets, calib=CALIB, zones=None,
                           session="sess_A", camera="cam_01",
                           trk_rows=None):
            return make_model_dir(
                Path(td) / name, n_frames=4,
                dets_rows=dets, tracks_rows=trk_rows if trk_rows is not None
                else [box_trk(0, tid=1)],
                status_rows=ok_status, detected=len(dets),
                tracked=len(trk_rows) if trk_rows is not None else 1,
                session=session, calib=calib, zones=zones or ZONES_CAM,
                camera=camera)

        # 部分截断：f0 贴边（x1=0）排除，f1..f3 可靠；窗 [0,1]/[2,3]
        dets_p = [box_det_b(0, x1="0", y1="10", x2="20", y2="30")] + \
                 [box_det_b(f) for f in range(1, 4)]
        dp = make_calib_dir("partial", dets_p)
        rp = rj.joint_consume(rj.load_model_dir(dp),
                              window_frames=2, step_frames=2)
        dz = rp["det_occupancy"]["zones"]["A"]["density"]
        check("部分截断：全局密度=3/4/100=0.0075、峰值 0.01 且下界属性",
              dz["mean_per_m2"] == 0.0075 and dz["peak_per_m2"] == 0.01
              and dz["degraded_lower_bound"] is True
              and dz["scoring_eligible"] is False
              and dz["numerator_ok"] is True
              and dz["excluded_from_numerator"] == 1,
              str(dz))
        wd_p0 = rp["windows"][0]["window_density"]["A"]
        wd_p1 = rp["windows"][1]["window_density"]["A"]
        check("窗口均值/峰值手算（窗0=1/2/100=0.005/0.01，下界）",
              wd_p0["mean_per_m2"] == 0.005 and wd_p0["peak_per_m2"] == 0.01
              and wd_p0["degraded_lower_bound"] is True
              and wd_p0["scoring_eligible"] is False,
              str(wd_p0))
        check("窗口手算（窗1=0.01/0.01，无排除可评分）",
              wd_p1["mean_per_m2"] == 0.01 and wd_p1["peak_per_m2"] == 0.01
              and wd_p1["degraded_lower_bound"] is False
              and wd_p1["scoring_eligible"] is True,
              str(wd_p1))
        check("标定适用（合法实测接口模拟）",
              rp["meta"]["calibration"]["applicable"] is True
              and rp["meta"]["calibration"]["blockers"] == [])

        # 全部截断：密度 None（全局与窗口一致）
        dets_t = [box_det_b(f, x1="0", y1="10", x2="20", y2="30")
                  for f in range(4)]
        rt = rj.joint_consume(rj.load_model_dir(make_calib_dir("alltr", dets_t)),
                              window_frames=2, step_frames=2)
        dzt = rt["det_occupancy"]["zones"]["A"]["density"]
        check("全部截断：全局密度 None numerator_insufficient",
              dzt["mean_per_m2"] is None
              and dzt["reason"] == "numerator_insufficient"
              and dzt["numerator_ok"] is False)
        check("全部截断：窗口密度 None（不误判空场）",
              all(w["window_density"]["A"]["mean_per_m2"] is None
                  and w["window_density"]["A"]["reason"]
                  == "numerator_insufficient" for w in rt["windows"]))

        # 单窗口全排除、其他窗口有效
        dets_m = [box_det_b(0, x1="0", y1="10", x2="20", y2="30"),
                  box_det_b(1, x1="0", y1="10", x2="20", y2="30")] + \
                 [box_det_b(f) for f in range(2, 4)]
        rm = rj.joint_consume(rj.load_model_dir(make_calib_dir("mix", dets_m)),
                              window_frames=2, step_frames=2)
        wm0 = rm["windows"][0]["window_density"]["A"]
        wm1 = rm["windows"][1]["window_density"]["A"]
        check("单窗口全排除（窗0 None）但其他窗口有效（窗1=0.01）",
              wm0["mean_per_m2"] is None
              and wm0["reason"] == "numerator_insufficient"
              and wm1["mean_per_m2"] == 0.01,
              f"{wm0} / {wm1}")

        # 终审反例：全片分子不足（窗0 全部截断排除），窗1 为真实有效
        # 空场——窗1 必须输出 0.0 且原因码不得继承全片 numerator_insufficient
        dets_x = [box_det_b(0, x1="0", y1="10", x2="20", y2="30"),
                  box_det_b(1, x1="0", y1="10", x2="20", y2="30")]
        rx = rj.joint_consume(rj.load_model_dir(
            make_calib_dir("winreason", dets_x, trk_rows=[], camera=None)),
            window_frames=2, step_frames=2)
        dzx = rx["det_occupancy"]["zones"]["A"]["density"]
        wx0 = rx["windows"][0]["window_density"]["A"]
        wx1 = rx["windows"][1]["window_density"]["A"]
        check("终审反例：全片分子不足（全局 None + numerator_insufficient）",
              dzx["mean_per_m2"] is None
              and dzx["reason"] == "numerator_insufficient")
        check("终审反例：全排除窗口 None + numerator_insufficient",
              wx0["mean_per_m2"] is None
              and wx0["reason"] == "numerator_insufficient"
              and wx0["scoring_eligible"] is False)
        check("终审反例：真实空场窗口 0.0 且原因码不继承（None）+ 可评分",
              wx1["mean_per_m2"] == 0.0
              and wx1["reason"] is None
              and wx1["degraded_lower_bound"] is False
              and wx1["scoring_eligible"] is True,
              f"{wx0} / {wx1}")

        # 真实有效空场：密度 0.0 且可评分（无 det 无 trk；相机绑定由区域
        # 文件声明，summary 侧 unbound 合法）
        re_ = rj.joint_consume(rj.load_model_dir(
            make_calib_dir("empty", [], camera=None, trk_rows=[])))
        dze = re_["det_occupancy"]["zones"]["A"]["density"]
        check("真实空场：密度 0.0 可评分",
              dze["mean_per_m2"] == 0.0 and dze["scoring_eligible"] is True
              and dze["degraded_lower_bound"] is False)

        # 有效域一致性：B 区超出 GCP 凸包 → None + 原因，A 区不受影响
        zones_ab = {"camera_id": "cam_01",
                    "coordinate_system": "image_px_top_left_y_down",
                    "zones": [{"name": "A", "x1": 0, "y1": 0,
                               "x2": 100, "y2": 100},
                              {"name": "B", "polygon": [
                                  [100, 0], [200, 0], [200, 50],
                                  [100, 50]]}]}
        # B 与 A 共享边界 x=100（无正面积重叠）；B 地面投影超出 GCP 凸包
        dets_ab = [box_det_b(f) for f in range(4)]
        rd = rj.joint_consume(rj.load_model_dir(
            make_calib_dir("domain", dets_ab, zones=zones_ab)))
        da = rd["det_occupancy"]["zones"]["A"]["density"]
        db = rd["det_occupancy"]["zones"]["B"]["density"]
        wd_b = rd["windows"][0]["window_density"]["B"]
        check("有效域一致性：A 区内密度可用，B 区超域 None+原因",
              da["physical_ok"] is True and da["scoring_eligible"] is True
              and db["physical_ok"] is False
              and db["reason"] == "roi_extends_beyond_calibration_domain"
              and wd_b["mean_per_m2"] is None
              and wd_b["reason"] == "roi_extends_beyond_calibration_domain",
              f"A={da['reason']} B={db['reason']}")

        # 分辨率缩放系数语义：标定 50x50 = 0.5 × 数据 100x100（zones 声明）
        calib_s = dict(CALIB,
                       image_size={"width": 50, "height": 50},
                       gcp=[{"image": [0, 0], "ground": [0.0, 0.0]},
                            {"image": [50, 0], "ground": [10.0, 0.0]},
                            {"image": [50, 50], "ground": [10.0, 10.0]},
                            {"image": [0, 50], "ground": [0.0, 10.0]}],
                       homography=[[0.2, 0, 0], [0, 0.2, 0], [0, 0, 1]])
        zones_s = {"camera_id": "cam_01",
                   "coordinate_system": "image_px_top_left_y_down",
                   "pixel_scale_track_to_calib": 0.5, "zones": ZONES}
        rs = rj.joint_consume(rj.load_model_dir(make_calib_dir(
            "scale", dets_ab, calib=calib_s, zones=zones_s)))
        check("分辨率缩放系数语义：标定像素=0.5×数据像素 → 适用",
              rs["meta"]["calibration"]["applicable"] is True,
              str(rs["meta"]["calibration"]["blockers"]))

    # ---- 本轮 P0.1：raw_calib 与 effective_calib 隔离反例 ----
    with tempfile.TemporaryDirectory() as td:
        def moving_trk(f, tid=1):
            x = 10 + 10 * f
            return [str(f), str(f / FPS), str(tid), str(x), "10",
                    str(x + 20), "30", "0.9", "100", "100",
                    "image_px_top_left_y_down"]

        def legal_dir(name, calib):
            return make_model_dir(
                Path(td) / name, n_frames=4,
                dets_rows=[box_det(f) for f in range(4)],
                tracks_rows=[moving_trk(f) for f in range(4)],
                status_rows=[[str(f), "valid"] for f in range(4)],
                detected=4, tracked=4, session="sess_A",
                calib=calib, zones=ZONES_CAM, camera="cam_01")

        # 正对照：全部合法（相机/尺寸/坐标/ROI/GCP/版本/会话），有实际
        # 密度与有效移动轨迹物理速度
        # （显式 min_samples=3：本手算场景 1 人 3 对位移；共享配置默认
        # 为 5，小样本场景须显式声明，不依赖默认）
        rp0 = rj.joint_consume(rj.load_model_dir(legal_dir("pos", CALIB)),
                               min_samples=3)
        d0 = rp0["det_occupancy"]["zones"]["A"]["density"]
        sp0 = rp0["dynamic_digest"]["windows"][0]["zones"]["A"]["speed"]
        check("正对照：合法实测标定有实际密度（0.01）",
              d0["mean_per_m2"] == 0.01 and d0["scoring_eligible"] is True,
              str(d0))
        check("正对照：有效移动轨迹有物理速度",
              sp0 is not None and sp0.get("pair_median_mps") == 10.0,
              str(sp0))
        det_mean0 = rp0["windows"][0]["det"]["A"]["mean_per_frame_valid"]

        # 仅修改 session 为不匹配：物理指标全 None，图像人数不变
        rp1 = rj.joint_consume(rj.load_model_dir(
            legal_dir("sessbad", dict(CALIB, session_id="sess_B"))))
        cal1 = rp1["meta"]["calibration"]
        d1 = rp1["det_occupancy"]["zones"]["A"]["density"]
        sp1 = rp1["dynamic_digest"]["windows"][0]["zones"]["A"]["speed"]
        det_mean1 = rp1["windows"][0]["det"]["A"]["mean_per_frame_valid"]
        check("仅 session 不匹配：检测密度 None 且原因明确",
              d1["mean_per_m2"] is None
              and "calibration_blocked" in (d1["reason"] or "")
              and any("会话" in b for b in cal1["blockers"]),
              str(d1["reason"]))
        check("仅 session 不匹配：轨迹物理速度 None（禁用非仅记录）",
              sp1 is None)
        check("仅 session 不匹配：可靠图像人数不变 + raw 指纹保留",
              det_mean1 == det_mean0 == 1.0
              and cal1["raw_version"] == "calib-v1"
              and cal1["sha256"] and cal1["effective"].startswith("disabled"))

        # 仅移除必要 session 绑定（实测标定无 session）
        rp2 = rj.joint_consume(rj.load_model_dir(
            legal_dir("nosessbind", dict(CALIB, session_id=None))))
        cal2 = rp2["meta"]["calibration"]
        d2 = rp2["det_occupancy"]["zones"]["A"]["density"]
        sp2 = rp2["dynamic_digest"]["windows"][0]["zones"]["A"]["speed"]
        check("仅移除 session 绑定：密度/速度 None，人数不变",
              d2["mean_per_m2"] is None and sp2 is None
              and rp2["windows"][0]["det"]["A"]["mean_per_frame_valid"]
              == det_mean0
              and any("session" in b for b in cal2["blockers"]),
              f"{d2['reason']} | {cal2['blockers']}")

    # ---- 本轮 P0.2：窗口评分资格（局部资格 vs 综合资格）----
    with tempfile.TemporaryDirectory() as td:
        # 低覆盖但分子可靠：local_eligible=true，scoring_eligible=false
        status_lc = [["0", "valid"], ["1", "invalid"], ["2", "valid"],
                     ["3", "invalid"]]
        d_lc = make_model_dir(
            Path(td) / "lc", n_frames=4,
            dets_rows=[box_det(0), box_det(2)],
            tracks_rows=[box_trk(0), box_trk(2)],
            status_rows=status_lc, detected=2, tracked=2,
            session="sess_A", calib=CALIB, zones=ZONES_CAM, camera="cam_01")
        r_lc = rj.joint_consume(rj.load_model_dir(d_lc),
                                window_frames=4, step_frames=4)
        w_lc = r_lc["windows"][0]
        wd_lc = w_lc["window_density"]["A"]
        check("低覆盖但分子可靠：局部资格 true、综合评分资格 false",
              w_lc["degraded_low_coverage"] is True
              and wd_lc["local_eligible"] is True
              and wd_lc["scoring_eligible"] is False
              and wd_lc["reason"] == "low_window_coverage"
              and wd_lc["mean_per_m2"] == 0.01,   # 有效帧每帧 1 人 / 100㎡
              str(wd_lc))

        # 零有效帧窗口：密度 None 且非 0
        status_zv = [["0", "invalid"], ["1", "invalid"],
                     ["2", "invalid"], ["3", "invalid"]]
        d_zv = make_model_dir(
            Path(td) / "zv", n_frames=4,
            dets_rows=[], tracks_rows=[],
            status_rows=status_zv, detected=0, tracked=0)
        r_zv = rj.joint_consume(rj.load_model_dir(d_zv, allow_defaults=False),
                                window_frames=2, step_frames=2)
        w_zv = [w for w in r_zv["windows"] if w["frames_valid"] == 0][0]
        check("零有效帧窗口：window_density 为 None 非 0",
              w_zv["window_density"] is None
              or all(v["mean_per_m2"] is None
                     for v in w_zv["window_density"].values()),
              str(w_zv["window_density"]))

        # 低覆盖真实真空场：密度 0.0 局部有效，综合资格 false
        d_le = make_model_dir(
            Path(td) / "le", n_frames=4, dets_rows=[], tracks_rows=[],
            status_rows=status_lc, detected=0, tracked=0,
            session="sess_A", calib=CALIB, zones=ZONES_CAM)
        r_le = rj.joint_consume(rj.load_model_dir(d_le),
                                window_frames=4, step_frames=4)
        wd_le = r_le["windows"][0]["window_density"]["A"]
        check("低覆盖真实空场：密度 0.0（真实零值），综合资格 false",
              wd_le["mean_per_m2"] == 0.0
              and wd_le["local_eligible"] is True
              and wd_le["scoring_eligible"] is False,
              str(wd_le))

    # ---- 本轮 P0.3：正式 summary 声明 ----
    def b_no_basis(td):
        d = make_model_dir(td / "m", dets_rows=[box_det(0)],
                           tracks_rows=[box_trk(0)],
                           status_rows=ok_status, detected=1, tracked=1)
        (d / "run_summary.json").write_text(json.dumps(
            {"fps": FPS, "n_frames": 4, "video": {"path": "s"},
             "camera_binding": "unbound", "detected_persons": 1,
             "tracked_persons": 1, "image_width": 100,
             "image_height": 100,
             "coordinate_system": "image_px_top_left_y_down"}),
            encoding="utf-8")
        return rj.load_model_dir(d)
    expect_reject("正式 summary 缺 timestamp_basis 拒绝", b_no_basis,
                  "timestamp_basis")

    def b_acq_basis(td):
        d = make_model_dir(td / "m", dets_rows=[box_det(0)],
                           tracks_rows=[box_trk(0)],
                           status_rows=ok_status, detected=1, tracked=1,
                           summary_extra={"timestamp_basis": "acquisition"})
        return rj.load_model_dir(d)
    expect_reject("acquisition 时间基不属本轮正式范围拒绝", b_acq_basis,
                  "acquisition")

    # 缺登记值（显式兼容模式）：不得声称完成正式登记对账
    with tempfile.TemporaryDirectory() as td:
        d_nc = make_model_dir(Path(td) / "nc", dets_rows=[box_det(0)],
                              tracks_rows=[box_trk(0)],
                              status_rows=None, detected=None, tracked=None)
        r_nc = rj.joint_consume(rj.load_model_dir(d_nc, allow_defaults=True))
        check("缺登记值：reconciles=None 不声称完成对账",
              r_nc["det_reconciliation"]["reconciles"] is None
              and r_nc["track_reconciliation"]["reconciles"] is None
              and r_nc["det_reconciliation"]
              ["zones_plus_outside_equals_global"] is True,
              str(r_nc["det_reconciliation"]))

    print()
    if FAILS:
        print(f"{len(FAILS)} FAILED: {FAILS}")
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
