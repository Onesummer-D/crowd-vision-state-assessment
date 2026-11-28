# -*- coding: utf-8 -*-
"""RQ3 生产端契约 v1.2 接口测试（统筹复审 §一 十项限定整改验收）。

覆盖：时间戳（timestamp_s 全精度 / acquisition 时间基）、身份 ID
（track_id ≥ 1）、检测数据保留（未关联检出只留在 dets 层）、完整帧状态
（帧 ID 连续唯一、失败帧不当空场）、空场显式零值、数量比一致性
（track_det_count_ratio / track_obs_to_det_ratio，非关联覆盖率语义）、
绑定列整列一致与 camera unbound 声明、summary 必填与未标定/未绑定/
GT 声明、FPS 硬校验、来源登记核验、旧 ts 历史适配器、
与消费端 zone_metrics_v1 硬校验（load_tracks / load_run_metadata）对齐。

全部为合成 fixtures + 纯校验器（validate_model_dir），无需模型/视频；
真实视频冒烟测试由环境变量 RQ3_REAL_SMOKE=1 门控（默认跳过，不拖 CI）。

运行（仓库根目录）：
    python code/tests/test_rq3_video_eval_v11.py
    RQ3_REAL_SMOKE=1 python code/tests/test_rq3_video_eval_v11.py  # 含真实冒烟
"""
import csv
import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import rq3_video_eval as ve  # noqa: E402
import zone_metrics_v1 as zm  # noqa: E402  消费端（只读对接，禁止修改）

FPS = 30.00738186164609  # 真实视频实际帧率（全精度，禁止取整）
COORD_SYSTEM = "image_px_top_left_y_down"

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


def _write_model_dir(root: Path, tag: str = "b0", mutate=None) -> Path:
    """构造合法 v1.2 模型目录（扁平消费端布局，camera unbound）。

    mutate(files, summary) 可覆盖各文件内容制造缺陷。
    """
    d = root / tag
    d.mkdir(parents=True)
    frames = [
        # (frame_id, status, n_dets, n_tracked)
        (0, "valid", 2, 1),          # 1 个未关联检出（只留在 dets 层）
        (1, "valid", 0, 0),          # 有效空场：显式零值
        (2, "valid", 2, 2),          # 数量比 1.0
        (3, "invalid", None, None),  # 推理失败/钩子失效：计数空值
        (4, "missing", None, None),  # 视频缺帧：计数空值
        (5, "valid", 1, 1),
    ]
    det_rows, trk_rows, curve_rows = [], [], []
    for fid, st, nd, nt in frames:
        ts = fid / FPS
        if st == "valid":
            for k in range(nd):
                det_rows.append([fid, 100.0 + k, 200.0, 180.0 + k, 400.0,
                                 0.5, ts])
            for k in range(nt):
                trk_rows.append([fid, ts, 100 + fid * 10 + k, 100.0, 200.0,
                                 180.0, 400.0, 0.5, 3840, 2160,
                                 COORD_SYSTEM])
            nu = nd - nt
            curve_rows.append([fid, ts, nd, nt, nu,
                               round(nt / nd, 4) if nd else ""])
        else:
            curve_rows.append([fid, ts, "", "", "", ""])
    files = {
        "dets.csv": (
            ["frame_id", "x1", "y1", "x2", "y2", "conf", "timestamp_s"],
            det_rows),
        "tracks.csv": (
            ["frame_id", "timestamp_s", "track_id", "x1", "y1", "x2", "y2",
             "conf", "image_width", "image_height", "coordinate_system"],
            trk_rows),
        "count_curve.csv": (ve.CURVE_HEADER, curve_rows),
        "frame_status.csv": (
            ["frame_id", "status"], [[f, s] for f, s, *_ in frames]),
        "run_summary.json": None,
    }
    n_dets, n_trk = len(det_rows), len(trk_rows)
    summary = {
        "fps": FPS, "n_frames": 6, "video": "/data/raw/test.mp4",
        "session_id": "sess_test", "run_version": ve.RUN_VERSION,
        "source_id": "src_test", "camera_id": None,
        "camera_binding": "unbound",
        "timestamp_basis": "frame_index_over_fps",
        "fps_source": "video_metadata",
        "detected_persons": n_dets, "tracked_persons": n_trk,
        "unassigned_dets": n_dets - n_trk,
        "track_obs_to_det_ratio": round(n_trk / n_dets, 6),
        "ratio_semantics": "quantity_ratio",
        "ground_truth": {"status": "UNAVAILABLE", "mae": "N/A"},
        "calibration": {"calibrated": False, "calibration_id": None,
                        "note": ve.UNCALIBRATED_NOTE},
    }
    if mutate:
        mutate(files, summary)
    for name, payload in files.items():
        if name.endswith(".json"):
            (d / name).write_text(json.dumps(summary, ensure_ascii=False),
                                  encoding="utf-8")
        else:
            with open(d / name, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerows([payload[0]] + payload[1])
    return d


# ---------- 缺陷构造 ----------

def _mut_rename_ts(files, summary):
    hdr, _ = files["tracks.csv"]
    hdr[hdr.index("timestamp_s")] = "ts"


def _mut_legacy_dets_ts(files, summary):
    hdr, _ = files["dets.csv"]
    hdr[hdr.index("timestamp_s")] = "ts"


def _mut_add_bad_id(bad):
    def m(files, summary):
        _, rows = files["tracks.csv"]
        rows.append([0, 0 / FPS, bad, 50.0, 60.0, 90.0, 200.0, 0.5,
                     3840, 2160, COORD_SYSTEM])
        summary["tracked_persons"] += 1
    return m


def _mut_drop_status_row(files, summary):
    files["frame_status.csv"][1].pop(3)


def _mut_bad_status_value(files, summary):
    files["frame_status.csv"][1][0][1] = "ok"


def _mut_invalid_frame_counts_zero(files, summary):
    for r in files["count_curve.csv"][1]:
        if r[0] == 3:
            r[2], r[3], r[4], r[5] = 0, 0, 0, ""


def _mut_missing_frame_counts_zero(files, summary):
    for r in files["count_curve.csv"][1]:
        if r[0] == 4:
            r[2], r[3], r[4], r[5] = 0, 0, 0, ""


def _mut_empty_field_blank(files, summary):
    for r in files["count_curve.csv"][1]:
        if r[0] == 1:
            r[2], r[3], r[4], r[5] = "", "", "", ""


def _mut_break_ratio_arith(files, summary):
    for r in files["count_curve.csv"][1]:
        if r[0] == 0:
            r[4] = 0  # n_unassigned 0 但 nd=2, nt=1 → 算术破裂


def _mut_ratio_out_of_range(files, summary):
    for r in files["count_curve.csv"][1]:
        if r[0] == 2:
            r[5] = 1.2


def _mut_ratio_mismatch(files, summary):
    for r in files["count_curve.csv"][1]:
        if r[0] == 0:
            r[5] = 0.9  # 记录值 != 重算 round(1/2,4)=0.5


def _mut_ratio_empty_field_nonblank(files, summary):
    for r in files["count_curve.csv"][1]:
        if r[0] == 1:
            r[5] = 0.0


def _mut_perturb_ts(files, summary):
    files["tracks.csv"][1][0][1] += 1e-6


def _mut_binding_inconsistent(files, summary):
    files["tracks.csv"][1][1][8] = 1920  # image_width 变化


def _mut_drop_binding_col(files, summary):
    hdr, rows = files["tracks.csv"]
    idx = hdr.index("coordinate_system")
    hdr.pop(idx)
    for r in rows:
        r.pop(idx)


def _mut_camera_col_while_unbound(files, summary):
    hdr, rows = files["tracks.csv"]
    hdr.append("camera_id")
    for r in rows:
        r.append("cam_fake")


def _mut_dup_curve_frame(files, summary):
    _, rows = files["count_curve.csv"]
    rows.append(list(rows[0]))


def _mut_gap_curve_frame(files, summary):
    _, rows = files["count_curve.csv"]
    for r in rows:
        if r[0] == 2:
            r[0] = 6  # 帧 ID 跳号 + 超出预期范围


def _mut_tracks_rows_mismatch(files, summary):
    _, rows = files["tracks.csv"]
    rows.append([2, 2 / FPS, 999, 300.0, 200.0, 380.0, 400.0, 0.5,
                 3840, 2160, COORD_SYSTEM])  # curve 帧 2 nt=2，实际 3 行
    summary["tracked_persons"] += 1


def _mut_dets_nonfinite(files, summary):
    files["dets.csv"][1][0][1] = float("inf")


def _mut_summary_remove_field(key):
    def m(files, summary):
        summary.pop(key)
    return m


def _mut_summary_rounded_fps(files, summary):
    summary["fps"] = 30


def _mut_summary_fake_calibration(files, summary):
    summary["calibration"] = {"calibrated": True,
                              "calibration_id": "fake_calib_001"}


def _mut_summary_bad_persons(key):
    def m(files, summary):
        summary[key] = None
    return m


def _mut_summary_bound_without_id(files, summary):
    summary["camera_binding"] = "bound"


def _mut_summary_unbound_with_id(files, summary):
    summary["camera_id"] = "cam_fake"


def _mut_summary_ratio_mismatch(files, summary):
    summary["track_obs_to_det_ratio"] = 0.5


# ---------- 用例 ----------

def test_fixture_passes():
    d = _write_model_dir(Path(tempfile.mkdtemp()))
    assert ve.validate_model_dir(d) == []


VIOLATIONS = [
    ("旧 ts 列名（tracks）", _mut_rename_ts),
    ("旧 ts 列名（dets，未经适配器）", _mut_legacy_dets_ts),
    ("track_id=-1 哨兵", _mut_add_bad_id(-1)),
    ("track_id=0 保留值", _mut_add_bad_id(0)),
    ("frame_status 缺帧", _mut_drop_status_row),
    ("frame_status 非法状态值", _mut_bad_status_value),
    ("推理失败帧计数写 0（当有效空场）", _mut_invalid_frame_counts_zero),
    ("缺帧计数写 0（当有效空场）", _mut_missing_frame_counts_zero),
    ("有效空场计数留空", _mut_empty_field_blank),
    ("数量比算术破裂", _mut_break_ratio_arith),
    ("数量比越界", _mut_ratio_out_of_range),
    ("数量比记录与重算不一致", _mut_ratio_mismatch),
    ("空场帧数量比非空", _mut_ratio_empty_field_nonblank),
    ("时间戳非 frame_id/fps 全精度", _mut_perturb_ts),
    ("绑定列整列不一致", _mut_binding_inconsistent),
    ("绑定列缺失", _mut_drop_binding_col),
    ("unbound 样本输出 camera_id 列", _mut_camera_col_while_unbound),
    ("count_curve 帧 ID 重复", _mut_dup_curve_frame),
    ("count_curve 帧 ID 跳号", _mut_gap_curve_frame),
    ("tracks 行数与帧级计数不符", _mut_tracks_rows_mismatch),
    ("dets 含非有限值", _mut_dets_nonfinite),
    ("summary 缺 session_id", _mut_summary_remove_field("session_id")),
    ("summary 缺 run_version", _mut_summary_remove_field("run_version")),
    ("summary 缺 source_id", _mut_summary_remove_field("source_id")),
    ("summary fps 被取整", _mut_summary_rounded_fps),
    ("虚构标定参数", _mut_summary_fake_calibration),
    ("detected_persons 非整数", _mut_summary_bad_persons("detected_persons")),
    ("tracked_persons 非整数", _mut_summary_bad_persons("tracked_persons")),
    ("camera_binding=bound 但 camera_id 空", _mut_summary_bound_without_id),
    ("camera_binding=unbound 但 camera_id 非空",
     _mut_summary_unbound_with_id),
    ("summary 数量比与行数重算不一致", _mut_summary_ratio_mismatch),
]


def test_validator_rejects_violations():
    for frag, mutate in VIOLATIONS:
        d = _write_model_dir(Path(tempfile.mkdtemp()), mutate=mutate)
        errs = ve.validate_model_dir(d)
        assert errs, f"缺陷未检出: {frag}"
        print(f"  [已检出] {frag}: {errs[0]}")


def test_timestamp_full_precision_formula():
    d = _write_model_dir(Path(tempfile.mkdtemp()))
    with open(d / "tracks.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            fid = int(r["frame_id"])
            assert float(r["timestamp_s"]) == fid / FPS  # 全精度等值
            assert math.isfinite(float(r["timestamp_s"]))


def test_unassigned_dets_preserved():
    """未关联检出只留在 dets 层：帧 0 有 2 检出 1 轨迹，dets 不得丢行。"""
    d = _write_model_dir(Path(tempfile.mkdtemp()))
    assert ve.validate_model_dir(d) == []
    s = json.loads((d / "run_summary.json").read_text(encoding="utf-8"))
    assert s["detected_persons"] == 5 and s["tracked_persons"] == 4
    assert s["unassigned_dets"] == 1
    assert abs(s["track_obs_to_det_ratio"] - 0.8) < 1e-9
    assert s["camera_binding"] == "unbound" and s["camera_id"] is None


def test_fps_hard_guard():
    assert ve.resolve_fps(30.00738186164609, None) == \
        (30.00738186164609, "video_metadata")
    assert ve.resolve_fps(None, 25.0) == (25.0, "explicit_override")
    for bad in (0.0, -1.0, float("nan"), float("inf"), 2000.0, None):
        try:
            ve.resolve_fps(bad, None)
            raise AssertionError(f"非法 FPS 竟被接受: {bad!r}")
        except SystemExit:
            pass


def test_source_registry_and_video_gate(tmp_path=None):
    tmp = Path(tempfile.mkdtemp())
    reg = tmp / "registry.json"
    reg.write_text(json.dumps({"version": 1, "sources": [
        {"sha256": "ab" * 32, "source_id": "src_x",
         "authorization": "test"}]}), encoding="utf-8")
    old = ve.SOURCE_REGISTRY
    ve.SOURCE_REGISTRY = reg
    try:
        entry = ve.load_source_registry().get("ab" * 32)
        assert entry and entry["source_id"] == "src_x"
        # 临时库不应包含真实视频条目
        full = ("08ce59bd6eadded491e0a6c25e77efa9c2ab4588f5bac66dd99ee87594c"
                "8db03")
        assert full not in ve.load_source_registry()
    finally:
        ve.SOURCE_REGISTRY = old
    # 正式登记库可加载且完整 sha 可查
    real_reg = ve.load_source_registry()
    full = "08ce59bd6eadded491e0a6c25e77efa9c2ab4588f5bac66dd99ee87594c8db03"
    assert full in real_reg and real_reg[full]["source_id"] == \
        "src_sample04_firefestival"


def test_legacy_ts_adapter():
    src = Path(tempfile.mkdtemp())
    with open(src / "dets_b0.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["frame_id", "x1", "y1", "x2", "y2", "conf", "ts"])
        w.writerow([0, 1.0, 2.0, 3.0, 4.0, 0.5, 0.0])
    dst = src / "converted"
    trace = ve.legacy_ts_adapter(src, dst)
    assert trace["converted"][0]["rows"] == 1
    with open(dst / "dets_b0.csv", encoding="utf-8") as f:
        rd = csv.reader(f)
        assert next(rd)[-1] == "timestamp_s"
    assert (dst / "legacy_adapter_trace.json").exists()


def test_consumer_load_tracks_accepts_fixture():
    d = _write_model_dir(Path(tempfile.mkdtemp()))
    rows, meta = zm.load_tracks(d / "tracks.csv")
    assert len(rows) == 4
    assert all(r["track_id"] >= 1 for r in rows)
    assert meta["coordinate_system"] == COORD_SYSTEM
    assert meta.get("camera_id") is None  # unbound → 列省略
    fs = zm.load_frame_status(d / "frame_status.csv")
    assert fs[3] == "invalid" and fs[4] == "missing" and fs[1] == "valid"


def test_consumer_load_run_metadata_accepts_summary():
    d = _write_model_dir(Path(tempfile.mkdtemp()))
    m = zm.load_run_metadata(d / "run_summary.json")
    assert m["fps"] == FPS and m["n_frames"] == 6
    assert m["session_id"] == "sess_test"
    assert m["detected_persons"] == 5 and m["tracked_persons"] == 4


def test_consumer_hard_rejects_legacy_and_bad_ids():
    d = _write_model_dir(Path(tempfile.mkdtemp()), mutate=_mut_rename_ts)
    try:
        zm.load_tracks(d / "tracks.csv")
        raise AssertionError("旧 ts 列名竟被消费端接受")
    except ValueError:
        pass
    d2 = _write_model_dir(Path(tempfile.mkdtemp()) / "b",
                          mutate=_mut_add_bad_id(-1))
    try:
        zm.load_tracks(d2 / "tracks.csv")
        raise AssertionError("track_id=-1 竟被消费端接受")
    except ValueError:
        pass


def test_real_video_smoke():
    if os.environ.get("RQ3_REAL_SMOKE") != "1":
        print("  [跳过] 真实视频冒烟（需 RQ3_REAL_SMOKE=1）")
        return
    video = REPO.parent / "data" / "raw" / "baseline_video_sample04.mp4"
    if not video.exists():
        print("  [跳过] 授权视频不在本机")
        return
    out = Path(tempfile.mkdtemp()) / "smoke"
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    r = subprocess.run(
        [sys.executable, str(REPO / "scripts" / "rq3_video_eval.py"),
         "--video", str(video), "--outdir", str(out),
         "--models", "B0", "--max-frames", "48",
         "--session-id", "sess_smoke_test"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=str(REPO), env=env)
    assert r.returncode == 0, r.stderr[-2000:]
    assert ve.validate_model_dir(out / "b0", expected_frames=48) == []
    m = zm.load_run_metadata(out / "b0" / "run_summary.json")
    assert m["fps"] > 0 and m["n_frames"] >= 48
    s = json.loads((out / "b0" / "run_summary.json").read_text(encoding="utf-8"))
    assert s["camera_binding"] == "unbound" and s["hook_missed_frames"] == 0
    assert s["det_hook_frames"] + s["infer_fail_frames"] + \
        s["hook_missed_frames"] == s["frames_processed"]
    print(f"  [冒烟通过] {r.stdout[-300:]}")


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
