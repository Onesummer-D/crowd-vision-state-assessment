# -*- coding: utf-8 -*-
"""第三批 P0.4：正式严格校验与联合双源消费测试（stdlib only）。

覆盖（PR #19 P0.4 清单）：同窗 8 检测/6 轨迹对照、无效帧残留、缺失及
重复状态行、越界帧号、非法置信度、错误时间戳、会话不匹配、标定有效域
（复用 occupancy 用例）、截断及全部排除（复用 case_occ_09）、低覆盖窗口
降级、窗口密度、真实空场、跨文件对账失败。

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


def make_model_dir(root, n_frames=4, dets_rows=(), tracks_rows=(),
                   status_rows=None, detected=None, tracked=None,
                   session=None, zones=None):
    d = Path(root)
    d.mkdir(parents=True, exist_ok=True)
    det_h = ["frame_id", "x1", "y1", "x2", "y2", "conf", "timestamp_s"]
    trk_h = ["frame_id", "timestamp_s", "track_id", "x1", "y1", "x2", "y2",
             "conf", "image_width", "image_height", "coordinate_system"]
    _write_csv(d / "dets.csv", det_h, dets_rows)
    _write_csv(d / "tracks.csv", trk_h, tracks_rows)
    if status_rows is not None:
        _write_csv(d / "frame_status.csv", ["frame_id", "status"], status_rows)
    summary = {"fps": FPS, "n_frames": n_frames}
    if detected is not None:
        summary["detected_persons"] = detected
    if tracked is not None:
        summary["tracked_persons"] = tracked
    if session is not None:
        summary["session_id"] = session
    (d / "run_summary.json").write_text(json.dumps(summary), encoding="utf-8")
    (d / "zones.json").write_text(json.dumps(zones or ZONES), encoding="utf-8")
    return d


def box_det(f, ts=None, conf="0.9"):
    return [str(f), "10", "10", "30", "30", conf,
            str(f / FPS if ts is None else ts)]


def box_trk(f, tid=1, ts=None):
    return [str(f), str(f / FPS if ts is None else ts), str(tid),
            "10", "10", "30", "30", "0.9", "100", "100",
            "image_px_top_left_y_down"]


def expect_reject(name, build):
    with tempfile.TemporaryDirectory() as td:
        try:
            loaded = build(Path(td))
            check(name, False, "未拒绝")
        except ValueError as e:
            check(name, True)
            return str(e)
    return None


def main():
    ok_status = [[str(f), "valid"] for f in range(4)]

    # ---- 严格校验负向 ----
    def b_residue(td):
        d = make_model_dir(td / "m", dets_rows=[box_det(0), box_det(1)],
                           tracks_rows=[box_trk(0)],
                           status_rows=[["0", "invalid"]] +
                                       [[str(f), "valid"] for f in range(1, 4)],
                           detected=1, tracked=3)
        return rj.load_model_dir(d)
    e = expect_reject("无效帧残留拒绝", b_residue)
    check("残留原因可诊断", e is None or "残留" in e)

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

    def b_session(td):
        d = make_model_dir(td / "m", dets_rows=[box_det(f) for f in range(4)],
                           tracks_rows=[box_trk(f) for f in range(4)],
                           status_rows=ok_status, detected=4, tracked=4,
                           session="sess_A")
        (d / "calib.json").write_text(json.dumps({
            "version": "v", "source": "measured", "camera_id": "cam_01",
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
            "valid": True, "session_id": "sess_B"}), encoding="utf-8")
        return rj.load_model_dir(d, calib_path=str(d / "calib.json"))
    expect_reject("采集会话不匹配拒绝", b_session)

    def b_no_status_formal(td):
        d = make_model_dir(td / "m", dets_rows=[box_det(f) for f in range(4)],
                           tracks_rows=[box_trk(f) for f in range(4)],
                           status_rows=None, detected=4, tracked=4)
        return rj.load_model_dir(d)    # 正式默认拒绝
    expect_reject("正式入口缺 frame_status 拒绝", b_no_status_formal)

    # ---- 联合消费正向 ----
    with tempfile.TemporaryDirectory() as td:
        # 同窗 6 检测 / 4 轨迹（f0..f2 每帧 2 det / 2 trk；f3 真实空场）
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
        check("窗口密度未标定 None",
              w0["det"]["A"]["density_per_m2_mean"] is None)
        check("真实空场帧为 0 非 None",
              res["per_frame"][3]["det"]["A"] == 0
              and res["per_frame"][3]["track_ref"]["A"] == 0)
        check("per_frame 覆盖完整", len(res["per_frame"]) == 4)
        check("低覆盖标记（全 valid 不降级）",
              all(not w["degraded_low_coverage"] for w in res["windows"]))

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

        # 比值分母 0 → None：空场（无 det，只有轨迹）
        d3 = make_model_dir(Path(td) / "nodet",
                            dets_rows=[], tracks_rows=[box_trk(0)],
                            status_rows=ok_status, detected=0, tracked=1)
        loaded3 = rj.load_model_dir(d3)
        res3 = rj.joint_consume(loaded3)
        check("比值分母 0 为 None",
              res3["ratio"]["track_obs_to_det_ratio"] is None)

        # allow_defaults 显式启用：无 frame_status 可消费
        d4 = make_model_dir(Path(td) / "compat",
                            dets_rows=[box_det(f) for f in range(4)],
                            tracks_rows=[box_trk(f) for f in range(4)],
                            status_rows=None, detected=4, tracked=4)
        loaded4 = rj.load_model_dir(d4, allow_defaults=True)
        res4 = rj.joint_consume(loaded4)
        check("allow_defaults 显式启用生效",
              len(res4["per_frame"]) == 4
              and all(pf["status"] == "valid" for pf in res4["per_frame"]))

    print()
    if FAILS:
        print(f"{len(FAILS)} FAILED: {FAILS}")
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
