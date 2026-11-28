# -*- coding: utf-8 -*-
"""RQ2-RQ3 轨迹数据接口契约测试（消费端联调，2026-11-27）。

背景：RQ3 生产端（code/scripts/rq3_video_eval.py，PR #9）输出轨迹 CSV 字段为
frame_id, track_id, x1, y1, x2, y2, conf, ts, quality_status；
RQ2 消费端（zone_metrics_v1.load_tracks）要求 frame_id, timestamp_s, track_id,
x1..y2, conf（+可选绑定元数据列 camera_id/image_width/image_height/
coordinate_system）。差异详情见 docs/RQ2_RQ3轨迹数据接口契约.md。

覆盖（接口联调任务 §三）：
1. 生产端旧字段名 ts 被拒绝（修复前会静默置 0，全部时间戳失真）；
2. 缺 timestamp_s 列被拒绝；
3. ByteTrack 未分配身份哨兵 track_id=-1 被拒绝（否则会拼成跨帧伪轨迹）；
4. 负 frame_id 被拒绝；
5. 正常连续运动轨迹的消费（区域归属/占用/停留/物理指标）；
6. 区域跨界 → confirmed 进出事件分类；
7. 重复/倒序时间戳 → 质量计数与 dwell_status 降级；
8. 同帧重复身份 → 保留首条并计数；
9. 有效空场与缺失帧 → 真实零值与 None 区分；
10. 分辨率/坐标绑定不匹配 → 物理指标 None、计数不受影响；
11. track_id=0（保留值）被拒绝（复审 §三 场景，与 -1 哨兵同批整改）；
12. load_run_metadata 入口：正常解析 / 缺 fps / 负 n_frames /
    非整数 detected_persons（契约 §三.2/三.4）；
13. 标定 JSON session_id 透传到 quality["calibration_session"]（契约 §三.4）；
14. detected_persons ≠ tracked_persons 元数据保留（关联覆盖率口径待与邓
    共同确认，RQ2 占用只含有效身份，密度可能系统性低估，须随报告标注）。

纯标准库，CPU 可跑。用法（仓库根目录）：
    python code/tests/test_rq2_rq3_contract.py
"""
import csv
import io
import json
import math
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import zone_metrics_v1 as zm  # noqa: E402

FPS = 10.0

# RQ3 生产端整改后应声明的绑定元数据（cam01，200×100，y-down 图像坐标系）
BIND = {"camera_id": "cam01", "image_width": "200", "image_height": "100",
        "coordinate_system": "image_px_top_left_y_down"}

ZONES_AB = [
    {"name": "A", "x1": 0, "y1": 0, "x2": 100, "y2": 100},
    {"name": "B", "x1": 100, "y1": 0, "x2": 200, "y2": 100},
]

CALIB_OK = {
    "version": "v1-synthetic-rq3-contract", "source": "synthetic",
    "valid": True, "camera_id": "cam01",
    "image_size": {"width": 200, "height": 100},
    "coordinate_system": "image_px_top_left_y_down",
    "gcp": [{"image": [0, 0], "ground": [-5.0, 0.0]},
            {"image": [200, 0], "ground": [5.0, 0.0]},
            {"image": [200, 100], "ground": [5.0, 5.0]},
            {"image": [0, 100], "ground": [-5.0, 5.0]}],
    "homography": [[0.05, 0.0, -5.0], [0.0, 0.05, 0.0], [0.0, 0.0, 1.0]],
    "homography_direction": "image_to_ground",
    "verification": [{"image": [100, 50], "ground": [0.0, 2.5],
                      "error_m": 0.08}],
    "invalid_reason": None,
}


def _write_case(d, tracks_csv, zones=ZONES_AB, calib=CALIB_OK,
                frame_status=None):
    (d / "tracks.csv").write_text(tracks_csv, encoding="utf-8")
    (d / "zones.json").write_text(json.dumps(zones, ensure_ascii=False),
                                  encoding="utf-8")
    if calib is not None:
        (d / "calib.json").write_text(json.dumps(calib, ensure_ascii=False,
                                                 indent=1), encoding="utf-8")
    if frame_status is not None:
        (d / "frame_status.csv").write_text(frame_status, encoding="utf-8")
    return d


def _tracks_csv(rows, header=("frame_id", "timestamp_s", "track_id",
                              "x1", "y1", "x2", "y2", "conf"),
                bind=True):
    buf = io.StringIO()
    cols = list(header) + (list(BIND) if bind else [])
    w = csv.writer(buf)
    w.writerow(cols)
    for r in rows:
        w.writerow(list(r) + list(BIND.values()) if bind else r)
    return buf.getvalue()


def _consume(d, fps=FPS):
    zones, zones_meta = zm.load_zones_v1(d / "zones.json")
    tracks, track_meta = zm.load_tracks(d / "tracks.csv")
    frame_status = zm.load_frame_status(d / "frame_status.csv"
                                        if (d / "frame_status.csv").exists()
                                        else None)
    calib = zm.load_calibration(d / "calib.json") \
        if (d / "calib.json").exists() else None
    return zm.compute(tracks, zones, fps, frame_status=frame_status,
                      calibration=calib, zones_meta=zones_meta,
                      track_meta=track_meta)


def _summary_of(summary_rows, zone):
    for r in summary_rows:
        if r[0] == zone:
            return r
    raise AssertionError(f"汇总缺少区域 {zone}")


PASS = []
FAIL = []


def check(name, fn):
    try:
        fn()
    except Exception as e:  # noqa: BLE001
        FAIL.append(f"{name}: {type(e).__name__}: {e}")
        print(f"[FAIL] {name}: {e}")
    else:
        PASS.append(name)
        print(f"[PASS] {name}")


# ---------- 1. 生产端旧字段名 ts 被拒绝 ----------
def test_legacy_ts_header_rejected():
    d = Path(tempfile.mkdtemp())
    csv_text = ("frame_id,track_id,x1,y1,x2,y2,conf,ts,quality_status\n"
                "0,1,40,30,60,50,0.9,0.0,ok\n")
    _write_case(d, csv_text)
    try:
        zm.load_tracks(d / "tracks.csv")
    except ValueError as e:
        assert "timestamp_s" in str(e), f"错误信息未指明 timestamp_s: {e}"
    else:
        raise AssertionError("旧字段名 ts 未被拒绝（静默置 0 缺陷回归）")


# ---------- 2. 缺 timestamp_s 列被拒绝 ----------
def test_missing_ts_column_rejected():
    d = Path(tempfile.mkdtemp())
    csv_text = ("frame_id,track_id,x1,y1,x2,y2,conf\n"
                "0,1,40,30,60,50,0.9\n")
    _write_case(d, csv_text)
    try:
        zm.load_tracks(d / "tracks.csv")
    except ValueError:
        pass
    else:
        raise AssertionError("缺 timestamp_s 列未被拒绝")


# ---------- 3. ByteTrack 哨兵 track_id=-1 被拒绝 ----------
def test_negative_track_id_rejected():
    d = Path(tempfile.mkdtemp())
    rows = [(0, 0.0, -1, 40, 30, 60, 50, 0.9),
            (1, 0.1, -1, 41, 30, 61, 50, 0.9)]
    _write_case(d, _tracks_csv(rows))
    try:
        zm.load_tracks(d / "tracks.csv")
    except ValueError as e:
        assert "-1" in str(e), f"错误信息未指明哨兵值: {e}"
    else:
        raise AssertionError("track_id=-1 未被拒绝（会拼成跨帧伪轨迹）")


# ---------- 4. 负 frame_id 被拒绝 ----------
def test_negative_frame_id_rejected():
    d = Path(tempfile.mkdtemp())
    rows = [(-1, 0.0, 1, 40, 30, 60, 50, 0.9)]
    _write_case(d, _tracks_csv(rows))
    try:
        zm.load_tracks(d / "tracks.csv")
    except ValueError:
        pass
    else:
        raise AssertionError("负 frame_id 未被拒绝")


# ---------- 5. 正常连续运动轨迹消费 ----------
def test_normal_motion_consumption():
    d = Path(tempfile.mkdtemp())
    rows = [(f, f / 10.0, 1, 40 + f, 30, 60 + f, 50, 0.9) for f in range(10)]
    _write_case(d, _tracks_csv(rows))
    frame_rows, track_rows, summary_rows, zone_names, quality, _ = _consume(d)
    s = _summary_of(summary_rows, "A")
    assert s[13] == 1 and s[14] == 1.0, f"A 区占用异常: {s}"
    assert s[17] == 25.0, f"A 区物理面积异常: {s[17]}"   # 100×100 px × 0.05² = 25 m²
    assert s[18] == 0.04, f"A 区物理密度异常: {s[18]}"  # 1 人 / 25 m²
    tr = track_rows[0]
    assert tr[1] == "A" and tr[8] == "appearance" and tr[9] == "disappearance"
    assert tr[10] == "lower_bound" and abs(tr[3] - 1.0) < 1e-9, f"停留: {tr}"
    assert quality["calibration_binding_mismatch"] is False
    assert quality["dropped_duplicate_rows"] == 0


# ---------- 6. 区域跨界 → confirmed 事件 ----------
def test_zone_crossing_confirmed():
    d = Path(tempfile.mkdtemp())
    rows = [(f, f / 10.0, 1, 40 + 6 * f, 30, 60 + 6 * f, 50, 0.9)
            for f in range(20)]     # 帧 9→10 底边中心 x=100 跨界 A→B（边界包容归 A）
    _write_case(d, _tracks_csv(rows))
    _, track_rows, summary_rows, _, quality, _ = _consume(d)
    sa = _summary_of(summary_rows, "A")
    sb = _summary_of(summary_rows, "B")
    assert sa[9] == 1, f"A 区 exit_confirmed: {sa}"      # 索引 9 = exit_confirmed
    assert sb[5] == 1, f"B 区 enter_confirmed: {sb}"     # 索引 5 = enter_confirmed
    assert sb[6] == 0, f"B 区不应有 appearance 进入: {sb}"
    assert sa[6] == 1, "A 区段首 appearance（轨迹起点在 A）"
    assert quality["exit_confirmed"] == 1
    assert quality["enter_confirmed"] == 1


# ---------- 7. 重复/倒序时间戳 → 质量计数与降级 ----------
def test_anomalous_timestamps():
    d = Path(tempfile.mkdtemp())
    ts = [0.0, 0.1, 0.1, 0.2, 0.15, 0.4, 0.5, 0.6, 0.7, 0.8]  # dup@2, 倒序@4
    rows = [(f, ts[f], 1, 40, 30, 60, 50, 0.9) for f in range(10)]
    _write_case(d, _tracks_csv(rows))
    _, track_rows, _, _, quality, _ = _consume(d)
    assert quality["observations_duplicate_ts"] == 1, quality
    assert quality["observations_out_of_order_ts"] == 1, quality
    # 段含异常 ts 帧 → dwell_status 降级 estimated
    assert track_rows[0][10] == "estimated", track_rows[0]


# ---------- 8. 同帧重复身份 → 保留首条并计数 ----------
def test_same_frame_duplicate_identity():
    d = Path(tempfile.mkdtemp())
    rows = [(0, 0.0, 1, 40, 30, 60, 50, 0.9),
            (0, 0.0, 1, 45, 30, 65, 50, 0.8),   # 同 (tid, frame) 重复
            (1, 0.1, 1, 42, 30, 62, 50, 0.9)]
    _write_case(d, _tracks_csv(rows))
    _, _, summary_rows, _, quality, _ = _consume(d)
    assert quality["dropped_duplicate_rows"] == 1, quality
    assert _summary_of(summary_rows, "A")[13] == 1, "重复身份不得重复计数"


# ---------- 9. 有效空场与缺失帧 ----------
def test_empty_scene_and_missing_frames():
    d = Path(tempfile.mkdtemp())
    fs = "frame_id,status\n" + "\n".join(
        ["0,valid", "1,missing", "2,invalid"] +
        [f"{i},valid" for i in range(3, 20)]) + "\n"
    _write_case(d, _tracks_csv([], bind=False), frame_status=fs)
    frame_rows, _, summary_rows, _, quality, _ = _consume(d)
    sa = _summary_of(summary_rows, "A")
    assert sa[13] == 0 and sa[14] == 0.0, f"真实空场应为真实零值: {sa}"
    assert sa[18] == 0.0, "真实空场物理密度应为 0.0（非 None）"
    assert sa[19] == 18 and sa[20] == 1 and sa[21] == 1, f"帧统计: {sa}"
    # 全窗口无效 → None（与真实零值区分）
    d2 = Path(tempfile.mkdtemp())
    fs2 = "frame_id,status\n" + "\n".join(f"{i},invalid" for i in range(20)) + "\n"
    _write_case(d2, _tracks_csv([], bind=False), frame_status=fs2)
    _, _, s2, _, _, _ = _consume(d2)
    sa2 = _summary_of(s2, "A")
    assert sa2[13] is None and sa2[14] is None and sa2[18] is None, \
        f"全无效应输出 None: {sa2}"


# ---------- 10. 分辨率绑定不匹配 → 物理 None、计数不受影响 ----------
def test_binding_resolution_mismatch():
    d = Path(tempfile.mkdtemp())
    rows = [(f, f / 10.0, 1, 40, 30, 60, 50, 0.9) for f in range(10)]
    # 轨迹声明 400×100，与实测标定 200×100 不一致，且无缩放声明
    bad_bind = dict(BIND, image_width="400")
    calib_measured = dict(CALIB_OK, source="measured",
                          version="v1-measured-rq3-contract")
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["frame_id", "timestamp_s", "track_id", "x1", "y1", "x2", "y2",
                "conf"] + list(bad_bind))
    for r in rows:
        w.writerow(list(r) + list(bad_bind.values()))
    _write_case(d, buf.getvalue(), calib=calib_measured)
    _, _, summary_rows, _, quality, _ = _consume(d)
    sa = _summary_of(summary_rows, "A")
    assert sa[13] == 1, "人数计数不受影响"
    assert sa[17] is None and sa[18] is None, \
        f"绑定不匹配物理指标应为 None: area={sa[17]} dens={sa[18]}"
    assert quality["calibration_binding_mismatch"] is True


# ---------- 11. track_id=0（保留值）被拒绝 ----------
def test_zero_track_id_rejected():
    d = Path(tempfile.mkdtemp())
    rows = [(0, 0.0, 0, 40, 30, 60, 50, 0.9),
            (1, 0.1, 0, 41, 30, 61, 50, 0.9)]
    _write_case(d, _tracks_csv(rows))
    try:
        zm.load_tracks(d / "tracks.csv")
    except ValueError as e:
        assert "track_id" in str(e), f"错误信息未指明 track_id: {e}"
    else:
        raise AssertionError("track_id=0 未被拒绝（保留值，与 -1 哨兵同批拒绝）")


# ---------- 12. load_run_metadata 入口 ----------
def _write_meta(d, obj):
    p = d / "run_summary.json"
    p.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    return p


def test_run_metadata_entry():
    d = Path(tempfile.mkdtemp())
    # 正常解析（全字段）
    p = _write_meta(d, {"fps": 10.0, "n_frames": 1200, "video": "a.mp4",
                        "session_id": "sess-20261127-01",
                        "detected_persons": 10, "tracked_persons": 6})
    m = zm.load_run_metadata(p)
    assert m["fps"] == 10.0 and m["n_frames"] == 1200
    assert m["session_id"] == "sess-20261127-01"
    assert m["detected_persons"] == 10 and m["tracked_persons"] == 6
    assert m["video"] == "a.mp4"
    # 可选字段缺失为 None；n_frames=0（有效空场）合法
    p = _write_meta(d, {"fps": "25", "n_frames": 0})
    m = zm.load_run_metadata(p)
    assert m["fps"] == 25.0 and m["n_frames"] == 0
    assert m["session_id"] is None and m["detected_persons"] is None
    # 缺必需字段
    p = _write_meta(d, {"n_frames": 100})
    try:
        zm.load_run_metadata(p)
    except ValueError as e:
        assert "fps" in str(e), f"错误信息未指明 fps: {e}"
    else:
        raise AssertionError("缺 fps 的 run 元数据未被拒绝")
    # 负 n_frames
    p = _write_meta(d, {"fps": 10.0, "n_frames": -3})
    try:
        zm.load_run_metadata(p)
    except ValueError:
        pass
    else:
        raise AssertionError("负 n_frames 未被拒绝")
    # 非整数 detected_persons
    p = _write_meta(d, {"fps": 10.0, "n_frames": 100, "detected_persons": 3.5})
    try:
        zm.load_run_metadata(p)
    except ValueError as e:
        assert "detected_persons" in str(e), f"错误信息未指明字段: {e}"
    else:
        raise AssertionError("非整数 detected_persons 未被拒绝")
    # fps 非正
    p = _write_meta(d, {"fps": 0.0, "n_frames": 100})
    try:
        zm.load_run_metadata(p)
    except ValueError:
        pass
    else:
        raise AssertionError("fps=0 未被拒绝")


# ---------- 13. 标定 session_id 透传到质量输出 ----------
def test_calibration_session_passthrough():
    d = Path(tempfile.mkdtemp())
    rows = [(f, f / 10.0, 1, 40, 30, 60, 50, 0.9) for f in range(10)]
    calib = dict(CALIB_OK, session_id="sess-20261127-01")
    _write_case(d, _tracks_csv(rows), calib=calib)
    _, _, _, _, quality, _ = _consume(d)
    assert quality["calibration_session"] == "sess-20261127-01", quality
    # 无 session_id → None
    d2 = Path(tempfile.mkdtemp())
    _write_case(d2, _tracks_csv(rows))
    _, _, _, _, q2, _ = _consume(d2)
    assert q2["calibration_session"] is None, q2


# ---------- 14. detected ≠ tracked：关联覆盖率口径标注 ----------
def test_detected_tracked_coverage_semantics():
    """关联覆盖率 = tracked/detected 的口径待与生产端共同确认（契约 §四.6，
    未实现指标）。当前可验证：元数据完整保留，且 RQ2 占用只含有效身份——
    未分配身份的检出（detected - tracked）不计入占用，物理密度因此可能
    系统性低估，报告必须随附标注。"""
    d = Path(tempfile.mkdtemp())
    p = _write_meta(d, {"fps": 10.0, "n_frames": 20,
                        "detected_persons": 10, "tracked_persons": 6})
    m = zm.load_run_metadata(p)
    assert m["detected_persons"] == 10 and m["tracked_persons"] == 6
    coverage = m["tracked_persons"] / m["detected_persons"]
    assert abs(coverage - 0.6) < 1e-9
    # RQ2 占用只统计有效身份轨迹（track_id ≥ 1 且通过校验的观测）
    rows = [(f, f / 10.0, 1, 40, 30, 60, 50, 0.9) for f in range(10)]
    _write_case(d, _tracks_csv(rows))
    _, _, summary_rows, _, _, _ = _consume(d)
    assert _summary_of(summary_rows, "A")[13] == 1, "占用只含有效身份轨迹"


# ---------- 15. 绑定字段部分行缺失显式拒绝（复审三.5） ----------
def test_partial_binding_rows_rejected():
    d = Path(tempfile.mkdtemp())
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["frame_id", "timestamp_s", "track_id", "x1", "y1", "x2",
                "y2", "conf", "camera_id", "image_width", "image_height",
                "coordinate_system"])
    w.writerow([0, 0.0, 1, 40, 30, 60, 50, 0.9] + list(BIND.values()))
    w.writerow([1, 0.1, 1, 41, 30, 61, 50, 0.9, "", "", "", ""])  # 部分缺失
    _write_case(d, buf.getvalue())
    try:
        zm.load_tracks(d / "tracks.csv")
    except ValueError as e:
        assert "camera_id" in str(e) and "部分行缺失" in str(e), \
            f"错误信息未指明部分行缺失: {e}"
    else:
        raise AssertionError("绑定字段部分行缺失未被显式拒绝")
    # 整列不提供（可选列缺失）仍合法
    d2 = Path(tempfile.mkdtemp())
    rows = [(f, f / 10.0, 1, 40, 30, 60, 50, 0.9) for f in range(3)]
    _write_case(d2, _tracks_csv(rows, bind=False))
    zm.load_tracks(d2 / "tracks.csv")


# ---------- 16. 整数参数禁止静默截断（复审三.4） ----------
def test_integer_params_no_silent_truncation():
    d = Path(tempfile.mkdtemp())
    rows = [(f, f / 10.0, 1, 40, 30, 60, 50, 0.9) for f in range(5)]
    _write_case(d, _tracks_csv(rows))
    zones, zones_meta = zm.load_zones_v1(d / "zones.json")
    # compute n_frames 非整数
    try:
        zm.compute([], zones, 10.0, n_frames=19.5)
    except ValueError as e:
        assert "n_frames" in str(e), f"错误信息未指明 n_frames: {e}"
    else:
        raise AssertionError("compute(n_frames=19.5) 未拒绝（静默截断）")
    # run 元数据 n_frames 非整数
    p = _write_meta(d, {"fps": 10.0, "n_frames": 10.5})
    try:
        zm.load_run_metadata(p)
    except ValueError:
        pass
    else:
        raise AssertionError("run 元数据 n_frames=10.5 未拒绝")
    # DynamicConfig 整数参数非整数
    import zone_metrics_dynamic as zd
    for kw in ({"window_frames": 10.5}, {"step_frames": 3.5},
               {"min_samples": 2.5}, {"lost_frames": 4.5},
               {"timeout_frames": 9.5}, {"min_trend_points": 5.5}):
        try:
            zd.DynamicConfig(fps=10, **kw)
        except ValueError:
            pass
        else:
            raise AssertionError(f"DynamicConfig 未拒绝非整数参数 {kw}")
    # 整数值浮点（20.0）与整数均可接受；布尔拒绝
    zd.DynamicConfig(fps=10, window_frames=20.0, lost_frames=4)
    try:
        zd.DynamicConfig(fps=10, window_frames=True)
    except ValueError:
        pass
    else:
        raise AssertionError("DynamicConfig 未拒绝布尔整数参数")


def test_roi_continuous_full_frame_boundary():
    """验收 §二：连续坐标全幅 ROI [0,W]×[0,H] 的边界语义（3840×2160 夹具）。

    覆盖：四条图像外边中点、四角、共享边界及其两侧、真正区外点；
    共享边界唯一归属规则 = 先声明先赢（确定性，两次调用结果一致）。
    边界包容语义（point_in_polygon：点在边上含顶点属于该区域）保证
    贴边落脚点（y2 可达 2160.0 的连续浮点坐标）不再漏出 ROI。"""
    W, H, HALF = 3840, 2160, 1920
    zones_path = Path(tempfile.mkdtemp()) / "zones_full_frame.json"
    zones_path.write_text(json.dumps({
        "mode": "formal",
        "coordinate_system": "image_px_top_left_y_down",
        "zones": [
            {"name": "west_open", "type": "open", "polygon":
                [[0, 0], [HALF, 0], [HALF, H], [0, H]]},
            {"name": "east_corridor", "type": "corridor", "bottleneck": True,
             "polygon": [[HALF, 0], [W, 0], [W, H], [HALF, H]]},
        ]}, ensure_ascii=False), encoding="utf-8")
    zones, meta = zm.load_zones_v1(zones_path)
    assert meta["mode"] == "formal" and len(zones) == 2

    outside = zm.OUTSIDE
    cases = [
        # 四条图像外边中点（边界包容 → 属于 ROI）
        (0.0, H / 2, "west_open"), (W, H / 2, "east_corridor"),
        (HALF, 0.0, "west_open"), (HALF, H, "west_open"),
        # 四角（顶点属于多边形）
        (0.0, 0.0, "west_open"), (W, 0.0, "east_corridor"),
        (0.0, H, "west_open"), (W, H, "east_corridor"),
        # 共享边界及其两侧（恰在边界 → 先声明先赢，唯一且确定）
        (HALF, 500.0, "west_open"),
        (HALF - 1e-4, 500.0, "west_open"),
        (HALF + 1e-4, 500.0, "east_corridor"),
        # 合法连续坐标贴近边界（浮点落脚点落在像素间，不得漏出）
        (W - 1e-4, H - 1e-4, "east_corridor"),
        # 真正区外（检测坐标理论可略微越图，须显式留痕为区外）
        (-0.5, 100.0, outside), (W + 0.5, 100.0, outside),
        (100.0, -0.5, outside), (100.0, H + 0.5, outside),
    ]
    for px, py, exp in cases:
        name, _hits = zm.assign_zone_v1(px, py, zones)
        assert name == exp, \
            f"落脚点 ({px},{py}) 期望 {exp} 实际 {name}"
    # 共享边界归属的确定性（重复调用结果一致，先声明先赢）
    for _ in range(3):
        name, hits = zm.assign_zone_v1(HALF, 700.0, zones)
        assert name == "west_open" and hits == 2, \
            f"共享边界应两区命中且先声明先赢: name={name} hits={hits}"


def test_truncated_vs_legitimate_footpoint():
    """区分合法连续坐标与截断落脚点的物理可靠性（验收 §二）。

    标定绑定时：贴图边框（x1<=0 / y1<=0 / x2>=W / y2>=H）记 truncated
    （人员可能被画面截断，落脚点物理可靠性降级）；框在图内（含连续
    坐标贴近边界）不记。未标定时不得推断截断（保持 None 语义）。"""
    d = Path(tempfile.mkdtemp())
    (d / "zones.json").write_text(json.dumps(
        {"zones": [{"name": "A", "x1": 0, "y1": 0, "x2": 200, "y2": 100}]}),
        encoding="utf-8")
    rows = [
        # 合法连续坐标：框贴底边但未越界（y2=99.6 < 100）→ 不截断
        [0, 0.0, 1, 10, 20, 60, 99.6, 0.9],
        # 截断：框达图边界（y2=100.0 >= H）→ truncated
        [0, 0.0, 2, 150, 50, 190, 100.0, 0.9],
        # 截断：框越界（x2=200.4 > W）→ truncated
        [0, 0.0, 3, 150, 10, 200.4, 60, 0.9],
    ]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["frame_id", "timestamp_s", "track_id", "x1", "y1",
                "x2", "y2", "conf"])
    w.writerows(rows)
    (d / "tracks.csv").write_text(buf.getvalue(), encoding="utf-8")

    zones, zmeta = zm.load_zones_v1(d / "zones.json")
    tracks, tmeta = zm.load_tracks(d / "tracks.csv")
    # —— 未标定：不推断截断 ——
    out = zm.compute(tracks, zones, FPS, n_frames=1, calibration=None,
                     zones_meta=zmeta, track_meta=tmeta)
    assert out[4]["truncated_box_observations"] == 0, \
        "未标定时不得推断截断"
    # —— 合成标定绑定（200×100，合法分辨率一致）——
    calib_path = d / "calib.json"
    calib_path.write_text(json.dumps(CALIB_OK, ensure_ascii=False),
                          encoding="utf-8")
    calib = zm.load_calibration(calib_path)
    out = zm.compute(tracks, zones, FPS, n_frames=1, calibration=calib,
                     zones_meta=zmeta, track_meta=tmeta)
    q = out[4]
    assert q["truncated_box_observations"] == 2, \
        f"贴边/越界两框应记截断: {q['truncated_box_observations']}"
    assert q["calibration_resolution_mismatch_observations"] == 1, \
        "越图框（x2>W+eps）按既有 v1 语义同时记分辨率不匹配观测；贴边不越界不记"
    # 落脚点区域归属不受截断影响（三框落脚点均在 A 内 → 占用 3）
    assert out[0][0][1] == 3, f"帧 0 占用应含三框: {out[0][0]}"


def main():
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_") and callable(v)]
    for t in tests:
        check(t.__name__, t)
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    if FAIL:
        sys.exit(1)
    print("ALL PASS")


if __name__ == "__main__":
    main()
